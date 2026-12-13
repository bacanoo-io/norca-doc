---
title: "Boundaries of a federation"
linkTitle: "Boundaries"
weight: 4
description: "The five rules every part of a federation keeps: data and never workload, no order between regions, results that stay in their region, advice only, and job state that does not cross regions. How each is enforced, what crosses regions besides the bus, what the regions give up, and the known limits."
---

A federation keeps **five rules**. A change that breaks one is out of scope, whatever it would add.

| # | Rule | Enforced by |
| --- | --- | --- |
| 1 | **A package carries data, never workload** | The origin's servers check the kinds and fields of a package for every region when it is published; each region checks again at plan and at apply, and holds changes that stop work for a person |
| 2 | **No order between regions** | Every region's binding reacts to its own copy; no component lists regions in a sequence or holds a version back |
| 3 | **The result of an apply stays in its region** | The binding status is a regional object; nothing is published to the federation account about a result |
| 4 | **Advice only** | `place` and `propose` write lists and files; they submit nothing and read no job state |
| 5 | **Job state does not cross regions** | The topology and the link permissions of the bus |

## 1. Data, never workload

A [configuration package](/docs/federation/packages#what-a-package-may-hold) may hold configuration kinds
only. A job, a volume, a hook, an object of an operator kind that is not allowed, a secret value, a
generated value and a Variable are **refused by the servers of the origin when the package is published**,
for every region of the federation, not only by the tool that publishes it. **Each region checks the
package again** when it plans and applies it, with the `allowed_kinds` of its own block.

A change whose effect is to stop workloads (deleting a node pool, a namespace, a `NodeGroup`, a
`CertificateIssuer`, lowering the bounds of a `NodeGroup` below its size) is **never applied by itself**:
it is held and [waits for a person](/docs/federation/applying#deletions-that-stop-work) in the region.

## 2. No order between regions

Every region applies a new version **when it sees it**. Nothing holds a version back for one region until
another has applied it, and nothing lists regions in a sequence or in waves. A region may choose for
itself to [only plan](/docs/federation/applying#a-region-that-only-plans); that choice is regional.

**To try a version on one region first,** use a region that only plans, or publish to a federation of
test regions: a federation has no canary order of its own.

## 3. Results stay in their region

Whether a region holds version N is shown **by that region**: `norca-federation status -region r`, read
with a token of that region, prints the pointer of its own copy and the status of its configuration
binding, and its `Federation` events tell when its copy changed. Whether it applied the version is the
[binding status](/docs/federation/applying#status-and-events) of that region. No component collects the
results of several regions, and no decision is taken from them.

## 4. Advice only

`norca-federation place` ranks regions for a job and can write the job's variant for one region;
`norca-federation propose` writes a proposed change. **Neither submits a job, publishes a package or reads
the state of jobs, deployments or allocations.** See [advice](/docs/federation/advice).

## 5. Job state does not cross regions

Only three things travel between the buses of the regions:

1. the configuration packages and the pointer;
2. the capacity summaries;
3. the registry change notices.

The events, the telemetry, the KV and the change data capture of the account `NORCA` stay in their region.
This is **enforced, not only documented:**

```mermaid
flowchart LR
    subgraph US["Region us"]
        UN["Account NORCA<br/>events, telemetry, KV, CDC"]
        UF["Account FEDERATION"]
        UL["Account FEDLINK"]
        UF -->|"service exports:<br/>stream info, own durable reset,<br/>deliveries of own pairs"| UL
    end
    subgraph EU["Region eu (origin)"]
        EN["Account NORCA"]
        EF["Account FEDERATION"]
        EL["Account FEDLINK"]
        EF --> EL
    end
    UL <==>|"leaf link<br/>certificates both ways<br/>deny $O.>, $KV.>, norca.federation.>"| EL
    UN -.-|"no link"| EN
```

- **By topology.** Only the account `FEDLINK` is linked. `NORCA` has no remote to another region, so none
  of its subjects can reach another region, whatever a token is granted.
- **By link permissions.** A link carries only the JetStream API calls the mirrors need (the stream info
  of the federation streams, the reset of the region's own durable), the deliveries and flow control of
  the region's own pairs, and the answers of the service imports. `$O.>`, `$KV.>` and
  `norca.federation.>` are denied on every link, both ways. **No stream of another domain can be created,
  updated or deleted over a link, and no consumer created, listed or deleted.**
- **By the servers' API.** No token connects to `FEDERATION` or `FEDLINK`: only the server's own
  connection enters `FEDERATION`, and only a federation link enters `FEDLINK`. Every read and write of the
  federation goes through a server endpoint.
- **By certificate.** A link is taken only from a server whose certificate names exactly one other region
  of the list, and a spoke takes only the origin's certificate.

## What crosses regions besides the bus

**Serf WAN** (port `4648`) and **RPC forwarding** (port `4647`) stay as in every multi-region setup:

- the CLI and the API reach another region with `-region`;
- the public roots of the workload CAs are exchanged, so [native mTLS](/docs/features/native-mtls) works
  across regions.

RPC forwarding carries a request of a person or of the root exchange, **never a replication of state.**

## What the regions give up

- **An ACL token is valid in one region.** The auth methods and policies are the same everywhere through the
  package, so a person logs in to each region the same way.
- **A secret is written in each region.** A package carries no secret value: a secret, a generated value
  and the OIDC client secret of an auth method are refused in it.
- **A region changed by hand drifts** from the package, and is healed or reported by its binding, as its
  `policy.drift` says.
- **A workload of a lost region is not started elsewhere by the system.** See
  [when a region is lost](/docs/federation/advice#when-a-region-is-lost).
- **A region decides the delete of a namespace or a node pool from its own jobs and nodes.** It asks no
  other region, so a namespace or a pool still in use in another region is that region's to keep.

## Known limits

These limits remain after the link hardening, and are accepted:

- **Service answers are readable in transit.** Any spoke can read the answers of the service imports
  that pass the hub: stream and consumer information that it could request itself. It can't forge one,
  because the random reply subject is visible only after the real answer has passed.
- **The hub is a trusted transit.** The origin carries the traffic between the spokes and could read or
  forge it; a tree makes this unavoidable. Packages are signed, and the binding of each region applies
  only a package signed by a key it trusts, for the pair it was published as, so a forged package is never
  applied.
  Capacity summaries and registry notices are not signed: the origin is already the source of the
  configuration, and capacity is only advice.
- **Every reader validates.** A pointer, summary or notice that does not decode and validate is ignored,
  and the reader keeps its last valid value.
