---
title: "GitOps glossary and FAQ"
linkTitle: "Glossary and FAQ"
weight: 15
description: "The terms of GitOps in Norca (binding, run, stack binding, workbook binding, platform workbook, generated and written stacks, layer, startup configuration, binding status, Degraded, held, drift, heal, change window, freeze, placement, scoped token) and answers to common questions."
---

## Glossary

**Binding**
: The tie between a directory of a Git repository and a place in a cluster, with the policy of its runs. A
  binding is configured under `rigger.gitops` of a deployment plan, or in the `watch` block of a startup
  configuration. See [stack bindings](/docs/gitops/stack-bindings).

**Stack binding**
: A binding of one [Rigger stack](/docs/rigger/writing-a-stack): a directory with a `stack.hcl`, or a published
  stack of a registry (`source`).

**Workbook binding**
: A binding with a `workbook {}` block: its `subpath` is the root of a platform workbook, and a run applies every stack of
  the workbook. See [workbook bindings](/docs/gitops/workbook-watch#workbook-bindings-of-the-gitops-daemon).

**Run**
: One pass of a binding: fetch into memory, verify, plan, and apply when there are changes and the policy allows
  it. Started by `gitops run`, `apply`, a push, a poll, `gitops sync`, the opening of a change window, or a drift to
  heal.

**Unsigned stack**
: A stack that no signature vouches for: a binding without a `verify` block. It is sent to apply, or to plan what a
  push or the poll brought, only to servers that evaluate stacks in a process of their own, which the run asks
  them with `GET /v1/rigger/info`. See [unsigned stacks](/docs/gitops/stack-bindings#unsigned-stacks).

**Operation**
: An apply of a stack on the servers, an object of the kind `rigger.norca.io/Operation` with a log. A run follows
  it until it ends `Succeeded`, `Failed`, `Cancelled` or `Interrupted`. See [Rigger stacks API](/docs/api/rigger-stacks).

**Release**
: One install of a module, owned by its stack, with a revision per change. The unit of drift and of a heal. See
  [releases on the servers](/docs/rigger/releases).

**Platform workbook**
: A directory of plain object files (namespaces, quotas, node pools, policies, intentions, object kinds, jobs,
  Variables, CSI volumes, secrets, external services, objects, the scheduler and autopilot configuration, keys of
  the built-in Consul KV) and written stacks, applied as Rigger stacks. See [platform workbook](/docs/gitops/platform-workbook).

**Generated stack**
: A stack the deployer builds from a part of the workbook: `workbook-shared` from `shared/`, `workbook-ns-<ns>` from
  `namespaces/<ns>/`. Each has one release (`workbook-shared`, `workbook-<ns>`) and is applied atomic by default.

**Written stack**
: A Rigger stack written by hand below `stacks/<name>/`, sent as it is, with the modules of `modules/` it uses copied
  in.

**Manifest**
: `workbook.hcl` (or `workbook.yaml`): the name and format version of a workbook, its `stack_order`, `requires` and
  `layers`. It holds only what the files mean.

**Layer**
: A directory whose files a workbook takes below its own, such as the fleet that every region shares; a later layer
  wins per file, and `_ignore.hcl` leaves files out. See [layers](/docs/gitops/platform-workbook#layers-one-fleet-many-regions).

**Unchanged (not sent)**
: A stack the servers answer has not changed since their last apply: the run neither sends nor plans it, and it is in
  sync. `--full` sends every stack.

**Startup configuration**
: `norca-workbook.hcl`, outside the workbook: how the program reaches the cluster (regions, tokens, placement, proxies) and
  what it may do (`limits`, `values` settings), and the `watch` block. A commit can't widen it.

**Scoped token**
: A token of the startup configuration used only for the stacks it names, or only for plans (`for = ["plan"]`).

**Value forms**
: `!enc:`, `@path`, `!env:` and `!generate:` values in the secrets and written stacks of a workbook, resolved by the
  deployer (or, for `!generate:`, the servers) and sent only as sensitive variables.

**Binding status**
: What the controller knows of a binding between runs, kept in the Variable `gitops/<binding>/status` in the
  cluster. See [status and lifecycle](/docs/gitops/status-and-lifecycle).

**InSync, OutOfSync, Applying, Failed, Degraded, AwaitingApproval, Paused**
: The phases of a binding. `Degraded`: `max_failures` failed runs of one commit in a row; the commit is not retried.
  `AwaitingApproval`: the last apply ended at the [approval gate](/docs/job-specification/gate) of a job, and
  its deployments wait for an operator. `Paused` is a flag over the phase.

**Good commit**
: The last commit whose run succeeded (applied, in sync, or planned). Where `gitops rollback` goes back to.

**Held stack**
: A stack of a workbook binding that the run planned and left for a person's `workbook apply`: its plan changes a kind
  outside `auto_apply`, or the watcher's own job, or a stack before it was held.

**Guard**
: A check of a workbook run that blocks it before anything is applied: deletes without their flags, kinds outside
  the limits, too many changes.

**Drift**
: A difference between a release's live resources and its deployed revision. **Heal**: rolling a drifted release
  back to its deployed revision. See [drift and heal](/docs/gitops/drift-and-heal).

**Change window**
: `policy.window`: when a binding may apply. Outside it, runs only plan. **Freeze**: a file named `freeze` in the
  repository that makes every run only plan while a commit has it. See
  [change windows and freeze](/docs/gitops/change-windows-and-freeze).

**Placement**
: Where the tool runs relative to the cluster (`local`, `proxy`, `node`), which decides how it reaches the API. See
  [placement and proxies](/docs/gitops/placement-and-proxies).

**Break-glass path**
: A watcher or daemon outside the cluster it manages, which still runs when the cluster is down.

## FAQ

**Does the deployer keep any state on disk?**
: No. Repositories are read into memory; the binding status is a Variable in the cluster; releases and operations
  are on the servers. Only `placement.json`, a cache of connection probes, is in the user's cache directory.

**Can two daemons watch the same bindings?**
: Not both applying: they would both apply. A second one is safe when it is `plan-only`. High availability with a
  leader is the operator form of the controller, which is not available yet.

**When does a binding need signed commits?**
: When the servers evaluate stacks in their own process: a stack that exhausts the memory would end the leader,
  and running every push would put that within reach of everyone who can push; a signature limits that to the
  holders of the keys. So a binding that applies, or a `plan-only` binding that a webhook or the poll runs, needs
  a `verify` block there; one run only by hand does not. Servers that evaluate stacks in a process of their own
  lose only that process, so such a binding runs there without signatures: the run asks them
  ([unsigned stacks](/docs/gitops/stack-bindings#unsigned-stacks)). A signature still decides who may change the
  cluster. See [Security](/docs/gitops/security).

**Which branch does a binding follow?**
: Its `branch`, `ref` or tag; without any of them `main`, whatever the default branch of the repository is. A
  binding pinned by `ref` ignores pushes to other branches.

**What does a replayed or redelivered webhook do?**
: Nothing new. An event only triggers a run, and the run takes the head the branch or tag has on the Git host
  at that moment, never the commit named in the payload.

**What happens to a commit that is pushed while a run is under way?**
: It waits for the run and runs next; several pushes in the debounce window become one run of the latest.

**What if a webhook is lost?**
: The poll catches it up: every `poll_interval` the daemon compares the head of the branch with the last good
  commit.

**I changed a job by hand in an emergency. Will the daemon undo it?**
: A stack binding with `drift = "heal"` will, at the next drift check inside the change window. A workbook binding heals
  jobs only when `heal` names `job`. Pause the binding, or commit a `freeze` file, while the emergency lasts.

**How do I stop all applies right now?**
: `gitops pause <binding>` (or `workbook pause`) with a token of the cluster, or commit a `freeze` file without one.
  `gitops cancel` also stops a running operation.

**How do I go back to the previous commit?**
: `gitops rollback <binding>` applies the last good commit and pauses the binding until a new commit. Or revert the
  commit in Git, sign and push.

**Does deleting a file delete the object?**
: In a workbook, only with `--prune` (and `--prune-jobs` for jobs, `--prune-data` for Variables, CSI volumes, Consul KV keys and the secrets of a deleted namespace), or `policy.prune` for
  a binding. Secrets are never deleted. In a stack binding, a release the stack no longer has is uninstalled only
  with `policy.prune`.

**Can a workbook and a node plan both manage ACL policies?**
: Yes, but not the same policy: `--deploy-plan` (and the `workbook` stage of `apply`) refuses an object both claim.
  The plan's `security.acl.policies`, `namespaces` and `node_pools` are warned about: write them in the workbook.

**Why is the first workbook apply refused with "which exists and no release owns"?**
: The object was made outside a release: by hand, by an import, or by the node plan. The plan marks it
  `(takes over: no release)`. Apply once with `--adopt`: `workbook apply --adopt`, or `norca-deployer apply
  --adopt` for the `workbook` block of a node plan
  ([objects nobody owns](/docs/gitops/platform-workbook#objects-nobody-owns)).

**Can the watcher run inside the cluster it manages?**
: Yes, as a Norca job with its workload identity, and it never changes its own job. Keep one outside the cluster too,
  as the break-glass path. See [workbook watch as a Norca job](/docs/gitops/workbook-watch#as-a-norca-job).

**Does a run reach several regions?**
: No. A run of a workbook or a binding goes to one region, through that region's endpoint; several regions are several
  runs (or bindings). One binding with `${region}` in its `subpath` serves them all, a directory each
  ([one fleet, many regions](/docs/rigger/fleet)).

**Does `SIGHUP` work on Windows?**
: No. Restart the watcher there to apply a changed configuration.
