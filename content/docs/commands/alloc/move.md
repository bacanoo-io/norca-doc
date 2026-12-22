---
title: "Command: alloc move"
linkTitle: "alloc move"
description: "The alloc move command moves one running allocation to another node or datacenter, after a check that the scheduler can place it there."
---

The `alloc move` command (Norca) moves one running allocation to another node or
datacenter. The servers first check, with the checks of the scheduler, that the
replacement can be placed there. **When it cannot, the move is refused and the
allocation keeps running.** Otherwise the allocation is stopped like a migration
of a node drain, and its replacement is sent to the target. **The allocation does not
wait for a healthy replacement**: a group with `count = 1` is interrupted until the
replacement runs.

| You want to | Use |
| --- | --- |
| Move one allocation to a place you name, or away from its node | `norca alloc move` |
| Stop an allocation and have it placed anywhere, without a check and without regard to its disruption budget | [`norca alloc stop`](/docs/commands/alloc/stop) |
| Move all the work off one node | [`norca operator rebalancer move`](/docs/commands/operator/rebalancer/move) or [`norca node drain`](/docs/commands/node/drain) |

- **The target is not reserved.** When other work takes it before the replacement
  is placed, the replacement goes to another node, which can be the one it came
  from. **When no node has room any more, the allocation is stopped and its
  replacement waits until there is room.** The command says so and exits with `1`.
- **The [disruption budget](/docs/features/disruption-budget) of the group
  applies**, also with `-force`.
