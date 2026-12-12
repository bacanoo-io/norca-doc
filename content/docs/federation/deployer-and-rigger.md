---
title: "Federation, the deployer and Rigger"
linkTitle: "Deployer and Rigger"
weight: 8
description: "How a federation relates to norca-deployer and to Rigger: setting up the regions with the deployer's regional mode, what the deployer will add for a federation, why a configuration package is a Rigger stack, which Rigger functions a federation uses, and how it differs from GitOps."
---

A federation is built from parts that exist on their own:

| Part | Its role in a federation |
| --- | --- |
| **Norca servers** | Carry the packages and the pointer on the [system bus](/docs/features/system-bus) (the capacity summaries are planned), check the packages at publish; applying the stacks in each region is planned |
| **[norca-deployer](/docs/deployer)** | Installs every region from one plan per region, with the shared CA, the agent `federation` block, the firewall, and the token of each region's binding |
| **[Rigger](/docs/rigger)** | The format of a package (a stack), vendoring, its digest and signature, the kind check, and the releases a region's apply will create |
| **[norca-gitops](/docs/gitops/operator)** | Will apply the package in each region, as the binding of kind `federation` (planned) |
| **norca-federation** | Publishes packages at the origin and shows the state of the federation; keeps no token of its own |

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

The picture shows the whole design. **Built today:** the deployer's part (without installing the
binding), `publish` and `status` of `norca-federation`, and the mirrors. The `norca-gitops` bindings, the
Rigger releases of the stack `federation`, and `place` and `propose` are planned.

## The deployer

### The regional mode

The deployer installs each region of a federation from **one plan per region**, kept **in one directory**,
so the plans share the CA (`certs/`) and the gossip key: the regions trust each other's certificates
`server.<region>.norca`, which the federation link checks. **Setting `federation.origin` in a plan turns
on the regional mode:** every region is its own cluster, bootstraps its own ACLs, and mirrors the origin.
There is no authoritative region and no replication token.

