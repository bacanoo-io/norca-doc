---
title: "group Block"
linkTitle: "group"
description: "The \"group\" block defines a series of tasks that should be co-located on the same Norca client. Any task within a group will be placed on the same client."
upstream:
  path: "website/content/docs/job-specification/group.mdx"
---

**Placement:** `job -> group`

The `group` block defines a series of tasks that should be co-located on the
same Norca client. Any [task][] within a group will be placed on the same
client.

```hcl
job "docs" {
  group "example" {
    # ...
  }
}
```

## `group` Parameters

- `constraint` <code>([Constraint][]: nil)</code> -
  This can be provided multiple times to define additional constraints.

- `affinity` <code>([Affinity][]: nil)</code> - This can be provided
  multiple times to define preferred placement criteria.

- `spread` <code>([Spread][spread]: nil)</code> - This can be provided
  multiple times to define criteria for spreading allocations across a
  node attribute or metadata. See the
  [Norca spread reference](/docs/job-specification/spread/) for more details.

- `colocate` <code>([Colocate](/docs/job-specification/colocate): nil)</code> -
  (Norca) Places the group close to the allocations of other jobs selected by
  their meta (cross-job affinity). This can be provided multiple times.

- `separate` <code>([Separate](/docs/job-specification/separate): nil)</code> -
  (Norca) Places the group away from the allocations of other jobs selected by
  their meta (cross-job anti-affinity). This can be provided multiple times; at
  most 8 `colocate` and `separate` blocks per group.

