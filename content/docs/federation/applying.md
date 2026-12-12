---
title: "Applying a package in a region"
linkTitle: "Applying in a region"
weight: 6
description: "How each region applies a configuration package on its own: the federation binding of the GitOps operator, a run step by step, the order of versions, the first apply and take-overs, regions that only plan, deletions that wait for a person, status and events."
---

> [!IMPORTANT]
> **Planned.** The binding of kind `federation`, the `federation` stack runs of the servers and the held
> deletions are not built yet. This page describes the agreed design; names and fields may still change
> before it is built.
>
> **Built today:** a [published](/docs/federation/packages#publishing-a-version) version reaches every
> region through its mirror, the `Federation` event announces it, and the package can be read there with
> `GET /v1/federation/package/<name>`. The deployer's [regional mode](/docs/federation/deployer-and-rigger#the-regional-mode)
> already makes each region's token for the binding. **Nothing applies the package in a region yet.**

Every region applies a configuration package **by itself, from its own copy**, when it sees a new
version. No component pushes a package into a region, and no region waits for another. The region's
[GitOps operator](/docs/gitops/operator), `norca-gitops`, does the work with a third kind of source, beside
a Git repository and a published stack: the **federation**.

## The federation binding

```hcl
kind      = "gitops.norca.io/Binding"
name      = "federation"
namespace = "norca-system"

spec {
  federation {
    trusted_keys = ["-----BEGIN PUBLIC KEY-----\n..."]   # PEM, cosign-format ECDSA P-256
    adopt        = false
  }

  tokens {
    default = "gitops/federation/token"
  }

  policy = {
    mode  = "apply"        # or plan-only
    prune = true
    drift = "heal"
  }
}
```

| Field | Meaning |
| --- | --- |
| `federation.trusted_keys` | The public keys a package must be signed with; a package without a valid signature of one of them is refused |
| `federation.adopt` | Whether the runs may take over a resource of the region that no release owns ([below](#the-first-apply-and-take-overs)) |
| `tokens.default` | The secret with the region's token the runs apply with. The deployer already makes that token in each region, a management token in the secret `norca-system/federation-binding`; the path the binding names is settled when the binding is built |
| `policy.mode` | `apply`: every new version is applied. `plan-only`: every new version is planned and waits for a person of the region ([below](#a-region-that-only-plans)) |
| `policy.drift` | `heal` sets a resource changed by hand back to the applied version |

**The token is regional.** Every region has its own binding, its own token secret and its own trusted
keys; nothing in the binding names another region.

## A run

```mermaid
sequenceDiagram
    autonumber
    participant B as Event stream (topic Federation)
    participant G as norca-gitops (leader)
    participant S as Servers of the region
    participant V as Binding status
    B-->>G: FederationPointerChanged {epoch, version, digest, object}
    G->>G: the pair greater than the last applied? else refuse
    G->>S: GET /v1/federation/package/#lt;object#gt;
    alt the object has not arrived yet (mirror lag)
        G->>V: waiting, mirror lag shown, not a failure
    end
    S-->>G: the archive from the region's own store
    G->>G: verify the digest and a signature by a trusted key
    G->>G: signed epoch.version equal to the pointer? else refuse
    G->>S: stack plan: Files, Values = regions/#lt;own#gt;.vars.hcl, federation = true
    S->>S: check the kinds and fields again, own region, no take-over without adopt
    S-->>G: the plan
    alt plan-only, or the first run of the binding
        G->>V: Planned
    else apply
        G->>S: stack apply (federation = true)
        S-->>G: operation, followed to its end
        G->>V: InSync at e#lt;epoch#gt;.v#lt;version#gt;, held deletions listed
    end
```

1. **Watch.** The operator follows the `Federation` topic of its region's
   [event stream](/docs/features/event-stream). A new pointer starts a run at once. It also reads the
   pointer again every 5 minutes, in case an event was missed.
2. **Order.** The pointer's pair `(epoch, version)` must be greater than the last applied pair. A pair
   that is not is refused, so an old pointer, for example of an origin that came back after a move, is
   never applied.
3. **Fetch.** The archive is read from the region's **own** store through `GET
   /v1/federation/package/<name>`. A pointer may arrive before its object, because they travel in two
   streams. A missing object is **transient**: the run waits and shows the mirror lag in its status,
   and the wait does not count as a failure.
4. **Verify.** The digest of the archive must match the pointer, a trusted key must have signed it, and
   the signed epoch and version must equal the pointer's. A cosign-verified run counts as signed for the
   operator's checks of unsigned stacks.
5. **Plan and apply.** The stack goes to the servers as files, like a stack of a Git binding, with the
   region's file `regions/<region>.vars.hcl` as its values and the flag `federation = true`. A run with the
   flag has no region in its files: the servers take their own. They check the kinds and fields at the
   plan render and again at the apply render.
6. **Record.** The revision of the binding is `e<epoch>.v<version>-<digest prefix>`. The servers record the
   last applied pair, and the [pruning](/docs/federation/architecture#retention-and-storage) never deletes
   that object, because healing a drift needs it.

**Refusals.** A bad signature, a pair not greater than the last applied, a remote source, or a refused
kind or field put the binding in `Failed` with the reason. **Nothing of that version is applied**, and the
region keeps the last good version.

**High availability.** As for every binding of the operator: several instances, a lease with
check-and-set, and the leader checked before every side effect. A new leader runs again a run that was
`Applying`.

## The first apply and take-overs

A release that writes a resource another release owns fails with a conflict, and a resource of a tenant
always fails ([ownership](/docs/rigger/releases#ownership)). An existing resource that **no** release owns
would normally be updated and become the release's. For a federation that joins regions which already
have configuration, that would take their hand-made namespaces, policies and quotas silently. So:

- with `federation = true` the servers **refuse to take over** a resource no release owns, unless the
  binding sets `adopt = true`;
- **the first run of a new binding is always a plan.** Its result lists what would be taken over, and
  an operator of the region either applies it with `adopt` or removes the conflict.

The releases belong to **one stack named `federation`** in the namespace `norca-system`.

## A region that only plans

`policy.mode = "plan-only"` makes the binding plan each new version and stop at `Planned`. An operator of
that region applies it with:

```shell
norca-gitops sync -object federation
```

**It does not wait for, or start, any other region.** Planning only is a choice of the region, never an
order between regions.

## Deletions that stop work

Some changes would stop work in a region:

- dropping a node pool or a namespace;
- dropping an object whose deletion destroys: a `NodeGroup` drains its nodes, a `CertificateIssuer` stops
  issuing, a `NodeProvider` takes its groups with it;
- lowering the bounds of a `NodeGroup` below its current size.

**A version is applied without those changes.** The release keeps such a resource in its status with the
mark `held` instead of deleting or disowning it, the plan shows it as held (not as drift), and the binding
reports it as needing a person. The rest of the version is applied. A person of the region finishes the
deletion with:

```shell
norca-gitops sync -object federation -prune-guarded
```

```mermaid
flowchart TD
    V["New version"] --> P["Plan in the region"]
    P --> Q{"Does a change stop work?<br/>node pool, namespace, NodeGroup,<br/>CertificateIssuer, NodeProvider"}
    Q -->|no| A["Applied with the version"]
    Q -->|yes| H["Held: kept and marked held<br/>in the release status"]
    H --> R["Binding reports: needs a person"]
    R --> S["norca-gitops sync -object federation -prune-guarded"]
    S --> D["Deleted in this region"]
```

**Namespace and node pool deletes decide locally.** A region checks its own jobs and nodes before it
deletes one of its namespaces or node pools; it does not ask other regions.

## Status and events

The binding status is the operator's status of the Binding, as for every binding, with the events of its
runs in its region. **Nothing about the result is published to other regions.** To see whether region
`us` applied a version, read that region:

```shell
norca-gitops status -object federation           # in the region
norca-federation status -region us               # from anywhere, with a token of us
```

Today `norca-federation status -region us` prints the pointer that `us` holds; the binding status joins
it with the binding.

No component collects the results of several regions, and no decision is taken from them (the
[third boundary](/docs/federation/boundaries)).
