---
title: "Status and lifecycle of a binding"
linkTitle: "Status and lifecycle"
weight: 4
description: "The binding status kept in the cluster, the phases InSync, OutOfSync, Applying, Failed, Degraded, AwaitingApproval and Paused, retries and backoff, deployments that wait for approval, pause and resume, sync, cancel, rollback, destroy, tests after an apply, and pending image updates."
---

The daemon keeps what it knows of each binding **in the cluster**, so that a restarted daemon, or one on
another machine, goes on where the last stopped and never applies an unchanged commit again. This page is
about that status and the commands that change it.

## The binding status

The status of a binding is the Variable **`gitops/<binding>/status`** in the namespace of the binding
(`default` for a workbook binding), item `status`, as JSON. The daemon's token needs `read` and `write` on that
path. It holds:

| Field | Meaning |
| --- | --- |
| `phase` | `InSync`, `OutOfSync`, `Applying`, `Failed`, `Degraded` or `AwaitingApproval` (below) |
| `lastSeenCommit`, `lastAppliedCommit`, `lastGoodCommit` | The last commit a run saw, the last it applied, the last whose run succeeded (applied, in sync or planned) |
| `previousAppliedCommit` | The commit applied before the last one: where `gitops rollback` goes back to |
| `lastOperation`, `lastRun`, `lastApplied` | The last operation of the servers and the times of the last run and the last apply |
| `lastFailedCommit`, `lastError`, `consecutiveFailures` | The last failure, its error (secrets removed), the failures of that commit in a row |
| `retryable`, `nextRetry` | Whether the failure may pass by itself, and when the commit is tried again |
| `lastPoll`, `lastPollError` | The last poll of the Git host |
| `stack`, `stacks` | The stack of a stack binding; the outcome of each stack of a workbook binding (`applied`, `in-sync`, `planned`, `held` with the reason) |
| `outputs` | The outputs of the stack after the last apply, the sensitive ones left out |
| `drifted`, `lastDriftCheck`, `lastHeal`, `healPending` | The drift found by the last check, and the heals |
| `frozen` | The reason of the `freeze` file of the last run's commit |
| `windowWait` | When the change window opens, after a run outside it only planned |
| `paused`, `pauseReason`, `pausedHead` | A pause, why, and the head that ends a pause of a rollback |
| `awaitingApproval`, `approvalCommit` | The releases whose deployments wait for an operator's [approval](#awaiting-approval) (stack, namespace, release, revision, and the job and ID of each deployment), and the commit whose apply ended at them |
| `rejectedCommit`, `rejectedReason` | A commit a deployment of which was rejected, or replaced by a newer version (`rejectedReason` `Rejected` or `Superseded`): not run again by itself |
| `failedApprovalCommit` | A commit a deployment of which failed after its approval: no drift is healed while it is the last failed commit |

```text
$ norca-deployer -c cluster-deploy.hcl gitops status
=== Configured GitOps Bindings (1) ===
Binding:   platform
  Stack:   platform (Namespace: platform, Region: eu-1)
  Policy:  mode: apply, prune: false, verify: true
  Repo:    https://forgejo.internal/acme/platform-env.git (forgejo, branch: main)
  Webhook: events: [push], branches: [main], tags: []
  Status:  Failed
    Seen:     9b1e47c0d2aa
    Applied:  51c0aa3e9f10
    Good:     51c0aa3e9f10
    Operation: platform-...
    Failed:   9b1e47c0d2aa
    Error:    ...
    Failures: 1 in a row, retried from 2026-11-28T10:21:00Z
```

`gitops status` reads the plan for the bindings and the cluster for their status (`--server`,
`NORCA_ADDR`, `NORCA_TOKEN`); `--releases` also lists the releases the stacks of each binding own, with
their revision and phase. The `Webhook:` line appears for every binding with a webhook: its events (`[push]`
when none are set), branch filters and tag filters. Other lines appear when they apply: `Paused:`, `Poll:`
(the last poll failed), `Frozen:`, `Window:` (outside the change window, applies when it opens at ...),
`Stack:` (each stack of a workbook binding), `Approval:` (a release whose deployments wait for approval:
`Approval:  apps/web (deployment 3f2a91c4-7b0e-2d51-96c8-1e0f4a6b3d27 of the job web) waits (commit 9b1e47c0d2aa)`),
`Rejected:` (a commit whose deployment was rejected: `not applied again until a new commit or gitops sync`),
`Replaced:` (a commit whose deployment a newer version replaced:
`replaced by a newer version; not applied again until a new commit or gitops sync`) and `Drifted:`.

