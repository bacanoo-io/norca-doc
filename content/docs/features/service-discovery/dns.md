---
title: "Built-in DNS"
weight: 2
description: "A DNS server on every client that answers service names from the native catalog with healthy instances."
---

## What and why

Many applications and tools find their peers by DNS name, and configurations written for Consul often
contain `*.service.consul` names. Nomad v1.6.5 has no DNS interface for its native catalog.

Every Norca client can run a DNS server that answers `<service>.service.norca` names from the native
catalog, with A, AAAA and SRV records of the healthy instances of its region, ordered by topology.
Optionally it answers `*.service.consul` names as well, so existing configurations keep
working during a migration. **The server is off by default.**

## How it works

```mermaid
flowchart LR
  q["Query: api.service.prod.norca"] --> dns["Built-in DNS (client)"]
  dns --> parse{"In a served zone?"}
  parse -->|"no"| rec["Recursors, or REFUSED"]
  parse -->|"yes"| cache["Catalog cache"]
  cache -->|"first lookup, then blocking queries"| servers["Servers of the region"]
  cache --> sel["Healthy instances, topology order"]
  sel --> answer["A / AAAA / SRV / CNAME"]
```

**Names.** With the default domain `norca` (configurable with `domain`):

| Name | Answer |
| --- | --- |
| `<service>.service.norca` | Instances of the service in the first namespace of `namespaces` (default `default`), in the client's region |
| `<service>.service.<namespace>.norca` | The same in the given namespace |
| `<service>.service.<namespace>.<region>.norca` | The same, naming the client's region; a name of another region gets `REFUSED` |
| `<tag>.<service>.service...` | Only instances registered with the tag |
| `_<service>._<tag>.service...` | RFC 2782 style SRV name; `_tcp` and `_udp` mean no tag filter |
| `<hex IP>.addr.norca` | The address of an SRV target |
| `<service>.service[.<datacenter>].consul` | With `consul_compat = true`: the same in Consul's naming. The optional label is the client's region (another region gets `REFUSED`), or a datacenter of the local region with `client { consul_compat { datacenter_from = "datacenter" } }`. |
| `<service>.service[.<namespace>.ns][.<datacenter>.dc].consul` | (Norca) With `consul_compat = true`: Consul's labeled form, for a namespace other than the first of `namespaces` and, optionally, a datacenter (as above) |

**Records.** A and AAAA queries return the addresses of the instances (each address once, in random
order). SRV queries return one record per instance with its port; the target is
`<hex IP>.addr.<domain>`, and its address is in the additional section. An instance whose address is a
host name, such as an [external service](/docs/features/service-discovery/external-services) of kind
`alias`, is answered with a CNAME record; a name has a CNAME only when no instance has an IP address.

An answer has 1000 records at most, and fewer when the names are long: of a service with more
instances, a random part.

**Names have no case.** `Web.service.norca` and `web.service.norca` find the service `Web`, and when a
service `web` exists as well, the instances of both. The same holds for the namespace, a tag and a
datacenter in a name. The API, templates and the
[Consul-compatible API](/docs/features/service-discovery/consul-compatible-api) ask for the exact name.

**Which instances.** **Only healthy instances** (and those of services with
`discovery { include_not_ready = true }`) **are returned**, all of the client's own region, selected by
the [topology preference](/docs/features/service-discovery/topology) of the service. A service without
eligible instances in the region answers `NXDOMAIN`; the answer never comes from another region.

**Regions.** Service discovery is region-local: every region is its own cluster, and the server answers
only for the region of its client. A name of another region, or a `.consul` name whose datacenter is
another region, is answered with `REFUSED`, as a name of a namespace it does not serve; it is never
forwarded.

**Namespaces.** The server answers only for the namespaces in `namespaces`; a name in any other
namespace is answered with `REFUSED`. The entries after the first may be patterns (`"team-*"`, `"*"`),
so the namespaces of new [tenants](/docs/features/tenants) can be answered without a change of every
client; the first entry, the namespace of names without one, must be a name. The queries are not
authenticated, so the list also decides which namespaces' service addresses can be learned on the
node.

