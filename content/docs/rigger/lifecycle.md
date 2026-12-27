---
title: "Lifecycle: install, upgrade, rollback, uninstall"
linkTitle: "Lifecycle"
weight: 8
description: "The life of a release and a stack: install, upgrade, rollback, uninstall and destroy, prune, taking over with --adopt, tests, drift detection; and the rigger program as the authoring tool beside the servers, which evaluate and apply."
---

Every install of a module is a **release**, and every change of a release is a new **revision**:

```mermaid
flowchart LR
    I["install<br/>revision 1"] --> U["upgrade<br/>revision 2"]
    U --> R["rollback to 1<br/>revision 3 = content of 1"]
    R --> X["uninstall<br/>release deleted"]
```

## One release, without a stack

```shell
# Install: revision 1.
norca rigger install ./web --name shop --namespace apps -f values.vars.hcl
norca rigger install norca/nats --version "~> 2.0" --name nats --namespace apps

# Upgrade: the same name with other values or another version, revision 2.
norca rigger install ./web --name shop --namespace apps -f values.vars.hcl --var count=4

# Look.
norca rigger release list --namespace apps
norca rigger release status shop --namespace apps        # the deployed revision and what drifted
norca rigger release history shop --namespace apps       # every kept revision

# Roll back: the content of an earlier revision, applied as a new revision (3).
norca rigger release rollback shop 1 --namespace apps
norca rigger release rollback shop --namespace apps      # the revision before the deployed one

# Uninstall: pre-delete hooks, resources deleted in reverse order, post-delete hooks.
norca rigger release uninstall shop --namespace apps
```

- **`install` is install-or-upgrade.** Of a directory the module is taken as it is on the disk; of a
  source, the newest version that meets `--version` (the global registry: only with its listed digest
  and a signature of its namespace).
- **`install` waits until the release is ready** (the deployments of its jobs healthy, its post-hooks
  done), up to `--timeout`.
- **A rollback applies stored content**: the resources of the old revision as they were rendered,
  without evaluating the module again. Secret items that the rollback sends no value for keep their
  stored value.
- **An uninstall deletes only what is still the release's.** A resource someone else re-created
  under its name, or one another release or a tenant owns now, is left with a warning.
