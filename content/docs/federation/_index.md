---
title: "Federation"
linkTitle: "Federation"
description: "Federation in Norca: independent regions that share one platform configuration over the system bus. The leaf node tree with the origin as hub, the mirrored packages, the agent configuration, moving the origin, the boundaries that keep workloads and job state regional, applying a package in each region, capacity advice, and the relation to the deployer and Rigger."
weight: 9
---

A **federation** joins several Norca regions that **share one platform configuration**: ACL policies and
roles, auth methods, namespaces, node pools, quotas, network policies, service intentions, admission
policies, object kinds, tenants. A change is published **once**, at the origin region, and every region
sees it within seconds. **Each region applies it by itself**, with the configuration binding of its own
GitOps operator.

**Every region stays its own cluster.** Each region has its own Raft, schedules its own jobs, keeps its
own tokens and secrets, and keeps working when the others are gone. **Jobs are single-region:** an
application that runs in several regions is several jobs, written and submitted per region by its owner.
A federation distributes **configuration** and gives **advice**; it never moves a workload.

```mermaid
flowchart TB
    Pub["norca-federation publish<br/>(signed configuration package)"]
    subgraph EU["Region eu: the origin (hub)"]
        EUsrc["fed-packages, fed-config<br/>sources"]
        EUapp["norca-gitops applies<br/>in eu"]
    end
    subgraph US["Region us (spoke)"]
        USm["fed-packages, fed-config<br/>mirrors"]
        USapp["norca-gitops applies<br/>in us"]
    end
    subgraph AP["Region ap (spoke)"]
        APm["fed-packages, fed-config<br/>mirrors"]
        APapp["norca-gitops applies<br/>in ap"]
    end
    Pub --> EUsrc
    EUsrc ==>|"leaf link (us dials eu)"| USm
    EUsrc ==>|"leaf link (ap dials eu)"| APm
    EUsrc --> EUapp
    USm --> USapp
    APm --> APapp
```

## Status

**Only the parts marked *Available* can be used.** The transport, the configuration packages, their
publishing and **the apply in each region** are built. The advice, the registry notices and the traffic
between regions are planned.

