---
title: "Federation, the deployer and Rigger"
linkTitle: "Deployer and Rigger"
weight: 8
description: "How a federation relates to norca-deployer and to Rigger: setting up the regions with the deployer's regional mode, the configuration binding it writes, why a configuration package is a Rigger stack, which Rigger functions a federation uses, and how it differs from GitOps."
---

A federation is built from parts that exist on their own:

| Part | Its role in a federation |
| --- | --- |
| **Norca servers** | Carry the packages and the pointer on the [system bus](/docs/features/system-bus) (the capacity summaries are planned), check the packages at publish, and plan and apply the stack of each region as a federation run |
| **[norca-deployer](/docs/deployer)** | Installs every region from one plan per region, with the shared CA, the agent `federation` block, the firewall, `norca-gitops`, and each region's configuration binding with its token |
| **[Rigger](/docs/rigger)** | The format of a package (a stack), vendoring, its digest and signature, the kind check, and the releases a region's apply creates |
| **[norca-gitops](/docs/gitops/operator)** | Applies the package in each region, as the Binding `norca-system/federation` with a `federation` source |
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

**Built today:** everything in the picture but `place` and `propose` of `norca-federation`, which are
planned with the [advice](/docs/federation/advice).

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
  trusted_keys: [federation.pub]      # the public key the packages are signed with