```hcl
client {
  dns {
    enabled    = true
    namespaces = ["default", "team-*"]   # default first, then every team namespace
  }
}
```

With this configuration, `api.service.team-a.norca` and, with `consul_compat = true`,
`api.service.team-a.ns.consul` resolve to the instances of `api` in the namespace `team-a`.

**Other names.** Queries outside the served zones are forwarded to the `recursors` when the query asks
for recursion; without recursors they are refused.

**Cache.** The client keeps the registrations of each looked-up service in memory and keeps them up to
date with blocking queries, so repeated answers don't reach the servers. An entry that is not used for
five minutes is dropped. A name that no service has is not kept up to date: it is asked for again when
it is looked up, so **a service that is registered for the first time is found within 30 seconds**.

**Unknown names are limited**, so that lookups of random names don't take the memory of the client: 4096
different names without a service at a time, and 1024 of one client address. Over the limit, new names are
answered with `SERVFAIL` until the others have not been asked for during 5 seconds. Services that are in
use are answered as always.

**Authorization.** The cache reads the catalog with the `token` of the `dns` block, or with the
identity of the node, which can read the services of every namespace of its region. A `token` is a token
of the client's region with `read-job` on the namespaces answered.

**TTL.** Answers and the negative-cache TTL of the SOA record use `ttl` (default 5 seconds).

## Example

```hcl {filename="client.hcl"}
client {
  dns {
    enabled    = true
    bind       = "127.0.0.1:8600"
    namespaces = ["default", "apps", "observability"]
    recursors  = ["10.0.0.2"]
  }
}
```

```shell
dig @127.0.0.1 -p 8600 test-app.service.apps.norca SRV
dig @127.0.0.1 -p 8600 _test-app._tcp.service.apps.norca SRV
dig @127.0.0.1 -p 8600 test-app.service.apps.eu-1.norca A   # on a client of eu-1; REFUSED elsewhere
```

To use the server as the resolver of the host for the `norca` zone only, point a forwarding resolver
(for example systemd-resolved, dnsmasq or unbound) at `127.0.0.1:8600` for that zone.

## Configuration reference

All keys are in the `client { dns { ... } }` block. Full reference: [dns](/docs/configuration/dns).

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `enabled` | bool | `false` | Start the DNS server. |
| `bind` | string | `"127.0.0.1:8600"` | Address to listen on, over UDP and TCP. |
| `domain` | string | `"norca"` | Domain of the native catalog. |
| `consul_compat` | bool | `false` | Answer `*.service.consul` names as well. Not allowed with `domain = "consul"`. |
| `recursors` | list(string) | `[]` | Nameservers (`host` or `host:port`) for other names. |
| `ttl` | duration | `"5s"` | TTL of the answers. |
| `namespaces` | list(string) | `["default"]` | Namespaces answered for; the first is used for names without a namespace and must be a name, the others may be patterns (`*`, `?`, `[...]`). |
| `token` | string | node identity | ACL token of the region used to read the catalog. Also used by native mTLS sidecars. |

## CLI and API

The DNS server has no CLI or API of its own. Check what it would return with
[`norca service info -healthy`](/docs/commands/service/info) or
[`GET /v1/service/:name?healthy=true&near=self`](/docs/api/services#norca-extensions) on the same
client.

## Limits and status

- The server listens on the host (by default on the loopback address). **Workloads in `bridge` networking
  do not get it as their nameserver**; the design deferred that, as `resolv.conf` has no port field and
  cannot be limited to one zone. Workloads use templates, the Task API or environment variables
  instead.
- No PTR, TXT or other record types; DNSSEC is not supported.
- Consul's prepared query (`*.query.consul`), node (`*.node.consul`) and other Consul DNS names are not
  answered.

## Design

[Consul independence – plan, item 2](/docs/design/consul-independence-plan#2-built-in-dns).