## Phases

```mermaid
stateDiagram-v2
    [*] --> Applying: first run
    Applying --> InSync: applied, or nothing to do
    Applying --> OutOfSync: only planned with changes, or stacks held
    Applying --> Failed: the run failed
    InSync --> Applying: new commit, window opens, gitops sync
    OutOfSync --> Applying: new commit, window opens, gitops sync
    Failed --> Applying: retry after the backoff, or a new commit
    Failed --> Degraded: max_failures failed runs of one commit
    Degraded --> Applying: new commit, or gitops sync
    Degraded --> OutOfSync: gitops resume
    Failed --> OutOfSync: gitops resume
    Applying --> AwaitingApproval: applied, deployments wait for approval
    AwaitingApproval --> InSync: the deployments succeeded
    AwaitingApproval --> OutOfSync: a deployment was rejected or replaced
    InSync --> AwaitingApproval: a gate closes after the release was ready
    AwaitingApproval --> Failed: a deployment failed after the approval
```

| Phase | Meaning |
| --- | --- |
| `Applying` | A run is under way (it is written when the run starts) |
| `InSync` | The last run applied its commit, or found nothing to do |
| `OutOfSync` | The last run only planned and the plan has changes: a `plan-only` binding, a run outside the change window, a frozen commit, or stacks of a workbook held for a person |
| `Failed` | The last run failed; the commit is retried after a backoff, or waits for a new one |
| `Degraded` | `max_failures` runs of one commit failed in a row: the binding stops retrying that commit |
| `AwaitingApproval` | The last run applied its commit, and deployments of its releases wait for an operator's [approval](#awaiting-approval); neither out of sync nor a failure, and not retried |
| `Paused` | Shown as `Paused (<phase>)`: a pause is a flag over the phase. A paused binding is still watched (polled, its drift checked) but runs nothing |

## Awaiting approval

A job with [`gate { approval = true }`](/docs/job-specification/gate) does not roll out a submitted
version until an operator approves its deployment (`norca deployment run <id>`) or rejects it
(`norca deployment fail <id>`). **An apply that ends at such a gate is no failure:** the servers record
the release as deployed, with the `Ready` condition `Unknown` and the reason `AwaitingApproval`, and the
binding is `AwaitingApproval`.

```mermaid
flowchart TD
    Apply["A run applies commit C"] --> Gate{"Ready of the releases"}
    Gate -- "AwaitingApproval" --> Wait["AwaitingApproval: C applied, not yet good;<br/>no retry, no heal, notify awaiting-approval"]
    Wait --> Look["The poll, the drift check and every run<br/>read the releases again"]
    Look -- "True: the deployments succeeded" --> Sync["InSync: C is the good commit,<br/>notify applied"]
    Look -- "False / Rejected or Superseded" --> Out["OutOfSync: C not run again by itself,<br/>notify rejected"]
    Look -- "False / DeploymentFailed" --> Fail["Failed, as a failed apply,<br/>notify failed"]
    Look -- "still waiting" --> Wait
```

- **While the deployments wait** the commit is applied, but not yet the last good one, and no poll runs
  it again. The status names the releases and the deployments that wait (`Approval:` in `gitops
  status`, `awaitingApproval` in the JSON). **A release that can't be read after the apply** is read
  once more, then taken as waiting (without a deployment ID) until a later look reads it: the commit
  never becomes the good one on a guess. A `gitops sync` that finds the stack in sync keeps the
  binding waiting; a new commit is applied, and its releases that still wait keep the binding
  `AwaitingApproval` too.
