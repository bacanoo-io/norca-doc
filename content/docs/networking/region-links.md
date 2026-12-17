---
title: "Region links"
linkTitle: "Region Links"
description: "Link services of independent Norca regions over mTLS through Envoy: a region exports a service to named peer regions, and a peer imports it as a local service of its mesh."
---

Every region is its own cluster: [native mTLS](/docs/features/native-mtls) and
[service discovery](/docs/networking/service-discovery) are region-local, and a sidecar trusts the
certificates of its own region only. **A region link connects a service of one region to the mesh
clients of another**, over mTLS through Envoy, with the
[region-link module](https://github.com/bacanoo-io/norca-registry/blob/main/modules/region-link/README.md)
of the [norca registry](/docs/rigger/norca-registry). A region **exports** a local service to named
peer regions; a peer **imports** it as a local service that its mesh clients reach through their
sidecars. Any TCP protocol passes, for example the replication of a database between two regions, or
an application that writes into several regions.

The regions stay independent:

- **No trust root, token or secret is shared** between them. Each region trusts the public CA bundles
  of its peers, given as values (in git), and **only the link listeners trust them**: the trust
  bundle of a region still holds its own CAs only.
- **No Norca control traffic crosses a link.** Jobs, the catalog, intentions and Variables stay in
  their region; a link carries the connections of applications only.
- **One release of the module per region**, each with that region's values, applied by that region's
  servers.

Requirements: Norca 0.3.0 or later, native mTLS on the servers of every linked region (it is on by
default), bridge networking on the nodes of the link groups
([CNI plugins](/docs/networking#bridge-networking)), and Envoy on those nodes, as an image or a binary.
**Norca does not ship Envoy.**

## How a link works

A link connects a caller region to a receiver region, for one exported service. Here region `eu` calls
the PostgreSQL that region `us` exports as `db`:

```mermaid
flowchart LR
  subgraph EU["Caller region eu"]
    C["billing (mesh client)"] -->|"mesh mTLS"| S1["sidecar of us-db"]
    S1 -->|"127.0.0.1:19100"| O["outbound link Envoy<br/>(group outbound)"]
  end
  subgraph US["Receiver region us"]
    I["inbound link Envoy<br/>(group inbound, link port 8443)"] -->|"chain (db, eu)<br/>127.0.0.1:19001"| S2["sidecar of region-link-in"]
    S2 -->|"mesh mTLS"| P["postgres"]
  end
  O -->|"mTLS, SNI db.eu.us.link"| I
```

**Export (the receiver).** The inbound link Envoy listens on the link port (8443) of its nodes and
requires a client certificate. Each export has one filter chain per peer it names, chosen by the
SNI name. A chain admits only a certificate that chains to that peer's CA bundle and carries the
SPIFFE ID of that peer's outbound group; **a name with no chain is closed**. The chain hands the
stream to a local port, where the sidecar of the service `region-link-in` takes it into the mesh of
the receiver. So **the receiver's intentions decide what a link reaches**.

**Import (the caller).** Each import is a local service, `<peer>-<service>` by default (`us-db`), in
mode `sidecar`. Its sidecar accepts the mesh clients of the caller with mesh mTLS and enforces the
caller's intentions. It forwards to the outbound link Envoy on `127.0.0.1`, which calls the peer's link
gateways over TLS: it presents the outbound group's workload certificate, sends the SNI name of the
import, and accepts only a gateway that chains to the peer's CA bundle and carries the SPIFFE ID of the
peer's inbound group.

A region may export and import at once. Each link is configured on both sides.

## The identities

The job of the module (`region-link` by default) has two groups, one per direction, and Norca gives
each group its own workload identity:

| Group | Exists when | SPIFFE ID | Role |
| --- | --- | --- | --- |
| `inbound` | `exports` is not empty | `spiffe://<trust domain>/ns/<namespace>/job/<job>/group/inbound` | The link gateway, with the certificate of the service `region-link`: the callers verify this identity |
| `outbound` | `imports` is not empty | `spiffe://<trust domain>/ns/<namespace>/job/<job>/group/outbound` | The link client, with the certificate of the service `region-link-out`: the receivers admit this identity |

**The SNI name of a link** is `<export>.<caller region>.<receiver region>.link`, with the region names
in lower case: `eu` calls `us`'s `db` as `db.eu.us.link`, `us` calls `eu`'s `api` as `api.us.eu.link`.
The name selects one filter chain of the receiver, and that chain trusts only that caller's CA bundle
and SPIFFE ID: **a peer that sends another peer's name fails the chain's certificate check.**

The module builds a peer's identities from `peers.<region>`: its `trust_domain`, `namespace`, `job`,
`inbound_group` and `outbound_group`. They default to Norca's default trust domain of the region name
(lower case, characters other than `a-z 0-9 . _ -` as `-`, then `.norca`: `eu.norca`), `default`,
`region-link`, `inbound` and `outbound`. **Give `trust_domain` when the peer's servers set
[`mtls { trust_domain }`](/docs/configuration/mtls#mtls-parameters).**

## The values of both regions

`us` exports PostgreSQL to `eu` as `db`; `eu` exports its orders API to `us` as `api`. Both releases are
in the namespace `default` with the job `region-link`, which the defaults of `peers` assume.

{{< tabs >}}
{{< tab name="Region us" >}}

```hcl
exports = [
  { name = "db", service = "postgres", peers = ["eu"] },
]

imports = [
  { peer = "eu", service = "api",
    addresses = ["gw1.eu.example.net:8443", "gw2.eu.example.net:8443"] },
]

peers = {
  eu = {
    # norca mtls roots -pem, in eu
    ca_bundle = <<-EOT
      -----BEGIN CERTIFICATE-----
      ...
      -----END CERTIFICATE-----
    EOT
  }
}
```

{{< /tab >}}
{{< tab name="Region eu" >}}

```hcl
exports = [
  { name = "api", service = "orders-api", peers = ["us"] },
]

imports = [
  { peer = "us", service = "db", addresses = ["gw1.us.example.net:8443"] },
]

peers = {
  us = {
    # norca mtls roots -pem, in us
    ca_bundle = <<-EOT
      -----BEGIN CERTIFICATE-----
      ...
      -----END CERTIFICATE-----
    EOT
  }
}
```

{{< /tab >}}
{{< /tabs >}}

What the two sides agree on, for `eu`'s import of `us`'s `db`:

| | In the caller's values (`eu`) | In the receiver's values (`us`) |
| --- | --- | --- |
| The export | `imports[].service = "db"` | `exports[].name = "db"` |
| The receiver | `imports[].peer = "us"`, a key of `peers` | `us`'s own region name |
| The caller | `eu`'s own region name | `exports[].peers` names `eu`, a key of `peers` |
| The gateways | `imports[].addresses`: `us`'s inbound nodes, `host:port` on the link port (IPv4) | `port`, `host_network` and the placement of the inbound group |
| The identities | `peers.us`: trust domain, namespace, job and inbound group of `us`'s release | `peers.eu`: trust domain, namespace, job and outbound group of `eu`'s release |

**`peers` has no default**: every export and import names a peer, and a release without any link
(`exports` and `imports` both empty) is refused. Unknown peers, duplicate local names, region names
that differ only in case, CA bundles without a certificate, IPv6 gateway addresses,
`distinct_hosts = false` with more than one instance of a group with a static port, and ports that
collide are refused before rendering, with a message.

## Install

One release per region, in each region's own cluster, with that region's values:

```shell
# in region us (a server of us as NORCA_ADDR)
norca rigger registry sync global
norca rigger install norca/region-link --name region-link -f us.vars.hcl
# in region eu (a server of eu as NORCA_ADDR)
norca rigger registry sync global
norca rigger install norca/region-link --name region-link -f eu.vars.hcl
```

`rigger module render <module> -f <values> --region us` prints the job and the Envoy configurations
without a cluster.

### In a GitOps stack

One stack serves every region: it installs the module, and **each region's values are in
`regions/<region>.vars.hcl` of the stack**, which Rigger reads by itself in that region
([values per region](/docs/rigger/stack-language#values-per-region)). The CA bundle of each region is a
file of the stack that every peer reads:

```plaintext
links/
├── stack.hcl
├── variables.hcl
├── files/ca/
│   ├── eu.pem        # norca mtls roots -pem, in eu
│   └── us.pem        # norca mtls roots -pem, in us
└── regions/
    ├── eu.vars.hcl
    └── us.vars.hcl
```

```hcl {filename="stack.hcl"}
rigger {
  name = "links"
}

module "region-link" {
  source  = "norca/region-link"
  version = "~> 0.1"
  enabled = length(var.link_peers) > 0
  values = {
    exports = var.link_exports
    imports = var.link_imports
    peers   = { for p in var.link_peers : p => { ca_bundle = file("files/ca/${p}.pem") } }
  }
}
```

```hcl {filename="variables.hcl"}
variable "link_exports" {
  description = "The services this region exports to its peers."
  type        = any
  default     = []
}

variable "link_imports" {
  description = "The services this region imports from its peers."
  type        = any
  default     = []
}

variable "link_peers" {
  description = "The peer regions; the CA bundle of each is files/ca/<region>.pem."
  type        = list(string)
  default     = []
}
```

{{< tabs >}}
{{< tab name="regions/us.vars.hcl" >}}

```hcl
link_exports = [
  { name = "db", service = "postgres", peers = ["eu"] },
]

link_imports = [
  { peer = "eu", service = "api", addresses = ["gw1.eu.example.net:8443", "gw2.eu.example.net:8443"] },
]

link_peers = ["eu"]
```

{{< /tab >}}
{{< tab name="regions/eu.vars.hcl" >}}

```hcl
link_exports = [
  { name = "api", service = "orders-api", peers = ["us"] },
]

link_imports = [
  { peer = "us", service = "db", addresses = ["gw1.us.example.net:8443"] },
]

link_peers = ["us"]
```

{{< /tab >}}
{{< /tabs >}}

- `enabled` leaves the release out in a region without links, so `rigger stack validate`, which
  evaluates the stack without a region file, passes too.
- A peer whose release is not the default one (another namespace, job or trust domain) gets those keys
  in the `for` expression, from a variable of the region file.
- One GitOps binding, the same in every region, applies the stack
  ([one repository for several regions](/docs/gitops/stack-bindings#one-repository-for-several-regions));
  `rigger stack render . --region eu` shows what `eu` gets.

## Intentions in both regions

The intentions of each region decide, as for any mesh connection: **without an intention that
allows, a sidecar denies**.

- **In the receiver**, a link reaches an exported service as the service `region-link` of the
  namespace of the release. For `us`'s export of `postgres` in the namespace `data`, with the release
  in `default`:

  ```shell
  norca service intention create -namespace data default/region-link postgres
  ```

- **In the caller**, a local client reaches an import as its local name, a service of the namespace of
  the release. For `eu`'s client `billing` in the namespace `apps` and the import `us-db`:

  ```shell
  norca service intention create -namespace default apps/billing us-db
  ```

  The client's sidecar has an upstream of it:

  ```hcl
  mtls {
    mode = "sidecar"
    upstream "us-db" {
      service    = "us-db"
      namespace  = "default"
      local_port = 5432
    }
  }
  ```

**The receiver admits a peer region's link, not single remote workloads**: which callers of the peer
use the link is decided by the peer's own intentions. See [intentions](/docs/features/native-mtls/intentions).

## CA bundles

A peer's `ca_bundle` is the PEM text of every root of the peer's trust bundle, from the peer's cluster:

```shell
norca mtls roots -pem > files/ca/us.pem     # in region us
```

[`norca mtls roots -pem`](/docs/commands/mtls/roots) prints the active, the prepared and the retired
roots. Commit the file, which the [stack above](#in-a-gitops-stack) reads (for a release installed by
hand, its text is `peers.us.ca_bundle`), and apply the releases of every region that links with `us`.
The roots are public; no key leaves the region.

**The bundles are a Variable, not a part of the job.** The module writes them into the Variable
`nomad/jobs/<job_name>` in the namespace of the release, one item per peer. The link tasks read it with
their workload identity, without an ACL policy, and the link Envoys take each bundle through
file-based SDS: **a new bundle is in force for the next TLS handshake, without a restart, and
established links stay.** So applying a new `ca_bundle` changes the Variable only, and **no allocation
is replaced**. The Variable belongs to the release; applying the release again restores it. Without
the whole Variable the link task waits and does not start; a peer's missing item does not block it,
and that peer's links fail until the item is back (see [troubleshooting](#troubleshooting)).

**The CA bundle is the only value of a link that does not touch the job.** Everything else is a part
of it, the Envoy configuration included, and a change replaces allocations: see
[what still interrupts links](#what-still-interrupts-links).

**A renewal under the same CA needs nothing**: the link Envoys read their certificate and key through
file-based SDS too, and take a renewed certificate without a restart and without dropping a link.

## Rotating a CA without interruption

The [CA of a region rotates in two steps](/docs/features/native-mtls#how-it-works), so that its
peers trust the new CA before it signs anything. For a rotation in `us` by hand:

{{% steps %}}

### Prepare the next CA

```shell-session
$ norca mtls ca prepare                     # in us
Prepared certificate authority 8b0d6e1f-3c4a-4f5e-9a7b-0c2d1e3f4a5b: it is in the trust bundle and signs nothing until it is activated
```

The new CA enters `us`'s trust bundle and signs nothing yet.

### Give it to the peers

```shell
norca mtls roots -pem > files/ca/us.pem     # in us: the old and the new root
```

Commit the file and apply the releases of every peer of `us`. Their Variables change; **their links stay
up**.

### Activate it

```shell
norca mtls ca activate -root-id 8b0d6e1f-3c4a-4f5e-9a7b-0c2d1e3f4a5b    # in us
```

The new CA signs, the clients of `us` issue the certificates of their tasks again with it, and the old
CA retires. The peers trust both already.

Activate soon after the peers hold the new root. A CA prepared by hand and never activated is
activated by the leader once the active CA reaches two thirds of its lifetime; its own lifetime
started at the preparation, so an old prepared CA brings the next rotation early.

### Drop the retired CA later

Once the retired CA has left `us`'s trust bundle (`leaf_cert_ttl` plus one hour after the activation),
`norca mtls roots -pem` no longer prints it: update the peers again.

{{% /steps %}}

**The automatic rotation of the leader works the same way**: at two thirds of the CA's lifetime
(`ca_cert_ttl`, 5 years by default) it prepares the next CA, and activates it
[`ca_activation_delay`](/docs/configuration/mtls#mtls-parameters) later (30 days by default). Watch
for a prepared CA and update the peers within that delay:

- `norca mtls roots` shows its state `prepared`;
- the gauge [`norca.server.mtls.ca.prepared`](/docs/operations/metrics-reference#server-metrics) is 1;
- the [event stream](/docs/api/events#norca-extensions) topic `MTLSRoot` has an `MTLSRootUpserted`
  event.

When less than `leaf_cert_ttl` is left of the active CA, the leader activates the prepared CA early,
without waiting for the delay, and logs a warning, so that the active CA never expires; with no CA
prepared by then, it creates and activates the next one in one step, also with a warning.
`ca_activation_delay = "0"` turns the two steps off.

### What still interrupts links

No step above replaces an allocation or closes a link. These changes do:

- [`norca mtls ca rotate`](/docs/commands/mtls/ca-rotate) prepares and activates in one step, and so does
  the automatic rotation with `ca_activation_delay = "0"`: the peers refuse the certificates of the new
  CA until their values hold it. **New links fail until then**; established links stay until they end.
- **A change of the trust domain** rotates the CA in one step and changes the SPIFFE IDs the peers
  admit: their `trust_domain` values change with it, a change to a group as below.
- **Any change to a group.** The job holds the Envoy configuration of each group, so every value it is
  made of changes the job: adding or removing an export or a peer of an export (the inbound group); any
  change to the imports, a new gateway address included (the outbound group); a peer's `trust_domain`,
  `namespace`, `job` or group (the groups that link with it); `port` and `host_network` (the inbound
  group); `local_port_base`, the metrics values, `envoy_image`, `envoy_log_level` and
  `envoy_resources` (both groups). Norca replaces the allocations of each changed group one at a time,
  and **the links through a replaced instance are closed**; their clients connect again. With one
  instance (`inbound_count` or `outbound_count` of 1) that direction is down while its instance is
  replaced.

**Run two or more instances of each group**, on different nodes, and **list every gateway of the peer
in the callers' `addresses`**: then the other instances carry new links while one is replaced. Only
`ca_bundle` changes without a replacement.

## Ports and placement

- **On a node the module publishes the link port** (`port`, 8443, static, on `host_network` when given:
  the interface the peer regions reach), **one port per injected sidecar**, and, with
  `metrics_enabled`, the metrics listeners. **No port without mTLS is published** apart from the
  metrics listeners, and the Envoy admin interface is local to its group.
- **The link port is reached over IPv4.** The groups run in Norca's
  [bridge network](/docs/networking#bridge-networking), which has no IPv6: the node maps the link port
  to the link Envoy over IPv4 only, a `host_network` needs an IPv4 address, and the outbound Envoys
  reach their gateways over IPv4. A gateway address is an IPv4 address or a DNS name, of which only the
  A records count; an IPv6 address is refused.
- **The sidecar ports**: Norca publishes the inbound listener of each injected sidecar on a dynamic
  port of the node's default network (`mtls-proxy-<service>`), which takes mesh mTLS only: one in the
  inbound group (`mtls-proxy-region-link-in`), one per import in the outbound group
  (`mtls-proxy-<local name>`). The mesh clients of the region reach them as every sidecar, in the
  clients' dynamic port range; the peer regions need only the link port.
- **The local ports** are inside the groups' network namespaces only and never published, from
  `local_port_base` (19000):

  | Port | Is |
  | --- | --- |
  | `local_port_base` (19000) | The inbound mesh service `region-link-in` |
  | `local_port_base + 1` and up (19001-) | The exports, one each |
  | `local_port_base + 90` (19090) | The outbound identity service `region-link-out` |
  | `local_port_base + 91` (19091) | With `metrics_enabled`, the Envoy admin interface of each group, on `127.0.0.1` only |
  | `local_port_base + 100` and up (19100-) | The imports, one each |

  **The span `local_port_base` to `local_port_base + 99 + <number of imports>` stays outside the
  clients' dynamic port range** ([`min_dynamic_port`](/docs/configuration/client) to
  [`max_dynamic_port`](/docs/configuration/client), 20000 to 32000 by default), because the injected
  sidecars listen on a dynamic port in the same network namespace. The module refuses that span in
  20000-32000, and a link port in that range with `host_network`. **The check knows the default range
  only**: on clients with another range, choose `local_port_base` so that the span is outside it.
- **Placement**: `datacenters`, `node_pool` and `constraints` place both groups, for example on the
  gateway nodes the peers reach; `inbound_count` and `outbound_count` set the instances, on different
  nodes by default (`distinct_hosts`). Two instances of a group with a static port (the link port, a
  static `metrics_port`) never share a node, so `distinct_hosts = false` with more than one of them is
  refused.
- **Memory**: each group runs its link Envoy (200 MHz / 128 MB by default) and one injected sidecar
  per mesh service (100 MHz / 128 MB each): one in the inbound group, **one per import** in the
  outbound group.

The service `region-link-out` shows in the catalog with an empty address and the port 19090, on which
nothing listens: it carries the identity of the outbound group only.

## Envoy

The link Envoys run with `envoy_driver` (`docker` by default, `podman`, or `exec` with `envoy_binary`,
an Envoy installed on the nodes), in the network namespace of their group, with a static configuration
that the task's templates write.

**The image and the log level default to the node meta of the sidecars**,
`norca.mtls.envoy_image` and `norca.mtls.envoy_log_level`; when a node does not set them, the client
fills in Norca's defaults (`docker.io/envoyproxy/envoy:v1.40.1`, `info`), as for every task
([Envoy image](/docs/features/native-mtls/sidecar#envoy-image)). `envoy_image` and `envoy_log_level` set
them for the release.

**Health checks.** The outbound Envoy checks each gateway address of an import with a **plain TCP
connection** every 10 seconds (2 failures take it out, 1 success brings it back). A link goes only to
a gateway that passes; when every gateway fails, a new link fails at once. Every IPv4 address a DNS
name resolves to is a gateway of its own. A link whose gateway refuses the connection or the TLS handshake
is attempted again on the next passing gateway: at most three attempts, and with IP addresses only, at
most one per address. The check does not use TLS, because a TLS check would pass the gateway and open
a connection to the exported service each time. So **a gateway with a wrong certificate or CA bundle
passes the check**; it shows only when a client connects, in the TLS statistics, and in the log at
`debug`.

**Idle links.** A link that carries no byte for an hour is closed: Envoy's TCP proxy default, which the
link Envoys and every mesh sidecar on the way keep. Keep long-lived idle connections, such as those of
a connection pool, alive below that.

## Metrics

With `metrics_enabled = true` each link Envoy serves `GET /stats/prometheus`, and nothing else, on the
port `metrics` of its group (dynamic, or `metrics_port` for the inbound group and `metrics_port + 1`
for the outbound group, on the default network of the node), registered as a service tagged
`metrics`: `region-link-metrics` for the inbound group and `region-link-out-metrics` for the outbound
group. The [otel-collector module](/docs/rigger/norca-registry#otel-collector) scrapes them with

```hcl
region_link_metrics_services = ["region-link-metrics", "region-link-out-metrics"]
```

and the namespace of the release in its `discovery_namespaces`. The scrape job of each service is
named after it, so the metrics carry `job="region-link-metrics"` and `job="region-link-out-metrics"`.

The statistics are Envoy's, named after the links:

| Statistic | Of |
| --- | --- |
| `tcp.export_<export>_<peer>.*` | The connections and bytes of one export and peer (inbound) |
| `tcp.import_<peer>_<service>.*` | The connections and bytes of one import (outbound) |
| `cluster.import_<peer>_<service>.health_check.*`, `.membership_healthy` | The health of the gateways of one import |
| `cluster.import_<peer>_<service>.ssl.*` | The TLS handshakes with the gateways of one import |
| `listener.0.0.0.0_<port>.ssl.*`, `.no_filter_chain_match` | The TLS handshakes of the callers, and names with no chain (inbound) |

In the Prometheus format Envoy writes them as `envoy_tcp_*`, `envoy_cluster_*` and `envoy_listener_*`
with the name as a label (`envoy_cluster_name="import_us_db"`).

## Limits

- **No failover between regions.** An import reaches the gateways of one peer region. When that region
  is down, the import is down; no other region takes over its traffic.
- **Mesh clients only.** An import is reached only through an upstream of a client's sidecar, so the
  caller's intentions always apply. No port of an import without mTLS is published on a node: its
  local port stays in the group's network namespace, its sidecar's port takes mesh mTLS only. There is
  no plain-DNS path to it.
- **IPv4 only**: the links go over IPv4, because the bridge network of the link groups has no IPv6.
- **Application traffic only.** No Norca control traffic crosses a link, and nothing is discovered
  across regions: the peers' gateway addresses and exported names are values.
- **TCP only**, as native mTLS: no HTTP routing and no L7 intentions.
- One release per region; the module never installs into several regions in one request.

## Troubleshooting

Start with the job, the logs of a link Envoy and the Variable:

```shell
norca job status region-link                          # groups inbound and outbound, task link and the sidecars
norca service info region-link                        # the link listener on each inbound node, with its port
norca alloc logs <alloc> link                         # the link Envoy
norca var get -namespace default nomad/jobs/region-link   # the peers' CA bundles, one item per peer
```

| Symptom | Cause | What to check |
| --- | --- | --- |
| The receiver closes the connection at the start of the handshake, without a certificate error | **Unknown SNI name**: no chain for it. The caller's `imports[].service` is not an export name of the receiver, the export's `peers` does not name the caller, or a region name differs | `no_filter_chain_match` of the inbound listener; the SNI names in the output `export_chains` of the receiver and `import_routes` of the caller (`rigger module render`) |
| The TLS handshake fails at the caller: the gateway's certificate is refused | **The caller's `peers.<receiver>`** lacks the receiver's CA (after `norca mtls ca rotate` in the receiver, or an activation before the caller took the new root), or its `trust_domain`, `namespace`, `job` or `inbound_group` does not match the receiver's release | The outbound Envoy of the caller verifies: `cluster.import_<peer>_<service>.ssl.fail_verify_error` (CA) and `.ssl.fail_verify_san` (identity); at debug it logs `verify cert failed` (`unable to get local issuer certificate`, or `SAN matcher`). The receiver sees only a TLS alert |
| The TLS handshake fails at the receiver: the caller's certificate is refused | **The receiver's `peers.<caller>`** lacks the caller's CA (after a rotation in the caller), or its `trust_domain`, `namespace`, `job` or `outbound_group` does not match the caller's release | The inbound Envoy of the receiver verifies: `listener.0.0.0.0_<port>.ssl.fail_verify_error` and `.ssl.fail_verify_san`; at debug it logs `verify cert failed` with `CERTIFICATE_VERIFY_FAILED`. The caller sees only a TLS alert. Compare `norca mtls roots -pem` in the peer with the peer's item of the Variable |
| The handshake passes, then the connection closes | **An intention denies**: in the receiver from `region-link` to the exported service, or in the caller from the client to the import | `norca service intention check -namespace data default/region-link postgres` in the receiver, `norca service intention check -namespace default apps/billing us-db` in the caller |
| A new link fails at once | Every gateway of the import fails its health check: the receiver's inbound group is down or its link port is not reachable | `health_check.failure` and `membership_healthy` of the cluster `import_<peer>_<service>` |
| The link task does not start | The whole Variable `nomad/jobs/<job_name>` is missing: the bundle templates wait | `norca var get`; apply the release again |
| A peer's links fail at the handshake while the others work | The peer's item of the Variable is missing: its bundle file is empty. A running link Envoy keeps its last bundle; a task that starts starts, and that peer's links fail until the item is back | `norca var get`; apply the release again |

**A refused certificate is not logged at the default level `info`**: the link Envoys log verification
failures at `debug` only. Set `envoy_log_level = "debug"` for the release while you look, or read the
statistics ([metrics](#metrics)).

## Reference

- The module:
  [region-link README](https://github.com/bacanoo-io/norca-registry/blob/main/modules/region-link/README.md)
  (all variables, outputs and checks).
- The CA: [`norca mtls`](/docs/commands/mtls), [`server { mtls }`](/docs/configuration/mtls),
  [mTLS HTTP API](/docs/api/mtls).
- Intentions and sidecars: [native mTLS](/docs/features/native-mtls),
  [`norca service intention`](/docs/commands/service/intention).
