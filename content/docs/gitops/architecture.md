---
title: "How GitOps works"
linkTitle: "How it works"
weight: 1
description: "A run of a binding step by step: the repository read into memory, the signature checked, the stack packed with its sources and sent only when it changed, planned by the servers, the apply run as an operation and followed; what starts a run, how a run ends, and where the controller keeps its state."
---

GitOps in Norca has three parts: **the repository**, which holds the desired state; **the controller**
(`norca-deployer`), which fetches it and decides when to run; and **the servers**, which evaluate the
stack, compare it with the cluster and apply it. The controller never writes a job, a policy or a
Variable itself: everything goes through the [stacks API](/docs/api/rigger-stacks) of Rigger with the
controller's token, so admission, quotas and ACLs hold for every resource.

## Bindings and runs

A **binding** ties a directory of a Git repository to a place in the cluster:

- a **stack binding** names a directory with a `stack.hcl` (a [Rigger stack](/docs/rigger/writing-a-stack)),
  or a published stack of a registry, and the namespace and region the stack is sent to;
- a **workbook binding** names the root of a [platform workbook](/docs/gitops/platform-workbook) (the directory with
  `workbook.hcl`); each stack the workbook is built into has its own namespace.

A **run** is one pass of a binding: fetch, verify, plan and, when the plan has changes and the policy
allows it, apply. A run is started by `gitops run`, by `apply` of a deployment plan, or by the daemon
(`gitops daemon`, `workbook watch`) on a push, a poll, a request, the opening of a change window or a drift
to heal.

## A run of a stack binding

```mermaid
sequenceDiagram
    autonumber
    participant D as norca-deployer
    participant G as Git host
    participant S as Norca servers (leader)
    participant V as Variable gitops/binding/status
    D->>V: read the binding status
    Note over D,V: paused, Degraded or a failed commit before its retry: no run
    D->>V: phase Applying
    D->>G: fetch the directory into memory (archive API, else an in-memory clone)
    D->>D: check the PGP signature of the commit or tag (verify block)
    opt no verify block, and an apply or an unattended plan
        D->>S: GET /v1/rigger/info (once per run and region)
        S-->>D: evaluation mode process, else the run is refused
    end
    D->>S: PUT /v1/rigger/stack/plan with the files and values
    S-->>D: what an apply would do to each release
    alt nothing to do
        D->>V: InSync, good commit
    else plan-only, outside the change window, or frozen
        D->>V: OutOfSync, the plan is logged
    else changes to apply
        D->>S: PUT /v1/rigger/stack/apply
        S-->>D: operation name
        loop until the operation ends
            D->>S: read the log of the operation
        end
        S-->>D: Succeeded, Failed, Cancelled or Interrupted
        D->>V: InSync and applied commit, or Failed with the error
    end
```

1. **Fetch.** The directory of the binding (`subpath`) is read into memory, through the archive API of
   the provider or, failing that, with an in-memory clone; a clone after a failed archive API says why in
   the log. Nothing is written to disk. A binding with a `verify` block always clones, because an archive
   carries no signatures; that takes longer and more memory.
