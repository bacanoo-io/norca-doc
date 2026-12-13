---
title: "Federation configuration"
linkTitle: "Configuration"
weight: 2
description: "The federation block of the server configuration: every key, what it requires (TLS for RPC, ACLs, the system bus), the leaf port and the firewall, the certificates of the regions, the storage of the bus, what a reload changes, and a three-region example."
---

A federation is turned on by the `federation` block in the `server` block of every server of every region.
**The block is the same in every region** except `labels` and `weight`, which describe the region itself.

```hcl
server {
  enabled = true

  federation {
    origin         = "eu"                    # required
    regions        = ["eu", "us", "ap"]      # required, includes the own region
    origin_servers = []                      # optional: leaf addresses of the origin; empty = from Serf
    labels         = { tier = "gold" }       # this region's labels (advice)
    weight         = 100                     # this region's weight (advice)
    allowed_kinds  = []                      # operator kinds allowed in a package, beyond the built-in ones
  }
}
```

## Keys

| Key | Default | Meaning |
| --- | --- | --- |
| `origin` | required | The region that holds the sources of the packages and the pointer, and the hub of the leaf node tree. Must be in `regions` |
| `regions` | required | Every region of the federation, the own one included. A region name holds letters, digits, dashes and underscores only; names that differ only in case are the same region |
| `origin_servers` | `[]` | The leaf addresses of the origin's servers, `host:port` or `nats-leaf://host:port`. Empty: taken from the Serf tags of the origin's servers. Use it when Serf can't reach the origin, or to pin the addresses |
| `labels` | `{}` | Labels of this region, for the [advice](/docs/federation/advice) (`place -label`) |
| `weight` | `0` | Weight of this region in the ranking of the advice; not negative |
| `allowed_kinds` | `[]` | Object kinds of operators that a [package](/docs/federation/packages#what-a-package-may-hold) may hold, beyond the built-in configuration kinds. An entry is a bare kind name (`DNSRecord`) and allows that name in every group. List only kinds whose operator writes data and starts no job |

> [!NOTE]
> **`allowed_kinds` is used twice:** a publish checks the package against the `allowed_kinds` of the
> origin's block, and each region checks it against its own block when it
> [applies the package](/docs/federation/applying#what-the-servers-check). A built-in name in another group (`example.io/Tenant`) is an operator's kind and needs
> its name (`Tenant`) in the list; the record and volume kinds stay refused even when listed. `labels` and
> `weight` are checked and kept for the advice, which is planned.

**What the agent refuses:**

- a missing `origin` or `regions`, an `origin` not in `regions`, or a list without the own region;
- a region name the bus can't take, a region named twice, and two region pairs whose names join to the same
  `<source>_<destination>` text (`a_b` and `c`, `a` and `b_c`): they would share a durable consumer;
- an entry of `origin_servers` with a user, a path, a query, a fragment, surrounding whitespace, another
  URL scheme, or no valid port, and one address given twice;
- a negative `weight`, and an empty or repeated entry of `allowed_kinds`;
- an unknown key (`server.federation: ...`).

## Requirements

| Requirement | Why | Message when it is missing |
| --- | --- | --- |
| `tls { rpc = true }` with a server certificate | The regions authenticate each other by certificate | `federation needs tls.rpc: the regions authenticate each other by certificate` |
| `acl { enabled = true }` | The endpoints of the configuration packages need tokens | `federation needs acl.enabled: its endpoints need tokens` |
| The system bus (`server.bus` not disabled) | The federation runs on the bus | `server.federation needs the system bus, but server.bus is disabled (enabled = false)` |
| One CA for every region | Each side checks the other's certificate against its RPC CA | the link is refused ([certificates](#certificates)) |

## Ports and network

| Port | Default | Between the regions |
| --- | --- | --- |
| Leaf port of the bus, `ports.bus_leafnode` | `4652` | Open on the **origin's servers** to the servers of every spoke. Open it on every region's servers if the origin may move |
| Serf, `ports.serf` | `4648` | Between all servers of all regions (Serf WAN) |
| RPC, `ports.rpc` | `4647` | Between all servers of all regions (`-region` forwarding, the mTLS roots) |

- **The block turns the leaf listener on**, also when `bus.leafnodes` is off.
- **Change data capture stays explicit.** When the listener runs only because of the block, the leaf
  readers of [change data capture](/docs/features/change-data-capture) are refused: `a leaf node of the
  change feed needs bus.leafnodes enabled: the leaf listener runs only for the federation`.
- **The network between regions** is a full-mesh VPN (WireGuard, Headscale, Nebula) or public addresses
  with TLS. Serf wants every server to see every other server, so private networks behind NAT without a
  VPN do not work.

## Certificates

The federation uses the **server certificates of the RPC TLS**; it needs no certificate of its own. Every
region's certificates must come from **one CA**, so each side can verify the other.

| Side | Checks |
| --- | --- |
| The origin, accepting a link | A verified chain that names `server.<r>.norca` for **exactly one** region `r` of `regions` other than its own. A link without a certificate, with the certificate of its own region, of a region not in the list, or naming several regions of the list is refused |
| A spoke, dialing the origin | The origin's certificate names `server.<origin>.norca` |

**A refused link** is logged on the accepting server as `bus federation link refused`, at most once a minute
per remote host, with the reason. A spoke dials with its own check in place of the standard host name
check, so NATS logs a warning about an insecure leaf remote TLS: it is expected.

**A CA that is no longer trusted** ([shutting out a node CA](/docs/configuration/tls#shutting-out-a-node-ca)) closes the links of its
certificates on the next TLS reload.

## Storage of the bus

```hcl
server {
  bus {
    federation_max_bytes = "1GiB"   # the default
  }
}
```

`bus.federation_max_bytes` is the JetStream limit of the account `FEDERATION`. It must be positive, and the
storage plan of the bus counts it only when the `federation` block is set: a plan that does not fit names
it among the keys to lower. NATS counts the limit once per replica of every stream: the 10 versions a region keeps, of at most
8 MiB each, are 240 MiB at 3 replicas, besides the pointer, the history and the summaries.

## Reload

| Change | Takes effect |
| --- | --- |
| `origin` | At once on SIGHUP: the remotes dial the new origin and the leaders [move the origin](/docs/federation/origin#moving-the-origin) |
| `regions` | At once: the accounts of the bus are reloaded, **the clients of the bus reconnect once**, and every link is checked again under the new list |
| `origin_servers` | At once: the remote dials the new addresses |
| `labels`, `weight`, `allowed_kinds` | At once. A publish whose checks run while `regions`, `allowed_kinds` or `origin` change is refused with `409`, and nothing is published |
| Adding or removing the whole block | **After a restart** of the server; a reload only warns: `the federation block applies only after a restart` |
| `bus.federation_max_bytes`, `ports.bus_leafnode` | After a restart of the server |
| The TLS certificates | At once: the hub closes links it now refuses, a spoke checks the hub of its open link again and dials it again when it is refused |

**An invalid block on reload** aborts the reload of the server configuration: the agent logs `failed to
convert server config` and keeps running with the old configuration.

**A change of the remote addresses** (an origin server added or removed for good) is a bus reload and
costs one reconnect of that server's bus clients. A member that failed but did not leave stays in the
list, so a Serf flap causes no reload.

## A three-region example

The origin `eu` and the spokes `us` and `ap`. Every server of every region has, besides its usual
configuration:

```hcl
# eu: every server
region = "eu"

server {
  enabled = true
  federation {
    origin  = "eu"
    regions = ["eu", "us", "ap"]
    labels  = { tier = "gold", continent = "europe" }
    weight  = 100
  }
}

tls {
  http      = true
  rpc       = true
  ca_file   = "/etc/norca.d/tls/ca.pem"          # the same CA in every region
  cert_file = "/etc/norca.d/tls/server.pem"      # names server.eu.norca
  key_file  = "/etc/norca.d/tls/server-key.pem"
  verify_server_hostname = true
}

acl {
  enabled = true
}
```

```hcl
# us: every server (ap alike, with its own region, labels and weight)
region = "us"

server {
  enabled = true
  federation {
    origin  = "eu"
    regions = ["eu", "us", "ap"]
    labels  = { tier = "gold", continent = "america" }
    weight  = 80
  }
}
# tls with a certificate that names server.us.norca, acl as in eu
```

The regions are joined over Serf as for any [multi-region](/docs/deployer/multi-region) setup
(`server_join` or `norca server join` with the address of a server of another region).

**Check it** on a server of `us`:

```shell
norca operator bus status
```

```text
Server            = us-1.us
...
Leaf Node Port    = 4652
TLS               = true
JetStream Domain  = fed-us
...

Federation Links
Region  Server     Address          Direction  RTT
eu      eu-1       10.1.0.10:4652   out        12ms
```

On a server of `eu`, the links of `us` and `ap` show with the direction `in`. The streams of the account
`FEDERATION` are listed in the stream table with the account `FEDERATION`. See
[operations](/docs/federation/operations).

**With the deployer:** its [regional mode](/docs/federation/deployer-and-rigger#the-regional-mode) writes
this block from the plan's `federation` keys, opens the ports to the other regions, keeps a token file
per region and writes the region's configuration binding; the [regional federation example](/docs/deployer/examples/federation) sets up three regions.
