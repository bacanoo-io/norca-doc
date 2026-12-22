---
title: "service_lookup Block"
linkTitle: "service_lookup"
description: "The \"service_lookup\" block makes a task wait for the healthy instances of a service of the built-in catalog and gives it their addresses (Norca)."
---

**Placement:**

- `job -> group -> task -> service_lookup`

The `service_lookup` block (Norca) makes a task wait, before it starts, until a service of the built-in
catalog has enough healthy instances, and gives the task their addresses as `${service.<label>.addresses}`,
`${service.<label>.address}` and `${service.<label>.count}` in its `env` and driver `config` (`args`
too). **The values are read once for each start of the task and stay as they are while it runs.** The block
can be repeated; the label names the lookup within the task. See
[Service lookups](/docs/features/service-discovery/lookups) for the full description.

```hcl
task "app" {
  service_lookup "sentinels" {
    service     = "cache-sentinel"
    datacenters = ["dc-1"]
    min         = 3
    timeout     = "5m"
  }

  env {
    REDIS_SENTINELS = "${service.sentinels.addresses}"
  }
}
```

## `service_lookup` Parameters

- `service` `(string: <required>)` - The name of the service in the catalog.

- `namespace` `(string: "")` - The namespace of the service. Empty is the namespace of the job. Reading
  another namespace needs `read-job` there.

- `datacenters` `(array<string>: [])` - Glob patterns (`"dc-*"`); only the instances in a matching
  datacenter count. Empty is every datacenter of the region. The lookup reads its own region only:
  service discovery is region-local.

- `tag` `(string: "")` - Only the instances that carry the tag count.

- `min` `(int: 1)` - The number of healthy instances to wait for; at least 1.

- `timeout` `(string: "5m")` - How long the task waits for `min` instances; must be positive. When it
  passes, the start fails with a recoverable `Task hook failed` event
  (`<service>: <n> of <min> healthy within <timeout>`) and the task's
  [`restart`](/docs/job-specification/restart) policy decides what follows.

- `exclude_self` `(bool: false)` - Leaves out the instances of the task's own allocation; `min` counts the
  instances that are left.

- `scheme` `(string: "")` - Put in front of every address: `scheme = "redis"` gives `redis://host:port`.

- `port` `(bool: true)` - `false` writes the host alone, without the port. An IPv6 host is written in
  brackets when the port is added.

- `separator` `(string: ",")` - Joins the addresses of `addresses`; must not be empty.

`service`, `namespace`, `datacenters` and `tag` take literal values: a runtime interpolation such as
`${NOMAD_JOB_NAME}` or `${node.datacenter}` is refused when the job is registered. A variable of the job
file (`var.cluster`) or of a Rigger module is resolved before the job is sent, so `service =
"${var.cluster}-peers"` works.

## References

| Reference | Value |
| --- | --- |
| `${service.<label>.addresses}` | Every selected instance, formatted, in the order of [topology-aware routing](/docs/features/service-discovery/topology), joined with `separator`. |
| `${service.<label>.address}` | The first of them. |
| `${service.<label>.count}` | The number of selected instances. |

A reference is allowed in the `env` of the task and in its driver `config`, including `args`, in the
`source` and `destination` paths of its `template` blocks, and in the `dns` block of the group's `network`,
which each task resolves with its own lookups.

**It is refused when the job is registered** in:

- the data of a `template` (the template reads the task's environment, which holds the resolved value);
- the source, destination, options and headers of an `artifact`, and the destination of a `volume_mount`;
- the `hostname` of the group's `network`;
- the `meta` of the job, a group or a task;
- services and checks, and the parts of the `connect` block of a group service that take interpolation.

A reference to a label the task does not have (in `dns`, a label no task of the group has), a malformed
reference and an unknown attribute are refused too. See
[service lookups](/docs/features/service-discovery/lookups#the-references).

## `service_lookup` Examples

### Peer bootstrap with a group service without checks

A lookup of a service of the task's own group can be met only when that service has no checks:

```hcl
group "kv" {
  count = 3

  network {
    port "cluster" {}
  }

  service {
    name     = "kv-cluster"
    port     = "cluster"
    provider = "nomad"
  }

  task "kv" {
    service_lookup "peers" {
      service      = "kv-cluster"
      exclude_self = true
      min          = 2
    }

    env {
      KV_ROUTES = "${service.peers.addresses}"
    }
  }
}
```

### Functions in HCL job files

`service_addresses(name, options)` and `service_address(name, options)` add a block with a generated
label to the task and return the reference:

```hcl
env {
  NATS_SERVERS = service_addresses("nats", { min = 3, scheme = "nats" })
}
```
