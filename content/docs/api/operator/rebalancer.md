---
title: "Rebalancer Operator HTTP API"
linkTitle: "Rebalancer"
description: "The /operator/rebalancer endpoints report the status of the rebalancer of the region and move the work off one node by hand."
---

The `/operator/rebalancer` endpoints read the status of the
[rebalancer](/docs/features/rebalancer) of the region and move the work off one
node by hand. **The leader answers both:** a server that is not the leader
forwards the request to it, because only the leader runs the rebalancer.

## Read the Rebalancer Status

This endpoint returns the mode of the rebalancer, its live settings and its
last pass.

| Method | Path                      | Produces           |
| ------ | ------------------------- | ------------------ |
| `GET`  | `/v1/operator/rebalancer` | `application/json` |

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required    |
| ---------------- | --------------- |
| `NO`             | `operator:read` |

The status shows the job and allocation IDs of every namespace (in the plans, the
blocked work and the reasons) to any token with `operator:read`, and the
[`Rebalance` event topic](/docs/api/events) shows the same to `node:read`.

**The endpoint does not block**: it ignores the `index` of a blocking query and
answers at once. Poll it to follow the rebalancer, or subscribe to the
[`Rebalance` events](/docs/api/events).

### Sample Request

```shell-session
$ curl -H "Authorization: Bearer $NORCA_TOKEN" \
    https://localhost:4646/v1/operator/rebalancer
```

### Sample Response

```json
{
  "Server": "norca-1.global",
  "Mode": "active",
  "Running": true,
  "Config": {
    "Enabled": true,
    "DryRun": false,
    "Interval": 300000000000,
    "MaxConcurrentDrains": 1,
    "DrainTimeout": 3600000000000,
    "FragmentationThreshold": 0.5,
    "MinImprovement": 0.1,
    "MaxCandidateUtilization": 0.4,
    "MaxTargetUtilization": 0.85,
    "MaxScoreLoss": 0.5,
    "NodeCooldown": 21600000000000,
    "NodePools": [],
    "MinPoolNodes": 3,
    "CancelOnBlockedEvals": true,
    "AfterDrain": "eligible",
    "Scope": "datacenter",
    "Trigger": "fragmentation"
  },
  "LastPass": {
    "Time": "2026-12-21T10:05:00Z",
    "Duration": 18000000,
    "Error": "",
    "Supervising": false,
    "DryRun": false,
    "Scope": "datacenter",
    "Fragmentation": [
      { "NodePool": "default", "Datacenter": "dc1", "CPU": 0.652, "Memory": 0.598, "Max": 0.652 },
      { "NodePool": "default", "Datacenter": "dc2", "CPU": 0.231, "Memory": 0.31, "Max": 0.31 }
    ],
    "Plans": [
      {
        "NodeID": "9c41e0d7-3a5b-4f2e-8d16-b7a0c5e2f938",
        "NodeName": "client-4",
        "NodePool": "default",
        "Datacenter": "dc1",
        "Scope": "datacenter",
        "Before": { "CPU": 0.652, "Memory": 0.598, "Max": 0.652 },
        "After": { "CPU": 0.565, "Memory": 0.510, "Max": 0.565 },
        "Improvement": 0.2,
        "Utilization": 0.21,
        "ScoreChange": -0.4,
        "MaxScoreLoss": 0.4,
        "Moves": [
          { "AllocID": "6e2b8d1f-0c4a-4b7e-9a35-d1f0e8c2a647", "TargetNodeID": "b71c09de-5f2a-4c8e-a3d1-70e9b4c6f215", "HintDatacenter": "dc1", "Scored": true, "ScoreBefore": 1, "ScoreAfter": 1 },
          { "AllocID": "d4a7c3e9-2b5f-4a1d-8e60-f3b9c7a1d052", "TargetNodeID": "b71c09de-5f2a-4c8e-a3d1-70e9b4c6f215", "HintDatacenter": "dc1", "Scored": true, "ScoreBefore": 0, "ScoreAfter": 0 },
          { "AllocID": "a90f1e6b-7c2d-4f83-b5a4-0e8d2c6f9b31", "TargetNodeID": "e0a4f5c2-7b1d-4e93-8c2a-5f6d0b9e1a47", "HintDatacenter": "dc1", "Scored": true, "ScoreBefore": 0, "ScoreAfter": -0.4 }
        ],
        "BlockedWork": ""
      }
    ],
    "Skips": [
      {
        "NodePool": "default",
        "Datacenter": "dc1",
        "NodeID": "0b6e93c4-1d7f-4a2b-8e50-c3f9a6d1e274",
        "NodeName": "client-1",
        "Kind": "utilization",
        "Reason": "utilization 0.62 above max_candidate_utilization 0.40"
      },
      {
        "NodePool": "default",
        "Datacenter": "dc2",
        "NodeID": "",
        "NodeName": "",
        "Kind": "below_threshold",
        "Reason": "fragmentation 0.310 below threshold 0.500"
      }
    ],
    "SkipsDropped": 0,
    "Drains": [
      {
        "NodeID": "9c41e0d7-3a5b-4f2e-8d16-b7a0c5e2f938",
        "NodeName": "client-4",
        "StartedAt": "2026-12-21T10:05:00Z",
        "RequestedBy": "",
        "Meta": {
          "norca.rebalance": "true",
          "norca.rebalance.fragmentation": "0.652->0.565",
          "norca.rebalance.reason": "pool default, datacenter dc1, fragmentation 0.652 -> 0.565, improvement 0.20, utilization 0.21, 3 allocations, score -0.40",
          "norca.rebalance.scope": "datacenter"
        }
      }
    ],
    "Cooldowns": [
      {
        "NodeID": "9c41e0d7-3a5b-4f2e-8d16-b7a0c5e2f938",
        "NodeName": "client-4",
        "Until": "2026-12-21T16:05:00Z",
        "DrainBy": "rebalancer",
        "BackedOff": false,
        "CancelReason": ""
      }
    ],
    "DatacenterChanges": [],
    "BlockedWork": [],
    "BlockedWorkDropped": 0,
    "BlockedWorkChecked": false
  }
}
```