2. **Verify.** With a `verify` block, the commit (or the annotated tag) must be signed with one of its
   PGP keys. A failure stops the run. See [Security](/docs/gitops/security#signed-commits-and-tags).
   Without one, a run that applies or that nobody started by hand first asks the servers
   (`GET /v1/rigger/info`) whether they evaluate stacks in a process of their own, and stops when they do
   not ([unsigned stacks](/docs/gitops/stack-bindings#unsigned-stacks)).
3. **Pack and check.** The deployer packs the stack with every source it uses, as `norca rigger stack apply`
   packs it, and [asks the servers](/docs/api/rigger-stacks#check-which-stacks-changed)
   (`POST /v1/rigger/stack/check`) whether it changed since their last apply. A stack that did not is
   not sent: it is **in sync**, shown as `unchanged (not sent)`. **Only a token that may apply gets these
   answers**: with a token that may only read (a plan token), every stack is sent and planned.
4. **Plan.** The package goes to the servers with `PUT /v1/rigger/stack/plan`. The servers evaluate the
   stack, check every source it records against the registries they have synced, and answer what an
   apply would do to each release.
5. **Decide.** A plan with nothing to do means the stack is **in sync**: the run ends. A binding that only
   plans (`mode = "plan-only"`), a run outside the [change window](/docs/gitops/change-windows-and-freeze)
   and a commit with a `freeze` file end here too, with the plan logged.
6. **Apply.** Otherwise `PUT /v1/rigger/stack/apply` starts the apply. The servers run it as an
   **operation**, an object of the kind `rigger.norca.io/Operation`, on the leader. The run passes the
   log of the operation on and waits for its end.
7. **Record.** The outcome goes into the [binding status](/docs/gitops/status-and-lifecycle) in the
   cluster: the commit seen, applied and good, the operation, the error, the failures in a row.

### What is sent

- `stack.hcl` must be at the root of the `subpath`. **The package holds that directory, the stack's own
  modules and parts, and every module and part of a source its lock file pins** (a registry, Git, OCI),
  fetched by the deployer. The stack's own modules and parts may be outside the `subpath`
  (`source = "../../modules/db"`, a fleet layer `../../fleet`), anywhere in the repository: the run fetches
  the directories they are in at the commit of the stack. The servers fetch nothing for it, but they check
  each source against the registries they have synced (see
  [Rigger stacks of the deployer](/docs/deployer/rigger#modules-of-a-registry)).
- **The credentials of the binding go to its own origin only**: its token or password, `ca_cert_pem` and
  `insecure_skip_verify` for the sources with the scheme, host and port of the binding's repository, its SSH
  key for ssh sources on the same host and port. Any other source is read anonymously and verified against
  the CAs of the system, or with the credentials of the deployer's machine
  ([security](/docs/gitops/security#credentials-of-the-sources)).
- The sources stay in a cache between runs, so a run asks each repository only whether it changed. A run
  packs each stack once, for its plan, its apply and its status.
- Files and directories whose name starts with a dot (`.env`, `.rigger/`) are not sent.
- A stack directory can have **4096 files and 64 MiB** at most, and **16 MiB compressed**.
- The `rigger` block of the stack names its namespace and region. The `namespace` and `region` of the
  binding are where the request is sent, and must be the same: the servers refuse a stack of another
  namespace or region. A stack without a region is of the region of the servers it is sent to, so one stack
  serves every region (see [one repository for several regions](/docs/gitops/stack-bindings#one-repository-for-several-regions)).
- **Where a stack came from** is recorded by the servers: the operation has the repository (without
  credentials), the branch or tag, the commit and, when the signature was checked, who signed. The
  releases of the stack's own modules have the commit.

### How a run ends

| The operation ends | The run |
| --- | --- |
| `Succeeded` | succeeds |
| `Failed`, `Cancelled` | fails, with the error of the operation |
| `Interrupted` (the leader of the servers changed) | applies again at once, three operations at most; the releases already done come back unchanged, and count as changed by the run |

- **One operation of a stack runs at a time.** While another runs, the servers answer `409` and name it;
  the run waits, plans again every 5 seconds, and fails after 10 minutes.
- **A registry the servers never synced** fails the run at once: sync it (`norca rigger registry sync <name>`),
  or name it in `sync_registries` of the binding.
- **A read of the log that fails** is tried again after 2 seconds (a change of leader fails some); the
  tenth failed read in a row ends the run. Records below `INFO` are not passed on; the servers keep the full
  log (`norca rigger operation follow <name>`).
- **The wait for an operation has no time limit of its own.** Stopping the deployer leaves a running
  operation running; `gitops cancel <binding>` or `norca rigger operation cancel <name>` stops it before its
  next release.
- **A release that another stack owns**, or that another tool applied, **or an object that exists and no
  release owns**, is not taken over: the run fails and names it, with the servers' reason. The plan marks
  each take-over (`(takes over: no release)`). `gitops run --adopt` takes it over for one run, and its
  refusal names that flag; a binding never does it by itself.

## A run of a workbook binding

A workbook binding runs the same steps for a whole workbook. Between the fetch and the plans the deployer
**builds** the workbook into stacks and **checks** the whole of it; every stack is planned before any is
applied, and the stacks are applied one at a time, in the order of the workbook.

```mermaid
sequenceDiagram
    autonumber
    participant D as norca-deployer
    participant G as Git host
    participant S as Norca servers
    D->>G: fetch the workbook into memory
    D->>D: verify the commit, read workbook.hcl and the freeze file
    D->>D: build the stacks workbook-cluster, workbook-ns-ns and the written stacks
    D->>D: check the whole workbook: paths, kinds, values, limits
    D->>S: version preflight: agent and servers against requires
    loop every stack, in order
        D->>S: plan the stack (its scoped token, or the plan token)
        S-->>D: the changes of each release
    end
    D->>D: guards: prune flags, kinds, max_changes, auto_apply, the watcher's own job
    loop every stack that may be applied, in order
        D->>S: apply the stack
        S-->>D: operation ends
    end
    Note over D: a stack that is held holds every stack after it
```

- An invalid file, a version outside `requires` or a stack a guard blocks applies **nothing**, and the
  commit is not retried until a new one. Servers on mixed versions (an upgrade under way) are retried later.
- With `policy.auto_apply`, a stack whose plan changes a kind the policy does not name is **held** for a
  `workbook apply` by a person, and so is every stack after it. See [workbook bindings](/docs/gitops/workbook-watch#workbook-bindings-of-the-gitops-daemon).
- The commit goes into each operation and release, as for a stack binding.

## What starts a run

```mermaid
flowchart TD
    Push["Webhook: a push or a release"] --> Debounce["Debounce<br/>pushes within debounce_duration"]
    Poll["Poll: the head of the branch or tag<br/>every poll_interval"] --> Check
    Debounce --> Check{"Binding status:<br/>may it run?"}
    Sync["gitops sync / workbook sync"] --> Check
    Window["The change window opens"] --> Check
    Manual["gitops run, apply, workbook apply"] --> Run
    Check -- "paused" --> Skip["SKIPPED, logged"]
    Check -- "Degraded, or a failed commit<br/>before its retry" --> Skip
    Check -- "yes" --> Lock["One run per stack directory"]
    Lock --> Run["Run: fetch, verify, plan, apply"]
    Drift["Drift check every drift_interval"] --> Heal{"Heal allowed?"}
    Heal -- "yes" --> Rollback["Set the drifted releases back<br/>to their deployed revision"]
    Heal -- "no" --> Report["Record and report the drift"]
```

- **A poll** looks at the head of the branch or tag the way `git ls-remote` does, with the credentials of
  the binding. A head that is not the last good commit starts a run, as a push would; a lost webhook is
  caught up this way.
- **A webhook** is a trigger only: the run reads the head of the branch or tag the same way when it starts,
  never the commit of the payload, so a replayed old push changes nothing.
- **`gitops sync`** runs a `Degraded` binding too, and applies outside the change window: a person asked for
  it. It does not run a paused binding.
- `gitops run` and `apply` run the binding at once, without the daemon and without its status checks.

## Where the state is

This is the state of the daemon and the watcher. [The operator](/docs/gitops/operator) keeps the status of a
binding in the object of its `Binding` instead of the Variable.

| What | Where | Lost when the deployer stops? |
| --- | --- | --- |
| The desired state | The Git repository | No |
| The fetched files | Memory of the run | Yes, by design |
| Releases, revisions, operations and their logs | The servers (Rigger objects) | No |
| The binding status: phase, commits, failures, pause, drift, held stacks | The Variable `gitops/<binding>/status` in the binding's namespace (`default` for a workbook binding) | No |
| Pending image updates | The Variable `gitops/<binding>/image-updates` | No |
| The log of the daemon | Memory, `log_buffer_size` entries | Yes |
| Webhook events waiting in the debounce | Memory | Yes; the next poll catches them up |
| The probes of the placements | `placement.json` in the user's cache directory | A cache only |

Because the status is in the cluster, a restarted daemon, or one started on another machine, goes on where
the last one stopped and does not apply an unchanged commit again. Two daemons for the same bindings
would both apply: run one, unless the other is `plan-only`.

## Who does what

| | The controller (`norca-deployer`) | The servers (Rigger) |
| --- | --- | --- |
| Reads | The Git repository, with the binding's credentials | The files the controller sends; the registries they synced; imported bundles |
| Checks | The PGP signature of the commit or tag; the workbook's paths, kinds, values and guards | The stack, its lock file, the signatures of registry modules; ACLs, quotas and admission of every resource |
| Decides | When to run, whether the policy lets it apply, whether to heal | What changed, in which order to apply, what a release owns |
| Applies | Nothing by itself | Every resource, as an operation with a log |
| Keeps | The binding status, written to a Variable | Releases, revisions, operations |

See also the [lifecycle of Rigger](/docs/rigger/lifecycle) and the [releases on the servers](/docs/rigger/releases).
