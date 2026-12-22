---
title: "resources Block"
linkTitle: "resources"
description: "The \"resources\" block describes the requirements a task needs to execute. Resource requirements include memory, cpu, and more."
upstream:
  path: "website/content/docs/job-specification/resources.mdx"
---

**Placement:** `job -> group -> task -> resources`

The `resources` block describes the requirements a task needs to execute.
Resource requirements include memory, CPU, and more.

```hcl
job "docs" {
  group "example" {
    task "server" {
      resources {
        cpu    = 100
        memory = 256

        device "nvidia/gpu" {
          count = 2
        }
      }
    }
  }
}
```

## `resources` Parameters

Every number has a [largest value](#largest-values).

- `cpu` `(int: 100)` - Specifies the CPU required to run this task in MHz.

- `cores` <code>(`int`: &lt;optional&gt;)</code> - Specifies the number of CPU cores
  to reserve specifically for the task. **This may not be used with `cpu`.** The behavior
  of setting `cores` is specific to each task driver (e.g. [docker][docker_cpu], [exec][exec_cpu]).
  A task keeps its cores when a new version of the job updates it in place.
  **The CPU of the cores counts for the whole life of the allocation,** on the node and in
  the [quota](/docs/features/quotas), also for a `prestart` or `poststop` task: the client
  holds the cores that long.

- `memory` `(int: 300)` - Specifies the memory required in MB.

- `memory_max` <code>(`int`: &lt;optional&gt;)</code> - Optionally, specifies the
  maximum memory the task may use, if the client has excess memory capacity, in MB.
  See [Memory Oversubscription](#memory-oversubscription) for more details.

- `device` <code>([Device][]: &lt;optional&gt;)</code> - Specifies the device
  requirements. This may be repeated to request multiple device types.

## `resources` Examples

The following examples only show the `resources` blocks. Remember that the
`resources` block is only valid in the placements listed above.

### Cores

This example specifies that the task requires 2 reserved cores. With this block, Norca will find
a client with enough spare capacity to reserve 2 cores exclusively for the task. Unlike the `cpu` field, the
task will not share cpu time with any other tasks managed by Norca on the client.

```hcl
resources {
  cores = 2
}
```

If `cores` and `cpu` are both defined in the same resource block, **validation of the job will fail.**

### Memory

This example specifies the task requires 2 GB of RAM to operate. 2 GB is the
equivalent of 2048 MB:

```hcl
resources {
  memory = 2048
}
```

### Devices

This example shows a device constraints as specified in the [device][] block
which require two nvidia GPUs to be made available:

```hcl
resources {
  device "nvidia/gpu" {
    count = 2
  }
}
```

## Memory Oversubscription

Setting task memory limits requires balancing the risk of interrupting tasks
against the risk of wasting resources. If a task memory limit is set too low,
the task may exceed the limit and be interrupted; if the task memory is too
high, the cluster is left underutilized.

To help maximize cluster memory utilization while allowing a safety margin for
unexpected load spikes, Norca allows job authors to set two separate memory
limits:

* `memory`: the reserve limit to represent the task’s typical memory usage —
  this number is used by the Norca scheduler to reserve and place the task

* `memory_max`: the maximum memory the task may use, if the client has excess
  available memory, and may be terminated if it exceeds

If a client's memory becomes contended or low, the operating system will
pressure the running tasks to free up memory. **If the contention persists, Norca
may kill oversubscribed tasks and reschedule them to other clients.** The exact
mechanism for memory pressure is specific to the task driver, operating system,
and application runtime.

The `memory_max` limit attribute is currently supported by the official
`docker`, `exec`, and `java` task drivers.  Consult the documentation of
community-supported task drivers for their memory oversubscription support.

**Memory oversubscription is opt-in.** Norca operators can enable [Memory
Oversubscription in the scheduler configuration][api_sched_config].
[Resource quotas](/docs/features/quotas) can limit the `memory_max` of the jobs
in a namespace.

To avoid degrading the cluster experience, we recommend examining and monitoring
resource utilization and considering the following suggestions:

* Set `oom_score_adj` for Linux host services that aren't managed by Norca, e.g.
  Docker, logging services, and the Norca agent itself. For Systemd services, you can use the `OOMScoreAdj` field.

* Monitor hosts for memory utilization and set alerts on Out-Of-Memory errors

* Set the [client `reserved`](/docs/configuration/client#reserved) with enough
  memory for host services that aren't managed by Norca as well as a buffer
  for the memory excess. For example, if the client reserved memory is 1GB,
  the allocations on the host may exceed their soft memory limit by almost
  1GB in aggregate before the memory becomes contended and allocations get
  killed.

## Largest values

A job can ask for at most these values. The amounts are sized by the largest
machines, with a wide margin; the count of a group is enough for 10
allocations of the group on each of 10000 clients. A job with a larger or a
negative value is refused by `norca job validate`, `norca job plan` and
`norca job run`, with the field, the value and the limit in the message.

| Value | Largest value |
| --- | --- |
| `cpu` of a task | 67108864 MHz |
| `cores` of a task | 65535 |
| `memory` and `memory_max` of a task | 268435456 MB (256 TiB) |
| [`count` of a `device`](/docs/job-specification/device#device-parameters) | 65536 |
| [`size` of the `ephemeral_disk`](/docs/job-specification/ephemeral_disk#ephemeral_disk-parameters) of a group | 1073741824 MB (1 PiB) |
| [`mbits` of a `network`](/docs/job-specification/network#network-parameters) | 67108864 |
| [`max_files` and `max_file_size`](/docs/job-specification/logs#logs-parameters) of a `logs` block | 1073741824 |
| [`count` of a group](/docs/job-specification/group#group-parameters), [`min` and `max` of its `scaling`](/docs/job-specification/scaling#scaling-parameters), [`canary` of its `update`](/docs/job-specification/update#update-parameters) | 100000 |

The limits hold for the job as it is stored: also for resources the servers fill
in from the [`task_defaults`](/docs/other-specifications/quota#task_defaults-and-task_max-parameters)
of a quota, for the task of a [sidecar](/docs/job-specification/sidecar_task),
for the count of [`norca job scale`](/docs/commands/job/scale), and when a job is
reverted to an earlier version. An allocation that asks for more, because it was
stored without these limits, counts with the largest value for the capacity of
its node and the usage of its quota.

[api_sched_config]: /docs/api/operator/scheduler#update-scheduler-configuration
[device]: /docs/job-specification/device/ 'Norca device Job Specification'
[docker_cpu]: /docs/drivers/docker#cpu
[exec_cpu]: /docs/drivers/exec#cpu