- **A namespace with secrets in it needs `--purge-secrets`.** An install, an apply, an uninstall or a
  destroy that would delete a namespace with secrets or secret engines changes nothing without it, and
  names them; see
  [releases](/docs/rigger/releases#install-upgrade-rollback-uninstall).

## A stack

```shell
rigger stack sync                             # pin the versions (rigger.lock.hcl)
norca rigger stack plan  -f values/prod.vars.hcl
norca rigger stack apply -f values/prod.vars.hcl
norca rigger stack status
norca rigger stack apply -f values/prod.vars.hcl --prune     # also uninstall what the stack no longer has
norca rigger stack destroy                    # uninstall every release of the stack
```

- **The stack owns its releases** (by its namespace and name, recorded in `spec.owner` of each).
  `apply` sends the stack to the servers as a [package](/docs/api/rigger-stacks#the-package); the leader
  installs and upgrades the releases in the order of their references, waiting for each, as an
  operation. A release whose digest did not change and whose resources did not drift is left alone.
- **A drifted release is an upgrade.** The plan asks the servers for the drift of each unchanged
  release; one that drifted is shown as `upgrade (drifted)` with what drifted, and the apply writes it
  again.
- **The digest of a release** covers the module, the values converted to the types of the variables
  (`--var size=1` and `size = 1` are the same), the rendered resources, and `atomic` and
  `max_history`; not `wait` and `timeout`. The values a revision records are typed the same way. A new
  version of Rigger that renders a resource otherwise upgrades its release once.
- **`--prune`** uninstalls the releases the stack owns whose `module` block is gone. A block with
  `enabled = false` is not gone: its release stays installed. A release to remove is a change of the
  plan only with `--prune`.
- **`destroy`** uninstalls every release of the stack, in the reverse order of an apply, and prints
  `remove <namespace>/<name>: done` for each. A release that is gone already counts as done, for a
  prune too.
- **Ctrl-C** cancels the operation of an apply or a destroy before its next release; the release being
  written finishes. A second Ctrl-C leaves the operation running
  (`norca rigger operation follow <name>` reaches it again).
- **An operation cut short by a change of the leader ends `Interrupted`**, not `Failed`: apply the
  stack again, and the releases already done come back unchanged.
- **Rollback is per release:** `norca rigger release rollback <name>` rolls back one release of a stack;
  the next `stack apply` brings it to what the stack says again.

## Taking over: `--adopt` {#taking-over-adopt}

**A release has one owner.** An install or apply that would take a release from another stack, or
from another manager, is refused:

```plaintext
release apps/web belongs to the stack apps/other: it is taken over only when asked to (adopt; the flag --adopt)
```

`--adopt` (`stack apply --adopt`, `install --adopt`, `release rollback --adopt`, **Take over the
release** in the web UI) takes it over. An apply takes over only what its plan showed; a release that
became another's after the plan is refused.

**A resource has one owner too.** A release renamed in a stack keeps the ID of its job, which the
release of the old name still owns. The plan shows such a change as
`job web: update (taken over from release apps/old, with --adopt)`; `stack apply --adopt` and
`install --adopt` take the resource over, and without the flag nothing is applied. The two take-overs
are apart: an apply takes over a release only where the plan shows the release taken over, and the
resources of other releases only where the plan lists them.

```plaintext
release apps/app takes over job web of release apps/old: it is taken over only when asked to (adopt; the flag --adopt)
```

**An object nobody owns is taken over only with `--adopt` too.** An object that exists and that no
release owns (made by hand, with a CLI apply command such as `norca acl policy apply`, created by the
deployer's node plan, or left by an uninstall that orphaned it) is no longer taken over without a word.
The plan shows it as `exists and no release owns it: taken over with --adopt` (the `owner`
`(no release)` of a change in JSON), and the servers refuse the apply or the install without `--adopt`:

```plaintext
release apps/app takes over acl-policy reader, which exists and no release owns: it is taken over only when asked to (adopt; the flag --adopt)
```

A direct write of the [release API](/docs/api/releases) is refused with
`acl policy reader exists and no release owns it; give --adopt to take it over`.

- **Objects Norca makes itself need no `--adopt`**: the namespaces `default` and `norca-system`, the
  node pools `all` and `default`, the scheduler and autopilot configuration, and the object kinds of the
  servers. A release may declare them as they are.
- **Nor does a node pool the servers made for a client**: a client that joins with a `node_pool` that
  does not exist makes the servers create the pool with its name only. A release takes it without
  `--adopt` while it has no description, meta or scheduler configuration; one that has any of them is
  taken over only with `--adopt`.
- **An object a controller owns is never taken over**, with or without `--adopt`: a custom object with
  owner references is refused (`<kind> <name> belongs to object <owner kind>/<owner name>; a release
  cannot take it over`), as an object of a tenant is.
- **An apply with `--adopt` records the event `Adopted`** on the release, with the resources it took
  over.
- **What an operation cut short by a change of the leader made of its own revision stays the
  release's**: the next apply takes it without `--adopt`. A failed operation has restored or recorded
  what it made, so this holds only for an interrupted one.
- **A resource the token may not read is not checked**, so that its existence is not told: a token that
  may write such an object but not read it takes it over without `--adopt`. Give the token that applies
  read on what it writes.
- **`--adopt` is for one run.** The workbook and GitOps give it with `workbook apply --adopt`,
  `gitops run --adopt` and `norca-deployer apply --adopt`; no binding keeps it. A cluster whose
  objects were made before the workbook declared them needs one run with `--adopt`.

The CLI apply commands (`norca acl policy apply`, `norca namespace apply` and the like) stay for ad hoc
work. An object they make belongs to no release until a release takes it over with `--adopt`.

## Tests

The `test` hooks of a release (batch jobs with `hook { on = ["test"] }`) run on request: from the page
of the release in the web UI, or with `POST /v1/release/:name/test`. The result is recorded in the
release (`status.lastTest`) and its event log. See [hooks and tests](/docs/rigger/releases#hooks-and-tests).

## Drift detection

After every apply the servers record a hash of the content of each resource. `norca rigger release
status`, `norca rigger stack status` and a check on the leader every 5 minutes compare the live
resources with it:
a resource that was changed or deleted outside the release sets the condition `Drifted` and publishes
a `ReleaseDrifted` event. **A batch or sysbatch job that ran is no drift**: stopped, dead, or removed by
the garbage collector of the jobs, it is not reported (an upgrade would run it again). A service job
that is gone is drift. **Drift is never corrected on its own**: `norca rigger stack plan` shows a
drifted release as an upgrade and `norca rigger stack apply` writes it again, or roll it back. The web
UI shows the drift on the page of each release and stack.

## The authoring tool and the servers

**Only the servers evaluate and apply.** The `rigger` program and `norca rigger` split the work:

| | The `rigger` program | `norca rigger` |
| --- | --- | --- |
| Is | the authoring tool | the operations client |
| Commands | `validate`, `test`, `render`, `fmt`, `sync`, `vendor`, `publish`, `key`, `index`, `login`, `cache`, `search`, `show`, the generators | all of those but the generators, and every command of a cluster: `stack plan`, `apply`, `status`, `destroy`, `install`, `release`, `operation`, `registry`, `bundle import` |
| A command of a cluster | prints the `norca rigger` command to run and exits with 1 | sends the request to the servers |

- **A stack in a directory is resolved on the client and evaluated on the servers.** `norca rigger`
  fetches every source of the stack with the credentials of its machine (git, OCI, registries, local
  files), packs the result and uploads it; the servers evaluate exactly that package, in their region,
  and check every source it records. See [the package](/docs/api/rigger-stacks#the-package).
- **A published stack, or a module by name**, is fetched by the servers from the registries they have
  synced, or an imported bundle. That serves the web UI, the [install API](/docs/api/rigger-install),
  and installs and stacks named by reference.
- **One path for everyone.** The CLI, the web UI, GitOps and the deployer's workbook share one lock per
  stack and one log of operations, and every apply is an operation on the leader that outlives the
  terminal that started it.
- **Admission sees the same everywhere**: every release a server evaluates is
  `release.pack.serverRendered`, and `release.sources` says where its content came from
  ([the sources admission sees](/docs/api/rigger-stacks#the-sources-admission-sees)).

```shell
rigger stack render ./platform --region eu -f values/prod.vars.hcl   # what eu would get, offline
norca rigger stack apply ./platform -f values/prod.vars.hcl          # the servers apply it
norca rigger operation follow platform-20261122-140938-a847          # reach a running operation again
norca rigger operation cancel platform-20261122-140938-a847
```

`install` takes a directory (sent as the archive of the module), `<namespace>/<name>` of the global
registry, or `<name> --registry <registry>` of another registry of the cluster. A git or `oci://`
address is refused: use such a module in a stack, which goes to the servers with every source it uses.

## Atomic installs

With `atomic = true` (a module of a stack) a failure of any step of an install or upgrade restores what
the operation changed, and the release stays on its previous revision. In a **production namespace**
(its meta `environment` is `production` or `prod`) operations are atomic unless the release says
otherwise. See [atomic mode](/docs/rigger/releases#atomic-mode-and-production-namespaces).
