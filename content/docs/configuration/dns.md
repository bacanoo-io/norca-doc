---
title: "dns Block"
linkTitle: "dns"
description: "The dns block of the client configuration runs the built-in DNS server that answers from the native service catalog."
---

**Placement:** `client -> dns`

In a plan of the deployer, the block is a key of [`client_settings`](/docs/deployer/configuration#client-blocks-of-norca), without `token`.

The `dns` block (Norca) configures the [built-in DNS server](/docs/features/service-discovery/dns) of a
client. The server answers `<service>.service.norca` names (and optionally `*.service.consul` names) with
the healthy instances of the native catalog, over UDP and TCP. **It is off by default.**

```hcl
client {
  dns {
    enabled       = true
    bind          = "127.0.0.1:8600"
    domain        = "norca"
    consul_compat = true
    recursors     = ["10.0.0.2"]
    ttl           = "5s"
    namespaces    = ["default", "prod"]
  }
}
```

## `dns` Parameters

- `enabled` `(bool: false)` - Starts the DNS server.

- `bind` `(string: "127.0.0.1:8600")` - The `host:port` to listen on, over UDP and TCP.

- `domain` `(string: "norca")` - The DNS domain of the native catalog. Leading and trailing dots are
  ignored.

- `consul_compat` `(bool: false)` - Also answers `<service>.service[.<datacenter>].consul` names. The
  datacenter label is the region of the client (a name of another region gets `REFUSED`), or a
  datacenter of the local region with
  [`consul_compat { datacenter_from = "datacenter" }`](/docs/configuration/consul_compat). Cannot be used
  with `domain = "consul"`.

- `recursors` `(array<string>: [])` - Nameservers (`host` or `host:port`, port 53 by default) that
  queries outside the served domains are forwarded to, when the query asks for recursion. Without
  recursors such queries are refused.

- `ttl` `(string: "5s")` - TTL of the answers, and the minimum TTL of the SOA record (the negative cache
  TTL). Must be a non-negative duration.

- `namespaces` `(array<string>: ["default"])` - Namespaces the server answers for. The first one is used
  for names without a namespace; names of other namespaces are refused. Case makes no difference, as in
  the names that are looked up. (Norca) **The entries after the
  first may be patterns**: `*` matches any characters, `?` one character, `[...]` one of a set, so
  `"team-*"` answers for every namespace whose name starts with `team-`, and a new
  [tenant](/docs/features/tenants) namespace of that name needs no change of the clients; `"*"`
  answers for every namespace. The first entry must be a namespace name, not a pattern; an invalid
  pattern is refused when the agent starts. **The queries are not authenticated:** whoever can reach
  the server learns the addresses of the services of every namespace the list allows, so allow only
  the namespaces whose addresses may be known on the node.

- `token` `(string: "")` - ACL token used to read the catalog, a token of the client's region. Defaults
  to the identity of the node, which can read the services of every namespace of its own region (the
  `namespaces` setting limits what is answered). The
  [native mTLS](/docs/features/native-mtls/sidecar) sidecars of the client read the catalog with it too.

The server answers for the region of its client only: service discovery is region-local. A name of
another region (`<service>.service.<namespace>.<region>.norca`, or a `.consul` name whose datacenter is
another region) gets `REFUSED`, as a name of a namespace it does not serve; it is never forwarded.

## `dns` Examples

### Three namespaces, no recursion

```hcl
client {
  dns {
    enabled    = true
    namespaces = ["default", "apps", "observability"]
  }
}
```

### A catalog token

```hcl
client {
  dns {
    enabled = true
    token   = "<secret ID of a token of the region with read-job>"
  }
}
```
