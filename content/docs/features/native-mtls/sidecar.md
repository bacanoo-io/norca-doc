---
title: "Sidecar and upstreams"
linkTitle: "Sidecar and upstreams"
weight: 2
description: "The Envoy sidecar of native mTLS and its upstreams to other services of the region."
aliases:
  - /docs/features/native-mtls/sidecar-and-gateway/
---

Norca issues every workload of a task group with an `mtls` service a short-lived SPIFFE certificate
(`spiffe://<trust-domain>/ns/<namespace>/job/<job>/group/<group>`, plus the DNS names
`<service>.service.<namespace>[.<region>].norca` of its mtls services) and decides with `ServiceIntention`
objects who may connect to whom. Applications can use the certificate themselves (`mode = "app"`, see the
[`api/mtls` Go library](/docs/features/native-mtls/app-mode)), or let an Envoy sidecar do it
(`mode = "sidecar"`). This page covers the sidecar mode and its upstreams, all in one region. No Consul is
involved.

Design and implementation notes:
[Consul independence – plan, item 5](/docs/design/consul-independence-plan#5-native-mtls-and-service-authorization).

## Sidecar mode

```hcl
job "web" {
  group "web" {
    network {
      mode = "bridge"
    }

    service {
      name     = "web"
      port     = "8080"          # the port the application listens on inside the group network namespace
      provider = "nomad"

      mtls {
        mode = "sidecar"

        upstream "api" {
          service    = "api"     # in the namespace of the job, in this region
          local_port = 9001      # the application connects to 127.0.0.1:9001
        }

        upstream "db" {
          service    = "postgres"
          namespace  = "data"
          local_port = 5432
        }
      }
    }

    task "web" {
      driver = "docker"
      config {
        image = "example/web:1"
      }
    }
  }
}
```

When the job is registered, the servers add to the group:

- a prestart sidecar task `mtls-proxy-<service>` (kind `mtls-proxy:<service>`, driver docker, or podman if the
  group only uses podman) running the official Envoy image, 100 MHz / 128 MB;
- a dynamic port `mtls-proxy-<service>` for the inbound listener of the sidecar.

The service is registered in the catalog with the address and port of the sidecar, so everybody reaching
it through the catalog, the [built-in DNS](/docs/features/service-discovery/dns) or the
[Consul-compatible layer](/docs/features/service-discovery/consul-compatible-api) connects with mTLS. Its
registrations carry the meta `norca-mtls = "sidecar"` (`"app"` for app mode services).

The sidecar:

- **inbound**: terminates mTLS on the injected port, requires a client certificate signed by a CA of the
  trust bundle of the region, authorizes the peer with the service intentions of the namespace and forwards
  the plain TCP stream to `127.0.0.1:<port>` of the application;
- **upstreams**: listens on `127.0.0.1:<local_port>` in the network namespace of the group and opens an mTLS
  connection to a healthy instance of the upstream service, with its workload certificate; it verifies that
  the server certificate carries `<service>.service.<namespace>.<region>.norca` of its own region and is
  signed by a CA of the trust bundle of the region, and sends that name as SNI.

```mermaid
flowchart LR
  subgraph g1["Group web (bridge network)"]
    app1["web"] -->|"127.0.0.1:9001"| sc1["mtls-proxy-web (Envoy)"]
  end
  subgraph g2["Group api (bridge network)"]
    sc2["mtls-proxy-api (Envoy): mTLS + intentions"] -->|"plain TCP 127.0.0.1:8080"| app2["api"]
  end
  sc1 -->|"mTLS, SNI api.service.default.global.norca"| sc2
```

> [!WARNING]
> **The application port should not be mapped to the host**: use a port number (`port = "8080"`) or a group port
> label without a host mapping, otherwise the application is also reachable without mTLS. Service checks of
> the native provider still use the application port.

**Changing `mtls` blocks of sidecar services is a destructive update, except for the upstreams.**
Adding, removing or changing an upstream is an in-place update: the running Envoy takes the new list,
and the listeners of the other upstreams, with their connections, stay. Intentions, upstream instances,
certificate renewals and CA rotations are applied to the running Envoy without restarting it too.

### Authorization

Intentions are evaluated like the `api/mtls` library: the most specific matching intention decides (exact
destination, then exact source namespace, then exact source service), deny wins at equal specificity, and
without a matching intention the connection is denied. The source namespace comes from the SPIFFE ID of the
peer certificate, the source services from its DNS names. See
[service intentions](/docs/features/native-mtls/intentions) for the details.

```shell
norca service intention create web api
norca service intention create -deny 'batch/*' api
```

Intentions are regional: they are stored in the Raft state of one region and, like every object of a
region, are not copied to other regions. A write goes to the region of the agent the CLI talks to, and the
sidecars of a region enforce only the intentions stored in that region. The source of an intention has no
region: a sidecar trusts only certificates of its own region, so it matches services of that region. To
apply the same rules in every region, create them in each region.

A change applies to new connections within about a second. The intentions are part of the inbound listener,
so a change to the intentions of the service replaces it: connections that were established before keep
running on the previous listener version until Envoy has drained it (`--drain-time-s`, 600 s by default), then
they are closed and the clients reconnect under the new rules. Changes to intentions of other services, new
certificates and changed upstream instances don't touch the listener. **Restart the sidecar task to cut the
existing connections immediately.**

### Envoy image

The image is set by node meta, so air-gapped clusters can use a mirror and pin a digest:

| Node meta | Default |
| --- | --- |
| `norca.mtls.envoy_image` | unset: built from the four keys below |
| `norca.mtls.envoy_registry` | `docker.io` |
| `norca.mtls.envoy_repository` | `envoyproxy/envoy` |
| `norca.mtls.envoy_tag` | `v1.40.1` |
| `norca.mtls.envoy_digest` | unset (`sha256:...` to pin) |
| `norca.mtls.envoy_log_level` | `info` |

```hcl
client {
  meta {
    "norca.mtls.envoy_registry" = "registry.internal:5000"
    "norca.mtls.envoy_digest"   = "sha256:..."
  }
}
```

**Norca does not distribute Envoy**; the client pulls the image like any other task image.

**The client fills in `norca.mtls.envoy_image` and `norca.mtls.envoy_log_level` for every task**: when
a node does not set them, `${meta.norca.mtls.envoy_image}` and `${meta.norca.mtls.envoy_log_level}`
read the defaults above (the image built from the four keys) in the configuration and the environment
of any task, so a job that runs Envoy itself, such as the links of the
[region-link module](/docs/networking/region-links#envoy), uses the same image as the sidecars. The
servers see only the meta a node sets: a constraint or an affinity on these keys does not get the
defaults.

**Do not set a node meta key `norca` or `norca.mtls`.** Because the client always fills in the two keys
above, the meta of every task holds `norca.mtls.envoy_image` and `norca.mtls.envoy_log_level`. HCL2
interpolation reads dotted meta keys as nested objects, so `meta.norca` and `meta.norca.mtls` are
objects there, and the value of a key `norca` or `norca.mtls` conflicts with them: the object wins and
the value is lost to `${meta...}`.

To change the resources, the driver or anything else of the proxy task, define the task in the group yourself
with `kind = "mtls-proxy:<service>"`; the servers then don't inject one. Its
configuration is in `${NORCA_SECRETS_DIR}/envoy/bootstrap.json`.

### How the client configures Envoy

The client writes Envoy's configuration as files in `secrets/envoy` of the Envoy task (file-based xDS): a
static bootstrap whose listeners and clusters come from files, one endpoint file per upstream, and the
certificate, key and trust bundle as SDS files. It replaces a file atomically and only when its content
changes, and Envoy reloads it. It reads the certificate and its key from one version of the pair, so the
two always match. Once a second, and right after an intention change, the client renders the
configuration from the intentions of the namespace and the healthy instances of the upstreams, which it
follows with blocking queries. The first configuration waits up to 10 seconds for the servers; **until
intentions are known, every inbound connection is denied.** Envoy keeps its last configuration when the
client restarts.

## Within the region

Native mTLS is region-local. **An upstream names a service of the job's region**: its sidecar trusts the
CAs of its own region's trust bundle only, and the leader of a region serves and trusts the roots of its
region only. There is no gateway between regions; every region is its own cluster. These are refused when
the job is parsed, validated or registered (HCL or JSON):

| Input | Message |
| --- | --- |
| `upstream "x" { region = "..." }` | `mtls upstream region is not supported: workload mTLS is region-local` |
| `upstream "x" { gateway = "..." }` | `mtls upstream gateway is not supported: workload mTLS is region-local` |
| `mtls { mode = "gateway" }` | `mtls mode "gateway" is not supported: workload mTLS is region-local` |

To reach a service of another region, link the regions with the region-link module: a peer imports
the service as a local service of its own region, which an upstream names as any other.
See [region links](/docs/networking/region-links).

## Across the datacenters of a region

A region may span several datacenters. The CA, the trust bundle and the intentions belong to the
region, so the sidecars of all its datacenters trust each other with no further setting.

**Which instances an upstream reaches** is decided by the
[`discovery`](/docs/job-specification/discovery) block of the destination service, as for the built-in
DNS: with `prefer = "datacenter"` the sidecar connects to the healthy instances in the datacenter of
its own client, and adds the rest of the region while fewer than `min_local` instances, or less than
`overflow_fraction` of all instances, are there. Only instances that accept mTLS count. Without a
`discovery` block every healthy instance of the region is an endpoint. The sidecar follows the catalog
and selects again within about a second when instances come, go or change their health. The rules are
in [topology-aware routing](/docs/features/service-discovery/topology).

```hcl
service {
  name     = "db"
  port     = "db"
  provider = "nomad"

  mtls {
    mode = "sidecar"
  }

  discovery {
    prefer = "datacenter"   # the caller's datacenter first
  }
}
```

**Ports.** A sidecar connects to the inbound port of the destination sidecar, a dynamic port of the
allocation (20000-32000 by default), or to the port of an `app` mode service. When instances of
another datacenter can be selected (no `discovery` block, or an overflow), those ports must be open
between the networks of the datacenters: with the deployer's `open_ephemeral_ports`,
`ephemeral_cidrs` (default `cluster_cidrs`) must cover every datacenter of the region. See the
[firewall table](/docs/deployer/networking-and-tuning#firewall) and
[multi-datacenter](/docs/deployer/multi-datacenter).

## Limits

- TCP only: no HTTP routing, retries or L7 intentions.
- One sidecar per sidecar mode service; all of them share the network namespace of the group, so the
  `local_port` values of a group must differ.
- Sidecar mode is only supported on group services with exactly one network.
- Upstreams reach services of the job's region only.
- Envoy's admin interface is disabled.

## Reference

- Job specification: [`mtls` block](/docs/job-specification/mtls).
- Agent configuration: [`server { mtls }`](/docs/configuration/mtls), [`client { dns { token } }`](/docs/configuration/dns).
- CLI: [`norca service intention`](/docs/commands/service/intention).
- HTTP API: [service intentions](/docs/api/service-intentions), [mTLS](/docs/api/mtls).