| Part | Status | Page |
| --- | --- | --- |
| The agent `federation` block, its checks and its reload | Available | [Configuration](/docs/federation/configuration) |
| The bus account `FEDERATION`, the JetStream domain of each region, the storage budget | Available | [How it works](/docs/federation/architecture) |
| The leaf node tree with the origin as hub, certificate checks on both sides, the link account and durable sourcing | Available | [How it works](/docs/federation/architecture) |
| Sources and mirrors of the packages, the pointer, capacity and registry streams, reconciled by each leader; pruning | Available | [How it works](/docs/federation/architecture) |
| Moving the origin: promotion with a raised epoch, the wait of the old origin and of the spokes for the new origin's epoch and version, moving it back, the lineage of the configuration | Available | [The origin region](/docs/federation/origin) |
| Health checks of the links and mirrors, `norca operator bus status` | Available | [Operations](/docs/federation/operations) |
| Configuration packages: vendoring, the kind and field check, the signature, publishing at the origin, the next pair, the history | Available | [Configuration packages](/docs/federation/packages) |
| The `/v1/federation/*` endpoints (`package`, `current`, `history`, `origin/check`), the `federation` ACL rule, the `Federation` event topic | Available | [Configuration packages](/docs/federation/packages#server-endpoints-and-acl) |
| `norca-federation`: `publish`, `status`, `history`, `origin check` | Available | [Configuration packages](/docs/federation/packages#the-commands-of-norca-federation) |
| The deployer's regional mode: `origin`, `regions`, `labels`, `weight`, `allowed_kinds`, `cidrs`, a token file per region, the binding's token | Available | [Deployer and Rigger](/docs/federation/deployer-and-rigger#the-regional-mode) |
| The federation source of `norca-gitops` (the Binding `norca-system/federation`): verify, plan first, apply, `--prune-guarded`, the status | Available | [Applying in a region](/docs/federation/applying) |
| Federation runs of the servers: the own region, the check at plan and apply, no take-over without `adopt`, held deletions, the pin of the applied package; local namespace and node pool delete checks | Available | [Applying in a region](/docs/federation/applying#what-the-servers-check) |
| The deployer writes the binding in every region (`trusted_keys`, `apply_mode`, `adopt`) | Available | [Deployer and Rigger](/docs/federation/deployer-and-rigger#the-configuration-binding) |
| Capacity summaries, `GET /v1/federation/capacity`, `place`, `propose` | Planned | [Advice](/docs/federation/advice) |
| Registry notices between regions | Planned | [Deployer and Rigger](/docs/federation/deployer-and-rigger#rigger-bundles-and-registries) |
| An upstream over several regions, weighted DNS records across regions | Planned | [Operations](/docs/federation/operations#traffic-between-regions) |

## The rules in short

A federation keeps five rules, whatever it adds ([Boundaries](/docs/federation/boundaries)):

1. **A package carries data, never workload.** No job, volume, hook, secret or Variable; changes that stop
   work wait for a person in each region.
2. **No order between regions.** Every region applies a new version when it sees it; nothing waits for
   another region.
3. **The result of an apply stays in its region.** No component collects the results of several regions.
4. **Advice only.** Placing and sizing produce lists and files for a person; nothing is submitted.
5. **Job state does not cross regions.** Only packages, capacity summaries and registry notices travel
   between the regions, and the topology enforces it.

## Terms

| Term | Meaning |
| --- | --- |
| **Region** | A Norca cluster with its own servers and Raft. In a federation every region is its own authority |
| **Origin** | The region that holds the sources of the packages and of the pointer, and the hub of the leaf node tree; named by `federation { origin }` |
| **Spoke** | Every other region: it dials the origin and keeps mirrors |
| **Configuration package** | A vendored, signed Rigger stack of configuration kinds, with a values file per region |
| **Pointer** | The key `current` of the bucket `fed-config`: `{epoch, version, digest, object}`, the version every region should apply |
| **Epoch** | The first half of a pointer's order; it rises by one when the origin moves |
| **Mirror** | A copy of a stream of another region that follows its source through the leaf links |
| **Leaf link** | A NATS leaf node connection of a spoke's server to the origin, bound to the federation accounts only |

## Pages in this section

{{< cards >}}
  {{< card link="/docs/federation/architecture" title="How federation works" subtitle="The leaf node tree, the accounts, the streams and buckets, durable sourcing, mirrors, retention." >}}
  {{< card link="/docs/federation/configuration" title="Configuration" subtitle="The agent federation block, its requirements, ports, certificates, reload, a three-region example." >}}
  {{< card link="/docs/federation/origin" title="The origin region" subtitle="What the origin does, when it is lost, moving it, a lost store, a region that becomes clustered." >}}
  {{< card link="/docs/federation/boundaries" title="Boundaries" subtitle="The five rules and how each is enforced: topology, link permissions, server endpoints, known limits." >}}
  {{< card link="/docs/federation/packages" title="Configuration packages" subtitle="Content, allowed kinds, region files, signature, publishing, the history, the endpoints and the commands." >}}
  {{< card link="/docs/federation/applying" title="Applying in a region" subtitle="The federation binding, a run step by step, take-overs, plan-only regions, held deletions." >}}
  {{< card link="/docs/federation/advice" title="Advice" subtitle="Capacity summaries, place and the variant of a job for one region, propose, a lost region. Planned." >}}
  {{< card link="/docs/federation/deployer-and-rigger" title="Deployer and Rigger" subtitle="The deployer's regional mode, packages as Rigger stacks, federation and GitOps." >}}
  {{< card link="/docs/federation/operations" title="Operations and troubleshooting" subtitle="bus status, health checks and their remedies, storage, what crosses regions, what regions give up." >}}
{{< /cards >}}

## Elsewhere

- **The system bus**, on which the federation runs: [System bus](/docs/features/system-bus) and its
  [`bus` block](/docs/configuration/bus).
- **A worked example:** three regions and a package with the deployer, in
  [Regional federation](/docs/deployer/examples/federation).
- **Several regions without a federation:** [multi-region with the deployer](/docs/deployer/multi-region) and
  the [multi-region example](/docs/getting-started/examples/04-multi-region).
- **Traffic between regions:** the cross-region gateway of
  [native mTLS](/docs/features/native-mtls/sidecar-and-gateway).
