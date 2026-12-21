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
  Must be greater than zero.

- `max_concurrent_drains` `(int: 1)` - The number of rebalance drains that may
  run at the same time in the region. **Every draining node of the region
  counts, whoever drains it.** Must be at least `1`.

- `drain_timeout` `(string: "1h")` - How long a rebalance drain may run before the
  rebalancer cancels it. Must be greater than zero.

- `fragmentation_threshold` `(float: 0.5)` - The fragmentation of the free
  capacity of a node pool in a datacenter from which on it is rebalanced. The
  fragmentation of a dimension (CPU or memory) is the share of the free capacity
  that is not on the node with the most free capacity; the larger of the two
  counts. Between `0` and `1`.

- `min_improvement` `(float: 0.1)` - The smallest drop of the fragmentation that
  makes a drain worth starting. Between `0` and `1`. It does not apply with
  `after_drain = "ineligible"`, where the drained node leaves the pool.

- `max_candidate_utilization` `(float: 0.4)` - The highest utilization (the larger
  of the CPU and the memory share) of a node that may be drained. Between `0` and
  `1`, and less than `max_target_utilization`.

- `max_target_utilization` `(float: 0.85)` - The highest utilization a node may
  reach by taking over the allocations of a drained node. Between `0` and `1`.

- `node_cooldown` `(string: "6h")` - How long a node is left alone after its
  last drain by the rebalancer or by an operator, takeovers included, counted
  from the start of that drain. **The node's own shutdown drain
  (`drain_on_shutdown`) does not count**, and does not end a cooldown that runs
  ([the rule](/docs/features/rebalancer#the-guards)). A manual move ignores the
  cooldown. Must not be negative.

- `node_pools` `(array<string>: [])` - The node pools that are rebalanced. An
  empty list means all pools.

- `min_pool_nodes` `(int: 3)` - The smallest number of schedulable nodes a pool
  needs in a datacenter (in the region with `scope = "region"`) to be rebalanced.
  Must be at least `2`.

- `cancel_on_blocked_evals` `(bool: true)` - Cancels a rebalance drain, at the
  next pass, after a blocked evaluation, created after the drain started, of a
  job other than a system or sysbatch job that has an allocation on the node.

- `after_drain` `(string: "eligible")` - The eligibility of a node once its
  rebalance drain is done. `"eligible"` makes the rebalancer mark the node
  eligible again, when it is sure that no operator changed it
  ([the rules](/docs/features/rebalancer#restoring-eligibility)); `"ineligible"`
  leaves it ineligible.

- `scope` `(string: "datacenter")` - Where work may move. `"datacenter"` plans
  inside each datacenter; `"region"` plans over all the datacenters of the
  region that the jobs allow. A task group can narrow `"region"` with
  [`rebalance_scope`](/docs/job-specification/migrate#rebalance_scope).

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

- `rebalancer.interval must be greater than 0, not <value>`
- `rebalancer.max_concurrent_drains must be at least 1, not <value>`
- `rebalancer.drain_timeout must be greater than 0, not <value>`
- `rebalancer.<key> must be between 0 and 1, not <value>`, for
  `fragmentation_threshold`, `min_improvement`, `max_candidate_utilization` and
  `max_target_utilization`
- `rebalancer.max_candidate_utilization must be less than rebalancer.max_target_utilization, not <a> >= <b>`
- `rebalancer.node_cooldown must not be negative, not <value>`
- `rebalancer.min_pool_nodes must be at least 2, not <value>`
- `rebalancer.after_drain must be "eligible" or "ineligible", not "<value>"`
- `rebalancer.scope must be "datacenter" or "region", not "<value>"`
- `rebalancer.<key> can't parse time duration <value>`, for `interval`,
  `drain_timeout` and `node_cooldown`
