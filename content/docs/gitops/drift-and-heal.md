---
title: "Drift and heal"
linkTitle: "Drift and heal"
weight: 5
description: "How the GitOps daemon finds the drift of the releases its stacks own, records and reports it, and heals it by setting a drifted release back to its deployed revision: drift = heal for a stack binding, policy.heal by kind for a workbook binding."
---

A release **drifts** when its live resources differ from what its deployed revision applied: someone
changed a job, deleted a Variable or edited a policy by hand. The servers find drift themselves (see
[releases on the servers](/docs/rigger/releases)); the GitOps daemon asks them for it regularly, records
it in the [binding status](/docs/gitops/status-and-lifecycle), reports it, and, when the policy says so,
heals it.

## How drift is checked

Every `policy.drift_interval` (default `5m`, at least `1m`, `off` never; the first check after a random part
of the interval) the daemon asks the servers for the drift of every release the binding's stacks own
(`GET /v1/release/<name>/drift`, which checks a release at once).

- A drift is recorded in the status (`drifted`: the release, its deployed revision, and each resource with
  whether it is `missing` or `modified`), shown by `gitops status` (`Drifted:` lines), counted in the metric
  `norca_deployer_gitops_drifted_releases`, and logged.
- It is logged and notified (`drifted`) **when it changes**, not at every check.
- **Fields the autoscaler owns are no drift**: a count the autoscaler scaled is not reported.
- **A batch or sysbatch job that ran is no drift**: stopped, dead or garbage-collected, it is not
  reported. A service job that is gone is.
- The token needs `read` on the releases to check drift, and `write` on them to heal.

```text
  Status:  InSync
    Applied:  51c0aa3e9f10
    Drifted:  platform/web: job web modified
```

## Healing: back to the deployed revision

A heal **rolls each drifted release back to its deployed revision**, once per new drift. The rollback
writes the resources of that revision again, which ends the drift. A plan of the stack shows a drifted
release as an upgrade too, so an apply of the same commit writes it again as well; the heal needs no new
commit.

```mermaid
sequenceDiagram
    participant D as GitOps daemon
    participant S as Norca servers
    participant V as Binding status
    loop every drift_interval
        D->>S: GET /v1/release/name/drift for each release of the stacks
        S-->>D: drifted releases and resources
        D->>V: record the drift
        opt the drift changed
            D->>D: log it, notify drifted
        end
        opt the policy heals this drift
            alt outside the change window, or the commit is frozen
                D->>V: healPending, healed by the first check that may
            else
                D->>S: roll the release back to its deployed revision
                S-->>D: a new revision with the same content
                D->>D: log APPLY and SUCCESS, notify healed
            end
        end
    end
```

- A heal runs as a run of the binding (trigger `heal`): one run per stack directory at a time, not while
  the binding is paused.
- **Not outside the [change window](/docs/gitops/change-windows-and-freeze), and not while the commit is
  frozen.** Such a drift is marked `healPending`, and the first drift check that may heals it.
- A drift that a heal did not end is not healed again until it changes: a heal never loops.
- **Not while deployments wait for an operator's
  [approval](/docs/gitops/status-and-lifecycle#awaiting-approval), not after a rejection (or a
  deployment a newer version replaced), and not while the binding is `Failed` after an approval** (as
  long as that commit is the last failed one). Before a heal the drift check reads each drifted release
  once more: one that a rejection, a newer version or a failure after the approval left drifted goes
  to the approval check instead, and a gate that closed after the release was ready makes an `InSync`
  binding `AwaitingApproval`. The job is then
  back on another version, which the servers report as drift; a heal would submit the version again.
  A new commit or `gitops sync` ends the hold. A heal that runs is itself never gated: it brings back
  a version that already ran.
- A release with no deployed revision can't be healed; the heal fails with
  `the release <ns>/<name> has no deployed revision to restore` and is notified as `failed`.

## Stack bindings: drift = "heal"

