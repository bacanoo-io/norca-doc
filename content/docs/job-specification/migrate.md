---
title: "migrate Block"
linkTitle: "migrate"
description: "The \"migrate\" block specifies the group's migrate strategy. The migrate strategy is used to control the job's behavior when it is being migrated off of a draining node."
upstream:
  path: "website/content/docs/job-specification/migrate.mdx"
---

**Placement:**

- `job -> migrate`
- `job -> group -> migrate`

The `migrate` block specifies the group's strategy for migrating allocations from
[draining][drain] nodes. If omitted, a default migration strategy is applied.
If specified at the job level, the configuration will apply to all groups
within the job. **Only service jobs with a count greater than 1 support migrate
blocks.** A drain lets the allocations of [batch jobs](/docs/concepts/schedulers#batch)
finish until its deadline.

```hcl
job "docs" {
  migrate {
    max_parallel     = 1
    health_check     = "checks"
    min_healthy_time = "10s"
    healthy_deadline = "5m"
  }
}
```

When one or more nodes are draining, only `max_parallel` allocations will be
stopped at a time. **Node draining will not continue until replacement
allocations have been healthy for their `min_healthy_time` or
`healthy_deadline` is reached.**

> [!NOTE]
> Note that a node's drain [deadline][deadline] **will override the `migrate`
> block** for allocations on that node. The `migrate` block is for job authors to
> define how their services should be migrated, while the node drain deadline is
> for system operators to put hard limits on how long a drain may take.

> [!NOTE]
> **Norca:** a group can also have a [`disruption`](/docs/job-specification/disruption)
> block (disruption budget) with an absolute or percentage minimum of healthy
> allocations. During drains the stricter of `max_parallel` and the budget
> applies; the budget also covers evictions
> (`norca alloc stop -respect-disruption`).

See the [`norca node drain`](/docs/commands/node/drain) command for details
on node draining.

## `migrate` Parameters

- `max_parallel` `(int: 1)` - Specifies the number of allocations that can be
  migrated at the same time. This number must be less than the total
  [`count`][count] for the group as `count - max_parallel` will be left running
  during migrations.

  - **A replacement that is not healthy at its `healthy_deadline` no longer holds the
    drain.** So with replacements that never get healthy a drain goes on until none of
    the old allocations is left. A [`disruption`](/docs/job-specification/disruption)
    block prevents that until the deadline of the drain.

  - Canaries that wait for their promotion and allocations whose client is disconnected
    do not count as running, and move without taking one of the `max_parallel` places.

  - While a version of the job waits at its [approval gate](/docs/job-specification/gate),
    the `count` and the `migrate` block of the version that runs are used. The same holds
    for a group with a higher `count` whose canaries wait for their promotion, or whose
    [rollout failed](/docs/job-specification/update): then all allocations that run count, when
    they are more than the version before has.

  - It is also a preference when allocations are
    [preempted](/docs/concepts/scheduling/preemption#several-allocations-of-one-group).

- `health_check` `(string: "checks")` - Specifies the mechanism in which
  allocations health is determined. The potential values are:

  - `"checks"` - Specifies that the allocation should be considered healthy when
    all of its tasks are running and their associated [checks][checks] are
    healthy, and unhealthy if any of the tasks fail or not all checks become
    healthy. This is a superset of `"task_states"` mode.

  - `"task_states"` - Specifies that the allocation should be considered healthy when
    all its tasks are running and unhealthy if tasks fail.

- `min_healthy_time` `(string: "10s")` - Specifies the minimum time the
  allocation must be in the healthy state before it is marked as healthy and
  unblocks further allocations from being migrated. This is specified using a
  label suffix like "30s" or "15m". The time counts from the moment when all tasks
  run and all checks pass, and begins again when a task starts again. With `"0s"`
  the allocation is healthy as soon as all tasks run and each check has passed once.

- `healthy_deadline` `(string: "5m")` - Specifies the deadline in which the
  allocation must be marked as healthy after which the allocation is
  automatically transitioned to unhealthy. This is specified using a label
  suffix like "2m" or "1h".

- `rebalance` `(bool: false)` - (Norca) Lets the [rebalancer](/docs/features/rebalancer)
  drain a node that runs allocations of this group, to gather the free capacity of
  its node pool or to make
  [room for blocked work](/docs/features/rebalancer#room-for-blocked-work) of the same or
  a higher priority. **A group takes part only when it sets `rebalance = true`;**
  without it, the node stays out of the rebalancer's reach as long as one
  allocation of the group runs on it. It applies to the allocations of
  [service jobs](/docs/job-specification/job#type) only. Set at the job level it
  applies to every group that does not set it itself (the group's value wins).

- `rebalance_scope` `(string: "")` - (Norca) Where the replacements of the group
  may be placed when the rebalancer drains the node: `"datacenter"` keeps them in
  the datacenter of the drained node, `"region"` lets them go to any datacenter
  of the job in the region. Unset is the same as `"region"`, so the setting
  **only narrows** the scope of the rebalancer: with the rebalancer's own
  `scope = "datacenter"` every group stays in its datacenter, and `"datacenter"`
  here makes a group stay when the rebalancer's scope is `"region"`. Any other
  value is refused at registration. It is inherited from the job level like
  `rebalance`.

## The rebalancer

The `rebalance` setting is the **opt-in to the [rebalancer](/docs/features/rebalancer)**,
which is off by default and drains a node of a fragmented node pool so that the
free capacity gathers on fewer nodes. The drain moves the allocations with this
`migrate` strategy and the [disruption budget](/docs/job-specification/disruption).
[`norca job status`](/docs/commands/job/status) lists the groups that opted in
under `Rebalancing`.

```hcl
job "docs" {
  group "web" {
    count = 3

    migrate {
      rebalance       = true
      rebalance_scope = "datacenter"
    }
  }
}
```

### What makes a node a candidate

The rebalancer drains only a node that is a candidate. A node is **not** a
candidate when:

- it is [protected](/docs/features/rebalancer#the-guards) with the node meta
  `norca.rebalance.protect = "true"`, or is in its cooldown after a drain of the
  rebalancer or of an operator;
- an allocation on it belongs to a job of another type, a group that did not set
  `rebalance = true` (in the version it runs or in the current version of the
  job), or a job with an active deployment, with canaries that were not promoted
  or with a version that waits at the [approval gate](/docs/job-specification/gate);
- a group with an allocation on it waits for room itself: it misses another allocation
  and has a blocked evaluation;
- a sysbatch allocation runs on it;
- an allocation on it is tied to the node: **host volumes, a sticky ephemeral disk
  that does not migrate**, a CSI volume with a single-node access mode, a
  `multi-node-single-writer` volume it writes to, a CSI volume with requested
  topologies for which the storage provider returned none, or a client status of
  `unknown`.

**Everything else is checked on the nodes the allocation could go to**, as the
scheduler checks them: constraints, static ports, devices, `distinct_hosts`,
`distinct_property`, `separate`, `colocate` and the topology of a CSI volume. A
group with such rules moves when another node meets them.

The allocations of system jobs, including their CSI plugins, stay on the node
and do not count. A CSI plugin of any other job moves like its job, so it needs
`rebalance = true` too. The reason of each node that is left alone is
published in a `RebalanceSkipped` event.

### Why a group is not moved

The [status of the rebalancer](/docs/commands/operator/rebalancer/status) shows for
each node why it was left alone. These reasons come from the job:

| Kind | What it means for the group | What you can do |
| --- | --- | --- |
| `not_opted_in` | The group, or another one on the node, did not set `rebalance = true`, in the version it runs or in the current one | Set it, and let the new version replace the old allocations |
| `pinned` | The group is tied to its node | Set `migrate = true` on a sticky [`ephemeral_disk`](/docs/job-specification/ephemeral_disk). A group with host volumes or a volume that only one allocation may hold stays |
| `deployment` | The job is being deployed, has canaries to promote or waits for an approval | Finish the deployment: promote, approve, or submit a new version |
| `blocked_group` | The group, or another one on the node, misses an allocation that the scheduler finds no room for | Make room for it, or lower its `count` |
| `no_fit` | No other node has the room and passes the checks of the scheduler; the reason names the most frequent ones, or none when CPU and memory alone ruled the drain out | Compare the constraints with the nodes: a static port is free on few nodes, and `distinct_hosts` needs a node without the group. A pair with a required `colocate` rule that runs together on one node only is not moved |
| `score_loss` | The group could move, but would lose what it asked for: an affinity, a spread, a node without others of its group | Decide whether the preference matters more than the move. The operator can allow more with [`max_score_loss`](/docs/configuration/rebalancer#what-max_score_loss-means) or move the node by hand |

**A small group is moved less often.** With the default `max_score_loss` a group of
2 or 3 stays when its only allocation on the node would join another one of it.
When several allocations of a group run on the node, they stay when all of them
would go to one other node and are more than half of the group. A `spread` over
`${node.unique.name}` asks for an allocation on every node, so such a group stays
too, unless a node without it has room.

### Registration warnings

A job with a group that sets `rebalance = true` is **never refused** for it; the
registration answers with a warning when the group would move badly or never:

- `group "<name>": migrate.rebalance with count = 1 and no disruption budget: a rebalance stops the only allocation before its replacement runs`
- `group "<name>": migrate.rebalance with <pin>: the rebalancer never moves this group`,
  where `<pin>` is `host volumes` or
  `a sticky ephemeral disk that does not migrate`. The other pins depend on the
  volume or on the state of the allocation and give no warning.

[checks]: /docs/job-specification/check#check-parameters
[count]: /docs/job-specification/group#count
[drain]: /docs/commands/node/drain/
[deadline]: /docs/commands/node/drain#-deadline
