---
title: "Rebalancer"
linkTitle: "Rebalancer"
weight: 53
description: "A subsystem of the leader that drains an underused node of a fragmented node pool so that its allocations move to other nodes and the free capacity gathers on fewer nodes. Off by default; a job opts in per task group."
---

## What and why

Over time the allocations of a node pool spread thin: every node keeps a small
part of its capacity free, but no node has room for a large allocation. The pool
is **fragmented**, although the sum of its free capacity would be enough. Nothing
moves a running allocation on its own, so the free capacity stays scattered until
an operator drains nodes by hand.

The **rebalancer** is a subsystem of the leader server that does this carefully.
At every interval it measures the fragmentation of each node pool in each
datacenter. When a pool is over the threshold, it picks the least used node
whose allocations all fit on the other nodes, and drains it with the ordinary
node drain. The drain moves the allocations under their `migrate` strategy and
the [disruption budget](/docs/features/disruption-budget); the replacements go
to the nodes that already hold most of the work, and the drained node is left
empty. An empty node is then free for a large allocation, or, with
`after_drain = "ineligible"`, it takes no new work and stays empty for an
operator to remove.

**The rebalancer is off by default, and a job takes part only when it opts in.**
The first version only starts and supervises drains. The status API, a command
to see its state, and moving a single node or allocation by hand come later; the
decisions can already be followed on the [`Rebalance` event
topic](#events) and in the [metrics](#metrics).

## The modes

| Setting | What the rebalancer does |
| --- | --- |
| `enabled = false` (default) | Nothing. It does not run, it reads nothing, it publishes nothing. |
| `enabled = true` | Measures the pools every `interval`, plans, starts, supervises and restores drains, and publishes events and metrics. |
| `enabled = true`, `dry_run = true` | Measures, plans and decides as above, logs every decision and publishes the events with `DryRun` set, but **writes nothing at all**: no drain is started, canceled or restored. |

The settings are on the [`rebalancer` block](/docs/configuration/rebalancer) of
the server configuration. Start with `dry_run = true` and read the events before
you let it drain.

## Opting in

The rebalancer only moves allocations of **service jobs whose task group opts
in** with [`migrate { rebalance = true }`](/docs/job-specification/migrate#rebalance).
The setting is `false` by default and can be given on the job or on the group.

A node is a **candidate** for a drain only when every allocation on it that the
rebalancer would move belongs to such a group. One allocation of a job that has
not opted in keeps the node out. [`rebalance_scope`](/docs/job-specification/migrate#rebalance_scope)
narrows where the replacements of a group may go.

## The guards

The rebalancer drains a node only when none of these stops it. Each of them
shows up as a reason in a `RebalanceSkipped` event.

- **Protection.** A node whose [meta](/docs/configuration/client#meta) has
  `norca.rebalance.protect = "true"` is never drained by the rebalancer.
  Protecting a node while a rebalance drain of it runs does not stop that drain:
  to stop it, use `norca node drain -disable`, which also takes the drain over.
- **Cooldown.** After a rebalance drain a node is left alone for
  [`node_cooldown`](/docs/configuration/rebalancer#node_cooldown) (6 hours by
  default), counted from the start of the drain. Only a drain of the rebalancer
  starts a cooldown, and the rebalancer reads only the last drain of the node:
  after an operator took over a rebalance drain, or drained the node later, the
  node has no cooldown, and once it is eligible again it can be drained at the
  next pass.
- **Budgets.** The drain moves the allocations under the `migrate` block and the
  disruption budget of their groups, as every drain does. A node does not become
  a candidate when its utilization is over
  [`max_candidate_utilization`](/docs/configuration/rebalancer#max_candidate_utilization),
  when an allocation would fill another node over
  [`max_target_utilization`](/docs/configuration/rebalancer#max_target_utilization),
  or when the drain would not lower the fragmentation by at least
  [`min_improvement`](/docs/configuration/rebalancer#min_improvement).
  [`max_concurrent_drains`](/docs/configuration/rebalancer#max_concurrent_drains)
  limits the drains of the region, whoever started them: a drain of an operator
  counts.
- **Never forced.** The drain it starts has no deadline (`Deadline = 0`) and
  leaves the system jobs on the node (`IgnoreSystemJobs`). It is never a forced
  drain. Instead the rebalancer cancels a drain that runs longer than
  [`drain_timeout`](/docs/configuration/rebalancer#drain_timeout).
- **Pins.** An allocation that is tied to its node keeps the node out: a group
  with static ports, devices, host volumes, or a sticky ephemeral disk that does
  not migrate; a CSI volume with single-node access or with topology; a
  `distinct_hosts` or `distinct_property` constraint; a required
  [`separate`](/docs/job-specification/separate) or
  [`colocate`](/docs/job-specification/colocate) rule; an allocation whose client
  status is `unknown`. So does a running sysbatch allocation, and a job with an
  active deployment. The event gives the node and the reason.
- **Not a pool it may touch.** A pool is skipped when it is not in
  [`node_pools`](/docs/configuration/rebalancer#node_pools) (if the list is not
  empty), when it has fewer schedulable nodes than
  [`min_pool_nodes`](/docs/configuration/rebalancer#min_pool_nodes), when it uses
  the `spread` scheduler algorithm, or when a node of the unit is already
  draining.
- **Node groups are skipped.** A pool and datacenter that an enabled
  [node group](/docs/features/node-scaling/nodegroup) covers is left to node
  scaling. The rebalancer does not touch it.
- **Concurrency.** A rebalance drain starts only while fewer than
  `max_concurrent_drains` nodes of the region drain, and a plan over the limit is
  a skip, not an error.

A skip is published when it is new: when the pass before did not have the same
skip with the same reason. It is published again after the rebalancer restarts
or a new leader takes over, and **whenever its reason changes**. A reason that
carries numbers, such as a utilization or a fragmentation, changes with them, so
such a skip can be published at every pass while the allocations change. Events
are not replayed after a leader change, so a subscriber reconnects to the new
leader and misses what the old one published.

The servers check every write of the rebalancer against the node as it is when
the write applies. A node that started draining, became ineligible or was
protected between the measurement and the start, a drain that completed or was
taken over before its cancel, and a node whose eligibility an operator changed
before its restore are skips as well, with the reason, and **never an error**:
the rebalancer writes nothing for them.

## The life of one rebalance

One pass of the rebalancer runs on the leader at every `interval` (the first
one an interval after it starts), in this order.

1. **Supervise.** For every running rebalance drain: if
   [`cancel_on_blocked_evals`](/docs/configuration/rebalancer#cancel_on_blocked_evals)
   is on and there is a blocked evaluation, created after the drain started, of
   a job other than a system or sysbatch job that has an allocation on the node,
   or if the drain runs past `drain_timeout`, the rebalancer cancels it (the node
   becomes eligible again) and publishes `RebalanceCanceled` with the reason. An
   allocation counts while it is not terminal, or when it stopped after the
   drain started; one that left the node before the drain does not.
2. **Restore.** For a node whose rebalance drain completed and that is
   ineligible, with `after_drain = "eligible"`, the rebalancer makes the node
   eligible again and publishes `RebalanceRestored`. See
   [restoring eligibility](#restoring-eligibility).
3. **Measure and plan.** For every node pool and datacenter it computes the
   fragmentation of the free CPU and the free memory of the schedulable nodes,
   per dimension: the share of the free capacity that is not on the node with the
   most. 0 means all the free capacity is on one node. The larger of the two is
   the number of the gauge. A unit under
   [`fragmentation_threshold`](/docs/configuration/rebalancer#fragmentation_threshold)
   is skipped. In the others, the candidates are tried from the least used one:
   the planner places each allocation of the node on the node that is left with
   the least memory, then the least CPU, and accepts the first drain that
   passes the checks of the guards. It publishes `RebalancePlanned`.
4. **Start.** The best plans, those with the largest improvement first, start
   while `max_concurrent_drains` allows. The rebalancer starts the drain with
   the identity `rebalancer` and publishes `RebalanceStarted`.

The drain it starts carries meta that stays on the node as the last drain:

| Meta key | Value |
| --- | --- |
| `norca.rebalance` | `true`: the drain belongs to the rebalancer |
| `norca.rebalance.reason` | The pool, the datacenter, the fragmentation before and after, the utilization and the number of allocations |
| `norca.rebalance.fragmentation` | For example `0.652->0.565` |
| `norca.rebalance.scope` | `datacenter` or `region` |
| `norca.rebalance.cancel_reason` | Set when the rebalancer cancels the drain: why |

The drain itself is the ordinary one, so the `Node` events of the drain are
published as for a drain of an operator.

### The identity

The rebalancer acts as the built-in identity `rebalancer`, which exists only on
the current leader and holds a single permission, `node { policy = "write" }`.
It cannot write an allocation, a job or anything else. The drain is recorded
with this identity as its author, so the rebalancer finds its own drains by it.
The `rebalancer` identity is reserved: a node cannot register with it as its ID.

### Taking over a drain

An operator who changes a drain the rebalancer started, with
[`norca node drain`](/docs/commands/node/drain), **takes that drain over**. From
then on it is the operator's: the rebalancer no longer supervises, cancels or
restores it.

### Restoring eligibility

A completed drain leaves the node ineligible. With `after_drain = "eligible"`
(the default) the rebalancer makes the node eligible again, so that it can take
work, but only when it can be sure that no one else changed the node meanwhile:

- the node events must still reach back to the start of the drain: they hold the
  start of the drain and its completion, and
- **an operator's change of the eligibility since the drain started always
  wins**: with one in the events the node is not restored. The servers check
  this again when the restore is written, so a change that the operator makes
  while the pass runs wins as well.

Otherwise the node stays ineligible. The `RebalanceSkipped` event of the node and
the reason in it say why. With `after_drain = "ineligible"` the node stays
ineligible, and an operator makes it eligible.

## The datacenter scope and the placement hint

With the default `scope = "datacenter"` the rebalancer plans inside one
datacenter at a time: it moves work to the nodes of the same datacenter, so the
free capacity gathers where it was. With `scope = "region"` it plans over the
nodes of all the datacenters of the region that the jobs allow. A group can
narrow this with `rebalance_scope = "datacenter"`.

To make the scheduler keep its word, the drain carries a **placement hint**:

- **Who sets it.** The node drainer writes the hint, only for a drain that the
  rebalancer started, only when the scope applies to the allocation (the scope of
  the rebalancer is the datacenter, or the group narrows it). It sets
  `DesiredTransition.MigrateDatacenter` to the datacenter of the drained node,
  next to `Migrate`. **A drain of an operator never gets a hint.** The
  rebalancer itself writes no allocation.
- **What it does.** The scheduler places the replacement of that allocation only
  on a node of that datacenter. A node of another datacenter that would do is
  filtered out, and the placement failure says `migrate hint: datacenter <name>`.
- **When it is blocked.** If no node of the datacenter can take the replacement,
  the allocation stays stopped, as in any drain; there is no fallback to another
  datacenter. With `cancel_on_blocked_evals` on, the rebalancer cancels the
  drain at the next pass after the evaluation is blocked, so other migrations
  of the drain may stop before the cancel. The placement that the blocked
  evaluation makes later is the scheduler's own and **is not bound by the hint**.

## Events

Every decision is published on the `Rebalance` [event
topic](/docs/api/events#additional-topics). The events are not written to Raft:
the leader that runs the rebalancer publishes them, so a subscription served by a
follower sees none of them. Subscribing needs `node:read`, as for the `Node` topic.

| Type | When |
| --- | --- |
| `RebalancePlanned` | The planner chose a drain. |
| `RebalanceSkipped` | A pool or a node was left alone; the `Reason` says why. Published when the skip is new or its reason changes. |
| `RebalanceStarted` | A rebalance drain was started. Not in `dry_run`. |
| `RebalanceCanceled` | A rebalance drain was canceled; the `Reason` is a blocked evaluation of a job (`blocked evaluation of job <namespace>/<job>`) or `drain_timeout <duration> exceeded`. Not in `dry_run`. |
| `RebalanceRestored` | A node was made eligible after its completed rebalance drain. Not in `dry_run`. |

The payload is a `RebalanceEvent`; see the
[event types](/docs/api/events#additional-event-types) for its fields. With
`dry_run` every decision event has `DryRun` set, and the rebalancer writes
nothing. A cancel or a restore that would have happened shows up as a
`RebalanceSkipped` event with the reason `not canceled in dry_run: <reason>` or
`not restored in dry_run`.

## Metrics

The leader emits the metrics of the family `norca.rebalancer.*`; see the
[metrics reference](/docs/operations/metrics-reference#rebalancer-metrics).

## Limits and status

- The rebalancer measures CPU and memory only.
- It moves allocations of service jobs only, and only of groups that opted in.
- It drains one node at a time per unit, and at most `max_concurrent_drains` in
  the region.
- The status API, the command line and a manual move of a node or an allocation
  come later.
