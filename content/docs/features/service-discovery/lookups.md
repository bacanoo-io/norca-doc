---
title: "Service lookups"
weight: 7
description: "A task waits at its start for the healthy instances of a service of the built-in catalog and reads their addresses from its environment, arguments and driver configuration; in a Rigger module the same functions also gate a task template."
---

## What and why

A **service lookup** makes a task wait until a service of the [native catalog](/docs/features/service-discovery/catalog)
has enough healthy instances, and gives the task their addresses **before it starts**. The task reads
them from its `env`, its `args` or its driver `config`, like any other value, with no template and no
client library.

Use it when a task needs the addresses of other instances at its first moment:

- **Peer bootstrap**: the members of a clustered service (a NATS cluster, an etcd or Redis Sentinel
  group) need the routes of their peers to form the cluster.
- **A client of a clustered service**: an application that takes a list of servers (`REDIS_SENTINELS`,
  `NATS_SERVERS`) and should not start before a quorum of them is up.

**The values are frozen at the start.** The addresses are read once for each start of the task and
stay as they are while it runs; a restart reads them again and may get other addresses. This suits a
service that has discovery of its own (a cluster protocol, a client library that follows Sentinel or
the NATS cluster) and needs the addresses only to find its first peers. A task that must follow the
catalog while it runs reads it with a [template](/docs/features/service-discovery/catalog) (`nomadService`)
or the DNS instead.

**Three ways to write it:**