- `Server` is the name of the leader that answered.
- `Mode` is one of:

  | Mode | Meaning |
  | --- | --- |
  | `off` | `enabled = false`, and the loop does not run. |
  | `supervising` | `enabled = false`, and the loop runs only to supervise and restore drains the rebalancer started (by a [manual move](#move-a-node), or before it was disabled). It stops by itself when none is left; a new leader and a reload into `enabled = false` run it for a moment to look for such drains. |
  | `dry_run` | `enabled = true` and `dry_run = true`. |
  | `active` | `enabled = true` and `dry_run = false`. |

- `Running` is whether the loop of the rebalancer runs.
- `Config` is the **live** configuration of the
  [`rebalancer` block](/docs/configuration/rebalancer), so a reload shows in it at
  once; `Mode` follows from it. Durations are nanoseconds.
- `LastPass` is the last pass, `null` before the first one. Its `DryRun`,
  `Supervising` and `Scope` are those of that pass, which can differ from
  `Config` after a reload. `Time` is when it ran and `Duration` how long it took.
  `Error` is why it failed, with the error of each cancel and restore that did. After a
  pass that panicked it says so, and the log of the server has the stack. **A zero `Time`
  with `Error` set is an error of the loop before any pass**, for example a failed state snapshot.
  - `Fragmentation`: per node pool and datacenter, the fragmentation of the free
    `CPU` and `Memory` and the larger of the two (`Max`). Empty in a pass of the
    `supervising` mode, which measures nothing.
  - `Plans`: the drains the pass chose, best first: the fragmentation `Before`
    and `After` the drain, the `Improvement`, the `Utilization` of the node and the
    expected `Moves`. `Improvement` is by how much the drain makes the largest free
    block of CPU or of memory on one node larger, whichever grows more, as a share of
    the drained node
    ([what it means](/docs/configuration/rebalancer#what-min_improvement-means)); its
    limit is `MinImprovement` of `Config`. It is `0` when the node stays ineligible after
    the drain. `BlockedWork` is the work the drain makes room for, as
    `<namespace>/<job>/<group>@<version>`, and empty without `trigger = "blocked"` and for
    a manual move. A move's
    `HintDatacenter` is the datacenter the drainer holds the replacement in,
    empty when it may go to any datacenter the job allows. `ScoreBefore` and
    `ScoreAfter` are the score the scheduler gives the allocation for its own
    preferences, on the node it runs on and on the target
    ([what it means](/docs/configuration/rebalancer#what-max_score_loss-means));
    `Scored` is `false`, and both are `0`, when the scheduler would not place the
    allocation on its own node today. `ScoreChange` is the sum of the changes,
    negative for a loss, and `MaxScoreLoss` the largest loss of one allocation,
    `0` for none. **`MaxScoreLoss` of `Config` is the limit**, that of a plan is
    what the drain costs.
  - `Skips`: the units and nodes the pass made no plan or write for, with the
    `Kind` (the stable part, see the
    [kinds](/docs/features/rebalancer#reason-kinds)) and the `Reason` (the text
    with the numbers of this pass). `NodeID` is empty for a skip of a whole
    unit. At most 1000 are kept; `SkipsDropped` counts the rest.
  - `Drains`: the running drains of the rebalancer, with their meta.
    `RequestedBy` is who asked for a manual move (the meta
    `norca.rebalance.requested_by`), empty for a drain of the loop.
  - `Cooldowns`: the nodes in their [cooldown](/docs/features/rebalancer#the-guards)
    until `Until`, also while the drain that started it runs. `DrainBy` is the
    accessor of the last drain of the node, as
    [`LastDrain.AccessorID`](/docs/api/nodes#read-node) has it.
    `node:<node ID>` there means the node's own shutdown drain came after the
    drain the cooldown runs from, which never starts one itself; the bare node
    ID means the node shut down during that drain, with ACLs on, and with ACLs
    off too when that drain started after the server checked the shutdown
    drain; empty means no identity. `BackedOff` is `true` when the
    rebalancer canceled its own drain, and `CancelReason` says why.
  - `DatacenterChanges`: the allocations a rebalance drain moved whose
    replacement runs in another datacenter, for the running drains and for those
    that ended in the last hour or in the last two intervals, whichever is longer
    ([what counts](/docs/features/rebalancer#replacements-in-another-datacenter)).
    Also in a pass of the `supervising` mode. `AllocID`, `Namespace`, `JobID` and
    `Group` name the allocation; `NodeID`, `NodeName` and `Datacenter` are where it
    ran; `ReplacementAllocID`, `ReplacementNodeID`, `ReplacementNodeName` and
    `ReplacementDatacenter` are its replacement and where that was placed. The
    datacenters are those the nodes have now.
  - `BlockedWork`: with `trigger = "blocked"`, the task groups that wait for room, the
    highest priority first and then the one that waits longest. `Namespace`, `JobID`,
    `Group`, `JobVersion` and `Priority` name the work, and `Since` is when its blocked
    evaluation was created. `State` is `planned`, `held`, `fits_now`, `fits_drained`,
    `no_fit` or `not_checked`
    ([what they mean](/docs/features/rebalancer#why-does-my-job-still-wait)), and `Reason`
    explains it; its numbers and nodes change from pass to pass. `NodeID` and `NodeName`
    are the node the drain is planned for, the drained node that holds the work, or the
    node it fits on, for `fits_now` any ready and eligible node of the region. `HeldUntil`
    is set for `held` work only. At most 200 are kept;
    `BlockedWorkDropped` counts the rest. **`BlockedWorkChecked` is whether the pass looked
    for room for blocked work**: when it is `false`, an empty list does not say that no
    work waits.

Every list is `[]` when it is empty, never `null`.

## Move a Node

This endpoint moves the work off one node with a rebalance drain, checked,
started, supervised and restored by the rebalancer, also while it is disabled;
or, with `DryRun`, only checks the node and returns the plan. See
[`norca operator rebalancer move`](/docs/commands/operator/rebalancer/move) for
the checks and the ones a move skips.

| Method | Path                           | Produces           |
| ------ | ------------------------------ | ------------------ |
| `PUT`  | `/v1/operator/rebalancer/move` | `application/json` |

`POST` is accepted too.

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required |
| ---------------- | ------------ |
| `NO`             | `node:write` |

The request is forwarded to the leader with the caller's token, and the leader
starts the drain as the identity `rebalancer`. The request is recorded in the
[audit log](/docs/operations/audit-log) as `Operator.RebalancerMove`, and the
drain as the `Node.UpdateDrain` of `rebalancer`.

### Parameters

- `NodeID` `(string: <required>)` - The full ID of the node.
- `Scope` `(string: "")` - Where the allocations may go: `datacenter` or
  `region`. Empty means the `scope` of the server's `rebalancer` block.
- `DryRun` `(bool: false)` - Check the node and return the plan without
  starting the drain. A move that is not a dry run is refused while the
  rebalancer runs with `dry_run = true`.

### Sample Payload

```json
{
  "NodeID": "5d2e7f1a-8c40-4b1e-9f62-0a7d3c1b9e44",
  "Scope": "",
  "DryRun": false
}
```

### Sample Request

```shell-session
$ curl -X PUT -H "Authorization: Bearer $NORCA_TOKEN" \
    --data @payload.json \
    https://localhost:4646/v1/operator/rebalancer/move
```

### Sample Response

```json
{
  "NodeID": "5d2e7f1a-8c40-4b1e-9f62-0a7d3c1b9e44",
  "NodeName": "client-3",
  "Scope": "datacenter",
  "DryRun": false,
  "Started": true,
  "RequestedBy": "7c1a5d2e-0b4f-4f43-9a51-3f0f9c2d6b10",
  "Plan": {
    "NodeID": "5d2e7f1a-8c40-4b1e-9f62-0a7d3c1b9e44",
    "NodeName": "client-3",
    "NodePool": "default",
    "Datacenter": "dc1",
    "Scope": "datacenter",
    "Before": { "CPU": 0.583, "Memory": 0.531, "Max": 0.583 },
    "After": { "CPU": 0.444, "Memory": 0.479, "Max": 0.479 },
    "Improvement": 0.25,
    "Utilization": 0.35,
    "ScoreChange": -1,
    "MaxScoreLoss": 1,
    "Moves": [
      { "AllocID": "8f3e2a1c-4b6d-4e0f-a719-2c5d8e3b0f61", "TargetNodeID": "b71c09de-5f2a-4c8e-a3d1-70e9b4c6f215", "HintDatacenter": "dc1", "Scored": true, "ScoreBefore": 1, "ScoreAfter": 0 },
      { "AllocID": "2c9d4b7e-1a3f-4d8c-b602-9e7f1a4c5d38", "TargetNodeID": "e0a4f5c2-7b1d-4e93-8c2a-5f6d0b9e1a47", "HintDatacenter": "dc1", "Scored": true, "ScoreBefore": 0, "ScoreAfter": 0 }
    ],
    "BlockedWork": ""
  },
  "RefusalKind": "",
  "Refusal": ""
}
```

- `Started` is `true` when the drain started. A dry run that would start it
  returns `Started` `false` with the `Plan`.
- **A loss of score never refuses a move**: the `Plan` shows it, as in the sample,
  where the first allocation gives up an affinity. Its `MaxScoreLoss` can be above
  the `max_score_loss` of the configuration.
- **A refusal is an answer, not an error**: the status is `200`, `Started` is
  `false`, and `RefusalKind` and `Refusal` give the kind and the reason (for
  example `not_opted_in` and
  `not a candidate: allocation <ID> of default/web group api does not allow rebalancing`,
  or `no_fit` and
  `allocation <ID> fits no other node: 6 nodes checked, network: reserved port collision http=8080 (4), distinct_hosts (2)`).
  `Plan` is `null` for a refusal before or by the simulation.
- `RequestedBy` is the accessor ID of the caller's token, `alloc:<allocation ID>`
  for a workload identity, or `anonymous` without an identity (ACLs off). The
  drain carries it as the meta `norca.rebalance.requested_by`.
- **Errors publish no event:** `400` for a missing `NodeID` or a `Scope` other
  than `datacenter` or `region`, `404` for an unknown node, `403` without
  `node:write`, and an error when there is no leader or the write fails.
- **A write that times out has an unknown outcome:** the drain may still start.
  Read the status, or the node, before you send the request again: a second
  request is refused with `node_draining` while that drain runs. The rebalancer
  supervises such a drain when it did start.
