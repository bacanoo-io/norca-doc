---
title: "Command: operator rebalancer move"
linkTitle: "move"
description: "The operator rebalancer move command moves the allocations off one node with a rebalance drain, checked and supervised by the rebalancer, also while the rebalancer is disabled."
weight: 2
---

The `operator rebalancer move` command moves the work off one node by hand. The
leader's [rebalancer](/docs/features/rebalancer) checks the node, simulates
where its allocations go
[with the checks of the scheduler](/docs/features/rebalancer#the-planning-step)
and starts a **rebalance drain**: the same drain a pass of the rebalancer starts,
under the identity `rebalancer`, without a deadline, leaving the system jobs on
the node. The command returns once the drain has started; it does not wait for the
drain to complete.

From then on the rebalancer supervises the drain and restores the node as it
does for a drain of its loop: it cancels the drain when the node gets protected,
when the replacement of a moved allocation finds no place, or after
`drain_timeout`, and makes the node eligible again after the drain with
`after_drain = "eligible"`.

- **The move needs no configuration** and **works with `enabled = false`**: the
  rebalancer then runs only to supervise and restore the drains it started,
  and stops by itself when none is left (the mode `supervising` of
  [`operator rebalancer status`](/docs/commands/operator/rebalancer/status)).
- **Under `dry_run = true` a move is refused unless it is a dry run itself**
  (`-dry-run`), because the rebalancer would neither supervise nor restore its
  drain.

See [moving a node by hand](/docs/features/rebalancer#moving-a-node-by-hand)
for the life cycle of the drain. To move a single allocation, use
[`norca alloc move`](/docs/commands/alloc/move).

## Usage

```plaintext
norca operator rebalancer move -node <node ID> [options]
```

If ACLs are enabled, this command requires a token with the `node:write`
capability.

## Options

- `-node`: The node to move the work off: its ID, or a unique prefix of at least
  two characters. Required.
- `-scope`: Where the allocations may go: `datacenter` (the other nodes of the
  pool in the node's datacenter) or `region` (the nodes of the pool in every
  datacenter of the region that the jobs allow). Defaults to the `scope` of the
  [`rebalancer` block](/docs/configuration/rebalancer#scope). A group's
  [`rebalance_scope = "datacenter"`](/docs/job-specification/migrate#rebalance_scope)
  still keeps its allocations in the node's datacenter.
- `-dry-run`: Check the node and print the plan, without starting the drain.
- `-json`: Output the result in JSON format: the
  [result of the API](/docs/api/operator/rebalancer#move-a-node). The exit code
  stays.

## What a move checks

The checks run in this order, and the first that fails refuses the move with
its kind and its reason:

| Check | Kind of the refusal |
| --- | --- |
| The node is ready, not draining and eligible | `node_not_ready` (`node is <status>, not ready`), `node_draining` (`node is draining`), `node_ineligible` (`node is ineligible`) |
| The rebalancer does not run with `dry_run = true`, or the move is a dry run | `dry_run_config` |
| The node is a candidate: it is not protected (`norca.rebalance.protect = "true"`), no allocation on it is of a job with an active deployment, of a group that waits for room itself, of a sysbatch job or [tied to the node](/docs/features/rebalancer#the-guards), and every allocation that moves belongs to a group that opted in, in the version it runs and in the current version of its job | `protected`, `deployment`, `blocked_group`, `sysbatch`, `pinned`, `not_opted_in` (the reason starts with `not a candidate:`) |
| Fewer than `max_concurrent_drains` nodes of the region drain, whoever drains them | `max_concurrent_drains` |
| No other node of the unit (the pool in the datacenter, or the pool with the region scope) drains | `unit_draining` |
| The scheduler could place every allocation that moves on another node of the unit without filling it over `max_target_utilization`: its constraints, ports, devices, volumes, rules and quotas are checked on each node. It must place the current version of the job: no canaries wait for their promotion, and no version waits at the approval gate | `no_allocation`, `no_fit`, `deployment` (`job <namespace>/<job> does not place its current version yet`) |
| The node, its allocations and the versions of their jobs did not change between the check and the start, and no other drain took the slot or the unit | `start_changed`, `max_concurrent_drains`, `unit_draining` |

**The operator named the node, so a move skips the checks that choose a node
for a pass:** the node's
[cooldown](/docs/features/rebalancer#the-guards), the
`fragmentation_threshold` of the pool, `max_candidate_utilization`, the
acceptance of the plan (`min_improvement`, `max_score_loss`, and that the
largest free block of CPU or memory on one node does not shrink), and the skips of a
whole unit (`node_pools`, `min_pool_nodes`, a pool on the `spread` algorithm, a pool and
datacenter of a node group). The [`trigger`](/docs/configuration/rebalancer#trigger)
makes no difference either: a move does not look at blocked work. The plan still carries
the numbers; its `improvement` is
[by how much the largest free block grows](/docs/configuration/rebalancer#what-min_improvement-means).

**A loss of score is shown and never refuses the move.** The `Score` of each
allocation says what it gives up: its affinities, its spread, a node without
others of its group. Look at it with `-dry-run` before you move a node that the
rebalancer skips with `score_loss`
([what the numbers mean](/docs/configuration/rebalancer#what-max_score_loss-means)).

A move never runs during a pass of the rebalancer, and it reads the state only
when it runs: a move and a pass together never start more drains than
`max_concurrent_drains` allows. **A pass that is still planning stops for the
move** and starts over after it; a cancel, a restore or a start of a drain that
runs is waited for. The simulation itself can take some seconds in a large pool.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | The drain started, or a dry run would start it |
| `1` | An error: a bad flag, an unknown node, a denied request, no leader, or a failed write |
| `2` | The move was refused: a refusal is a decision of the rebalancer, not an error |

> [!IMPORTANT]
> **A move whose write times out has an unknown outcome.** The command exits
> with `1`, but the drain may still have started. A retry by hand can then be
> refused with `node_draining` (exit code `2`) while that drain runs. Check
> [`norca operator rebalancer status`](/docs/commands/operator/rebalancer/status)
> or [`norca node status`](/docs/commands/node/status) first. The rebalancer
> supervises and restores a drain of such a move when it did start, also with
> `enabled = false`.

## Events and audit

- Every request that the rebalancer decides publishes events on the
  [`Rebalance` topic](/docs/features/rebalancer#events), with `RequestedBy` (the
  accessor ID of the token, `alloc:<allocation ID>` for a workload identity,
  `anonymous` without an identity) and `DryRun` set for a dry
  run: a refusal publishes `RebalanceSkipped` with its `ReasonKind`, a dry run
  `RebalancePlanned`, and a start `RebalancePlanned` and `RebalanceStarted`. These
  events are never held back as repeated.
- A request that fails with an error (a bad request, an unknown node, not the
  leader) publishes no event: it is only in the
  [audit log](/docs/operations/audit-log).
- The audit log records every request as `Operator.RebalancerMove`, with the
  caller and `node_id`, `scope` and `dry_run`. The drain itself is recorded as
  `Node.UpdateDrain` by `rebalancer`.
- The drain carries the meta `norca.rebalance.requested_by` beside the meta of
  every rebalance drain, and [`norca node status -verbose`](/docs/commands/node/status)
  shows it as `Requested By`.
- A started move counts in the metric `norca.rebalancer.drains_started`.

## Examples

A dry run:

```shell-session
$ norca operator rebalancer move -node 5d2e7f1a -dry-run
Dry run: would start a rebalance drain of node client-3 (5d2e7f1a-8c40-4b1e-9f62-0a7d3c1b9e44), scope datacenter: fragmentation 0.583 -> 0.479, improvement 0.250, 2 allocations

Moves
Allocation  Target Node  Held In  Score
8f3e2a1c    b71c09de     dc1      1.00 -> 0.00
2c9d4b7e    e0a4f5c2     dc1      0.00 -> 0.00
```

`Held In` is the datacenter that the drainer holds the replacement in (the
[placement hint](/docs/features/rebalancer#the-datacenter-scope-and-the-placement-hint)),
empty when the allocation may move to any datacenter its job allows. `Score` is
the score of the allocation where it runs and on the target. Here the first one
gives up an affinity: a pass would refuse this drain with the default
`max_score_loss`, the move does it. It is `-` for an allocation that the
scheduler would not place on its own node today.

The move:

```shell-session
$ norca operator rebalancer move -node 5d2e7f1a
Started a rebalance drain of node client-3 (5d2e7f1a-8c40-4b1e-9f62-0a7d3c1b9e44), scope datacenter: fragmentation 0.583 -> 0.479, improvement 0.250, 2 allocations

Moves
Allocation  Target Node  Held In  Score
8f3e2a1c    b71c09de     dc1      1.00 -> 0.00
2c9d4b7e    e0a4f5c2     dc1      0.00 -> 0.00
```

A refused move, with exit code `2`:

```shell-session
$ norca operator rebalancer move -node 0b6e93c4
Refused to move node client-1: not a candidate: allocation 2f6a9c3e-7d1b-4e5a-b0c8-6a4d2e9f1b73 of default/web group api does not allow rebalancing (not_opted_in)
$ echo $?
2
```

The result in JSON:

```shell-session
$ norca operator rebalancer move -node 5d2e7f1a -dry-run -json
```