- **A hand-written job** declares a [`service_lookup` block](#the-service_lookup-block) in the task and
  reads it with `${service.<label>.addresses}`.
- **An HCL job file** calls the [jobspec functions](#jobspec-functions) `service_addresses()` and
  `service_address()`, which write the block.
- **A Rigger module** calls functions of the same names, and the place of the call decides: in a job
  attribute they write a lookup, in a task template they keep a dynamic list and add the lookup to the
  task as a gate ([In a Rigger module](#in-a-rigger-module)).

## Lookup or template?

Both read the native catalog. The difference is **when** they read it and **what happens next**:

| | **Template** (`nomadService`) | **Service lookup** |
| --- | --- | --- |
| **When it reads** | Watches the catalog while the task runs | Once, before each start of the task |
| **After a change** | Renders again and follows its `change_mode` (restart, signal, script or nothing) | Nothing: the values stay frozen until the task starts again |
| **Waits for instances** | No: it renders what the catalog holds, an empty list included | Yes: the task stays pending until `min` healthy instances are there |
| **Too few instances** | The task starts with a short or empty list | `Service` events while it waits; after `timeout` the start fails and the restart policy decides |
| **Which instances** | Every instance, unless the client sets `default_healthy_only` or the query asks for healthy ones | Healthy instances only |
| **Where the value goes** | A file, or the environment with `env = true` | `env`, `args` and the driver `config`, directly |
| **Format** | Anything a Go template can write | `ip:port` joined with `separator`, with an optional `scheme://` |

**Use a lookup** when the task needs the addresses once, at its start, and must not start with half of
them: peer bootstrap (`exclude_self = true`, `min` = the other members), or a client that takes a list
of servers and then follows the cluster itself (Redis Sentinel, NATS, Kafka seed brokers). A change of
the topology does not restart the task.

**Use a template** when the task must follow the catalog while it runs and has no discovery of its
own: an upstream list in a proxy's configuration that a reload signal picks up, or a configuration file
where the addresses are one part among many.

**Use both** when a configuration file needs the addresses but the task must not start without them:
the lookup fills an environment variable, and the template writes it into the file.

```hcl
service_lookup "sentinels" {
  service = "cache-sentinel"
  min     = 3
}

env {
  REDIS_SENTINELS = "${service.sentinels.addresses}"
}

template {
  data        = "sentinels {{ env \"REDIS_SENTINELS\" }}\n"
  destination = "local/app.conf"
}
```

The lookup finishes before the template renders, so the file is written only once three sentinels are
healthy, and it does not change while the task runs.

**In short:** if the addresses must change while the task runs, use a template; if they are needed
once, but all of them, use a lookup. A Rigger module can have both from one call: a template that
follows the catalog and a task that does not start before the service is there
([In a Rigger module](#in-a-rigger-module)).

## The `service_lookup` block

A [`service_lookup`](/docs/job-specification/service_lookup) block belongs to a task. Its label is the
name that the references use:

```hcl
task "app" {
  driver = "docker"

  service_lookup "sentinels" {
    service     = "cache-sentinel"
    datacenters = ["dc-1"]
    min         = 3
    timeout     = "5m"
  }

  env {
    REDIS_SENTINELS = "${service.sentinels.addresses}"
  }

  config {
    image = "example/app:1.0"
  }
}
```

Before the task starts, the client reads the service `cache-sentinel` with the task's identity and waits
until three healthy instances are in `dc-1`. Then it starts the task with
`REDIS_SENTINELS=10.0.1.5:24811,10.0.1.6:21907,10.0.1.7:30122`.

| Attribute | Default | Meaning |
| --- | --- | --- |
| `service` | required | The name of the service in the catalog. |
| `namespace` | the namespace of the job | The namespace of the service. |
| `datacenters` | all datacenters of the region | A list of glob patterns (`"dc-*"`); only the instances in a matching datacenter count. |
| `tag` | none | Only the instances that carry this tag count. |
| `min` | `1` | The number of healthy instances to wait for; at least 1. |
| `timeout` | `"5m"` | How long the task waits for `min` instances; positive. |
| `exclude_self` | `false` | Leaves out the instances of the task's own allocation. |
| `scheme` | none | Put in front of every address: `scheme = "redis"` gives `redis://host:port`. |
| `port` | `true` | `false` writes the host alone, without the port. |
| `separator` | `","` | Joins the addresses of `addresses`; must not be empty. |

`service`, `namespace`, `datacenters` and `tag` take **literal values**: a runtime interpolation such as
`${node.datacenter}` is refused when the job is registered, while a variable of the job file or of a
Rigger module is resolved before the job is sent (`service = "${var.cluster}-peers"` works).

Only **healthy** instances are counted, in the namespace of the job (or `namespace`). The count also
includes the not-ready instances of a service whose `discovery` block sets `include_not_ready = true`.
A lookup reads its own region only, as every catalog read does: service discovery is region-local.

### The references

A lookup gives three values, named by the label of the block:

| Reference | Value |
| --- | --- |
| `${service.<label>.addresses}` | Every selected instance, formatted, in [topology order](#datacenters-and-order), joined with `separator`. |
| `${service.<label>.address}` | The first of them. |
| `${service.<label>.count}` | The number of selected instances. |

**Where a reference may appear:** in the `env` of the task and in its driver `config`, which includes
`args`. A reference may sit in the middle of a longer string (`"redis://${service.cache.address}/0"`).
Two more places take one:

- the `source` and `destination` paths of a `template` of the task;
- the [`dns` block](/docs/job-specification/network#dns-parameters) of the group's network. Each task of the
  group resolves it with its own lookups, so **every task that uses the DNS settings needs the lookup**: in a
  task without it the text stays as it is. The job is refused only when no task of the group has the lookup.

**Where it may not:** in these places the job is refused when it is registered, and the error names the
field.

- **The data of a template.** A template reads the environment of the task, which already holds the
  resolved value: write `env { SENTINELS = "${service.sentinels.addresses}" }` and read
  `{{ env "SENTINELS" }}` in the template. The lookup also finishes before the task's `template`
  blocks render.
- **An `artifact`** (its source, destination, options and headers) **and the destination of a
  `volume_mount`**: the client fetches the artifacts and mounts the volumes before it resolves the lookups.
- **The `hostname` of the group's network**, which is set before the tasks start.
- **The meta of the job, a group or a task, and the fields of a `service` and its `check` blocks**, the
  parts of the `connect` block of a group service that take interpolation included (the port and tags of the
  sidecar, the proxy, the upstreams, the gateway): services are registered without the lookups.
- A reference needs a lookup of the **same task**. A reference to an unknown label, a malformed
  reference such as `${service.cache}`, or an unknown attribute is refused at validation.

Every selected instance is in `addresses`, not only the first `min` of them. The values are not exported
into the process environment under their own names; they exist as the text you put them into.

## Datacenters and order

Without `datacenters` a lookup takes the healthy instances of **the whole region**; with it, only the
instances in a datacenter that matches one of the glob patterns. The order depends on the
[`discovery`](/docs/job-specification/discovery) block of the service:

- **With `prefer = "datacenter"`**, the instances in the datacenter of the client node that starts the
  task come first, then the rest of the region, each group in catalog order.
- **Without it** there is no ordering: the instances come in catalog order.

Unlike the [DNS](/docs/features/service-discovery/topology), a lookup **drops nothing**: there is no
overflow cut, and every eligible instance is in `addresses`.

Two independent installations of a service in one region (for example one Redis in `dc-1` and an
unrelated one in `dc-2`) must have **different service names**: the catalog of a region is shared by its
datacenters, and a lookup would mix the instances of both. One logical service spread over datacenters
keeps one name.

## `exclude_self`

`exclude_self = true` leaves out the instances that belong to the task's own allocation. `min` counts the
instances that are left. It is for a cluster whose members look for the **other** members:

```hcl
service_lookup "peers" {
  service      = "kv-cluster"
  exclude_self = true
  min          = 2
}
```

## A lookup of the job's own service: peer bootstrap

A group can wait for the instances of its own service, so that the members of a cluster find each other.
There is one rule: **a lookup can only be met if the service registers before the task runs.**

- A service of a **task**, and a **group service with checks**, become healthy only after the tasks run
  (the checks need them). Every member would wait for the others, and none would start.
- A **group service without checks** is registered with the group's network and can be met by the tasks
  of the group. **It is the supported pattern.**

```hcl
group "kv" {
  count = 3

  network {
    port "cluster" {}
  }

  # No check: the instance is in the catalog as soon as the allocation exists.
  service {
    name     = "kv-cluster"
    port     = "cluster"
    provider = "nomad"
  }

  task "kv" {
    driver = "docker"

    service_lookup "peers" {
      service      = "kv-cluster"
      exclude_self = true
      min          = 2
      scheme       = "kv-route"
    }

    env {
      KV_ROUTES = "${service.peers.addresses}"
    }

    config {
      image = "example/kv:1.0"
    }
  }
}
```

With `count = 3` every member waits for the two others. Because the group service has no check, the
instances do not wait for their tasks to become healthy, so the members can start together.

**Validation refuses a lookup that can never be met.** For a service of the job's own namespace that the
same group registers in a task or in a group service with checks, registering the job fails with:

```text
service_lookup "peers" of task "kv" waits for service "kv-cluster", which group "kv" registers in a task
or in a group service with checks, so it can never be met; only a group service without checks can be
waited for by its own group
```

The job is accepted when another group of it registers the service too and does not wait for it itself.

A lookup of a service of another job is not checked this way; a lookup of a service that never appears
simply times out.

## Events and timeouts

While a task waits, it shows task events of the type `Service`, at most one every 30 seconds, naming
every unmet lookup:

```text
Service    waiting for cache-sentinel: 1 of 3 healthy (dc-1)
```

The text is `waiting for <service>: <n> of <min> healthy`, with the datacenter filter in parentheses and the
last error of the catalog read after `; `, the lookups joined with `; `.

If the lookup has fewer than `min` instances when its `timeout` passes, the start fails with a `Task hook
failed` event:

```text
Task hook failed    cache-sentinel: 1 of 3 healthy within 5m
```

**The error is recoverable**, so the task's [`restart`](/docs/job-specification/restart) policy decides
what follows: the task starts again and resolves again, until the policy gives up and the allocation
follows its [`reschedule`](/docs/job-specification/reschedule) policy. A service that never existed (a
typo in a hand-written job) fails the same way, after the timeout.

| Case | Result |
| --- | --- |
| Fewer than `min` healthy instances within `timeout` | `Task hook failed` event; the restart policy retries |
| An instance becomes unhealthy after the start | Nothing; the value is frozen |
| The servers are unreachable while waiting | The client keeps trying until `timeout` |
| The task restarts | The lookup runs again and may give other addresses |
| The client restarts while the task runs | The task keeps running with its saved values and does not wait |
| The identity may not read the namespace | The lookup fails at once with the ACL error, with no wait |

## ACL

The lookup reads the catalog with the **workload identity** of the task, the same ACL rule as the
[Task API](/docs/features/service-discovery/catalog): a task can read the services of its own namespace
without any policy. To look up a service in **another namespace**, a policy bound to the job needs
`read-job` in that namespace. Without it the lookup fails at once with the
permission error; the restart policy then decides what follows, and the wait does not run to the
timeout.

## Jobspec functions

In an HCL job file, two functions write the block for you. They can be used in a task's `env`, `args`
and `config`; each call adds a `service_lookup` block to the task with a generated label (`svc-` and six
hexadecimal characters of its content) and returns the reference:

```hcl
task "app" {
  driver = "docker"

  env {
    NATS_URL     = service_address("nats", { scheme = "nats", timeout = "2m" })
    NATS_SERVERS = service_addresses("nats", { min = 3 })
  }
}
```

| Function | Returns |
| --- | --- |
| `service_addresses(name, options)` | `${service.<label>.addresses}` of a generated lookup |
| `service_address(name, options)` | `${service.<label>.address}` of a generated lookup |

The first argument is the name of the service; `options` is an optional object with the attributes of the
block: `namespace`, `datacenters`, `tag`, `min`, `timeout`, `exclude_self`, `scheme`, `port` and
`separator`. `timeout` is a duration string (`"2m"`). Two calls with the same options in one task share one
block. An unknown option, or a value of the wrong type, is an error that names the option.

The functions work only in the `env` of a task and in its `config`, `args` included. In any other attribute
of the job (for example `meta`, a service or the paths of a template) the job is refused:

```text
service_addresses() can be used only in a task's env, args and config: found in ...
```

[Rigger](/docs/rigger/expressions-and-functions#service-lookups) has functions of the same names with
different options (it has no `separator`, it uses `join`; `port` belongs to `service_address` and
`exclude_self` to `service_addresses`) and takes a `service_ref`; in a template they keep the dynamic
range of `nomadService` and add a gate to the task, as the next section shows.

## In a Rigger module

A [Rigger](/docs/rigger/expressions-and-functions#service-lookups) module writes a lookup and a template
with one function, `service_addresses()` (or `service_address()`), and the place of the call decides which one
it is. There are three modes. In the examples, `var.redis` and `var.api` are references: the consumer
module declares each one as `variable "api" { type = service_ref }`, and the stack wires it from the
`service_ref()` output of the module that registers the service (see
[Wiring a service between releases](/docs/rigger/writing-a-stack#wiring-a-service-between-releases)).

**1. A worker: a job attribute.** The addresses go into `env`, `args` or `config`. The task gets a
`service_lookup` block, the task waits for the reference's `min` healthy instances, and the value is
frozen when the task starts.

```hcl
args = ["--sentinels", join(",", service_addresses(var.redis))]
```

**2. Prometheus: a template that does not wait.** Monitoring must not depend on what it monitors, so
the call says `wait = false`. The task starts at once and the template follows the catalog:

```hcl
locals {
  prometheus = {
    scrape_configs = [{
      job_name       = "shop-api"
      static_configs = [{ targets = service_addresses(var.api, { wait = false }) }]
    }]
  }
}

template {
  data          = yamlencode(local.prometheus)
  destination   = "local/prometheus.yml"
  change_mode   = "signal"
  change_signal = "SIGHUP"
}
```

**3. nginx: a gate and a dynamic list.** The task must not start with an empty upstream, but the list
must follow the API while nginx runs. A `service_ref` in a template adds a gate to the task, and the
template stays a dynamic range:

```hcl
template {
  data          = templatefile("files/upstream.conf.tftpl", { api = service_addresses(var.api, { timeout = "10m" }) })
  destination   = "local/upstream.conf"
  change_mode   = "signal"
  change_signal = "SIGHUP"
}
```

```text {filename="files/upstream.conf.tftpl"}
upstream shop_api {
  server ${join(";\n  server ", api)};
}
```

| Moment | What happens |
| --- | --- |
| First install, the API is not there | The task stays pending, with `Service` events |
| The first instance of the API is healthy | The task starts and the template renders one `server` line |
| The API scales | The template renders again, and nginx gets `SIGHUP` |
| nginx restarts while the API is down | The task waits again, as at the first start |
| No instance within `timeout` | The task fails with `Task hook failed` and follows its restart policy |

**The rule.** In a task template, a call with a `service_ref` adds the gate unless it gives
`wait = false`. A call with a plain service name adds it only when the call gives `wait = true`, `min` or
`timeout`: its `datacenters` and `tag` alone only filter the list. So the routes of a module's own cluster,
`service_addresses("kv-cluster", { exclude_self = true })`, get no gate, and the members do not wait for each
other; and `service_addresses("orders-db", { tag = "primary" })` lists the primaries without waiting for one
(add `wait = true` to wait). `wait = false` with
`min` or `timeout` in one call is an error, and `wait = false` in a job attribute is an error too (a job
attribute always waits).

**What the gate waits for.** For a `service_ref`, the gate takes the `min` and the `datacenters` of the
reference, unless the call gives its own; for a service name, those of the call. The `tag`, `timeout`
and `exclude_self` always come from the call. The `datacenters` and `tag` also filter the template's
list.

**Not on a service of the own group.** A gate on a service that the task's own group registers, in a
task or in a group service with checks, can never be met: the service registers only once the task
runs. Rigger refuses such a call when it renders the job and asks for `wait = false`, which reads the
service without waiting. The call is accepted when another group of the job registers the service too
and does not wait for it itself.

**A difference between the gate and the list: health.** The gate counts **healthy** instances. The
template lists what `nomadService` gives: every instance, unless the client sets
`default_healthy_only`. So the list may hold an unhealthy instance that the gate did not count.

**Use `join`, not `%{ for }`, over the addresses in a template file.** In a template file the list is
one runtime value, not a list of text items known at install time. `join` writes one line per instance. The rendered file:

```text
upstream shop_api {
  server 10.0.1.5:8080;
  server 10.0.1.6:8080;
}
```

With `%{ for a in api }server ${a};%{ endfor }` as the `server` line, the loop runs once, over the single
runtime item, and writes one line that holds all the addresses, comma-joined. The rendered file:

```text
upstream shop_api {
  server 10.0.1.5:8080,10.0.1.6:8080;
}
```
