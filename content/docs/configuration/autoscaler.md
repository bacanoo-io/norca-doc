---
title: "autoscaler Block"
linkTitle: "autoscaler"
description: "The \"autoscaler\" block of the server configuration enables and tunes the built-in autoscaler of Norca."
---

**Placement:** `server -> autoscaler`

In a plan of the deployer, the block is the [`autoscaler` section](/docs/deployer/configuration#autoscaler), written to every server.

The `autoscaler` block configures the [built-in autoscaler](/docs/features/autoscaler),
which runs on the leader server and evaluates the scaling policies of the
`builtin` engine. **Set the same block on every server:** the autoscaler runs on
whichever server is the leader.

```hcl
server {
  enabled = true

  autoscaler {
    enabled                     = true
    min_eval_interval           = "10s"
    default_evaluation_interval = "30s"
    default_cooldown            = "2m"

    apm "prometheus" {
      driver = "prometheus"
      config {
        address = "http://prometheus.service.internal:9090"
      }
    }
  }
}
```

- **The whole block can be changed with a configuration reload;** the autoscaler then
  restarts its evaluations with the new settings.
- **Clients need no configuration:**
  the servers tell them through the heartbeat response whether, and how often, to
  send the usage of their task groups.

## `autoscaler` Parameters

- `enabled` `(bool: true)` - Runs the built-in autoscaler on the leader. **While
  it is disabled, a job whose enabled scaling policy uses the `builtin` engine is
  rejected at submission.** Without scaling policies of the `builtin` engine and
  without node groups the autoscaler evaluates nothing and does not read the
  blocked evaluations.

- `default_engine` `(string: "builtin")` - The engine of scaling policies that
  do not set [`engine`](/docs/job-specification/scaling#scaling-parameters): `builtin` (the
  built-in autoscaler) or `external` (an external autoscaler agent). **A policy
  goes to an external autoscaler only when it, or this setting, says
  `external`.** Policies of the `builtin` engine are validated at submission,
  and an enabled one needs `enabled = true` here. A policy without a check
  only bounds the count and belongs to no engine.

- `min_eval_interval` `(string: "10s")` - The lower bound of a policy's
  `evaluation_interval`. A policy with a shorter interval is rejected at
  submission. Must be greater than zero.

- `min_cooldown` `(string: "10s")` - The lower bound of a policy's `cooldown`
  and `cooldown_on_scale_up`, checked at submission.

- `default_evaluation_interval` `(string: "10s")` - The `evaluation_interval` of
  policies that do not set one. It is raised to `min_eval_interval` if lower.

- `default_cooldown` `(string: "5m")` - The `cooldown` of policies that do not
  set one.

- `eval_workers` `(int: 10)` - The number of policy evaluations that may run in
  parallel on the leader for the policies with the same external or Prometheus
  sources and external strategies. Policies that use only built-in ones have as many
  of their own. **A slow source therefore delays only the policies that use it.** An
  evaluation asks external and Prometheus sources for one minute, or for its
  `evaluation_interval` when that is longer; the checks that are left then count as
  failed.

- `rate_limit` `(float: 10)` - The number of scaling actions per second allowed
  in the region (a token bucket). **Actions over the limit are dropped;** the policy
  is evaluated again at its next interval with fresh metrics.

- `rate_limit_burst` `(int: 50)` - The burst size of the token bucket.

- `settle_timeout` `(string: "20m")` - The longest time a task group that does
  not run what was asked for is kept from being scaled down. A group is not
  settled while allocations of it start, wait for capacity, migrate from a
  draining node or are being replaced after a node was lost. **Until it
  settles, its policy may scale it up but not down:** what such a group shows is
  its load on fewer instances than it will have. The time goes on after a
  leader change. It starts again when the policy was outside its `schedule` or
  the job was stopped in between. After the timeout a count that never came to run no longer
  holds the group, and a scale up is no longer made for a group whose waiting
  allocations [node scaling cannot help](#events).
  Must be greater than zero. With node scaling, **keep it at least 5 minutes longer than the
  longest `join.deadline` of the node groups** (15 minutes by default): with less, a group is
  scaled down while the node that it waits for is still to join.

- `hold_warn` `(string: "10m")` - How long a policy is held for the same reason
  (a deployment, canaries waiting for promotion, a group that does not settle,
  no data, ...) before a [`ScalingHeld`](/docs/api/events) event tells about it;
  another one follows when that hold ends, also when the policy is deleted or
  disabled. A hold for [`few reports`](/docs/features/autoscaler#few-reports-and-the-count-held)
  is told again every hour. The reason of a hold is always in
  the [status of the policy](/docs/api/scaling-policies#read-the-status-of-a-scaling-policy).
  Must be greater than zero.

- `metrics_window` `(string: "5m")` - How long the leader keeps the task group
  usage reported by clients, the data of the built-in metrics.
  - After a leader
    change, the new leader fills the window from its
    [metrics store](/docs/configuration/metrics_store); without the store, or
    when [the store has a gap in the window](/docs/configuration/metrics_store#autoscaler),
    **the built-in metrics report insufficient data until one full window has been
    collected.**
  - A check
    whose `query_window` reaches back beyond this window reads the built-in
    metrics from the metrics store (the average over the allocations: an interval
    weighs by the number of allocations that ran in it; the largest maximum);
    without points there, from this window only.
  - Must not be
    shorter than `client_metrics_interval`.

- `client_metrics_interval` `(string: "10s")` - The aggregation window of the
  task group usage on the clients, which is also how often they send it. Must be
  at least `1s`.

- `reported_ttl_max` `(string: "5m")` - The longest time the values an operator
  [reports](/docs/api/reported-metrics) stay current. **A report that asks for a
  longer `TTL` is refused with `400`** by the server that takes it, and a time to
  live that is not set is three times the `evaluation_interval` of the policy that
  reads the value. **Whatever a report asks for, the time to live counts at most
  as long as the smaller of this setting and `metrics_window`.** Must be greater
  than zero. **A configuration reload changes it without a restart of the
  evaluations:** the server takes its next report by the new value, and the
  checks of the running policies read it at once.

- `plugin_dir` `(string: "")` - The directory of external plugin binaries: APM
  and strategy plugins built with the autoscaler plugin SDK. Required if an
  `apm` or `strategy` block uses a driver that is not built in.

- `apm` <code>([APM](#apm-block): nil)</code> - Configures a named APM instance.
  May be repeated.

- `strategy` <code>([Strategy](#strategy-block): nil)</code> - Configures a named
  strategy instance. May be repeated.

**The oscillation protection (three direction changes within 10 minutes suspend a
group for 15 minutes) is not configurable.**

## `apm` Block

```hcl
apm "<name>" {
  driver     = "<driver>"
  args       = ["<arg>"]
  namespaces = ["<namespace or pattern>"]
  config {
    <key> = "<value>"
  }
}
```

The label is the name a check uses as its [`source`](/docs/features/autoscaler/reference/policy#check-options).
The `nomad-apm` source is always available and serves the
[built-in metrics](/docs/features/autoscaler/reference/plugins/apm/nomad); it
does not need a block.

`norca` is the name of the built-in source of the cluster values, which needs no
configuration and is always available. **An `apm "norca"` block may have
[`namespaces`](#namespaces) and nothing else**; with anything else the agent does not
start. A block with the driver `nomad-apm` under another name is valid.

- `driver` `(string: <label>)` - The plugin implementation. The built-in drivers
  are `nomad-apm` and [`prometheus`](/docs/features/autoscaler/reference/plugins/apm/prometheus).
  Any other value is the name of an executable in `plugin_dir`. Defaults to the
  label of the block. On Windows the `.exe` extension of the name is ignored,
  in any case; on other systems it is a part of the name of the file.

- `args` `(array<string>: [])` - Command line arguments of an external plugin
  binary.

- `config` `(map<string|string>: nil)` - The configuration passed to the plugin.
  Values are converted to strings.

- `namespaces` `(array<string>: <optional>)` - The namespaces whose scaling policies
  may use this source. A name can be a pattern, such as `team-*`. Without it every
  namespace may; an empty list is an error.

  **Set it when a source has values that not every team may see.** A policy sends any
  query to its source, and the value it read is in the status of the policy, so whoever
  may submit a job can read single values of a source that is open to its namespace.

  - A job whose check names a source that is not open to its namespace is refused at
    `norca job plan` and `norca job run`.
  - For a policy that is stored already the check counts as failed, and
    [`on_check_error`](/docs/job-specification/scaling) decides, as for a source that is
    down. The status of the policy says why.
  - The leader checks a submission by its own configuration, so set the same on all
    servers. A configuration reload takes it over.
  - The usage of task groups (`nomad-apm`: `norca.cpu`, `norca.memory`, `group.*`,
    `app.*`, `reported.*`) is always open, and `namespaces` can't be set for it. The
    checks of node groups are not limited: an operator writes them.

The values of the whole cluster (`source = "norca"`, `cluster.*`) are limited by a block
that has nothing else:

```hcl
apm "norca" {
  namespaces = ["operations"]
}
```

## `node_scaling` Block

Settings of node scaling that concern the groups of a node pool together, or
the whole region. A node group is a [`norca.io/NodeGroup`](/docs/features/node-scaling/nodegroup)
object; the built-in autoscaler derives its scaling policy from the object and
writes the scale to `spec.replicas`.

```hcl
autoscaler {
  enabled = true

  node_scaling {
    expander = "spread"        # the default of the region
    interval = "30s"           # how often the blocked work is looked at

    pool "edge" {
      expander  = "priority"   # overrides the region
      max_nodes = 12           # the most nodes of the groups of the pool
      max_step  = 3            # nodes added to the pool by one decision

      max_nodes_counts = "ready"   # the default; "spec" is a strict cap
      balance          = true      # the default

      reserve_datacenter_loss = false   # the default
    }
  }
}
```

- `expander` `(string: "spread")` - Which group of a pool grows for work that
  can go to several:
  - `spread` (the group with the fewest nodes),
  - `fill` (the
    fullest group below its `max`),
  - `priority` (the lowest `priority` of the
    group)
  - or `weighted` (by the `weight` of the group).
- `interval` `(string: "30s")` - How often the blocked work is looked at.
- `pool` - Overrides `expander` for a pool and limits it with `max_nodes` and
  `max_step` (0: no limit). **The limits hold for the checks of a node group
  too:** a check raises a group no further than the room and the step that the
  pool has left. It may still lower it.
  - `max_nodes_counts` `(string: "ready")` - What counts against `max_nodes`.
    With `ready`, `spec.replicas` of every group, but **of a group that is not
    healthy only the nodes it has** (ready or joining): the nodes of a
    datacenter that was lost do not keep the other datacenters of the pool from
    growing into their place. When they come back the pool can be above
    `max_nodes` for a while; it does not grow then, and the scale down brings it
    back. With `spec`, `spec.replicas` of every group always counts: a strict
    cap on what is paid for.
  - `balance` `(bool: true)` - Which group gives the node when the pool has one
    too many, see [Scale down](#scale-down).
  - `reserve_datacenter_loss` `(bool: false)` - Keeps free capacity in the pool
    for the work of a datacenter that is lost, see
    [Reserve for the loss of a datacenter](#reserve-for-the-loss-of-a-datacenter).

### Blocked work

Work that cannot be placed for want of capacity raises the scale of the groups
that could take it, without waiting for a check or for the cooldown of the
group. **Only a group with a ready node gets nodes for work**; without one it gets
its minimum first, see
[work needs a ready node first](/docs/features/node-scaling#work-needs-a-ready-node-first).

1. The unplaced allocations are packed into virtual nodes of the size of a
   node of the group (`status.allocatable` of the object, or `spec.node.capacity`
   less `spec.node.reserved`). Four allocations of 6 GB on nodes of 8 GB need
   four nodes.
   - **The largest goes first:** the one that takes the largest share of a node
     of its CPU (with its cores), memory or disk.
   - **The `system` jobs that are sure to run on a new node of the group are taken
     off its size**, with their cores, disk and devices.
   - Tasks of an allocation that never run at the same time, such as a `prestart`
     task and the main task, share their CPU and memory: the larger need counts,
     not the sum.
   - **Allocations of the same job (or task group) under `distinct_hosts` do not
     share a node, nor do those that ask for the same port by number.** Those of
     different jobs and with different ports do.
   - An allocation that reserves cores (`resources.cores`) is sized with the MHz
     of one core of the group's nodes, read from a node of the group.
   - The disk of a node is optional. When a group does not say it, no work is
     ruled out for its disk, and a `DiskUnknown` warning in the event log of the
     group says so.
2. Work that can go to several groups (the datacenters of the job) is split
   between them; **it is counted once, not once per datacenter.**
   - The datacenters of the job are taken as the job names them, patterns
     included (`datacenters = ["*"]` is the default of a job): **a pattern also
     matches the datacenter of a group whose first node is still on its way.**
   - **Where the job wants its allocations comes first.** A job with a `spread`
     on `${node.datacenter}` gets its nodes in the datacenters that are
     furthest below their share, counting the allocations it already has
     there; a job with an `affinity` for a datacenter gets them there. Among the
     groups that are left, or when the job says nothing, the expander chooses.
     The spreads of the job and of the task group both count, by their weights.
     What the targets of a spread leave of 100 percent is the share of each
     datacenter without a target.
   - **A group that is not healthy is left out.** No work goes to a group for
     which no machine can be made: its operator reports
     `ProviderAvailable` false, or `Provisioned` false with the reason
     `NoBootstrap`. A group of whose nodes fewer than half have been ready for
     two minutes (a datacenter that is cut off looks like this) gets work only
     when no healthy group can take it, and none while all its nodes are down:
     [the operator replaces them](/docs/features/node-scaling/nodegroup#when-all-nodes-are-down)
     one after the other.
   - **Nodes that the provider does not make are not asked for again and again.**
     When a group has waited 2 minutes for nodes without a machine, another group
     that can take the work grows in its place. What the first group still asks for
     and nothing needs is taken back, but not below the nodes it has, its minimum
     and the scale that it had before the autoscaler raised it: the scale that a
     person set stays. A `ScalingNodeBlocked` event names the group and how many
     nodes it waits for.
   - **A group whose nodes do not join is the last choice, at once** (`JoinFailing`, see
     [when the nodes do not join](/docs/features/node-scaling/nodegroup#when-the-nodes-do-not-join)).
     Work goes there only when no other group can take it, also when the time to its
     next try is over. Its scale asks for what this work, its minimum and its headroom
     need, and is taken back in the same way. A task group that waits for such a group
     is not scaled up meanwhile.
   - **Several such groups take turns for the work that no other group can take.** The
     group that tries a node keeps the work until that one has joined or failed, but for
     `join.deadline` and 5 minutes at most, also when its operator does not answer. Then
     it goes to the group whose next try comes first (the last failure and
     `join.retry_after`). So a group whose nodes join again gets the work after its own
     time and one try of each of the others at most. The replacement of a node that is
     down is no such try. `replicas` of a group goes up
     when its turn begins and down when it ends: about once for each of its tries, 19
     times a day with the default. A new leader goes on with the same order.
3. A `distinct_property` on `${node.datacenter}` or `${node.pool}` is checked
   against the group: the live allocations of the job (of the task group, when
   the constraint is on the group) are counted by the value of their node, a
   group whose value has no room left does not get the work, and the work is
   capped at the room that is left, which the groups with the same value share.
   A constraint on `${node.class}` is checked
   against the `node_class` of the group. A constraint on anything else (a
   `meta` key, an attribute) cannot be checked against a node that does not
   exist yet: **no node is added for it**, and the allocations are counted by
   `norca.cluster.blocked_unverifiable`.
   - **The scheduler's own reasons decide this.** Work is demand for nodes when
     its datacenter had no node to try, or when a node passed every check and
     only its free resources were short. When every node was filtered out, each
     reason must be one that a new node passes: `distinct_hosts`, a
     `distinct_property`, a constraint on `${node.class}`. Any other reason (an
     attribute or `meta`, a driver, a device, a volume, a network, a `colocate`
     or `separate` rule) stops a new node the same way, and the work counts as
     unverifiable. **A group that has only
     [machines of your own](/docs/features/node-scaling#your-own-machines) still gets
     its first node**, as that can be another kind of machine.
   - A group whose nodes are all of a class that the scheduler found ineligible
     for the work does not get it: a new node would be of the same class.
   - **A group is given up for work that its new nodes do not take**, see
     [Work that a new node does not take](#work-that-a-new-node-does-not-take).
4. A job of a node pool grows the groups of that pool; a job of any pool
   (`node_pool = "all"`) grows only the groups with `spill = true`.
5. The nodes that were asked for and have not joined yet (`status.joining`)
   count as capacity, so the same work is not asked for twice. Nor is it while they are slow
   to join ([`join.slow_after`](/docs/features/node-scaling/nodegroup#the-join-of-the-nodes)).
6. `spec.replicas` is raised by what is left, within `max` of the group and
   `max_nodes` and `max_step` of the pool. **The room that the pool leaves goes to
   blocked work first**, whichever group of the pool it is for, then to the headroom
   and the reserve.
7. **Without `spec.enforce` the decision is a dry run:** it is recorded once in the
   event log of the object and `spec.replicas` is not changed. Such a group takes
   no work and no part of the limits of the pool from the groups with
   `enforce = true`. It reports what it would do if it were enforced.

### Work that a new node does not take

The scheduler can have a reason against a new node that nobody knew before the node
was there. So that no more nodes are bought for nothing, the group is given up for the
work, and a `ScalingNodeBlocked` event says so. There are two cases:

- **A sound node joined for the work and has been empty for 2 minutes** (`system` jobs
  aside), or the first node beside
  [machines of your own](/docs/features/node-scaling#your-own-machines) refused it for
  2 minutes. No node of the group is added for this work, nor for other work that asks for
  the same and for no less CPU, memory and disk, **whatever its job is called**. This is
  kept in `status.noPlaceFor` of the group. It holds as long as these stay the same:
  - the template of the group: `provider`, `group`, `node`, `node_class` and
    `rolling.generation`;
  - the `system` jobs of its datacenter and node pool, in their versions.

  After a change **one node is tried: the first time at once, then at most one in an hour**.
  When it takes an allocation of the work, the group grows as before.
- **The new node is broken** (a driver, a device or a CSI plugin is unhealthy), **or five
  times in a row other work took the nodes that joined.** The group is given up for this
  task group until its job changes, the template changes, the maximum of the group or of
  the pool is raised, or **a node that was added for the task group** takes an allocation of
  it. Then one node is tried first. An allocation on an older node of the group does not
  count: it does not show that the machines made today can run the work.

Where a machine of your own stands by for the group, a first node that is broken or does not
join stops the purchases [for all work](/docs/features/node-scaling#a-broken-first-node), for
24 hours or until the template changes. `status.noPlaceFor` of such a group has an entry with
`all` in `asks`. It holds the purchases while it has `tried`, the time from which the 24 hours
count; `hasWorked` says that a node of the template has run work, and `after` from which index
of the state its nodes count.

**What to do:** find out why the scheduler does not use the node (`norca job status` and
`norca eval status` name the reason), and change that:

- The work asks for too much: lower its CPU, memory or disk, or take out the constraint,
  the volume, the network or the device that the node does not have. **A new image, other
  environment variables or another `count` do not change what the work asks for**, so they
  bring no new node in the first case.
- The machine is wrong: change the template, or raise `rolling.generation` when the
  template stays the same (see
  [machines that change without the template](/docs/features/node-scaling/nodegroup#machines-that-change-without-the-template)).

Another group that can take the work is tried with one node first, and grows further when
the node takes some of it. Work that a group is given up for does not hold the scale down
of that group.

### Headroom

A node takes minutes to start, so work that arrives after the capacity ran out
waits that long. Two fields of a node group keep room ahead of the work. When both
are set, both are kept, and an empty node counts for both:

| Field | What is kept |
| --- | --- |
| `headroom_nodes` | This many **whole nodes without work**. |
| `headroom_percent` | Free capacity worth this share of the nodes of the group. The free parts of busy nodes count. |

See [a base that is always there](/docs/features/node-scaling#a-base-that-is-always-there)
for examples, for the headroom by time and for machines of your own.

**For `headroom_nodes` a node counts** when it is ready and eligible, none of its
drivers, devices and CSI plugins is unhealthy, and no service or batch allocation is
on it. `system` and `sysbatch` jobs do not matter.

- **When work takes such a node, the next one is bought**, within `max` of the group
  and the limits of the pool.
- The scale down leaves these nodes, and does not move the work of other nodes there.
- **An empty node beyond the number goes**, one after the other, also when the other
  nodes are busy. This needs a `policy.scale_down` block, and a headroom in the group
  or in one of its windows.
- Broken nodes are replaced once. When the newest nodes, twice as many as wanted, are
  all broken, no more are bought until one is ready, and an event says so.

**For `headroom_percent`** the free capacity is read from the gauges of the group's own nodes
(`norca.nodegroup.nodes_ready`, `cpu_allocated`, `memory_allocated`: the
ready, eligible nodes that name the group in their meta, and the share of
their CPU and memory that is allocated, the scarcer of the two). **Other groups
of the same datacenter and pool do not count, nor do nodes that no group made, unless
they stand by for this group (`norca.scale_standby`).** A
group none of whose nodes names it (nodes made by hand) is measured by the
cluster gauges of its datacenter, pool and class instead. When the gauges can't be
read, nothing is added for this share.

For both:

- Nodes that were asked for and have not
  joined yet count, so the same headroom is not asked for twice.
- The nodes that blocked work needs do not count: **the headroom comes on top of
  them.**
- Nothing is bought for the headroom before a node of the group is ready. When only
  machines of your own stand by, one node is bought first.
- Unlike blocked
  work, **the headroom is an ahead-of-time trigger and waits for the cooldown of the
  group.**

**Work blocked by the quota of its namespace is not counted:** more nodes would
not help it. This goes by task group: another group of the same job that waits for
room on the nodes is counted.

### Reserve for the loss of a datacenter

The headroom of a group is measured against its own datacenter. When a
datacenter is lost, its work is placed again in the others, and the nodes for it
are asked for then: the work waits for machines.

**A pool with `reserve_datacenter_loss = true` keeps that capacity ahead of
time.** Every group of the pool keeps free the share it would get of the work of
the other datacenter of the pool that carries the most, so the pool without any
one of its datacenters still holds the work that is allocated. The work of a
lost datacenter is split between the groups of the others by their `weight`; for
n datacenters of the same size the pool is 1/(n-1) larger than its work needs
(half more with three datacenters, twice with two).

- The reserve is free capacity like `headroom_percent`, and **the larger of the two
  applies** to a group. It is read from the same gauges, waits for the cooldown
  of the group, and stays within the maximum of the group and of the pool.
  The empty nodes of `headroom_nodes` count as free capacity here too.
- **The scale down does not take it:** a group is not unneeded while its free
  capacity without one node is less than its reserve.
- With the sizes of the nodes known the work is counted in CPU and memory, so
  groups of different nodes stand in for each other.
- **No reserve is kept while a group of the pool is not healthy.** A datacenter
  is lost then, and the reserve is what its work is placed on; a second reserve
  is not bought for the datacenters that are left. It is kept again when the
  group is healthy. This holds **from the first look that finds fewer than half
  of the nodes of a group ready**, before the group counts as unhealthy: the
  group of the lost datacenter is not asked for machines either. The nodes
  are counted as the servers have them (the nodes that name the group in
  their meta), so it holds as soon as the servers mark them down, before
  the operator of the group reports it.
- Nothing is kept for a pool in one datacenter, or when the gauges of a group
  can't be read.
- A group with `enforce = false` holds no part of the reserve of the others.

### Scale down

A node group with a `scale_down` block is unneeded when its own nodes have been
little used for `unneeded_for` (see
[NodeGroup](/docs/features/node-scaling/nodegroup)). The pool then has a node
too many, and one group of the pool is lowered by one node.

- **A group on whose nodes only `system` jobs run is unneeded too**, however much
  of the nodes these jobs take. A running `sysbatch` allocation does not count as
  work either, unless the selector is `empty`.
- **A group with more empty nodes than its [headroom](#headroom) is unneeded too**, however
  busy its other nodes are, when it or one of its windows names a headroom.
- **A group with `utilization_below = 0` is never unneeded**, also with empty nodes. The
  balance can still take a node of it.
- **No group is lowered below its minimum**, which is at least one node.

**With `balance` (the default) and the expander `spread` or `weighted`, the node that goes is
one of the group that is furthest above its share of the pool's ready nodes** (the shares are the
`weight` of the groups), if that group may be lowered and is at least a node
above its share; otherwise the unneeded group itself is lowered.

This matters after a datacenter was lost and has come back. Its work was placed
again on nodes that were added to the other datacenters, and its own nodes are
back, empty. The unneeded group is the returned one; lowering it would leave all
the work where the loss put it. Lowering a group that grew drains one of its
nodes, the allocations are placed where there is room (the returned
datacenter), and the pool comes back into balance a node at a time.

- Work that is bound to its datacenter has no other place, so its node stays (see
  below), and the unneeded group is lowered.
- `balance = false` always lowers the unneeded group.
- **`balance` has no effect with the expanders `fill` and `priority`.** They keep the
  work in one group on purpose, so there are no shares to keep: the unneeded group is
  lowered.
- The balance leaves the headroom and the reserve of a group alone: a group that
  needs the node for them does not give it.

**A node goes only when the scheduler finds another place for its work.** Before the
scale is lowered, the nodes of the group are checked in the order in which the
operator takes them. An allocation that cannot move keeps its node, not the group:
another node goes.

- The nodes that may go, at most 3, are written to `status.scaleDownNodes`, and
  the operator takes one of them.
- A check ends after 5 nodes that cannot go. The next one is made after
  `unneeded_for`, and looks at other nodes first.
- The check of a node takes at most 10 seconds. After one that took longer, no other
  group is checked in this look, and this group is checked again after `unneeded_for`,
  at least 10 minutes, behind the others. `ScaleDownHeld` says then that the places were
  not found in 10 seconds: look for
  [drains without a deadline](/docs/features/node-scaling/nodegroup#give-a-drain-a-deadline).
- **When no node may go the scale is not lowered.** The condition `ScaleDownHeld` of
  the group says why, and one `ScalingNodeBlocked` event with the direction `down`
  tells it. With `enforce = false` there is only the event. Both name no node,
  allocation or job; the log of the leader does.
- With the selector `empty` nothing is checked here. The operator takes only a node on which
  nothing runs, and asks the servers for it before it goes.
- The same holds for a group above the maximum of a
  [scheduled window](/docs/features/node-scaling/nodegroup#scheduled-windows).

See [the removal of nodes](/docs/features/node-scaling/nodegroup#the-removal-of-nodes)
for what the operator does with the node, and for a group that is held.

### Events

When work is not helped by more nodes, a `ScalingNodeBlocked` event says why
(every group is at its maximum, a limit of the pool, the size of a node is not
known, no group fits it, a group is left out because it is not healthy, has no
ready node, was given up for the work, or waits for nodes that the provider does
not make); a
constraint that cannot be checked against a node that does not exist yet gives
`ScalingNodeUnverifiable`, and an allocation that does not fit an empty node
`ScalingNodeAllocationTooLarge`. Each is raised when the reason appears or
changes, not at every look.

**The policy of the task group knows of it too.** A group whose allocations have
waited for capacity for `settle_timeout`, and for which no node is coming, is
not scaled up further: its policy is held with the reason `capacity`.

## `strategy` Block

```hcl
strategy "<name>" {
  driver = "<driver>"
  args   = ["<arg>"]
  config {
    <key> = "<value>"
  }
}
```

The built-in strategies `target-value`, `threshold`, `fixed-value`,
`pass-through` and `backlog` are always available under their own names. A
`strategy` block is only needed for an
[external strategy plugin](/docs/features/autoscaler/reference/concepts/plugins),
or to register a built-in strategy under another name (not `backlog`, which is
reserved). The parameters are the same as those of the `apm` block.

**A `strategy` block named after a built-in strategy must use that strategy's
driver, or none.** `strategy "threshold" {}` and
`strategy "threshold" { driver = "threshold" }` are valid; `strategy "threshold"
{ driver = "target-value" }`, or an external driver under the name of a built-in
strategy, fails the agent configuration. A `strategy "backlog"` block stays
refused.

- **A built-in strategy registered under another name works as the built-in
  one.** Its driver decides, not its name: a `fixed-value` under another name
  needs no `source`, and a `pass-through` takes the value as the count.
- **A built-in strategy takes no `config` block.** Its options are set in the
  `strategy` block of each check. A `config` block on a `strategy` block whose
  driver is built in fails the agent configuration.

## Examples

### External plugins

```hcl
server {
  autoscaler {
    enabled    = true
    plugin_dir = "/opt/norca/autoscaler-plugins"

    # /opt/norca/autoscaler-plugins/my-apm; the config keys are those of
    # the plugin.
    apm "my-apm" {
      driver = "my-apm"
      config {
        address = "https://metrics.internal:8443"
      }
    }

    # /opt/norca/autoscaler-plugins/my-strategy
    strategy "my-strategy" {
      driver = "my-strategy"
      args   = ["-v"]
    }
  }
}
```

An external plugin runs in its own process. **A plugin that crashes, hangs or
fails to start only fails the checks that use it;** it is started again on its
next use, with an exponential backoff between attempts (1 second up to 2
minutes). A process that does not answer three calls in a row, each within the
call timeout of one minute, counts as hung: it is stopped and started again
like one that exited (metric `norca.autoscaler.plugin.hung`).

### Built-in and external autoscaler side by side

The engine of a policy decides which autoscaler evaluates it, so the built-in
and an external autoscaler can run side by side:

1. Set `default_engine = "external"` on the servers, so the policies that set
   no `engine` stay with the external autoscaler.
2. Configure the external autoscaler to list only its own policies with the
   `engine=external` filter of [`GET /v1/scaling/policies`](/docs/api/scaling-policies#list-scaling-policies).
3. Set `engine = "builtin"` job by job and run `norca job plan`: the servers
   validate the policy and report unsupported settings.
4. When no job is left to the external autoscaler, remove `default_engine`
   (the default is `builtin`) and stop the external autoscaler.

Setting `engine = "external"` on a job hands it back to the external autoscaler
**without a server restart.**
