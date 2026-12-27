---
title: "rebalancer Block"
linkTitle: "rebalancer"
description: "The \"rebalancer\" block of the server configuration enables and tunes the rebalancer of Norca, which drains underused nodes of fragmented node pools."
---

**Placement:** `server -> rebalancer`

The `rebalancer` block configures the [rebalancer](/docs/features/rebalancer),
which runs on the leader server. **Set the same block on every server:** the
rebalancer runs on whichever server is the leader. It is off by default.
**Enable it only once every server runs a version that has the rebalancer**:
a server without it applies the writes of the rebalancer without its checks.

```hcl
server {
  enabled = true

  rebalancer {
    enabled  = true
    dry_run  = true
    interval = "5m"

    node_pools     = ["default"]
    min_pool_nodes = 3
  }
}
```

- **The whole block can be changed with a configuration reload** (`SIGHUP`).
  The rebalancer then restarts its loop with the new settings, and its first
  pass runs one `interval` later. A reload into `enabled = false` looks for the
  drains of the rebalancer at once (see `enabled`). **A reload with an invalid
  block is refused as a whole:** the error is printed and the running settings
  stay.
- **`dry_run` writes nothing at all.** The rebalancer decides, logs each
  decision and publishes the events with `DryRun` set, but it starts, cancels and
  restores no drain. A reload that turns `dry_run` on while a rebalance drain
  runs also **suspends the cancel of that drain** (after `drain_timeout` or a
  blocked evaluation) **and its restore of the eligibility** until `dry_run` is
  off again. Under `dry_run` a
  [manual move](/docs/commands/operator/rebalancer/move) that is not itself a
  dry run is refused.
