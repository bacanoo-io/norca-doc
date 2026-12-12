---
title: "Federation, the deployer and Rigger"
linkTitle: "Deployer and Rigger"
weight: 8
description: "How a federation relates to norca-deployer and to Rigger: setting up the regions with the deployer today, what the deployer will write for a federation, why a configuration package is a Rigger stack, which Rigger functions a federation uses, and how it differs from GitOps."
---

A federation is built from parts that exist on their own:

| Part | Its role in a federation |
| --- | --- |
| **Norca servers** | Carry the packages, pointers and summaries on the [system bus](/docs/features/system-bus), check and apply the stacks |
| **[norca-deployer](/docs/deployer)** | Installs every region from one plan per region, with the shared CA, the agent `federation` block, the firewall and the binding of each region |
| **[Rigger](/docs/rigger)** | The format of a package (a stack), its digest and signature, the kind check, and the releases a region's apply creates |
| **[norca-gitops](/docs/gitops/operator)** | Applies the package in each region, as the binding of kind `federation` |
| **norca-federation** | Publishes packages at the origin and gives advice; holds no region's write token |

```mermaid
flowchart TB
    subgraph Ops["Operator machine"]
        Dep["norca-deployer<br/>one plan per region, shared CA"]
        Fed["norca-federation<br/>publish, status, place, propose"]
        Dir["Package directory<br/>Rigger stack + regions/*.vars.hcl"]
    end
    subgraph EU["Region eu (origin)"]
        EUS["Servers<br/>bus account FEDERATION: sources"]
        EUG["norca-gitops<br/>binding federation"]
        EUR["Rigger releases<br/>stack federation"]
    end
    subgraph US["Region us"]
        USS["Servers<br/>bus account FEDERATION: mirrors"]
        USG["norca-gitops<br/>binding federation"]
        USR["Rigger releases<br/>stack federation"]
    end
    Dep -->|"install, federation block,<br/>binding and its token"| EUS
    Dep -->|"install, federation block,<br/>binding and its token"| USS
    Dir --> Fed
    Fed -->|"publish (signed)"| EUS
    EUS ==>|"leaf link: mirrors"| USS
    EUS --> EUG --> EUR
    USS --> USG --> USR
```

## The deployer

### What it does today

The deployer installs each region of a federation from **one plan per region**, as for any
[multi-region](/docs/deployer/multi-region) setup. The plans are kept **in one directory**, so they share
the CA (`certs/`) and the gossip key: the regions trust each other's certificates `server.<region>.norca`,
which the federation link checks.

Until the deployer has keys of its own for this mode, a federation is set up with the existing keys:

1. **Every region is its own authority.** Set `federation.authoritative_region` to the plan's **own**
   region in every plan, so each region bootstraps its own ACLs and nothing is replicated. List the
   servers of the other regions in `federation.join`, which joins the regions over Serf.
2. **The agent block.** Write the [`federation` block](/docs/federation/configuration) of the servers with
   `server_settings.extra` of each server, the same `origin` and `regions` in every plan.
