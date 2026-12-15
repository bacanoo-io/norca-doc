---
title: "discovery Block"
linkTitle: "discovery"
description: "The discovery block of a service sets the topology preference and overflow rule of lookups in the region, and whether instances that are not ready are discoverable."
---

**Placement:**

- `job -> group -> service -> discovery`
- `job -> group -> task -> service -> discovery`

The `discovery` block (Norca) tells the consumers of the native catalog how to choose among the
instances of a service of the `nomad` provider: the built-in DNS, templates and the Task API, the HTTP
API with `near=self`, the Consul-compatible API with `near=_agent` and native mTLS upstreams. See
[topology-aware routing](/docs/features/service-discovery/topology) for how the tiers are built. The
settings are copied into every registration of the service. Discovery is region-local: a lookup answers
with instances of the caller's region only.

```hcl
service {
  name     = "api"
  port     = "http"
  provider = "nomad"

  discovery {
    prefer            = "datacenter"
    min_local         = 2
    overflow_fraction = 0.3
    include_not_ready = false
  }
}
```

## `discovery` Parameters

- `prefer` `(string: "none")` - Topology preference relative to the caller:

  - `none` - no preference: every eligible instance of the region;
  - `datacenter` - the instances in the caller's datacenter, then the rest of the region;
  - `region` - like `none`: every eligible instance of the region.

- `min_local` `(int: 0)` - Number of eligible instances the caller's datacenter must hold before the
  rest of the region is left out. Values below 1 act as 1. Must not be negative.

- `overflow_fraction` `(float: <server default>)` - Fraction of all eligible instances of the region the
  caller's datacenter must hold before the rest of the region is left out, between 0 and 1; **`0` disables the rule.** When unset,
  the servers fill in their
  [`default_overflow_fraction`](/docs/configuration/native_service_discovery#server-block) (0.2 unless
  configured) when the job is registered, so the stored job carries a concrete value.

- `include_not_ready` `(bool: false)` - Makes instances discoverable even when they are not healthy or
  not yet ready, for stateful clusters whose members must find each other before they are ready.

There is no `failover`: a `discovery` block that names failover regions is refused when the job is
parsed, validated or registered, in HCL and in JSON, with `discovery failover is not supported: service
discovery is region-local`.

## Requirements

- The service must use `provider = "nomad"`.
- The caller's datacenter is the [`datacenter`](/docs/configuration) of its node. Model
  one availability zone as one datacenter.

## `discovery` Examples

### Stay in the datacenter while two instances are healthy there

```hcl
discovery {
  prefer    = "datacenter"
  min_local = 2
}
```

### A cluster whose members discover each other at startup

```hcl
service {
  name     = "nats-cluster"
  port     = "cluster"
  provider = "nomad"

  discovery {
    include_not_ready = true
  }
}
```
