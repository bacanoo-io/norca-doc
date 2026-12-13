---
title: "Applying a package in a region"
linkTitle: "Applying in a region"
weight: 6
description: "How each region applies a configuration package on its own: the federation binding of the GitOps operator, a run step by step, the order of versions, the first apply and take-overs, regions that only plan, deletions that wait for a person, status and events."
---

Every region applies a configuration package **by itself, from its own copy**, when it sees a new
version. No component pushes a package into a region, and no region waits for another. The region's
[GitOps operator](/docs/gitops/operator), `norca-gitops`, does the work with a third kind of source, beside
a Git repository and a published stack: the **federation**. The servers of the region apply the stack as a
**federation run**, which checks the package again and keeps what would stop work for a person.

## The federation binding

The configuration binding of a region is the Binding `federation` in the namespace `norca-system`. The
deployer's [regional mode](/docs/federation/deployer-and-rigger#the-regional-mode) writes it when the plan
names `federation.trusted_keys`; it can also be written by hand:

```hcl
kind      = "gitops.norca.io/Binding"
name      = "federation"
namespace = "norca-system"

spec {
  federation {
    trusted_keys = ["-----BEGIN PUBLIC KEY-----\n...\n-----END PUBLIC KEY-----\n"]   # PEM, cosign-format ECDSA P-256
    adopt        = false
  }

  tokens {
    default = "gitops/federation/token"
  }

  policy = {
    mode  = "apply"        # or "plan-only"
    prune = true
  }
}
```