3. **TLS and ACLs.** `security.tls_enabled: true` (the agent's `tls.rpc`) and ACLs on: the agent refuses
   the block without them. **Give every plan its own `security.acl.management_token_output`**: each region
   bootstraps its own management token, which is valid in that region only, and the default file is one
   path for the whole directory.
4. **Firewall.** Between the regions open Serf (`4648`), RPC (`4647`) and the leaf port (`4652`) of the
   servers, for example with `tuning.firewall.cluster_cidrs` and an `extra_ports` entry with `roles:
   [server]` for `4652`. The deployer opens `4652` itself only with `bus.leafnodes`, which also admits the
   leaf readers of [change data capture](/docs/features/change-data-capture).

```yaml
# regions/us.yaml (eu.yaml and ap.yaml alike, each with its own region)
metadata:
  region: us
federation:
  authoritative_region: us          # its own region: no replication
  join: [10.1.0.10, 10.1.0.11, 10.1.0.12, 10.3.0.10, 10.3.0.11, 10.3.0.12]
security:
  tls_enabled: true
  verify_server_hostname: true
  acl:
    enabled: true
    auto_bootstrap: true
    management_token_output: .norca-deployer/us-management-token   # one file per region
tuning:
  apply_firewall_rules: true
  firewall:
    cluster_cidrs: [10.1.0.0/24, 10.2.0.0/24, 10.3.0.0/24]
    extra_ports:
      - port: "4652"
        proto: tcp
        cidrs: [10.1.0.0/24, 10.3.0.0/24]
        roles: [server]
inventory:
  masters:
    - host: 10.2.0.10
      hostname: us-1
      server_settings:
        extra: |
          federation {
            origin  = "eu"
            regions = ["eu", "us", "ap"]
            labels  = { tier = "gold" }
            weight  = 100
          }
```

> [!NOTE]
> The example is abridged to the keys of a federation: every server of `inventory.masters` gets the same
> `server_settings.extra`, and the [configuration reference](/docs/deployer/configuration) lists the rest
> of a plan. The firewall above
> assumes `10.1.0.0/24` is `eu`, `10.2.0.0/24` is `us` and `10.3.0.0/24` is `ap`.

**The order** is free: every region starts as a cluster of its own. A spoke dials the origin when it can,
and keeps retrying until the origin is up.

### What it will do (planned)

The deployer's `federation` block will be extended for this mode, so that `server_settings.extra` is no
longer needed:

- **new keys:** `origin`, `regions`, `labels`, `weight`, `allowed_kinds`, written into the agent block of
  every server;
- **every region bootstraps its own ACLs** and writes its own `security.acl.policies`;
- **`verify_server_hostname`** is on unless the plan turns it off, which warns;
- **a plan that would generate a CA while it joins other regions is an error** that names
  `ca_cert_path` and the shared directory;
- **one trust domain:** `security.pki.spiffe.trust_domain` must be set and equal in every plan of the
  directory; it is also the trust domain of the workloads' [native mTLS](/docs/features/native-mtls)
  across regions;
- **the firewall** opens only Serf, RPC and the leaf port to the other regions;
- **the binding:** it installs `norca-gitops` with the [binding `federation`](/docs/federation/applying) and
  its token secret in every region;
- **a worked three-region example.**

**The deployer applies no package and holds no package key.** Publishing stays with `norca-federation`
and the person who holds the signing key. After that, `authoritative_region` and
`replication_token_file` are removed from the block, together with the authoritative mode of the
servers.

## Rigger

### A package is a Rigger stack

A configuration package is a [Rigger stack](/docs/rigger/writing-a-stack) directory, vendored and signed.
A federation adds **no new package format and no new apply engine**:

| Rigger function | Use in a federation |
| --- | --- |
| [Stacks](/docs/rigger/writing-a-stack) and values files | The package, and the values of each region (`regions/<region>.vars.hcl`) |
| Stack digest | The digest of a package, over every file, vendored modules and region files included |
| [Cosign-format keys and signatures](/docs/rigger/publishing#keys-and-signatures) | The signature of a package, with the epoch and version in the signed payload |
| The kind and field check (new) | Refuses jobs, hooks, secrets and other workload in a package, called by the servers and by `publish` |
| [Stack plan and apply on the servers](/docs/rigger/lifecycle) | A region's apply: a stack run with `federation = true` |
| [Releases](/docs/rigger/releases): ownership, drift, revisions | The resources of a package belong to the releases of the stack `federation` in `norca-system`; drift is found and healed per region |

**What a federation stack run adds** (planned): the flag `federation = true`, which makes the servers

- take their own region for the stack;
- run the kind and field check at the plan render and at the apply render;
- refuse to take over a resource no release owns, unless the binding sets `adopt`;
- hold the deletions that stop work, marked `held`, until a run with `-prune-guarded`;
- record the last applied pair, so the pruning keeps its object.

### Rigger bundles and registries

- **A configuration package is not a Rigger bundle.** A bundle is the offline form of modules; a package
  is a stack whose modules are already copied in.
- **Registries.** `Registry` objects in a package give every region the same registries of modules.
  A planned registry notice on `norca.federation.registry.<region>` (stream `FED_REGISTRY_<region>`) then
  lets the other regions sync a registry of the same name when it changed in one region. A notice for a
  registry a region does not have is ignored, and a repeated notice is ignored by its revision.

## Federation and GitOps

[GitOps](/docs/gitops) applies a stack from a Git repository; a federation applies a stack from the bus.
The same operator does both:

| | GitOps binding | Federation binding |
| --- | --- | --- |
| **Source** | A Git repository or a published stack of a registry | The pointer and the package in the region's own bus |
| **Trigger** | A push, a poll, a request | The `Federation` event when the pointer changes, and a re-read every 5 minutes |
| **Signature** | PGP on the commit or tag | Cosign on the package digest, bound to the epoch and version |
| **What it may hold** | Anything a stack may hold | Configuration kinds only |
| **Regions** | One region per binding; another region needs its own binding and repository access | Every region of the federation, each with its own binding, applying the same version |

**Git can stay where it is useful:** a repository can hold the package directory, and a CI pipeline can run
`norca-federation publish` after a merge. Git is then before the publish, not between the origin and the
regions.
