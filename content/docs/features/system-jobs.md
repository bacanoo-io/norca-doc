---
title: "System jobs: what works and what does not"
linkTitle: "System jobs"
weight: 28
description: "Which blocks of a job work in a system or sysbatch job, which are accepted without any effect and which are refused, with short examples: an agent on every node or on some of them, a static port, an update in steps, one-off and periodic work on all nodes."
---

A `system` job runs one allocation of each task group on **every suitable node** and keeps it
running, for example an agent for logs or metrics. A `sysbatch` job does the same with work that
ends. How the two are scheduled, what they wait for and when a `sysbatch` job is finished is in
[Schedulers](/docs/concepts/schedulers#system).

A node is **suitable** when all of this holds:

- It is ready and eligible, and is not drained.
- It is in the [`datacenters`](/docs/job-specification/job#datacenters) and in the
  [`node_pool`](/docs/job-specification/job#node_pool) of the job.
- It meets the [constraints](/docs/job-specification/constraint) of the job.
- It has the driver, the volumes, the devices and the networks that the group asks for.

**No other block chooses nodes.** A suitable node without room is waited for.

## What works

- **Works**: as in a `service` or `batch` job, or as the last column says.
- **No effect**: the block is accepted and does nothing. **`norca job run`, `norca job plan` and
  `norca job validate` give a warning** that names it, and the exit code stays the same. A field with
  its default value gives none.
- **Refused**: the job is not registered.

| Function | `system` | `sysbatch` | What happens, or what to use instead |
| --- | --- | --- | --- |
| [`count`](/docs/job-specification/group#count) | Only `1` | Works | In a `sysbatch` job it is the number of instances **on each node**. **`count = 0` counts as `1` in a `system` job, with a warning:** stop the job instead. In a `sysbatch` job it runs nothing. |
| [`datacenters`](/docs/job-specification/job#datacenters), [`node_pool`](/docs/job-specification/job#node_pool) | Works | Works | The job runs on the nodes of the pool in these datacenters. `node_pool = "all"` takes every pool. |
| [`constraint`](/docs/job-specification/constraint) | Works | Works | The nodes that fail it are left out. An allocation on a node that a new version leaves out is stopped. |
| [`distinct_property`](/docs/job-specification/constraint#operator-values) | Works | Works | It limits the nodes: with `${node.datacenter}` and `value = "2"` a group has two allocations in each datacenter. |
| [`distinct_hosts`](/docs/job-specification/constraint#operator-values) | **No effect** | **No effect** | Each node still gets all groups, and all instances of `count`. |
| [`affinity`](/docs/job-specification/affinity), [`spread`](/docs/job-specification/spread) | Refused | **No effect** | See [not possible](#not-possible). |
| [`colocate`](/docs/job-specification/colocate), [`separate`](/docs/job-specification/separate), required or not | Refused | **No effect** | See [not possible](#not-possible). |
| [`priority`](/docs/job-specification/job#priority) and [preemption](/docs/concepts/scheduling/preemption) | Works | Works | Preemption is on by default for `system` jobs and off for `sysbatch` jobs. |
| [`update`](/docs/job-specification/update): `max_parallel`, `stagger` | Works | Refused | See [an update in steps](#an-update-in-steps). Without the block all nodes are updated at once, as in a `sysbatch` job. |
| `update`: `canary`, `auto_promote`, `auto_revert`, `health_check`, `min_healthy_time`, `healthy_deadline`, `progress_deadline` | **No effect** | Refused | There is no deployment. **The next step does not wait until the allocations of the last one are healthy**, and a bad version is not taken back. |
| [`gate`](/docs/job-specification/gate) | Refused | Refused | There is no deployment to hold. |
| [`restart`](/docs/job-specification/restart) | Works | Works | By default a `system` job gives up after 2 restarts within 30 minutes, a `sysbatch` job after 3 within 24 hours. |
| [`reschedule`](/docs/job-specification/reschedule) | Refused | **No effect** | A failed allocation goes to no other node. That of a `system` job is tried again on its own node, see [an agent that must not stay down](#an-agent-that-must-not-stay-down). |
| [`migrate`](/docs/job-specification/migrate) | Refused | Refused | A [drain](/docs/commands/node/drain) stops `system` allocations last, and with `-ignore-system` not at all. It leaves `sysbatch` allocations until its deadline. |
| [`disruption`](/docs/job-specification/disruption) | Refused | Refused | A drain needs no budget here, as nothing moves to another node. |
| [`max_client_disconnect`](/docs/job-specification/group#max_client_disconnect) | Works | Works | The allocation is `unknown` until its client is back. No other node takes its place. |
| [`stop_after_client_disconnect`](/docs/job-specification/group#stop_after_client_disconnect) | Refused | Refused | |
| [`scaling`](/docs/job-specification/scaling) | Refused | Only `min` and `max` | The number of nodes decides. |
| [`norca job scale`](/docs/commands/job/scale) | Refused | Works | It changes the number of instances on each node. |
| [`periodic`](/docs/job-specification/periodic), [`parameterized`](/docs/job-specification/parameterized) | Refused | Works | |
| [`service`](/docs/job-specification/service) with checks | Works | Works | |
| Static [ports](/docs/job-specification/network) | Works | Works | One allocation of a node can have the port, so a `sysbatch` group with `count = 2` has no room for its second instance while the first one runs. |
| [Volumes](/docs/job-specification/volume) of the host | Works | Works | A node without the volume is left out. |
| CSI volumes | Works | Works | Only with an access mode for several nodes, see [a volume on every node](#a-volume-on-every-node). |
| `per_alloc` of a volume | Refused | Refused | |
| [Quotas](/docs/features/quotas) | Works | Works | A node waits when the quota has no room for its allocation. `enforce = "submit"` does not check these jobs. |
| [`norca alloc stop`](/docs/commands/alloc/stop) | Works | Works | A `system` allocation is replaced at once on its node, a `sysbatch` allocation is not replaced. |
| [`norca job restart`](/docs/commands/job/restart) | Works | Works | `-reschedule` is refused for a `sysbatch` job. |
| [Rebalancer](/docs/features/rebalancer) | Not moved | Not moved | It leaves the `system` allocations on a node that it drains. A running `sysbatch` allocation keeps the node out. [`norca alloc move`](/docs/commands/alloc/move) refuses both. |
| [Node scaling](/docs/features/node-scaling) | No growth | No growth | **A waiting job of these types makes no node group grow**, as a new node does not help the full one. A new node is sized with room for the `system` jobs that will run on it. Nodes on which only `system` jobs run [count as unused](/docs/configuration/autoscaler#scale-down). |

## Examples

### An agent on every node

```hcl
job "node-agent" {
  type      = "system"
  node_pool = "all"

  group "agent" {
    task "agent" {
      driver = "docker"
      config {
        image = "prom/node-exporter:v1.8.2"
      }
      resources {
        cpu    = 100
        memory = 64
      }
    }
  }
}
```

One allocation runs on each node of the cluster, also on those that join later. Without
`node_pool` it runs on the nodes of the pool `default`.

### Only on some of the nodes

```hcl
job "disk-agent" {
  type      = "system"
  node_pool = "storage"

  constraint {
    attribute = "${meta.disk}"
    value     = "ssd"
  }

  group "agent" {
    task "agent" {
      driver = "docker"
      config {
        image = "example/disk-agent:1.4"
      }
    }
  }
}
```

The job runs on the nodes of the pool `storage` whose [`meta`](/docs/configuration/client#meta)
has `disk = "ssd"`.

### One instance for each zone

This is **not a system job**, as it does not run on every node. Use a `service` job with a
`count`:

```hcl
job "gateway" {
  type = "service"

  meta {
    app = "gateway"
  }

  group "gateway" {
    count = 3

    separate {
      scope    = "${meta.zone}"
      required = true
      selector {
        app = "gateway"
      }
    }

    task "gateway" {
      driver = "docker"
      config {
        image = "example/gateway:2.0"
      }
    }
  }
}
```

With three zones each gets one instance, and a fourth instance would wait. To let more instances
than zones run, replace the `separate` block with a preference:

```hcl
spread {
  attribute = "${meta.zone}"
}
```

### An update in steps

```hcl
job "log-agent" {
  type = "system"

  group "agent" {
    update {
      max_parallel = 2
      stagger      = "1m"
    }

    task "agent" {
      driver = "docker"
      config {
        image = "example/log-agent:3.1"
      }
    }
  }
}
```

A new version replaces the allocations on two nodes, and on two more after each minute. The time
decides, not the health of the new allocations.

The first step takes the nodes with the lowest IDs, so mostly the same ones for each version, and
the next steps take the others in a random order. An update that comes less than `stagger` after
the last step of another one waits for its turn, and then its first nodes are random too.

### A static port

```hcl
job "metrics-agent" {
  type = "system"

  group "agent" {
    network {
      port "metrics" {
        static = 9100
      }
    }

    task "agent" {
      driver = "docker"
      config {
        image = "prom/node-exporter:v1.8.2"
        ports = ["metrics"]
      }
    }
  }
}
```

The agent has port 9100 on each node. Where another job has the port, the allocation is queued with
the reason `reserved port collision` and is placed when the port is free.

### A volume on every node

A CSI volume of a job that runs on every node needs an
[`access_mode`](/docs/job-specification/volume#access_mode) for several nodes:
`multi-node-multi-writer`, or `multi-node-reader-only` with `read_only = true`.

```hcl
group "agent" {
  volume "shared" {
    type            = "csi"
    source          = "shared"
    access_mode     = "multi-node-multi-writer"
    attachment_mode = "file-system"
  }
}
```

**With any `single-node-` mode, or to write with `multi-node-single-writer`, the job is accepted with
a warning.** One allocation gets the volume, or those of one node with `single-node-multi-writer`.
The others wait without it, also before an update. With `access_mode = "single-node-writer"` in the
example, `norca job run`, `norca job plan` and `norca job validate` say:

```text
Job Warnings:
1 warning:

* volume "shared" (group "agent"): access mode single-node-writer lets one allocation have it, but a system job runs on every suitable node; use an access mode for several nodes, a host volume, or a constraint that leaves one node
```

What to do:

- Use an access mode for several nodes, when the storage has one.
- For data that belongs to the node use a [volume of the host](/docs/job-specification/volume)
  (`type = "host"`): each allocation gets the one of its node.
- When the job is meant for one node, add a `constraint` that leaves only that node. The warning
  stays, and the volume is right.

### An agent that must not stay down

```hcl
group "agent" {
  restart {
    attempts = 3
    interval = "10m"
    delay    = "15s"
    mode     = "delay"
  }
}
```

With `mode = "delay"` the client goes on trying in the same allocation. With the default
`mode = "fail"` the allocation fails after the last attempt, and **the servers place a new one on the
node after a wait**:

- The first wait is 30 seconds. Each further one is twice as long, up to an hour.
- An allocation that ran for more than an hour starts with 30 seconds again.
- [`norca alloc status`](/docs/commands/alloc/status) of the failed allocation shows the time of the
  next attempt as `Reschedule Eligibility`.
- [`norca job eval`](/docs/commands/job/eval), a new version of the job and a change of the node
  place the new allocation at once.

Choose `mode = "delay"` when the wait must stay short.

### Once on every node

```hcl
job "clear-cache" {
  type = "sysbatch"

  group "clear" {
    task "clear" {
      driver = "docker"
      config {
        image   = "busybox:1.36"
        command = "sh"
        args    = ["-c", "rm -rf /alloc/data/cache"]
      }
    }
  }
}
```

The task runs once on each node, and the job is `dead` when all of them ended.

### Every night on every node

```hcl
job "nightly-scan" {
  type = "sysbatch"

  periodic {
    crons            = ["0 3 * * *"]
    prohibit_overlap = true
  }

  group "scan" {
    task "scan" {
      driver = "docker"
      config {
        image = "example/scan:1.0"
      }
    }
  }
}
```

Each night at 03:00 UTC the job runs on all nodes, unless the last run still goes on.

## Not possible

### `spread`, `affinity`, `separate` and `colocate`

The job runs on every suitable node, so there is nothing to choose:

- **A `system` job with one of these blocks is refused**, as a requirement and as a preference.
- **A `sysbatch` job accepts them, and they have no effect:** also with a required rule the job
  runs on every suitable node all the same. `norca job run`, `norca job plan` and
  `norca job validate` give a warning, the exit code stays the same.

```hcl
job "clear-cache" {
  type = "sysbatch"

  spread {
    attribute = "${meta.zone}"
  }

  group "clear" {
    task "clear" {
      driver = "docker"
      config {
        image = "example/clear-cache:1.0"
      }
    }
  }
}
```

The warning names each block and where it is:

```text
Job Warnings:
1 warning:

* spread (job): no effect in a sysbatch job, it runs on every suitable node; use a constraint, a node pool or the datacenters
```

Use a constraint, a node pool or the datacenters to choose the nodes:

| Goal | Use |
| --- | --- |
| Run only on some nodes, or keep off some | a `constraint` on the `meta` of the node, a node pool or the datacenters |
| A few instances, spread over zones or kept apart | a `service` job with a `count`, as [above](#one-instance-for-each-zone) |
| Prefer some nodes | a `service` job with an `affinity` |
| Run only where job X runs | put the task into the group of X as a [sidecar task](/docs/job-specification/lifecycle), or give X and the `system` job the same `constraint` or node pool |

An agent for the nodes of the web servers, whose job has the same constraint:

```hcl
job "web-agent" {
  type = "system"

  constraint {
    attribute = "${meta.role}"
    value     = "web"
  }

  group "agent" {
    task "agent" {
      driver = "docker"
      config {
        image = "example/web-agent:1.0"
      }
    }
  }
}
```

The agent runs on all nodes with `role = "web"`, also on those where the other job has no instance.

The other direction works: a `separate` or `colocate` rule of a `service` job can select the
allocations of a `system` job by their `meta`.

### The errors

| Block | Refused for | Error |
| --- | --- | --- |
| `affinity` | `system` | `System jobs may not have an affinity block` |
| `spread` | `system` | `System jobs may not have a spread block` |
| `separate`, `colocate` | `system` | `System jobs may not have separate rules: they run on every suitable node; use a constraint or a node pool, or a service job` |
| `count = 2` | `system` | `Job task group main has count 2. Count cannot exceed 1 with system scheduler` |
| `update` | `sysbatch` | `Job type "sysbatch" does not allow update block` |
| `reschedule` | `system` | `System jobs should not have a reschedule policy` |
| `migrate` | both | `Job type "system" does not allow migrate block` |
| `disruption` | both | `Job type "system" does not allow disruption block` |
| `gate` | both | `gate: a system job creates no deployments to hold; the gate is for service jobs` |
| `per_alloc = true` | both | `volume cannot be per_alloc for system or sysbatch jobs` |
| `stop_after_client_disconnect` | both | `stop_after_client_disconnect can only be set in batch and service jobs` |
| `periodic` | `system` | `Periodic can only be used with "batch" or "sysbatch" scheduler` |
| `parameterized` | `system` | `Parameterized job can only be used with "batch" or "sysbatch" scheduler` |
| `scaling` | `system` | `Task groups with job type system do not support scaling blocks` |
| `scaling` with a `policy` | `sysbatch` | `the built-in autoscaler does not scale jobs of type "sysbatch", their count is per node (min and max alone are allowed)` |
| `norca job scale` | `system` | `cannot scale jobs of type "system"` |