A complete, commented example with three regions and a package is the deployer example
[Regional federation](/docs/deployer/examples/federation); every key is in the deployer's
[multi-region page](/docs/deployer/multi-region#regional-mode) and
[configuration reference](/docs/deployer/configuration#federation).

```yaml
# us.yaml (eu.yaml and ap.yaml alike, each with its own region, addresses and join list)
metadata:
  region: us
security:
  tls_enabled: true
  acl:
    enabled: true
    auto_bootstrap: true
  pki:
    ca_cert_path: certs/ca.pem        # the CA of the federation, the same file content in every plan
    ca_key_path: certs/ca.key
    spiffe:
      enabled: true
      trust_domain: fed.example.com   # written out, the same in every plan
tuning:
  apply_firewall_rules: true
  firewall:
    cluster_cidrs: [10.2.0.0/24]      # the region's own network
federation:
  origin: eu
  regions: [eu, us, ap]
  labels:
    tier: gold
  weight: 100
  allowed_kinds: []                   # operator kinds a package may carry here
  cidrs: [10.1.0.0/24, 10.3.0.0/24]   # the networks of the other regions
  join: [10.1.0.10]                   # a server of the origin
```

**The keys of the regional mode** (in the plan's `federation` block):

| Key | What it does |
| --- | --- |
| `origin` | The region that publishes the configuration package. Setting it turns the mode on |
| `regions` | Every region of the federation, the origin and the own region included, each once. Every plan of the directory lists the same set |
| `labels`, `weight` | This region's labels and weight (0 or more), for the advice |
| `allowed_kinds` | Object kinds, beyond the built-in ones, that a package may carry into this region. An entry is a bare kind name (`Tenant`, not `example.io/Tenant`) and allows that name in every group, so a built-in name in another group must be listed too |
| `cidrs` | The networks of the other regions. With `tuning.apply_firewall_rules`, they may reach Serf WAN (`ports.serf`), RPC (`ports.rpc`) and the bus leaf port (`ports.bus_leafnode`) of the servers, and nothing else; `cluster_cidrs` stays as it is |
| `join` | Servers of other regions, `host` or `host:serf_port`, added to the servers' `retry_join` |
| `authoritative_region` | Empty or the plan's own region in this mode |

**What `validate` and `apply` check:**

- in each plan: `regions` holds the `origin` and the own region; TLS and ACLs are on;
  `security.pki.spiffe.trust_domain` is written out; every plan, the origin's too, names the shared CA
  certificate with `security.pki.ca_cert_path` (a region must not generate a CA of its own, which the
  other regions would not trust); `security.verify_server_hostname` defaults to `true`, and a written
  `false` only warns;
- **across the plans of the directory** that set `federation.origin`: they must agree on the `origin`, the
  set of `regions`, the `trust_domain` and the content of the CA certificate, and **no two may keep their
  management tokens in one file**. The error names the plan files. A region of `regions` without a plan in
  the directory is only a warning;
- `cidrs` empty with `apply_firewall_rules` is a warning: a firewall that denies by default keeps the
  regions apart.

**What `apply` does in this mode:**

1. Writes the agent's [`federation` block](/docs/federation/configuration) into the servers' `norca.hcl`
   (`origin`, `regions`, `labels`, `weight`, `allowed_kinds`), with the bus leaf port, and opens the ports
   of the firewall to `cidrs`.
2. Bootstraps the region's own ACLs and writes its own policies, node pools and namespaces. **Each
   region's management token is in a file of its own:** `.norca-deployer/management-token-<region>`
   (encrypted when a master key exists), because a management token is valid in one region only.
3. Makes what the region's configuration binding will use: the ACL policy `federation-binding`, a
   **management token** named `federation-binding`, and the secret `norca-system/federation-binding` that
   holds it in its item `token`. The token is made once and kept while the region accepts it; a refused
   token is replaced. It is never printed.

> [!IMPORTANT]
> **In the regional mode, reading the secrets of the namespace `norca-system` is full management of the
> region.** The secret `norca-system/federation-binding` holds a management token. Grant secret read on
> `norca-system` to no one who should not have management.

**The order:** validate every plan, then apply the origin first and the other regions one after the
other. A region joins the origin's server over Serf, and its servers dial the origin's leaf port.

**Publishing** is not the deployer's job: run [`norca-federation publish`](/docs/federation/packages#the-commands-of-norca-federation)
with the origin's management token, for example
`NORCA_REGION=eu NORCA_TOKEN=$(cat .norca-deployer/management-token-eu)` when the file is not encrypted.
To read another region, use that region's token file.

> [!NOTE]
> **Deleting a namespace or a node pool currently fails in this mode.** The delete asks every region
> whether the namespace or the pool is still in use there, with the caller's token, and each region
> accepts only its own tokens. Making these checks local is part of the planned
> [apply in each region](/docs/federation/applying#deletions-that-stop-work).

### What it will do (planned)

- **The binding:** install `norca-gitops` with the [binding `federation`](/docs/federation/applying) in
  every region, using the token secret the deployer already makes.
- **The authoritative mode goes away:** `authoritative_region` and `replication_token_file` are removed
  from the block, together with the authoritative mode of the servers.

**The deployer applies no package and holds no package key.** Publishing stays with `norca-federation`
and the person who holds the signing key.

## Rigger

### A package is a Rigger stack

A configuration package is a [Rigger stack](/docs/rigger/writing-a-stack) directory, vendored and signed.
A federation adds **no new package format and no new apply engine**:

| Rigger function | Use in a federation |
| --- | --- |
| [Stacks](/docs/rigger/writing-a-stack) and values files | The package, and the values of each region (`regions/<region>.vars.hcl`) |
| Vendoring | Copies every module and part of a source into the package when it is published, so a region fetches nothing |
| Stack digest | The digest of a package, over every file, vendored modules and region files included |
| [Cosign-format keys and signatures](/docs/rigger/publishing#keys-and-signatures) | The signature of a package, with the epoch and version in the signed payload |
| The kind and field check | Refuses jobs, hooks, secrets and other workload in a package, called by `publish` and by the origin's servers |
| [Stack plan and apply on the servers](/docs/rigger/lifecycle) | A region's apply: a stack run with `federation = true` (planned) |
| [Releases](/docs/rigger/releases): ownership, drift, revisions | The resources of a package will belong to the releases of the stack `federation` in `norca-system`; drift found and healed per region (planned) |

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

[GitOps](/docs/gitops) applies a stack from a Git repository; a federation will apply a stack from the
bus. The same operator will do both; the federation binding is planned:

| | GitOps binding | Federation binding (planned) |
| --- | --- | --- |
| **Source** | A Git repository or a published stack of a registry | The pointer and the package in the region's own bus |
| **Trigger** | A push, a poll, a request | The `Federation` event when the pointer changes, and a re-read every 5 minutes |
| **Signature** | PGP on the commit or tag | Cosign on the package digest, bound to the epoch and version |
| **What it may hold** | Anything a stack may hold | Configuration kinds only |
| **Regions** | One region per binding; another region needs its own binding and repository access | Every region of the federation, each with its own binding, applying the same version |

**Git can stay where it is useful:** a repository can hold the package directory, and a CI pipeline can run
`norca-federation publish` after a merge. Git is then before the publish, not between the origin and the
regions.