```hcl
policy {
  mode           = "apply"
  drift          = "heal"     # report (default) | heal
  drift_interval = "5m"
}
```

With `drift = "heal"`, a binding that applies heals every drift of its releases. A `plan-only` binding
only reports. `drift = "report"` (the default) only reports.

A release whose drift includes the secrets of a CSI volume or the client secret of an auth method is **not
rolled back**: the rollback would keep the changed secret and the servers would record it, hiding the drift. It
stays drifted, and the log and a `drifted` notification say why (`not healed: the secrets of <type> <name>
changed; ...`); the binding's other drifted releases are rolled back.

## Workbook bindings: heal by kind

A workbook binding names **the kinds whose drift is healed** instead (`policy.drift` is a key of stack bindings
only):

```hcl
policy {
  mode       = "apply"
  auto_apply = ["job", "data", "custom-object"]
  heal       = ["admission-policy", "acl"]   # kind identifiers and groups
}
```

```mermaid
flowchart TD
    Drift["A release of the workbook drifted"] --> Self{"Is a drifted resource<br/>the watcher's own job?"}
    Self -- "yes" --> Report["Report only"]
    Self -- "no" --> Kinds{"Is every drifted resource<br/>of a kind in policy.heal?"}
    Kinds -- "no" --> Report
    Kinds -- "yes" --> Allowed{"Inside the change window<br/>and not frozen?"}
    Allowed -- "no" --> Pending["healPending: the next check heals it"]
    Allowed -- "yes" --> Secrets{"Did a secret of a volume<br/>or an auth method drift?"}
    Secrets -- "no" --> Heal["Roll each drifted release back<br/>to its deployed revision"]
    Secrets -- "yes" --> Reapply["Apply the stack that owns it again<br/>from the last good commit"]
```

- A drift is healed when **every** drifted resource is of a kind `heal` names. The kinds are the kind
  identifiers of the workbook and the groups `acl`, `network`, `data`, `foundation` and `all`
  ([kinds and groups](/docs/gitops/platform-workbook#kinds-and-groups)).
- The heal uses the daemon's token, not the scoped tokens of the stacks.
- **Jobs are not healed unless named**, so an operator's emergency `job scale` or `job stop` is not undone.
- A drift of the [watcher's own job](/docs/gitops/workbook-watch#the-watchers-own-job) is reported, never healed.
- Of the scheduler and the autopilot configuration, only the fields the workbook's file sets can drift; a change
  of another field is no drift.
- A key of the Consul KV of a `sync` prefix drifts when its value or flags change or it is gone, and a heal writes
  the value of the deployed revision again. **A key of a `create-only` prefix never drifts**: changed or deleted, it
  belongs to the application (the next apply creates a deleted one again).
- A changed secret of a CSI volume, or client secret of an auth method, is drift, and a rollback can't undo it:
  a revision holds no secrets. **Such a release is healed by applying the stack that owns it again from the
  binding's last good commit**, which resolves the value forms of its secrets and sends them. Only those stacks
  are planned and applied, with the daemon's token, and `auto_apply` does not hold them. Their plans must apply
  exactly the drifted releases again with their deployed content: a plan that installs, upgrades to other
  content or removes a release, writes a secret, generates a value or changes the watcher's own job heals
  nothing (the heal fails), and the guards of a run (prune, `limits.kinds`, `max_changes`) block it as they block
  a run. After the apply the next drift check is clean.
- Without `heal`, a workbook binding only reports.

## Without the daemon

The same information is available by hand:

```shell
norca-deployer workbook diff -d cluster-config --detailed-exitcode   # 2 when a release drifted
norca-deployer workbook status -d cluster-config                     # releases, revisions, drift, last operation
norca rigger release status web --namespace platform             # one release
norca rigger release rollback web --namespace platform           # one release, by hand
```

`workbook rollback --stack S` re-applies an earlier revision of the releases of one stack
([workbook commands](/docs/gitops/workbook-commands)).