- **What moves it on:** the poll and the drift check look at the waiting releases again, and so does
  every run before it starts. **When their deployments succeeded** the binding is `InSync`, the commit
  becomes its good one and an `applied` notification is sent. A binding with neither a poll nor a drift
  check (`poll_interval` and `drift_interval` off) looks again only at its next run.
- **After a rejection** the binding is `OutOfSync` (`Rejected:`), and **its commit is not run again by
  itself**: a run would submit the same version for approval again. Neither the poll, a webhook nor the
  change window resubmits it; **a new commit or `gitops sync` does**. A deployment that a newer
  version of the job replaced, approved or not (`Ready` `False` / `Superseded`, `Replaced:` in
  `gitops status`), is handled the same way, with the same `rejected` notification; its messages say
  "was replaced by a newer version", those of a rejection "was not approved".
- **A gate can close after the release was ready:** a scale up of a version that held nothing
  (`count = 0`) creates a deployment that waits, and the servers read the release `Unknown` /
  `AwaitingApproval` again. The drift check of an `InSync` binding notices it and makes the binding
  `AwaitingApproval` (an `awaiting-approval` notification, no run, no heal).
- **A deployment that fails after the approval** fails the run, as a failed apply does: `Failed`, not
  retried until a new commit.
- **No drift is healed** while the deployments wait, after a rejection or a replaced deployment, or
  while the binding is `Failed` after an approval (`failedApprovalCommit` is the last failed commit):
  the job is back on another version on purpose, and a heal would submit the version again. Before it
  heals, the drift check reads each drifted release once more; one that a rejection, a newer version
  or a failure after the approval left drifted goes to the approval check instead. See
  [drift and heal](/docs/gitops/drift-and-heal).
- **The stacks of a workbook after a gated stack are applied** in the same run, as the servers apply
  the releases after a gated one within a stack. They see the outputs of the submitted version even
  while its deployments wait, and a rejection does not roll them back: they stay as applied, on the
  outputs of a version that never ran. A stack that must not go ahead of an approval belongs in a
  later commit, pushed once the deployment is approved.