- **Clients need no configuration.** Jobs opt in with
  [`migrate { rebalance = true }`](/docs/job-specification/migrate#rebalance).

## `rebalancer` Parameters

- `enabled` `(bool: false)` - Runs the rebalancer on the leader. `false` stops
  the planning: no pass measures, plans or starts a drain. **The drains the
  rebalancer already started, by a pass or by a
  [manual move](/docs/commands/operator/rebalancer/move), are still supervised
  and restored until none is left**; then nothing runs. A manual move works with
  `false` too, and its drain is supervised the same way. The status shows the
  mode `supervising` while this runs, and `off` after.

- `dry_run` `(bool: false)` - Makes the rebalancer decide and publish its
  decisions without writing anything: no drain is started, canceled or
  restored. See above for what a reload that turns it on does. It refuses a
  manual move that is not a dry run (`dry_run_config`). With `enabled = false`
  too, it suspends the cancel and the restore of the drains the rebalancer
  supervises, so a completed drain that waits for its restore keeps no loop
  running: the node stays ineligible until `dry_run` is off again, or an
  operator makes it eligible.

- `interval` `(string: "5m")` - How often the rebalancer looks at the node pools.
  Must be at least `30s`: an agent with a shorter one does not start.

- `max_concurrent_drains` `(int: 1)` - The number of rebalance drains that may
  run at the same time in the region. **Every draining node of the region
  counts, whoever drains it.** Must be at least `1`.

- `drain_timeout` `(string: "1h")` - How long a rebalance drain may run before the
  rebalancer cancels it. Must be greater than zero.

- `fragmentation_threshold` `(float: 0.5)` - The fragmentation of the free
  capacity of a node pool in a datacenter from which on it is rebalanced. The
  fragmentation of a dimension (CPU or memory) is the share of the free capacity
  that is not on the node with the most free capacity; the larger of the two
  counts. Between `0` and `1`. **It holds back small pools only:** for `n` equally
  used nodes of one size the fragmentation is `1 - 1/n`, so 0.50 with 2 nodes, 0.75
  with 4 and 0.90 with 10. In a larger pool `min_improvement` decides. Not used with
  `trigger = "blocked"`.

- `min_improvement` `(float: 0.1)` - The smallest gain that makes a drain worth
  starting: how much larger the largest free block of CPU or of memory on one node
  gets, as a share of the drained node. `0.1` is a tenth of that node, **in a pool of
  any size**. Between `0` and `1`. With `0` any gain is enough, but there has to be one:
  a drain that makes neither block larger is refused. Not used with
  `after_drain = "ineligible"`, where
  the drained node leaves the pool, and with `trigger = "blocked"`. See
  [what the value means](#what-min_improvement-means).

  > [!IMPORTANT]
  > **With the default an enabled rebalancer drains nodes in large pools too**, not only
  > in pools of a few nodes: it does so wherever no node is nearly empty and the least
  > used ones may be drained. Set `dry_run = true` first and look at the plans in the
  > [status](/docs/commands/operator/rebalancer/status).

- `max_candidate_utilization` `(float: 0.4)` - The highest utilization (the larger
  of the CPU and the memory share) of a node that may be drained. Between `0` and
  `1`, and less than `max_target_utilization`.

- `max_target_utilization` `(float: 0.85)` - The highest utilization a node may
  reach by taking over the allocations of a drained node. Between `0` and `1`.

- `max_score_loss` `(float: 0.5)` - The most that one allocation may lose, by a
  drain, of the score the scheduler gives it for its own preferences: its
  affinities and spreads, and not sharing a node with others of its group. **A
  drain the rebalancer plans itself is refused when it costs one allocation
  more** (`score_loss`). A [manual move](/docs/commands/operator/rebalancer/move)
  shows the loss and is never refused for it. A number of at least `0`, not
  limited to `1`: `1000000` allows every loss in practice. See
  [what the value means](#what-max_score_loss-means).

- `node_cooldown` `(string: "6h")` - How long a node is left alone after its
  last drain by the rebalancer or by an operator, takeovers included, counted
  from the start of that drain. **The node's own shutdown drain
  (`drain_on_shutdown`) does not count**, and does not end a cooldown that runs
  ([the rule](/docs/features/rebalancer#the-guards)). A manual move ignores the
  cooldown. Must not be negative. With `trigger = "blocked"` it also sets how long
  the same work gets [no second drain](/docs/features/rebalancer#one-drain-for-one-work).

- `node_pools` `(array<string>: [])` - The node pools that are rebalanced. An
  empty list means all pools.

- `min_pool_nodes` `(int: 3)` - The smallest number of schedulable nodes a pool
  needs in a datacenter (in the region with `scope = "region"`) to be rebalanced.
  Must be at least `2`.

- `cancel_on_blocked_evals` `(bool: true)` - Cancels a rebalance drain, at the
  next pass, when the replacement of an allocation it moved finds no place: an
  evaluation of the job, created after the drain started, is blocked for the
  group of that allocation. Work of the job that waited for room before the drain
  does not cancel it.

- `after_drain` `(string: "eligible")` - The eligibility of a node once its
  rebalance drain is done. `"eligible"` makes the rebalancer mark the node
  eligible again, when it is sure that no operator changed it
  ([the rules](/docs/features/rebalancer#restoring-eligibility)); `"ineligible"`
  leaves it ineligible. Must be `"eligible"` with `trigger = "blocked"`.

- `scope` `(string: "datacenter")` - Where work may move. `"datacenter"` plans
  inside each datacenter; `"region"` plans over all the datacenters of the
  region that the jobs allow. A task group can narrow `"region"` with
  [`rebalance_scope`](/docs/job-specification/migrate#rebalance_scope).

- `trigger` `(string: "fragmentation")` - What a drain is started for.
  `"fragmentation"` gathers the free capacity of a fragmented pool ahead of need.
  `"blocked"` drains a node only when work that waits for room would then fit on
  it, and leaves the nodes alone while nothing waits. See
  [the trigger `blocked`](#the-trigger-blocked).

## The trigger `blocked`

```hcl
server {
  enabled = true

  rebalancer {
    enabled = true
    trigger = "blocked"
  }
}
```

With this trigger a drain needs a reason: a task group of a service or batch job
that the scheduler found no room for, and that fits on the node once it is empty.
[Room for blocked work](/docs/features/rebalancer#room-for-blocked-work) tells how a
node is chosen, what is not promised, and why a job can still wait. It changes what
some keys do:

| Key | With `trigger = "blocked"` |
| --- | --- |
| `fragmentation_threshold`, `min_improvement` | Not used. The largest free block of a pool may also shrink. |
| `after_drain` | Must be `"eligible"`: an ineligible node could not take the work it was emptied for. |
| `max_candidate_utilization` | Holds. **In a well used pool this is what most often keeps a node from being drained**: with the default only nodes used up to 40 % are drained. |
| `interval` | Work waits up to this long before a pass looks at it, and the drained node up to this long before it takes work again. |
| `node_cooldown`, `drain_timeout` | The longer of the two is how long a work that got a drain gets no second one. |
| All others | Hold as with `"fragmentation"`: the pools, `max_concurrent_drains`, `max_target_utilization`, `max_score_loss`, the protection of nodes and the opt-in of the groups that move. |

Work is never moved for blocked work of a lower
[priority](/docs/job-specification/job#priority); the same priority is allowed.

**The default `max_score_loss` can refuse every drain.** It does when the groups on the
nodes spread over them. An example: a group with `count = 4` and
`spread { attribute = "${node.unique.name}" }` runs in a pool of four nodes, one allocation
on each. Whichever node is drained, its allocation joins another one of the group and loses 1.50 of
its score: 1.00 for the spread and 0.50 for the shared node. That is above the default
`0.5`, so the blocked work waits although there is room in total. The
[status](/docs/commands/operator/rebalancer/status) shows it: the work is `no_fit` with
`its drain is refused: score_loss`, and the `score_loss` skip of each node names the
allocation and what it would lose. Then

- raise `max_score_loss` above the loss in these skips, when making room is worth an uneven
  spread: `1.5` is enough for the example, and `3` leaves room for a spread that is uneven
  already. **The limit is for all preferences of every group that opted in, not only for
  the spread**: with `1.5` or `3` an allocation may also lose all its affinities or its
  preferred `colocate` partner (1.00 each). Set it back when you change the trigger to
  `"fragmentation"`: its drains would then move such work although nothing waits; or
- [move a node by hand](/docs/commands/operator/rebalancer/move) this once: a manual move
  is not refused for its score; or
- leave it, when the spread matters more than the waiting work.

[What the value means](#what-max_score_loss-means) has the losses of other rules.

## What `min_improvement` means

The largest **free block** of a unit is the most free CPU, and the most free memory,
that one node has: the largest allocation it could take. A drain is worth it when it
makes one of the two larger. The improvement is that gain, as a share of what the
drained node has, and the larger one of the two dimensions. The two are looked at
apart, and their largest blocks can be on different nodes.

With nodes of one size:

| The unit | Improvement of a drain | With the default `0.1` |
| --- | --- | --- |
| The least used node is used to 30 %, and is drained | 0.30 | allowed |
| The least used node is used to 5 %, and is drained | 0.05 | refused |
| The least used node is used to 5 %, and one used to 30 % is drained | 0.05 | refused |
| One node is empty, and any other one is drained | 0.00 | refused |

So for nodes of one size the improvement is at most the utilization of the least used
node, whatever the number of the nodes. The rebalancer works towards **one large free
block in each unit**: it does not empty a second node beside an empty one.

**When nothing is drained**, look at the `low_improvement` skips in the
[status](/docs/commands/operator/rebalancer/status). This check comes before the
simulation of the drain, so the kind says nothing about whether the allocations would
fit elsewhere. Then

- leave it: the unit has a free block that is about as large as a drain could make it;
  or
- lower `min_improvement`, when a smaller gain is worth moving work for; or
- use `trigger = "blocked"`, when only work that waits is worth it.

**With `after_drain = "ineligible"`** the drained node leaves the unit, so the
improvement is `0` and the limit does not apply. What still holds is that the largest
free block of the nodes that stay does not shrink (`would_grow`):

- Of equal nodes one after the other can leave, pass after pass, until
  `fragmentation_threshold`, `min_pool_nodes`, `max_target_utilization` or that
  largest block stops it. Set `min_pool_nodes` to the number of nodes you want to keep.
- In a unit of two nodes (`min_pool_nodes = 2`) no node ever leaves: the work of the
  one would always take from the free block of the other.

## What `max_score_loss` means

The scheduler gives every node a score for an allocation. One part of it,
`binpack`, says how full the node is; the others say how well the node meets what
the job asked for. **The rebalancer adds up the other parts**, for the node the
allocation runs on and for the node it would go to. The difference is the loss.
**Each allocation is compared by itself**: the gain of one does not pay for the
loss of another. Within one allocation, a gain in one part does offset a loss in
another.

What an allocation gives up, and what that costs:

| The allocation gives up | Loss | With the default `0.5` |
| --- | --- | --- |
| The only [`affinity`](/docs/job-specification/affinity) of its group, whatever its weight, or all of them | 1.00 | refused |
| One of two affinities of the same weight | 0.50 | allowed |
| The partner of its only preferred [`colocate`](/docs/job-specification/colocate) rule | 1.00 | refused |
| Its place in an even [`spread`](/docs/job-specification/spread) of one allocation per rack, for a rack that has one | 1.00 | refused |
| A node without another allocation of its group, for one that runs another: `count = 2` | 1.00 | refused |
| The same with `count = 3` | 0.67 | refused |
| The same with `count = 4` | 0.50 | allowed |

So `0.5` keeps an allocation from losing all its affinities, unless a gain in
another part makes up for it, and the two allocations of a `count` of 2 from ending
on one node. `1` allows each of the two, and an allocation to join another one in a
rack.

**An even spread loses at most 2.00**, however uneven the racks are. With 2
allocations in one rack and 7 in another, a move from the first to the second
loses 1.00. Between racks that have the same number it loses less the more they
have: 0.67 with 4 in each, which the default refuses, and 0.50 with 5 in each,
which it allows. With more than one `spread` block each loss counts by its part of
the weights.
A spread with [`target`](/docs/job-specification/spread#target-parameters)
percentages is scored against the targets instead. With one `spread` block, a move
from a rack at its target to another one at its target of `n` allocations loses
1/`n`, for example 0.25 for a target of 4, and a move to a rack without a target
loses 1.00 when the percentages add up to 100.

**The rule behind the last three rows** is about an allocation that leaves no other
of its group behind on the drained node: the only one there, or the last of them
to leave. When its target then runs `k` allocations of the group, itself included
and at least 2, it loses `k` divided by the `count` of the group. With the default
the drain is refused when that is more than half of the group. It holds **also when
they all go to one target together**, although they shared a node before. This is
the usual reason why a small group is not moved.

An allocation that leaves others of its group behind shared its node already, so
it loses only the difference. With `count = 5`, the first of two to leave joins two
others: its score goes from -0.40 to -0.60, a loss of 0.20.

The reason of the refusal names the part that lost most:

```plaintext
allocation 6e2b8d1f-0c4a-4b7e-9a35-d1f0e8c2a647 of default/web group api would lose 1.00 of its score on node client-2, more than max_score_loss 0.5: node-affinity 1.00 -> 0.00
```

| Part | Where it comes from |
| --- | --- |
| `node-affinity` | The `affinity` blocks |
| `allocation-spread` | The `spread` blocks |
| `job-anti-affinity` | Other allocations of the same group on the node |
| `alloc-affinity` | The preferred `colocate` and [`separate`](/docs/job-specification/separate) rules |
| `devices` | The affinities of a [`device`](/docs/job-specification/device) |
| `node-reschedule-penalty` | An earlier run of the allocation failed on the node |

**How it is measured.** The allocations are moved one after the other in the
simulation, and the loss is that of each at its turn:

- The target is the node the scheduler scores highest, `binpack` included, as the
  scheduler will most likely choose it. A node that would cost less but scores
  lower is not tried.
- The score after is that on the target, with the moves planned before it.
- The score before is the higher one of two: on the node as it is today, and with
  the moves planned before it. So a partner that left first counts as a loss, and
  so does a node that the allocation has for itself once the others left. The
  reported change of a plan therefore leans to the pessimistic side. It is not
  the exact difference between the cluster before and after the drain.
- **A preferred `colocate` rule keeps the node when its partner runs only
  there**: the allocation leaves before the partner and loses 1.00, although the
  partner could follow. It passes only when the partner is moved first, as the one
  with more memory, to a node that has room for both. A required rule keeps such a
  pair in place too
  ([why](/docs/features/rebalancer#the-planning-step)).
- An allocation that the scheduler would not place on its own node today, for
  example after a new constraint, has no score and loses nothing.

**A spread over the node name works against the rebalancer.**
`spread { attribute = "${node.unique.name}" }` asks for an allocation on every
node, and a drain wants one node without any. Such a group moves only to a node
that runs none of it; when every node with room runs one, the loss is above
the default and the group stays where it is.

**When too little moves**, look at the `score_loss` skips in the
[status](/docs/commands/operator/rebalancer/status), and then

- move the node [by hand](/docs/commands/operator/rebalancer/move) when the loss
  is acceptable this once: `-dry-run` shows the score of every allocation before
  and after; or
- raise `max_score_loss`, when it is acceptable for every group that opted in.

## Known limits

- **ACLs off and a change of leader.** The rebalancer writes only on the leader,
  but any of its writes, the start, the cancel and the restore of a drain, can
  still reach the next leader when leadership moves at that moment. With ACLs
  on, the next leader refuses it. With ACLs off it arrives without the
  rebalancer's secret:
  - **a start** applies as a drain of an operator: the rebalancer never
    supervises, cancels or restores it, and **the node stays ineligible** after
    the drain completes;
  - **a cancel** applies as a cancel of an operator, and takes the drain over;
  - **a restore** applies **without the restore check**, so it can make eligible
    a node that an operator marked ineligible since the drain started.

  This holds for the drains of manual moves too. Set the eligibility the node
  should have with [`norca node eligibility`](/docs/commands/node/eligibility).

## Validation

The block is checked when the agent starts and on a reload. Every fault is
reported, in the order of the table above:

- `rebalancer.interval must be at least 30s, not <value>`
- `rebalancer.max_concurrent_drains must be at least 1, not <value>`
- `rebalancer.drain_timeout must be greater than 0, not <value>`
- `rebalancer.<key> must be between 0 and 1, not <value>`, for
  `fragmentation_threshold`, `min_improvement`, `max_candidate_utilization` and
  `max_target_utilization`
- `rebalancer.max_candidate_utilization must be less than rebalancer.max_target_utilization, not <a> >= <b>`
- `rebalancer.max_score_loss must be a number of at least 0, not <value>`
- `rebalancer.node_cooldown must not be negative, not <value>`
- `rebalancer.min_pool_nodes must be at least 2, not <value>`
- `rebalancer.after_drain must be "eligible" or "ineligible", not "<value>"`
- `rebalancer.scope must be "datacenter" or "region", not "<value>"`
- `rebalancer.trigger must be "fragmentation" or "blocked", not "<value>"`
- `rebalancer.after_drain must be "eligible" with rebalancer.trigger = "blocked"`
- `rebalancer.<key> can't parse time duration <value>`, for `interval`,
  `drain_timeout` and `node_cooldown`