| Field | Meaning |
| --- | --- |
| `federation.trusted_keys` | The PEM public keys a package must be signed with, at least one. A package without a valid signature of one of them is refused; a key that does not parse refuses the Binding |
| `federation.adopt` | Whether the runs may take over resources of the region that no release owns ([below](#the-first-apply-and-take-overs)) |
| `tokens.default` | **Required.** The secret with the token the runs apply with. The deployer makes a management token and keeps it in the secret `norca-system/gitops/federation/token`, item `token` |
| `policy.mode` | `apply`: every package after the first applied one applies by itself. `plan-only`: every package stops at its plan and waits for a person of the region ([below](#a-region-that-only-plans)) |
| `policy.prune` | `true` (the deployer writes it): a package that drops a module removes its release, while what stops work stays held ([below](#deletions-that-stop-work)) |
| `prune_guarded_request` | A new value runs the Binding once with prune-guarded, for the package whose plan the status shows; the CLI sets it ([below](#deletions-that-stop-work)) |

The other keys of `policy` (`poll_interval`, `drift`, `max_failures`, ...) and `sync_request` work as for
every [Binding](/docs/gitops/operator#a-binding).

**What the operator refuses in a federation Binding:**

- any other name or namespace than `norca-system/federation`, and a second source;
- a `region`, even the local one: the package applies in the region of the servers, and the operator fills
  in no region for this Binding;
- `values`, `values_secret` and `key_secret`: the package brings the values file of each region;
- a Binding without `tokens.default` or without a trusted key.

**The token is regional.** Every region has its own Binding, its own token secret and its own trusted
keys; nothing in the Binding names another region.

> [!IMPORTANT]
> **Reading the secrets of the namespace `norca-system` is full management of the region.** The secret
> `norca-system/gitops/federation/token` holds a management token, because a release writes namespaces
> and ACL objects only with one. Grant secret read on `norca-system` to no one who should not have
> management.

## A run

```mermaid
sequenceDiagram
    autonumber
    participant B as Event stream (topic Federation)
    participant G as norca-gitops (leader)
    participant S as Servers of the region
    participant V as Binding status
    B-->>G: FederationPointerChanged or FederationOriginPromoted
    G->>S: GET /v1/federation/current (the poll)
    G->>G: the pair of the pointer above the applied pair? else refuse
    alt the package applied already, under an epoch a promotion raised
        G->>V: InSync: the new revision recorded, nothing read or applied
    else another package
        G->>S: GET /v1/federation/package/#lt;object#gt;
        opt the object or the lineage has not arrived yet
            G->>V: Failed, counted in waits: run again after the back-off
        end
        S-->>G: the envelope from the region's own store
        G->>G: a trusted key signed the digest for the pair of the object and the lineage, and the stack has that digest
        G->>S: stack plan: Files, Values = regions/#lt;own#gt;.vars.hcl, Federation = true
        S->>S: the stack federation of norca-system, the own region, the kinds and fields, take-overs and holds
        S-->>G: the plan
        alt the first package, plan-only, published below the applied one, or of another lineage
            G->>V: OutOfSync: what the apply would take over and hold
        else apply
            G->>S: stack apply (Federation, FederationObject, Prune)
            S-->>G: the operation, followed to its end
            G->>V: InSync at e#lt;epoch#gt;.v#lt;version#gt;-#lt;digest#gt;, held resources listed
        end
    end
```

1. **Watch.** The operator **polls the pointer** of its region at the Binding's `policy.poll_interval`.
   It also polls at once when the servers publish `FederationPointerChanged` or `FederationOriginPromoted`
   on the `Federation` topic of the region's [event stream](/docs/features/event-stream), so a new package
   does not wait for the interval. The events need the `federation` read of the operator's ACL policy,
   which the module `norca/norca-gitops` grants when its release serves `*` or `norca-system`; the poll
   stays as the floor and finds what an event missed.
2. **Order.** The pair `(epoch, version)` of the pointer must be above the pair the Binding applied. **A
   pointer of a lower pair, and another package of the applied pair, are refused.** The applied package
   itself may run again.
3. **A raised epoch.** A [promotion](/docs/federation/origin#moving-the-origin) writes the pointer again at
   a higher epoch over the same package (pointer `3.5` over the object `1.5-<digest>`). When the region
   applied that package already (the same object, `<epoch>.<version>-<digest>` as it was published, kept
   in the status as `lastAppliedObject`), the run records the new revision and **reads, verifies and
   applies nothing**: the package was verified when it was applied, and the region may not hold it yet. A
   status without `lastAppliedObject` compares the whole digest (`lastAppliedDigest`) and the version,
   and one without either applies the package again.
4. **Fetch.** The envelope is read from the region's **own** store through `GET
   /v1/federation/package/<name>`. A pointer may arrive before its object, because they travel in two
   streams, most of all after a move of the origin, when every region makes its mirrors again: the run
   [waits for the package](#a-package-that-has-not-arrived).
5. **Verify.** Before anything is sent, a signature by one of the `trusted_keys` must sign the digest of the
   pointer for the pair the package was published as (the pair of its object) **and for the
   [lineage](/docs/federation/origin#the-lineage-of-the-configuration) of the configuration** the servers
   of the region report, and the stack of the envelope must have that digest. What the servers report is
   not signed, the statement of the package is: a package signed in another configuration, or by a
   statement without a lineage, is refused (`no signature by a trusted key signs the digest ... for the
   version 1.2 of the lineage ...`). A package that fails either check is not applied, and the run fails
   with the reason.
6. **Older, or of another lineage.** A package that was published below the applied one, or in a
   configuration of another lineage, is verified and then
   [only planned](#a-package-the-region-does-not-apply-by-itself).
7. **Plan and apply.** The stack goes to the servers as files, like a stack of a Git binding, with the
   region's file `regions/<region>.vars.hcl` as its values (no values when the package has none for the
   region), as a [federation run](#what-the-servers-check). The servers plan it and, unless the run only
   plans, apply it as an operation that the operator follows to its end.
8. **Record.** The revision of the Binding is `e<epoch>.v<version>-<the first 12 hex digits of the
   digest>`, for example `e1.v4-3f9a0c21b7d4`, in `lastAppliedCommit`; `lastAppliedObject` is the object
   of the package and `lastAppliedLineage` its lineage. The operation records the package object it
   applied, and the [pruning](/docs/federation/architecture#retention-and-storage) keeps that object,
   because healing a drift applies it again.

**Refusals.** A bad signature, a signature for another lineage, a pointer whose pair is not above the
applied one, a refused kind or field, or a take-over without `adopt` put the Binding in `Failed` with the
reason. **Nothing of that version is applied**, and the region keeps the last good version.

### A package that has not arrived

While the servers of the region answer that they do not hold the package (`404`), or cannot be reached or
cannot use their streams (a timeout, `5xx`), the run is `Failed` with that error in `lastError` and is
retried with the back-off of a failed run (1 minute, doubling, at most 30).

- **These waits are counted in `waits`, not in `consecutiveFailures`.** They never make the Binding
  `Degraded`, whatever `max_failures` says, and the package applies at the first retry after it arrived.
- The count and the time of the first wait (`waitSince`) are in the message of `Ready`, in the `Waiting:`
  row of `gitops status` and in the `Waiting:` line of `norca-federation status`, for example
  `Waiting: 6 runs waited for the package since 2026-12-13T10:00:00Z`. A package that never arrives is
  no error of its own: look at the mirror of the region when the count grows
  ([health checks](/docs/federation/operations#health-checks)).
- **A run waits in the same way while the servers report a pointer and no lineage** of their
  configuration (the key `lineage` holds another value, which the origin writes again by itself):
  `lastError` says that the lineage is not there yet, and the package is not fetched before it is.
- A read the servers refuse (`403`, `400`) or answer without a package is a failure as any other: it
  counts in `consecutiveFailures`.

### A package the region does not apply by itself

**The pair of the pointer is not signed.** The signed pair is the one the package was published as, the
pair in the name of its object, and the signed lineage is the configuration it was published in. A run
checks both against the applied package (`lastAppliedObject`, `lastAppliedLineage`), and in two cases it
verifies the package and **only plans it**, under the mode `apply` too:

| Case | Example | What to do |
| --- | --- | --- |
| **Published below the applied one.** A pointer of a higher pair names a package that was published as a pair that is not above the pair the applied package was published as | The region applied `1.9`, and the pointer `2.3` names the object `1.3-<digest>`: the mirror of a new origin was behind when it was promoted. Applying it would set the region back and, with `policy.prune`, remove what the later packages made | **Publish the missing versions again at the new origin**, which gives them pairs above every applied one |
| **Of another lineage.** The configuration of the federation was made again (its streams were deleted and the origin made them fresh): it has a new lineage, and the pairs of the two configurations do not order their packages | The region applied `1.5` of the old configuration, and the pointer names `1.1` of the new one | Check that the configuration was made again on purpose and that its package is the one the region should run |

The Binding is `OutOfSync` (or `InSync` when the plan changes nothing), `lastAppliedCommit` stays, and
`older` in the status, the `Ready` condition and the `Older:` row of `gitops status` and of
`norca-federation status` say why, for example:

```text
the package of the pointer 2.3 (e2.v3-3f9a0c21b7d4) was published as 1.3, which is not above 1.9, the pair the applied package (e1.v9-8be41f07c2a9) was published as
```

To apply such a package all the same (the region is meant to go back, or the new configuration is the
right one), a person of the region syncs, **after the status showed it**:

```shell
norca-deployer gitops sync --object norca-system/federation
```

- The sync applies the package, and its object and lineage become the applied ones.
- **A sync or prune-guarded request made before the status showed the package does not apply it**, also
  when it is still pending then, and neither does `--prune-guarded` alone.
- A status without `lastAppliedLineage` (written by an older operator) names no lineage of the applied
  package, so a run can't tell whether the configuration was made again: every package but the applied
  one itself is verified and only planned, and the same sync applies it and records its lineage. A status
  without `lastAppliedObject` compares the pair of the applied revision.
- A run that only plans never records a lineage.

**High availability.** As for every Binding of the operator: several instances, a lease with
check-and-set, and the leader checked before every side effect
([the operator](/docs/gitops/operator)).

## What the servers check

A stack request with `Federation = true` is a **federation run**. The servers refuse it with `400`:

- on servers without the `federation` block (`this region is in no federation`);
- in another namespace than `norca-system`, and for another stack than `federation`;
- for a published stack (`Source`): a federation run takes a stack sent as files only, and a region
  fetches nothing when it applies a package;
- for a stack that is not at the root of its files, and, when the run names a package object, for a stack
  whose digest is not the digest in the name of that object
  (`the stack sent, of the digest ..., is not the stack of the federation object "..."`);
- for a stack that names a region (`rigger.region`): **a federation stack names no region**, and the
  servers evaluate it in their own region, so `rigger.region` is the region that applies it;
- when its plan, or the plan made again at the start of the apply, renders anything a
  [package may not hold](/docs/federation/packages#what-a-package-may-hold), with the `allowed_kinds` of
  the region's own block.

Every release request of the run carries `Federation`, its plan included, so the plan shows what the apply
would take over and hold. See the [stack request](/docs/api/rigger-stacks#the-request) and the
[release API](/docs/api/releases#install-or-upgrade-release).

## The first apply and take-overs

A release that writes a resource another release owns fails with a conflict, and a resource of a tenant
always fails ([ownership](/docs/rigger/releases#ownership)). An existing resource that **no** release owns
would normally be updated and become the release's. For a federation that joins regions which already
have configuration, that would take their hand-made namespaces, policies and quotas silently. So:

- **a federation run takes over a resource that no release and no tenant owns only with `adopt`.** The plan
  names such resources (`takes over: resources no release owns: namespace/team`), and an apply without
  `adopt` fails with them and names `federation.adopt` of the Binding;
- **the first package of a Binding is only planned**, under the mode `apply` too. The Binding is
  `OutOfSync`, and its status names what the apply would take over (`takesOver`, for example
  `norca-system/base: an apply takes over resources no release owns: namespace/team`) and what it would
  hold (`held`). The `Ready` condition repeats it.

Review the plan, then apply the first package in the region, with a token of that region:

```shell
norca-deployer gitops sync --object norca-system/federation
```

To take the listed resources over, set `adopt = true` in the `federation` block of the Binding before the
sync (or `federation.adopt = true` in the deployer plan, then `apply`); otherwise remove them first.
**After the first apply each new package applies by itself.**

> [!NOTE]
> **A run that may apply and finds nothing to do makes its package the applied one.** When the plan of the
> package changes nothing, or only what the run holds, no apply is sent and the Binding is `InSync`; the
> region is as that package makes it, so `lastAppliedCommit`, `lastAppliedDigest` and `lastAppliedObject`
> name it and the next packages are compared with it. A sync of the first package that finds nothing to
> change counts so too, and the next package applies by itself. A run that only plans records nothing. A
> Binding written with a `sync_request` applies its first package at once: the request is a person's, as
> a sync is.

**A sync is for the pointer the status showed when it was asked** (`lastSeenCommit` then; with no pointer
seen yet, the first pointer a poll or a run reads after it). When the pointer names another package
before the sync was served, the run of that package goes on as the policy says, and the sync ends without
what it asked for ([requests](#requests-stay-pending-until-a-run-ended-them)).

The releases belong to **one stack named `federation`** in the namespace `norca-system`.

## A region that only plans

`policy.mode = "plan-only"` (`federation.apply_mode = "plan-only"` in the deployer plan) makes the Binding
plan each new package and stop at `OutOfSync`. An operator of that region applies the package of the
pointer with:

```shell
norca-deployer gitops sync --object norca-system/federation
```

**It does not wait for, or start, any other region.** Planning only is a choice of the region, never an
order between regions.

## Deletions that stop work

Some changes would stop work in a region. **A federation run holds them**; the reason is in brackets:

- deleting a node pool (`node pool`) or a namespace (`namespace`), and the quota a held namespace names;
- deleting an object whose deletion stops work (`deleting it stops work`): one whose deletion destroys
  (a `NodeGroup` its nodes, a `Tenant` its resources, a `Certificate` or a `CertificateIssuer` their
  certificates), one that takes such a dependent with it, one that running jobs depend on, and a
  `NodeProvider` that a `NodeGroup` names;
- changing a `NodeGroup` so that its `max` falls below its current size or its `min` rises above it, in
  its spec or in a window of its `schedule` (`lowers the bounds of the NodeGroup below its size`);
- setting the `replicas` of a `NodeGroup` below its current size
  (`lowers the replicas of the NodeGroup below its size`);
- setting `enabled = false` on a `NodeGroup` that is on, whatever its size (`switches the NodeGroup off`).

A field of a `NodeGroup` the package leaves as it is holds nothing, and a group that reports no size yet
holds only the switch-off.

**A version is applied without those changes.** The resource stays as it is, the release keeps it in its
status marked `held` with the reason, the plan shows the change as held, and a warning says so. The rest of
the version is applied:

- a release whose module the package drops is not uninstalled while it holds resources: it keeps only
  what it holds. **The servers decide each deletion when they make it**, so the holds of an apply can
  differ from those its plan showed;
- a resource that was written while the run deleted it stays the release's, held with the reason
  `changed while the run deleted it`. No plan shows this hold; the next run deletes the resource as it is
  then;
- a resource a release holds is no drift of the release, also when it is changed by hand or gone;
- a release that holds resources and has nothing else to change makes **no new revision** on the next runs;
- the Binding is `InSync` and lists what is held in its status, `held`, one entry per resource
  (`<kind>/<namespace>/<name>: <reason>`, `<kind>/<name>: <reason>` for a node pool or a namespace), and
  the `Ready` condition names them.

When the work has moved, a person of the region makes the changes:

```shell
norca-deployer gitops sync --object norca-system/federation --prune-guarded
```

```mermaid
flowchart TD
    V["New version"] --> P["Plan in the region"]
    P --> Q{"Does a change stop work?<br/>node pool, namespace, an object whose<br/>deletion stops work, NodeGroup bounds"}
    Q -->|no| A["Applied with the version"]
    Q -->|yes| H["Held: kept and marked held<br/>in the release status"]
    H --> R["Binding status: held"]
    R --> S["norca-deployer gitops sync<br/>--object norca-system/federation --prune-guarded"]
    S --> D["Deleted or changed in this region"]
```

- The command gives the Binding a new `prune_guarded_request`, and the operator runs it **once** with
  prune-guarded: the servers delete and change what the releases held, and `held` empties. The next runs
  hold again.
- Only the Binding `norca-system/federation` takes `--prune-guarded`; another Binding is refused and
  nothing is written.
- **The request is for the package whose plan the status shows.** A run that plans a package writes what
  it holds into `held` and the package into `plannedObject`, the object `<epoch>.<version>-<digest>` it
  was published as (the `Planned:` row of `gitops status` and of `norca-federation status`). The request
  is taken for that object (`pruneGuardedRequestObject`), and a run prunes what is held only when the
  package of the pointer it reads is exactly that object. A promotion, the same object under a higher
  epoch, is the same package.
- **While the status shows no plan of the package of the pointer** (a new Binding, or a pointer whose
  package no run has planned yet) the request ends as it is taken, without a run and without a prune.
  When the pointer names another package by the time the run reads it, the run is an ordinary one, prunes
  nothing, and the request ends. In both cases `requestEnded` says to ask again after the plan.
- A Binding that is `InSync` with its pointer runs nothing by itself. When its status has `held` and no
  `plannedObject` (after a `gitops destroy --object`, for example), `norca-deployer gitops sync --object
  norca-system/federation` plans the package and records `plannedObject`, and the request asked after it
  prunes.

### Requests stay pending until a run ended them

A sync or prune-guarded request is recorded in the status as pending (`syncRequestPending`,
`pruneGuardedRequestPending`) before a run starts for it, and **every run of the Binding carries what is
pending**: the retry of a run that failed and is retried (the package has not reached the region yet, the
servers could not be reached), the run of a new leader, the run of a restarted operator. So the retry
still applies the first package and still makes the held changes.

- A request is **served** (`syncRequestServed`, `pruneGuardedRequestServed`) when a run succeeded, and
  also when a run failed and is not retried (a refused package, a plan the servers refuse, a Binding that
  became `Degraded`): fix the cause and ask again.
- **A paused Binding takes a request without running, and a pause ends the pending ones:** ask again after
  `resume`.
- **A request you take back is dropped.** Removing `sync_request` or `prune_guarded_request` from the spec,
  or setting it back to the served value, while it is pending drops it from the status: it is not served,
  and the later runs do not carry it. A run that already started with it is not stopped.
- **`requestEnded` says why a request ended without what it asked for**, in the status, in the message of
  `Ready` and in the `Request:` row of `gitops status` and of `norca-federation status`, until the next
  request or until a run without a request ends `InSync`.

### Destroying the stack of the binding

`norca-deployer gitops destroy --object norca-system/federation` uninstalls the releases of the stack
`federation` as a **federation destroy** of the servers' region: the servers keep the resources whose
deletion stops work and the releases that hold them, the command lists them (`- node-pool/batch: node
pool`) and writes them to `held`. With `--prune-guarded` the servers remove those too. The command pauses
the Binding first; see [the operator's commands](/docs/gitops/operator#destroy) for its steps.

**Namespace and node pool deletes decide locally.** On servers with the `federation` block, the delete of a
namespace or a node pool is served by the region it is addressed to and checks only that region's jobs
(and, for a node pool, its nodes). It asks no other region: a namespace or a pool still in use in another
region is that region's to keep.

## Status and events

The Binding status is the operator's status of the Binding, as for every Binding, with the events of its
runs in its region. Beside the common fields it has:

| Field | Meaning |
| --- | --- |
| `lastAppliedDigest`, `lastAppliedObject`, `lastAppliedLineage` | The applied package: its whole digest, its object `<epoch>.<version>-<digest>` as it was published and signed, and the lineage of the configuration it was published in |
| `held` | The resources the runs hold, `<kind>/<namespace>/<name>: <reason>`. After a run that only planned, the holds the apply of the plan would make; after a run that applied, what the servers held when they applied |
| `takesOver` | What a plan that was not applied would take over |
| `plannedObject` | The object of the package `held` and `takesOver` are of: the package the last run that planned was for |
| `older`, `olderCommit` | Why the last run only planned the package of the pointer ([above](#a-package-the-region-does-not-apply-by-itself)), and the revision of that package |
| `waits`, `waitSince` | The runs in a row that waited for the package of the pointer or for the lineage, and when the first of them ran ([above](#a-package-that-has-not-arrived)) |
| `syncRequestPending`, `pruneGuardedRequestPending` | The requests no run has ended yet |
| `syncRequestServed`, `pruneGuardedRequestServed` | The last requests a run ended |
| `syncRequestCommit` | The revision the pending sync was asked for |
| `syncRequestOlderCommit` | The package of `older` the status showed when the pending sync was taken: only such a sync applies it |
| `pruneGuardedRequestObject` | The package the pending prune-guarded request is for: `plannedObject` when it was taken |
| `requestEnded` | Why the last request ended without what it asked for |

**Nothing about the result is published to other regions.** To see whether region `us` applied a version,
read that region, with a token of `us`:

```shell
norca-deployer gitops status --object norca-system/federation    # Held:, Takeover:, Waiting:, Older:, Request: and Planned: rows
norca-federation status -region us
```

`norca-federation status` prints the pointer the region holds and its configuration binding: `Binding:`
(its phase, or `not written yet`), `Applied:` (the revision it applied last), `Error:`, `Waiting:`,
`Older:`, `Request:`, `Planned:` and one `Held:` line per held resource. A Binding the token may not read
is one `Binding:` line that says why, and does not fail the command
([output](/docs/federation/packages#output)).

No component collects the results of several regions, and no decision is taken from them (the
[third boundary](/docs/federation/boundaries)).