- **Release tests** (`policy.test`) skip a release that waits.
- **Notifications:** `awaiting-approval` when a run's own apply ended at a gate (or the drift check
  found a gate that closed), `rejected` after a rejection or a replaced deployment; see [notifications](/docs/gitops/daemon#notifications).
- **Pending image updates** are settled when the deployments are decided.

## Retries and Degraded

```mermaid
flowchart TD
    Fail["A run of commit C fails"] --> Kind{"May it pass by itself?"}
    Kind -- "yes: servers or Git host unreachable,<br/>5xx, 429, a time-out, an upgrade under way" --> Backoff["Retry C after 1, 2, 4, 8, 16, 30, 30 ... minutes"]
    Kind -- "no: a stack the servers refused,<br/>a failed operation or test, a bad signature" --> Wait["Wait for a new commit"]
    Backoff --> Count{"max_failures failures of C in a row?"}
    Wait --> Count
    Count -- "yes" --> Degraded["Degraded: C is not run again"]
    Count -- "no" --> Next["Next poll, push or retry"]
    Degraded --> Out["A new commit, gitops sync, or gitops resume"]
```

- **A failure that may pass by itself** (the servers or the Git host unreachable, a `5xx` or `429` answer,
  a time-out, servers on mixed versions) is retried after **1 minute, doubling up to 30**.
- **A stack the servers refuse, a failed operation, a failed test, a signature that does not verify** are not
  retried: the binding waits for a new commit.
- **Degraded.** After `max_failures` (default 3) failed runs of a commit in a row the binding is `Degraded`:
  it keeps being watched and stops retrying that commit. A new commit runs, and so does `gitops sync`. An alert
  on `norca_deployer_gitops_degraded == 1` catches a binding that stopped trying.
- The count is per commit: a new commit starts again from zero.
- After a failed run of another commit, the good commit runs again when it becomes the head (a branch reset
  to it), since the cluster may have been left in between.

## Pause and resume

```shell
norca-deployer gitops pause platform --reason "database migration"   # writes the status in the cluster
norca-deployer gitops resume platform                                 # also clears the failures of a Degraded binding
```

- **`gitops pause`** stops the runs of a binding: pushes, polls and the opening of a change window. The
  binding is still watched; its drift is still recorded. The running daemon sees the pause before its next run.
- **`gitops resume`** ends a pause and clears the failures: a `Degraded` or `Failed` binding becomes
  `OutOfSync`, and its next poll or push runs the head (`gitops sync` runs it now).
- Both talk to the cluster (`--server`, `NORCA_ADDR`, `NORCA_TOKEN`), not to the daemon: they work while the
  daemon is down.
- Pause is the way to stop applies **without a commit**; a [`freeze` file](/docs/gitops/change-windows-and-freeze#freeze)
  is the way **from Git**, without access to the daemon.

## Sync

```shell
norca-deployer gitops sync platform        # --addr :9095, --api-token-env NORCA_GITOPS_API_TOKEN
```

`gitops sync` asks the running daemon to run a binding now (`POST /v1/gitops/sync/<binding>`). A person
asked for it, so it also runs a `Degraded` binding and **applies outside the change window**. It does not
run a paused binding, and a frozen commit still only plans.

## Cancel

```shell
norca-deployer gitops cancel platform
```

`gitops cancel <binding>` cancels the running operation of the binding's stack (of each stack of a workbook
binding); the servers stop it before its next release. With `policy.cancel_on_shutdown = true` the daemon
does so when it stops; by default an operation runs on after the daemon stopped.

## Rollback

```shell
norca-deployer gitops rollback platform                  # the last good commit
norca-deployer gitops rollback platform --commit 51c0aa3e9f10
```

`gitops rollback <binding>` applies an earlier commit of the binding:

- by default **the last good commit**: the last applied one when a later commit failed (an apply or a test),
  else the one applied before the last;
- `--commit C` names another; a [published stack](/docs/gitops/stack-bindings#a-published-stack) takes a
  version, by default the one applied before.

The commit is verified as a run is. The binding is then **paused until a commit other than the head of
that moment arrives**, so the next poll does not apply the head again; `gitops resume` ends the pause at once.
A rollback of one release is `rigger release rollback`, or `workbook rollback --stack S` for a workbook.

## Destroy

```shell
norca-deployer gitops destroy platform           # lists the releases and asks
norca-deployer gitops destroy platform --yes
```

`gitops destroy <binding>` uninstalls every release the stack of the binding owns (each stack of a workbook
binding, in reverse order) through the servers' stack destroy, after it listed them and asked, and
**pauses the binding**, so that the next push or poll does not install it again; `gitops resume` lets it
run. A destroy is never started by a push, a poll or a drift.

`gitops destroy --object <namespace>/<name>` does the same for a Binding object of the operator: the binding and
its status are those of the object, and the servers are asked with the token of the command
(`--norca-token-env`), not with one of the Binding. The object is paused in its spec before anything is
uninstalled, and stays paused when the destroy fails; `gitops resume --object` lets the operator install it
again. With `--object norca-system/federation` the stack is destroyed as a federation destroy, which keeps what
stops work unless `--prune-guarded` is given. See [the operator's destroy](/docs/gitops/operator#destroy) for
the steps and what each refusal leaves.

## Release tests

```hcl
policy {
  test            = "after-apply"
  on_test_failure = "rollback"
}
```

`policy.test = "after-apply"` runs, after an applied operation, the tests of every release it installed or
upgraded (`PUT /v1/release/<name>/test`, the `test` hooks of the module); a release without test hooks
passes, and a release whose deployments [wait for approval](#awaiting-approval) is skipped. A failed test **fails the run**: it is reported, counts toward `max_failures`, and is not retried on
the same commit.

`policy.on_test_failure = "rollback"` then rolls the upgraded releases back to the revision they had before
the run, newest first; a release the run installed stays installed, since removing it is a prune. The
default, `report`, leaves them as they are. A workbook binding has `limits.test` and `limits.on_failure` in its
[workbook configuration](/docs/gitops/platform-workbook#when-a-stack-fails) instead.

## Pending image updates

An **image updater**, a separate tool that is not part of the deployer, opens a pull request when a newer
image appears. The daemon and the updater meet in a marker per image: the Variable
`gitops/<binding>/image-updates` in the namespace of the binding, item `entries`, a JSON list.

```json
[{"image": "registry.example/acme/api", "from": "1.4.2", "to": "1.4.3",
  "pull_request": "https://git.example/acme/env/pulls/7", "proposed": "2026-11-28T10:00:00Z",
  "state": "applying", "failures": 0}]
```

```mermaid
sequenceDiagram
    participant U as Image updater
    participant G as Git host
    participant V as Variable gitops/binding/image-updates
    participant D as GitOps daemon
    U->>G: open a pull request 1.4.2 to 1.4.3
    U->>V: entry state proposed
    G->>U: the pull request is merged
    U->>V: state applying
    G->>D: push
    D->>D: run: apply the commit
    D->>V: look at the applying entries
    alt a task runs the new tag and the deployment succeeded
        D->>V: delete the entry, log IMAGE, notify image-updated
    else the operation, a test or the deployment failed
        D->>V: state failed, failures + 1, notify image-failed
    end
```

- **The updater** writes `proposed` when it opens the pull request and `applying` when it is merged, removes
  the entry of a pull request closed without a merge, and proposes no version that has an entry.
- **The daemon** looks at the `applying` entries after each run of a binding that applies. When a task of a
  job of the binding's releases runs the image (the same repository, or one ending in `/<image>`) at the new
  tag and the job's latest deployment succeeded (it waits up to 5 minutes for a running one), the entry is
  deleted, logged (phase `IMAGE`) and notified (`image-updated`). An image that does not run yet stays
  `applying`.
- **A failure** of the operation or of a release test, or a deployment that failed or did not end, marks the
  entry `failed` and counts it; it is logged and notified (`image-failed`). A run that failed before the
  servers' operation (a fetch, a signature) leaves the entries alone. The updater does not propose a failed
  version again until someone deletes the marker.

```shell
norca-deployer gitops images platform                                   # the markers, their state, failures and pull request
norca-deployer gitops images platform --delete registry.example/acme/api
```

## Binding objects of the operator

A binding of [the GitOps operator](/docs/gitops/operator) keeps its status **in its `Binding` object**
(`status`), not in a Variable, and `pause`, `resume` and `sync` take `--object <namespace>/<name>` for it:

```shell
norca-deployer gitops status --object apps/shop
norca-deployer gitops pause  --object apps/shop --reason "release freeze"
norca-deployer gitops resume --object apps/shop    # also clears the failures
norca-deployer gitops sync   --object apps/shop
```

They set `spec.paused`, `spec.resume_request` and `spec.sync_request` of the object. **A rollback is a revert
commit**: `gitops rollback --object` is refused.

## Commands

| Command | Talks to | What it does |
| --- | --- | --- |
| `gitops status [--releases]` | the cluster | The configuration and the status of each binding |
| `gitops pause <binding> [--reason R]` | the cluster | Stop the runs; still watched |
| `gitops resume <binding>` | the cluster | Run again; clears the failures |
| `gitops sync <binding> [--addr A]` | the daemon | A run now |
| `gitops cancel <binding>` | the cluster | Cancel the running operation of its stacks |
| `gitops rollback <binding> [--commit C] [--workbook-config F]` | the cluster and Git | Apply an earlier commit, pause until a new one |
| `gitops destroy <binding> [--yes]` | the cluster | Uninstall the releases of its stacks, pause |
| `gitops images <binding> [--delete IMAGE]` | the cluster | The pending image updates |
| `gitops logs [binding] [--tail N] [-f] [--addr A]` | the daemon | The in-memory log; `-f` prints every new entry ([logs](/docs/gitops/daemon#logs)) |

The commands that talk to the cluster take `--server`, `--norca-token-env`, `--norca-ca-cert`,
`--norca-insecure-skip-tls-verify`, and `--norca-client-cert` with `--norca-client-key` for a cluster that verifies
its clients; those that talk to the daemon take `--addr` (default `:9095`) and
`--api-token-env` (default `NORCA_GITOPS_API_TOKEN`). All read the bindings from the plan (`-c`).