- `count` `(int)` - Specifies the number of instances that should be running
  for this group. This value must be non-negative and has a [largest
  value](/docs/job-specification/resources#largest-values). This defaults to the
  `min` value specified in the [`scaling`](/docs/job-specification/scaling/)
  block, if present; otherwise, this defaults to `1`. In a
  [`system` job](/docs/features/system-jobs) `0` counts as `1`, with a warning.
  - **When the count of a service job is lowered, the allocations that failed stop first,**
    then those with the highest indexes ([`NORCA_ALLOC_INDEX`](/docs/runtime/environment)).
    When all of them run, the indexes that stay are 0 to `count` - 1.
  - **A running allocation is not stopped for an index that has no allocation at that time.**
    When one with a lower index failed, was preempted or lost, had to migrate or is on a
    disconnected client, and waits for a node or has stopped, one with an index of `count` or
    above goes on in its place and keeps its index. So an index below `count` can be missing
    until one of the running allocations stops or the count goes up. Do not use the index of a
    service job as the number of a shard that must always run.
  - **In a batch job each index is [a piece of work of its own](/docs/concepts/schedulers#batch).**
    When the count is lowered, the indexes from `count` on stop, and nothing else. An index
    below it whose allocation was preempted or lost gets its run, and one that failed is
    rescheduled as its [`reschedule`](/docs/job-specification/reschedule) block says.

- `consul` <code>([Consul][consul]: nil)</code> - Specifies Consul configuration
  options specific to the group.

- `disruption` <code>([Disruption](/docs/job-specification/disruption): nil)</code> -
  (Norca) Specifies the disruption budget of the group: how many allocations
  node drains and evictions may take down at the same time. Only service jobs
  support disruption blocks.

- `ephemeral_disk` <code>([EphemeralDisk][]: nil)</code> - Specifies the
  ephemeral disk requirements of the group. Ephemeral disks can be marked as
  sticky and support live data migrations.

- `meta` <code>([Meta][]: nil)</code> - Specifies a key-value map that annotates
  with user-defined metadata.

- `metrics` <code>([metrics](/docs/job-specification/metrics): nil)</code> -
  (Norca) Names the values the group's tasks expose on an HTTP endpoint, so that
  the client reads them and a [scaling policy](/docs/features/autoscaler#application-values)
  can scale the group on them.

- `migrate` <code>([Migrate][]: nil)</code> - Specifies the group strategy for
  migrating off of draining nodes. **Only service jobs with a count greater than
  1 support migrate blocks.**

- `network` <code>([Network][]: &lt;optional&gt;)</code> - Specifies the network
  requirements and configuration, including static and dynamic port allocations,
  for the group.

- `preemptible` `(bool: true)` - Specifies whether a job of a higher priority may
  [preempt](/docs/concepts/scheduling/preemption) the allocations of the group. With `false`
  they keep their node, whatever the other job needs there: CPU, memory, disk, cores, ports or
  devices. It is valid in jobs of every type.

  - It only counts for preemption. A drain, the [rebalancer](/docs/features/rebalancer) and
    an update of the job stop the allocations as before.
  - A changed value counts for the running allocations at once and restarts none.
  - An [admission policy](/docs/features/admission-control) can decide who may set `false`,
    see [Allocations that stay](/docs/concepts/scheduling/preemption#allocations-that-stay).

- `reschedule` <code>([Reschedule][]: nil)</code> - Allows to specify a
  rescheduling strategy. Norca will then attempt to schedule the task on another
  node if any of the group allocation statuses become "failed".

- `restart` <code>([Restart][]: nil)</code> - Specifies the restart policy for
  all tasks in this group. If omitted, a default policy exists for each job
  type, which can be found in the [restart block documentation][restart].

- `secret_access` <code>([secret_access](/docs/job-specification/secret_access): nil)</code> -
  (Norca) Grants the workload identities of all tasks of the group read access to
  matching secret paths of the built-in secret store. Can be repeated.

- `secrets` <code>([secrets](/docs/job-specification/secrets): nil)</code> - (Norca)
  Sets the default secret provider of the group's secret lookups; it wins over
  the job's.

- `service` <code>([Service][]: nil)</code> - Specifies integrations with Norca
  or [Consul](/docs/configuration/consul/) for service discovery. Norca
  automatically registers each service when an allocation is started and
  de-registers them when the allocation is destroyed.

- `shutdown_delay` `(string: "0s")` - Specifies the duration to wait when
  stopping a group's tasks. **The delay occurs between Consul or Norca service
  deregistration and sending each task a shutdown signal.** Ideally, services
  would fail health checks once they receive a shutdown signal. Alternatively,
  `shutdown_delay` may be set to give in-flight requests time to complete
  before shutting down. A group level `shutdown_delay` will run regardless
  of whether there are any defined group [services](/docs/job-specification/group#service)
  and only applies to these services. In addition, tasks may have their own
  [`shutdown_delay`](/docs/job-specification/task#shutdown_delay) which waits
  between de-registering task services and stopping the task. An allocation
  whose tasks have all exited is stopped without waiting for the group
  `shutdown_delay`.

- `stop_after_client_disconnect` `(string: "")` - Specifies a duration after
  which a Norca client will stop allocations, if it cannot communicate with the
  servers.
  - **By default, a client will not stop an allocation until explicitly
    told to by a server.**
  - A client that fails to heartbeat to a server within the
    [`heartbeat_grace`] window and any allocations running on it will be marked
    "lost" and Norca will schedule replacement allocations. The replaced
    allocations will normally continue to run on the non-responsive client. But
    you may want them to stop instead — for example, allocations requiring
    exclusive access to an external resource. When specified, the Norca client
    will stop them after this duration.
  - **The time counts from the moment at which a heartbeat was due and did not reach a
    server.** The servers tell each client when to send the next one: after 10 to 20 seconds,
    and after minutes in a large region. A client that sends its heartbeats in time stops
    nothing, however short this duration is.
  - When the client comes back after the servers can have given the allocation up, it asks them
    first, and counts anew only for an allocation that is still to run. When the client is back
    before the scheduler has marked the allocation as "lost", the allocation goes on, and the
    time counts anew on both sides.
  - The stop does not wait for the servers. Services are taken out in the background.
  - The Norca client process must be running for this to occur. A client that restarts goes on
    with the count, and stops the allocation when it starts if the time is over by then.
  - **The replacement is placed after this duration and the time to stop the tasks (at least
    5 seconds),** counted from the time the allocation was marked "lost". The time to stop is
    the `shutdown_delay` of the group, and the longest `shutdown_delay` and `kill_timeout` of
    a task. The leader task stops before the others and sidecars after them: their times add up.
    A new version of the job does not shorten the wait. The same is true for an update in place
    that shortens or removes this duration, or that shortens a `kill_timeout` or
    `shutdown_delay`: until the client has reported that it has the update, the replacement waits
    for the longer times of before.
  - **When the servers stop the allocation, its replacement waits for the end that the client
    reports**: for an update, a drain, a move or a preemption. A client that is cut off does not get
    the stop, and its node looks ready until a heartbeat is missed. When the node is lost before
    that report, the replacement is placed after the time above.
    - The group has one allocation less until then. With `count = 1` it has none.
    - **An update stops an allocation only when a node has room for the new version.** Otherwise
      the old one goes on, and the update waits for room. The room is not kept: when other work
      takes it before the old allocation has ended, the replacement waits for room. A drain or a
      move does not look for room first.
    - The wait has no limit while the client sends heartbeats and the allocation does not end.
  - **Stop the machine before you purge a node or set it to `down` by hand.** The servers then
    count from that moment, and the client only from its next heartbeat that fails, so the
    replacement can start before the client has stopped the old allocation. The same can happen
    when an update shortens this duration while the client is cut off.
  - Until then the lost allocation holds its place and its index in the group. The other
    allocations are placed, updated and rescheduled as usual. An allocation with an index
    at or above `count` holds no place, and is not replaced.
  - An allocation that the client stopped is placed again also when the client is back before
    the servers noticed that it was away. A batch job does its work again from the start.
  - The held place takes one of the places of
    [`max_parallel`](/docs/job-specification/update#max_parallel), and a deployment waits
    for its replacement. **When the wait is longer than the
    [`progress_deadline`](/docs/job-specification/update#progress_deadline), the deployment
    can fail meanwhile.**
  - Garbage collection keeps the lost allocation for this time, also when it is forced.
  - **This setting cannot be used with [`max_client_disconnect`].**

- `max_client_disconnect` `(string: "")` - Specifies a duration during which a
  Norca client will attempt to reconnect allocations after it fails to heartbeat
  in the [`heartbeat_grace`] window. See [the example code
  below][max-client-disconnect] for more details. **This setting cannot be used
  with [`stop_after_client_disconnect`].** With `0` an allocation is lost as soon as its
  client is disconnected.

- `task` <code>([Task][]: &lt;required&gt;)</code> - Specifies one or more tasks to run
  within this group. This can be specified multiple times, to add a task as part
  of the group.

- `update` <code>([Update][update]: nil)</code> - Specifies the task's update
  strategy. When omitted, a default update strategy is applied.

- `vault` <code>([Vault][]: nil)</code> - Specifies the set of Vault policies
  required by all tasks in this group. Overrides a `vault` block set at the
  `job` level.

- `volume` <code>([Volume][]: nil)</code> - Specifies the volumes that are
  required by tasks within the group.

### `consul` Parameters

- `namespace` `(string: "")` - Not supported in Norca: a job that sets a
  Consul namespace is rejected. Services and templates use the
  [`namespace`](/docs/configuration/consul#namespace) of the `consul` block in
  the agent configuration.

## `group` Examples

The following examples only show the `group` blocks. Remember that the
`group` block is only valid in the placements listed above.

### Specifying Count

This example specifies that 5 instances of the tasks within this group should be
running:

```hcl
group "example" {
  count = 5
}
```

### Tasks with Constraint

This example shows two abbreviated tasks with a constraint on the group. This
will restrict the tasks to 64-bit operating systems.

```hcl
group "example" {
  constraint {
    attribute = "${attr.cpu.arch}"
    value     = "amd64"
  }

  task "cache" {
    # ...
  }

  task "server" {
    # ...
  }
}
```

### Metadata

This example shows arbitrary user-defined metadata on the group:

```hcl
group "example" {
  meta {
    my-key = "my-value"
  }
}
```

### Network

This example shows network constraints as specified in the [network][] block
which uses the `bridge` networking mode, dynamically allocates two ports, and
statically allocates one port:

```hcl
group "example" {
  network {
    mode = "bridge"
    port "http" {}
    port "https" {}
    port "lb" {
      static = "8889"
    }
  }
}
```

### Service Discovery

This example creates a service in Consul. To read more about service discovery
in Norca, please see the [Norca service discovery documentation][service_discovery].

```hcl
group "example" {
  network {
    port "api" {}
  }

  service {
    name = "example"
    port = "api"
    tags = ["default"]

    check {
      type     = "tcp"
      interval = "10s"
      timeout  = "2s"
    }
  }

  task "api" { ... }
}
```

### Stop After Client Disconnect

This example shows how `stop_after_client_disconnect` interacts with
other blocks. For the `first` group, the client counts 90 seconds from the time at which its next heartbeat
was due, and then sends a stop signal (`SIGTERM`) to the `first-task` task. After 15 more
seconds because of the task's `kill_timeout`, it sends `SIGKILL`. The servers mark the
allocation "lost" when the default 10 second [`heartbeat_grace`] has passed after that same
heartbeat was due. They place the replacement 105 seconds later (the 90 seconds and the
`kill_timeout` of 15 seconds), so about 10 seconds after the task was stopped. The `second` group does not have
`stop_after_client_disconnect`, so the server will reschedule the
allocation after the 10 second [`heartbeat_grace`] expires. It will
not be stopped on the client, regardless of how long the client is out
of touch.

> [!NOTE]
> **Synchronize the clocks of all servers and clients**, with chrony for example. When the
> clocks of the servers differ, or the clock of a client is set back while its Norca agent
> does not run, the replacement can start before the client has stopped the allocation. The
> time in which a machine is suspended does not count on the client either: do not suspend
> machines that run such a group. The leader warns when a clock differs, see
> [Synchronized clocks](/docs/operations/clocks).

> [!NOTE]
> `heartbeat_grace` is the room between the stop on the client and the replacement. Do not set
> it below a few seconds when a group uses `stop_after_client_disconnect`.

> [!WARNING]
> Note also that **a group using this feature will be stopped on the
> client if the Norca server cluster fails**, since the client will be
> unable to contact any server in that case. Groups opting in to this
> feature are therefore exposed to an additional runtime dependency and
> potential point of failure.

```hcl
group "first" {
  stop_after_client_disconnect = "90s"

  task "first-task" {
    kill_timeout = "15s"
  }
}

group "second" {

  task "second-task" {
    kill_timeout = "5s"
  }
}
```

### Max Client Disconnect

`max_client_disconnect` specifies a duration during which a Norca client will
attempt to reconnect allocations after it fails to heartbeat in the
[`heartbeat_grace`] window.

By default, allocations running on a client that fails to heartbeat will be
marked "lost". When a client reconnects, its allocations, which may still be
healthy, will restart because they have been marked "lost". This can cause
issues with stateful tasks or tasks with long restart times.

Instead, an operator may desire that these allocations reconnect without a
restart. When `max_client_disconnect` is specified, **the Norca server will mark
clients that fail to heartbeat as "disconnected" rather than "down", and will
mark allocations on a disconnected client as "unknown" rather than "lost".** These
allocations may continue to run on the disconnected client. Replacement
allocations will be scheduled according to the allocations' reschedule policy
until the disconnected client reconnects. Once a disconnected client reconnects,
Norca will compare the "unknown" allocations with their replacements and keep
the one with the best node score. If the `max_client_disconnect` duration
expires before the client reconnects, the allocations will be marked "lost".
Clients that contain "unknown" allocations will transition to "disconnected"
rather than "down" until the last `max_client_disconnect` duration has expired.

- **An "unknown" allocation and its replacement have one place in the group.** When the
  count is lowered, an "unknown" allocation that the group does not need any more is left
  until its client is back, and is not replaced.
- **When a client comes back with an allocation of an older version of the job,** the
  allocation is stopped and one of the new version takes its place. While canaries wait for
  their promotion, or the deployment is paused, has failed or waits for approval, it goes on
  until the update reaches it, unless a newer version has its place already.
- An allocation that fails later, after its client has come back, is rescheduled as its
  [`reschedule`](/docs/job-specification/reschedule) block says, with the `delay` counted
  from that failure.
- **When an allocation of a batch job finished its work while its client was disconnected,**
  the work is done: its replacement is stopped after the client is back. The same holds for
  one that was marked "lost" meanwhile.

In the example code below, if both of these task groups were placed on the same
client and that client experienced a network outage, both of the group's
allocations would be marked as "disconnected" at two minutes because of the
client's `heartbeat_grace` value of "2m". If the network outage continued for
eight hours, and the client continued to fail to heartbeat, the client would
remain in a "disconnected" state, as the first group's `max_client_disconnect`
is twelve hours. Once all groups' `max_client_disconnect` durations are
exceeded, in this case in twelve hours, the client node will be marked as "down"
and the allocation will be marked as "lost". If the client had reconnected
before twelve hours had passed, the allocations would gracefully reconnect
without a restart.

Max Client Disconnect is useful for edge deployments, or scenarios when
operators want zero on-client downtime due to node connectivity issues. **This
setting cannot be used with [`stop_after_client_disconnect`].**

```hcl
# server_config.hcl

server {
  enabled         = true
  heartbeat_grace = "2m"
}
```

```hcl
# jobspec.norca.hcl

group "first" {
  max_client_disconnect = "12h"

  task "first-task" {
    ...
  }
}

group "second" {
  max_client_disconnect = "6h"

  task "second-task" {
    ...
  }
}
```

[task]: /docs/job-specification/task/ 'Norca task Job Specification'
[job]: /docs/job-specification/job/ 'Norca job Job Specification'
[constraint]: /docs/job-specification/constraint/ 'Norca constraint Job Specification'
[consul]: /docs/job-specification/group#consul-parameters
[spread]: /docs/job-specification/spread/ 'Norca spread Job Specification'
[affinity]: /docs/job-specification/affinity/ 'Norca affinity Job Specification'
[ephemeraldisk]: /docs/job-specification/ephemeral_disk/ 'Norca ephemeral_disk Job Specification'
[`heartbeat_grace`]: /docs/configuration/server#heartbeat_grace
[`max_client_disconnect`]: /docs/job-specification/group#max_client_disconnect
[max-client-disconnect]: /docs/job-specification/group#max-client-disconnect 'the example code below'
[`stop_after_client_disconnect`]: /docs/job-specification/group#stop_after_client_disconnect
[meta]: /docs/job-specification/meta/ 'Norca meta Job Specification'
[migrate]: /docs/job-specification/migrate/ 'Norca migrate Job Specification'
[network]: /docs/job-specification/network/ 'Norca network Job Specification'
[reschedule]: /docs/job-specification/reschedule/ 'Norca reschedule Job Specification'
[restart]: /docs/job-specification/restart/ 'Norca restart Job Specification'
[service]: /docs/job-specification/service/ 'Norca service Job Specification'
[service_discovery]: /docs/integrations/consul-integration#service-discovery 'Norca Service Discovery'
[update]: /docs/job-specification/update/ 'Norca update Job Specification'
[vault]: /docs/job-specification/vault/ 'Norca vault Job Specification'
[volume]: /docs/job-specification/volume/ 'Norca volume Job Specification'