- **The [rebalancer](/docs/features/rebalancer) is not needed.** The move works
  while it is off or in `dry_run`, the group needs no
  [opt-in](/docs/job-specification/migrate#rebalance), and none of the settings of
  the rebalancer applies: the protection of a node, its cooldown,
  `max_target_utilization` and `max_score_loss` do not refuse a move.
- The [`shutdown_delay`](/docs/job-specification/group#shutdown_delay) of the group
  and its tasks is always honored.

## Usage

```plaintext
norca alloc move [options] <allocation>
```

The argument is the ID of the allocation or a prefix of it that matches one
allocation only. Without `-node` and `-datacenter` the servers choose another node
of the datacenter the allocation runs in: the one the scheduler scores highest.

The command follows the evaluation of the move until the replacement is placed. It
does not wait until the replacement runs. It is safe to stop the command with
`ctrl-c`: the move goes on.

When ACLs are enabled, this command requires a token with the `alloc-lifecycle`
and `read-job` capabilities for the allocation's namespace. The `node:read`
capability is needed only for a prefix of a node ID in `-node`, and to check the
datacenter when the scheduler chose another node than the servers expected.

## General Options

- `-address=<addr>`: The address of the Norca server. Overrides the `NORCA_ADDR`
  environment variable if set. Defaults to `http://127.0.0.1:4646`.

- `-region=<region>`: The region the commands are for. It must be the region of
  the agent at `-address`: every region is its own cluster, and a request for
  another region is refused. Overrides the `NORCA_REGION` environment variable
  if set. Defaults to the Agent's local region.

- `-namespace=<namespace>`: The target namespace for queries and actions bound
  to a namespace. Overrides the `NORCA_NAMESPACE` environment variable if set.
  If set to `'*'`, subcommands which support this functionality query all
  namespaces authorized to user. Defaults to the "default" namespace.

- `-no-color`: Disables colored command output. Alternatively,
  `NORCA_CLI_NO_COLOR` may be set. This option takes precedence over
  `-force-color`.

- `-force-color`: Forces colored command output. This can be used in cases where
  the usual terminal detection fails. Alternatively, `NORCA_CLI_FORCE_COLOR`
  may be set. This option has no effect if `-no-color` is also used.

- `-ca-cert=<path>`: Path to a PEM encoded CA cert file to use to verify the
  Norca server SSL certificate. Overrides the `NORCA_CACERT` environment
  variable if set.

- `-ca-path=<path>`: Path to a directory of PEM encoded CA cert files to verify
  the Norca server SSL certificate. If both `-ca-cert` and `-ca-path` are
  specified, `-ca-cert` is used. Overrides the `NORCA_CAPATH` environment
  variable if set.

- `-client-cert=<path>`: Path to a PEM encoded client certificate for TLS
  authentication to the Norca server. Must also specify `-client-key`. Overrides
  the `NORCA_CLIENT_CERT` environment variable if set.

- `-client-key=<path>`: Path to an unencrypted PEM encoded private key matching
  the client certificate from `-client-cert`. Overrides the `NORCA_CLIENT_KEY`
  environment variable if set.

- `-tls-server-name=<value>`: The server name to use as the SNI host when connecting
  via TLS. Overrides the `NORCA_TLS_SERVER_NAME` environment variable if set.

- `-tls-skip-verify`: Do not verify TLS certificate. This is highly not
  recommended. Verification will also be skipped if `NORCA_SKIP_VERIFY` is set.

- `-token`: The SecretID of an ACL token to use to authenticate API requests with.
  Overrides the `NORCA_TOKEN` environment variable if set.

## Move Options

- `-node=<node ID>`: The node to move the allocation to. A prefix of the ID is
  enough.

- `-datacenter=<datacenter>`: The datacenter to move the allocation to. The
  scheduler chooses the node when it places the replacement. For the datacenter the
  allocation runs in already, the servers choose another node of it during the check,
  as without a target. Cannot be used with `-node`.

- `-dry-run`: Only check the move and show its target. Nothing is changed. **The
  disruption budget is not checked**: it is when the move is written.

- `-force`: Accept what the move loses or changes: data of the allocation that
  stays on its node, a batch job that starts over, and a replacement that runs
  another version of the job. The move is refused without it, with the reasons.
  **It accepts no other refusal**, see [the table](#why-a-move-is-refused).

- `-detach`: Return once the move is written, instead of following it. The ID of
  its evaluation is printed, which can be used with the
  [`eval status`](/docs/commands/eval/status) command.

- `-json`: Output the result and the replacement as one JSON document. The
  replacement is `null` with `-detach`, for a dry run and for a refused move. The
  exit codes stay, and messages go to standard error.

## Why a move is refused

A refusal names its kind and its reason, and nothing was changed. The exit code is
`2`.

| Kind | Meaning | What you can do |
| --- | --- | --- |
| `not_running` | The allocation has stopped or ended. | Nothing: there is nothing to move. |
| `already_moving` | The allocation is marked to move already, by a node drain, an eviction or another move. It keeps the target it got first. | Wait. If it does not stop, `norca alloc stop <allocation>` starts its evaluation again. |
| `client_unknown` | The servers do not know what the client does: the client status is `unknown`, or the node is down, disconnected or gone. A second copy of the allocation could run. | Wait until the client is back or the allocation is lost. |
| `job_type` | A `system` or `sysbatch` job runs on every node that fits it. | Nothing. |
| `no_placement` | The job places no replacement: it is stopped or gone, or the group is gone or has a `count` of 0. | Nothing. |
| `deployment` | The job is being deployed, has canaries that are not promoted, or waits for an [approval](/docs/job-specification/gate). | Finish the deployment first. |
| `blocked_group` | The group waits for room already, with a blocked evaluation. The scheduler would stop the allocation and not try its replacement. | Make room for the group, or lower its `count`. |
| `same_node` | `-node` names the node the allocation runs on. | Name another node. |
| `no_fit` | The replacement does not fit on the node, or on no (other) node of the datacenter. The reason is that of the scheduler: resources, constraints, ports, volumes, rules between jobs, quota, or a node that takes no work. | Read the reason, and choose another target. |
| `version_change` | The replacement would run another version of the job than the allocation does. This shows also for a moment after a new version was registered. | `-force`, or let the job be deployed. |
| `data_loss` | Data of the allocation stays on its node: the group has host volumes, or a sticky [`ephemeral_disk`](/docs/job-specification/ephemeral_disk) that does not migrate. | `-force`, when the data may stay behind. |
| `batch_restart` | The replacement of a batch job starts over. | `-force`, when it may. |
| `disruption_budget` | The disruption budget of the group does not allow it now. | Try again when more allocations of the group are healthy. `-force` does not help. |
| `changed` | Between the check and the write the job was stopped or got a new version, or the target node drains, is ineligible or is gone. | Run the command again. |

- **A place that only preemption would free is no place**: the check refuses it with
  `no_fit`.
- **A CSI volume with the access mode `single-node-multi-writer` keeps its
  allocation in place**, also when no other allocation uses it: every other node is
  refused with `no_fit` while the volume is claimed.
- **`Not checked`** in the output lists what the servers cannot know: whether the
  target reaches a CSI volume that has requested topologies only, because the
  storage provider returned none. Check it yourself before you move.
- **The check and the write are two steps.** The write looks at the job, the target node
  and the budget again. It does not look again at whether the group became blocked
  or a client was lost in between.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | The replacement is on the node or in the datacenter that was asked for, or, without a target, on another node of its datacenter. With `-dry-run`: the move would be accepted. With `-detach`: the move was written. |
| `1` | An error, or the move was written and did not end where it should (below). |
| `2` | The move was refused, and nothing was changed. |

After a move that was written, exit code `1` comes with one of these texts on
standard error, each after `Allocation <ID>`:

| Text | What happened | What to do |
| --- | --- | --- |
| `moved, but not to the target: placed on <node>` | Other work took the target first. A group with a sticky disk often lands on the node it came from. | Move the replacement again, by its new ID. |
| `stopped, but not placed: evaluation <ID> is blocked` | No node has room any more. | The replacement is placed as soon as there is room; see [`eval status`](/docs/commands/eval/status). |
| `stopped, but no replacement was found within 30s.` | The scheduler has not placed it yet. | Look at the job with [`job status`](/docs/commands/job/status). |
| `still runs on <node> and is not marked any more: ...` | An update of the job at the same time took the mark of the move back. Nothing was moved. | Move it again. |
| `still runs on <node>: it is marked to move, but did not stop within 30s.` | The evaluation of the move has not done its work. | Look at the evaluation with `eval status`. |
| `what became of the move is not known, because the server that answers is behind the move.` | The move was written, but the server the command asks does not have it yet. | Look at the allocation with [`alloc status`](/docs/commands/alloc/status). |

The text `The move was written, but what became of it could not be read: <error>` names
no allocation at its start: reading the state failed until the wait was over. Look at the
allocation with `alloc status`.

When the replacement could not be placed in the step that stopped the allocation,
the command adds that the data of the ephemeral disk did not move with it.

> [!IMPORTANT]
> **After some errors the outcome of the move is unknown**, for example when the
> leader changes during the write. The command then says
> `The move may have been written all the same.` and exits with `1`. Check the
> allocation with [`norca alloc status`](/docs/commands/alloc/status) before you try
> again.

## Events and audit

- Every request that is decided publishes one event on the
  [`Rebalance` topic](/docs/features/rebalancer#events), with `RequestedBy`:
  `RebalanceAllocMoved` for a move that was written, `RebalanceSkipped` with the
  `ReasonKind` for a refusal, and `RebalancePlanned` with `DryRun` for a dry run. A
  request that fails with an error publishes none.
- A move also publishes `AllocationEvicted`, as an eviction does.
- The [audit log](/docs/operations/audit-log) records every request as `Alloc.Move`.

## Examples

Check a move without changing anything:

```shell-session
$ norca alloc move -dry-run -node 4f8b57a2-05e9-b3bd-cd9d-7d8c35c5b11c 463f03b0
Dry run, nothing was changed. The allocation can move:
Allocation = 463f03b0
Job        = web, group group1, namespace default
From       = first (dbd69c89), datacenter dc1
To         = second (4f8b57a2), datacenter dc1
Score      = 0.00 -> 0.00
```

`Score` is what the scheduler gives the allocation for the preferences of its job,
such as an affinity, on its node and on the target
([what it means](/docs/configuration/rebalancer#what-max_score_loss-means)). A loss
is shown and never refuses the move.

Move the allocation to the node:

```shell-session
$ norca alloc move -node 4f8b57a2-05e 463f03b0
Allocation = 463f03b0
Job        = web, group group1, namespace default
From       = first (dbd69c89), datacenter dc1
To         = second (4f8b57a2), datacenter dc1
Score      = 0.00 -> 0.00
Evaluation = 09b52e06-4942-62ca-0b22-5f6f0f19fd0d
==> 2026-12-22T07:51:37Z: Monitoring evaluation "09b52e06"
    2026-12-22T07:51:37Z: Evaluation triggered by job "web"
    2026-12-22T07:51:37Z: Allocation "d402208e" created: node "4f8b57a2", group "group1"
    2026-12-22T07:51:38Z: Allocation "d402208e" status changed: "pending" -> "running" (Tasks are running)
    2026-12-22T07:51:38Z: Evaluation status changed: "pending" -> "complete"
==> 2026-12-22T07:51:38Z: Evaluation "09b52e06" finished with status "complete"
Allocation 463f03b0 moved: its replacement d402208e is placed on second (4f8b57a2)
```

A refused move:

```shell-session
$ norca alloc move -node 4f8b57a2-05e9-b3bd-cd9d-7d8c35c5b11c fd60a0cb
Refused to move allocation fd60a0cb: job default/report is a batch job: the replacement starts over (batch_restart)
Nothing was changed.
-force would accept:
  * job default/report is a batch job: the replacement starts over
$ echo $?
2
```

Move an allocation to another datacenter, with the result as JSON:

```shell-session
$ norca alloc move -json -datacenter dc2 d402208e
{
    "Replacement": {
        "AllocID": "591e8df4-f28b-f746-0581-6d716ecf5c53",
        "NodeID": "ecdebeb0-49bf-323e-2741-a8c1d1e3b821",
        "NodeName": "remote"
    },
    "Result": {
        "AllocID": "d402208e-bd46-72ec-882e-899291e22405",
        "Datacenter": "dc1",
        "DryRun": false,
        "EvalID": "908dc70a-6294-7d01-ebf8-461d31f1e8b3",
        "Forced": false,
        "Group": "group1",
        "HintDatacenter": "dc2",
        "HintNodeID": "",
        "JobID": "web",
        "Moved": true,
        "Namespace": "default",
        "NodeID": "4f8b57a2-05e9-b3bd-cd9d-7d8c35c5b11c",
        "NodeName": "second",
        "Refusal": "",
        "RefusalKind": "",
        "RequestedBy": "anonymous",
        "ScoreAfter": 0.0,
        "ScoreBefore": 0.0,
        "Scored": true,
        "TargetDatacenter": "dc2",
        "TargetNodeID": "ecdebeb0-49bf-323e-2741-a8c1d1e3b821",
        "TargetNodeName": "remote",
        "Unchecked": null,
        "Warnings": null
    }
}
```

The fields of `Result` are those of the
[API](/docs/api/allocations#move-allocation). With `-datacenter` the node in
`TargetNodeID` is only the best one at the moment of the check; `Replacement` has the
node the scheduler chose.
