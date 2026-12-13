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
| `prune_guarded_request` | A new value runs the Binding once with prune-guarded; the CLI sets it ([below](#deletions-that-stop-work)) |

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
    G->>S: GET /v1/federation/package/#lt;object#gt;
    opt the object has not arrived yet (mirror lag)
        G->>V: Failed, retryable: run again after the back-off
    end
    S-->>G: the envelope from the region's own store
    G->>G: a trusted key signed the digest for the pair of the object, and the stack has that digest
    alt the package applied already, under an epoch a promotion raised
        G->>V: InSync: the new revision recorded, nothing applied
    else another package
        G->>S: stack plan: Files, Values = regions/#lt;own#gt;.vars.hcl, Federation = true
        S->>S: the stack federation of norca-system, the own region, the kinds and fields, take-overs and holds
        S-->>G: the plan
        alt the first package, or plan-only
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
   lower pair, and another package of the applied pair, are refused**, so a region never goes back to an
   older package. The applied package itself may run again.
3. **Fetch.** The envelope is read from the region's **own** store through `GET
   /v1/federation/package/<name>`. A pointer may arrive before its object, because they travel in two
   streams: a read that fails is **retryable**, and the run is tried again after its back-off.
4. **Verify.** Before anything is sent, a signature by one of the `trusted_keys` must sign the digest of the
   pointer for the pair the package was published as (the pair of its object), and the stack of the
   envelope must have that digest. A package that fails either check is not applied, and the run fails with
   the reason.
5. **A raised epoch.** A [promotion](/docs/federation/origin#moving-the-origin) writes the pointer again at
   a higher epoch over the same package (pointer `3.5` over the object `1.5-<digest>`). When the region
   applied that package already (the same whole digest and version, kept in the status as
   `lastAppliedDigest`), the run records the new revision and **applies nothing**.
6. **Plan and apply.** The stack goes to the servers as files, like a stack of a Git binding, with the
   region's file `regions/<region>.vars.hcl` as its values (no values when the package has none for the
   region), as a [federation run](#what-the-servers-check). The servers plan it and, unless the run only
   plans, apply it as an operation that the operator follows to its end.
7. **Record.** The revision of the Binding is `e<epoch>.v<version>-<the first 12 hex digits of the
   digest>`, for example `e1.v4-3f9a0c21b7d4`, in `lastAppliedCommit`. The operation records the package
   object it applied, and the [pruning](/docs/federation/architecture#retention-and-storage) keeps that
   object, because healing a drift applies it again.

**Refusals.** A bad signature, a pair not above the applied one, a refused kind or field, or a take-over
without `adopt` put the Binding in `Failed` with the reason. **Nothing of that version is applied**, and the
region keeps the last good version.

**High availability.** As for every Binding of the operator: several instances, a lease with
check-and-set, and the leader checked before every side effect
([the operator](/docs/gitops/operator)).

## What the servers check

A stack request with `Federation = true` is a **federation run**. The servers refuse it with `400`:

- on servers without the `federation` block (`this region is in no federation`);
- in another namespace than `norca-system`, and for another stack than `federation`;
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
> A sync whose package plans no change is `InSync` but is no apply: `lastAppliedCommit` stays, so the next
> package is again only planned and needs a sync too. A Binding written with a `sync_request` applies its
> first package at once: the request is a person's, as a sync is.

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
- changing a `NodeGroup` so that its `max` falls below its current size or its `min` rises above it
  (`lowers the bounds of the NodeGroup below its size`).

**A version is applied without those changes.** The resource stays as it is, the release keeps it in its
status marked `held` with the reason, the plan shows the change as held, and a warning says so. The rest of
the version is applied:

- a release whose module the package drops is not uninstalled while it holds resources: it keeps only
  what it holds;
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
- The run records the request as served (`pruneGuardedRequestServed`) when it starts, so an operator that
  stops before the run leaves it to the next one. A run that cannot write the record goes on without
  prune-guarded and leaves the request to a later run.
- **A run that fails does not keep the request, and a paused Binding takes it without running:** ask
  again.

**Namespace and node pool deletes decide locally.** On servers with the `federation` block, the delete of a
namespace or a node pool is served by the region it is addressed to and checks only that region's jobs
(and, for a node pool, its nodes). It asks no other region: a namespace or a pool still in use in another
region is that region's to keep.

## Status and events

The Binding status is the operator's status of the Binding, as for every Binding, with the events of its
runs in its region. Beside the common fields it has `held`, `takesOver`, `lastAppliedDigest` and
`pruneGuardedRequestServed`. **Nothing about the result is published to other regions.** To see whether
region `us` applied a version, read that region, with a token of `us`:

```shell
norca-deployer gitops status --object norca-system/federation    # Held: and Takeover: rows
norca-federation status -region us
```

`norca-federation status` prints the pointer the region holds and its configuration binding: `Binding:`
(its phase, or `not written yet`), `Applied:` (the revision it applied last), `Error:` and one `Held:` line
per held resource. A Binding the token may not read is one `Binding:` line that says why, and does not fail
the command ([output](/docs/federation/packages#output)).

No component collects the results of several regions, and no decision is taken from them (the
[third boundary](/docs/federation/boundaries)).