```

The plan also installs `norca-gitops` with a [`rigger`](/docs/deployer/configuration#rigger) stack (the
module `norca/norca-gitops`), which runs the region's configuration binding.

**The keys of the regional mode** (in the plan's `federation` block):

| Key | What it does |
| --- | --- |
| `origin` | The region that publishes the configuration package. Setting it turns the mode on |
| `regions` | Every region of the federation, the origin and the own region included, each once. Every plan of the directory lists the same set |
| `labels`, `weight` | This region's labels and weight (0 or more), for the advice |
| `allowed_kinds` | Object kinds, beyond the built-in ones, that a package may carry into this region. An entry is a bare kind name (`Tenant`, not `example.io/Tenant`) and allows that name in every group, so a built-in name in another group must be listed too |
| `cidrs` | The networks of the other regions. With `tuning.apply_firewall_rules`, they may reach Serf WAN (`ports.serf`), RPC (`ports.rpc`) and the bus leaf port (`ports.bus_leafnode`) of the servers, and nothing else; `cluster_cidrs` stays as it is |
| `join` | Servers of other regions, `host` or `host:serf_port`, added to the servers' `retry_join` |
| `trusted_keys` | Files, relative to the plan, each with one PEM public key of a publisher (the `.pub` file of `rigger key generate`). **With them `apply` writes the region's configuration binding**; without them it writes none |
| `apply_mode` | The policy mode of the binding: `apply` (the default) or `plan-only`. Needs `trusted_keys` |
| `adopt` | `true` writes `adopt = true` into the binding; `false` (the default) leaves the binding's `adopt` as it is. Needs `trusted_keys` |
| `binding_without_keys` | What `apply` does when the plan gives no `trusted_keys` and the region has a federation Binding: `warn` (the default) or `refuse` ([below](#the-configuration-binding)). Any other value is refused. Does not need `trusted_keys` |
| `authoritative_region` | Empty or the plan's own region in this mode |

**What `validate` and `apply` check:**

- in each plan: `regions` holds the `origin` and the own region; TLS and ACLs are on; each file of
  `trusted_keys` holds one ECDSA public key in PEM, and the error names a file that does not; `apply_mode`
  and `adopt` come with `trusted_keys`, and all three only with `origin`;
  `security.pki.spiffe.trust_domain` is written out; every plan, the origin's too, names the shared CA
  certificate with `security.pki.ca_cert_path` (a region must not generate a CA of its own, which the
  other regions would not trust); `security.verify_server_hostname` defaults to `true`, and a written
  `false` only warns;
- **across the plans of the directory** that set `federation.origin`: they must agree on the `origin`, the
  set of `regions`, the `trust_domain` and the content of the CA certificate, and **no two may keep their
  management tokens in one file**. The error names the plan files. A region of `regions` without a plan in
  the directory is only a warning;
- `cidrs` empty with `apply_firewall_rules` is a warning: a firewall that denies by default keeps the
  regions apart;
- `trusted_keys` without a module of `norca/norca-gitops` in the plan's `rigger` stack is a warning: the
  module registers the kind of the binding.

**What `apply` does in this mode:**

1. Writes the agent's [`federation` block](/docs/federation/configuration) into the servers' `norca.hcl`
   (`origin`, `regions`, `labels`, `weight`, `allowed_kinds`), with the bus leaf port, and opens the ports
   of the firewall to `cidrs`.
2. Bootstraps the region's own ACLs and writes its own policies, node pools and namespaces. **Each
   region's management token is in a file of its own:** `.norca-deployer/management-token-<region>`
   (encrypted when a master key exists), because a management token is valid in one region only.
3. Makes what the region's configuration binding uses: the ACL policy `federation-binding`, a
   **management token** named `federation-binding`, and the secret `norca-system/gitops/federation/token`
   that holds it in its item `token`. The token is made once and kept while the region accepts it; a
   refused token is replaced. It is never printed.
4. **With `trusted_keys`, writes the configuration binding**, the Binding `norca-system/federation`,
   after the Rigger stack, whose release of `norca/norca-gitops` registers the kind and runs the operator
   ([below](#the-configuration-binding)).

> [!IMPORTANT]
> **In the regional mode, reading the secrets of the namespace `norca-system` is full management of the
> region.** The secret `norca-system/gitops/federation/token` holds a management token. Grant secret read
> on `norca-system` to no one who should not have management.

**The order:** validate every plan, then apply the origin first and the other regions one after the
other. A region joins the origin's server over Serf, and its servers dial the origin's leaf port.

**Publishing** is not the deployer's job: run [`norca-federation publish`](/docs/federation/packages#the-commands-of-norca-federation)
with the origin's management token, for example
`NORCA_REGION=eu NORCA_TOKEN=$(cat .norca-deployer/management-token-eu)` when the file is not encrypted.
To read another region, use that region's token file.

> [!NOTE]
> **In this mode a region decides the delete of a namespace or a node pool from its own jobs and nodes.**
> It asks no other region, as each region accepts only its own tokens: a namespace or a node pool still in
> use in another region is that region's to keep.

### The configuration binding

With `federation.trusted_keys`, `apply` writes the Binding `federation` of `norca-system`, which
[applies the package](/docs/federation/applying) in the region. **The plan owns five keys of it:**

1. `federation.trusted_keys`: the keys of the files;
2. `policy.mode`: `apply_mode`, `apply` by default;
3. `policy.prune`: always `true`, so a package that drops a module removes its release, while what stops
   work stays [held](/docs/federation/applying#deletions-that-stop-work) until `--prune-guarded`;
4. `tokens.default`: `gitops/federation/token`, the secret `apply` stores the token in;
5. `federation.adopt`, only when the plan sets `adopt = true`.

**A plan without `trusted_keys` leaves a Binding the region has as it is**, and the region goes on
applying the packages signed by the keys of that object: keys taken out of the plan stay trusted there.
`federation.binding_without_keys` says what `apply` does when it finds such a Binding:

| Value | What `apply` does |
| --- | --- |
| `"warn"` (the default) | Prints a `[WARN]` line and goes on, so a Binding written by hand works. The line names the object and the number of its keys |
| `"refuse"` | Stops with an error, as the first step on the running cluster: after the nodes are set up and the ACLs bootstrapped, before the decommission, the policies, the namespaces, the secrets and the Rigger stack. A Binding read that fails is an error too |

A region without that Binding passes without a line. Without a management token the Binding can't be
read: `apply` warns that it did not check, in both modes, and goes on. `validate` and `plan` read no
region, so they warn for every plan of the regional mode without `trusted_keys`
([configuration](/docs/deployer/configuration), [multi-region](/docs/deployer/multi-region)).

**Everything else on the object is kept:** `sync_request`, `prune_guarded_request`, the other keys of the
spec, the labels, and an `adopt = true` set on the object (as the review of the first package may ask
for). `apply` never writes a request, so it never starts a run of its own.

- The write is a check-and-set on the object as read: when another writer changed it since, `apply` reads
  it again and writes again, up to five times. An object whose keys already match is not written.
- A cluster where the kind is not registered (no release of `norca/norca-gitops`) fails the step with an
  error that says so. A Binding `federation` with a `repository`, `published` or `workbook` source is not
  written: remove that source, or the object, first.
- The release of `norca/norca-gitops` serves every namespace by default (its variable `namespace` is
  `*`). Its ACL policy grants the Bindings, their secrets and the federation read only in the namespaces it
  serves, so a release that sets `namespace` must keep `norca-system` (or `*`).

**The first package of each region is only planned:** review it, then apply it with
`norca-deployer gitops sync --object norca-system/federation` and a token of that region
([the first apply](/docs/federation/applying#the-first-apply-and-take-overs)).

**The deployer applies no package and holds no package key.** Publishing stays with `norca-federation`
and the person who holds the signing key.

> [!NOTE]
> **Planned:** `authoritative_region` and `replication_token_file` are removed from the block, together
> with the authoritative mode of the servers.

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
| [Stack plan and apply on the servers](/docs/rigger/lifecycle) | A region's apply: a stack run with `Federation = true` |
| [Releases](/docs/rigger/releases): ownership, drift, revisions | The resources of a package belong to the releases of the stack `federation` in `norca-system`; drift is found and healed per region |

**What a federation stack run adds:** the flag `Federation` of the
[stack request](/docs/api/rigger-stacks#the-request), which makes the servers

- accept only the stack `federation` of `norca-system`, which names no region, and evaluate it in their
  own region;
- run the kind and field check at the plan render and at the apply render;
- refuse to take over a resource no release owns, unless the binding sets `adopt`;
- hold the deletions and changes that stop work, marked `held`, until a run with `PruneGuarded`;
- record the package object the run applied (`FederationObject`) in the operation, so the pruning keeps
  that object and the retention of operations keeps that apply.

The [package](/docs/federation/packages#what-a-package-is) is therefore always the stack `federation` of
the namespace `norca-system`: `norca-federation publish` and the origin refuse another name or namespace,
and a stack that names a region.

### Rigger bundles and registries

- **A configuration package is not a Rigger bundle.** A bundle is the offline form of modules; a package
  is a stack whose modules are already copied in.
- **Registries.** `Registry` objects in a package give every region the same registries of modules.
  A planned registry notice on `norca.federation.registry.<region>` (stream `FED_REGISTRY_<region>`) then
  lets the other regions sync a registry of the same name when it changed in one region. A notice for a
  registry a region does not have is ignored, and a repeated notice is ignored by its revision.

## Federation and GitOps

[GitOps](/docs/gitops) applies a stack from a Git repository; a federation applies a stack from the
bus. The same operator does both:

| | GitOps binding | Federation binding |
| --- | --- | --- |
| **Source** | A Git repository or a published stack of a registry | The pointer and the package in the region's own bus |
| **Trigger** | A push, a poll, a request | The `Federation` events of the region, the poll of the pointer at `policy.poll_interval`, a request |
| **Signature** | PGP on the commit or tag | Cosign on the package digest, bound to the epoch and version |
| **What it may hold** | Anything a stack may hold | Configuration kinds only |
| **Regions** | One region per binding; another region needs its own binding and repository access | Every region of the federation, each with its own binding, applying the same version |

**Git can stay where it is useful:** a repository can hold the package directory, and a CI pipeline can run
`norca-federation publish` after a merge. Git is then before the publish, not between the origin and the
regions.
