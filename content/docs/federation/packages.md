---
title: "Configuration packages"
linkTitle: "Configuration packages"
weight: 5
description: "The configuration package of a federation: a vendored, signed Rigger stack of configuration kinds, what it may and may not hold, the values of each region, its format and signature, how it is published at the origin and the commands of norca-federation."
---

> [!IMPORTANT]
> **Planned.** Configuration packages, their server endpoints and the `norca-federation` program are not
> built yet. The transport they travel on is available: see [how federation works](/docs/federation/architecture).
> This page describes the agreed design; names and flags may still change before it is built.

A **configuration package** is what a federation distributes: one version of the platform configuration
that every region applies. It is called a configuration package to keep it apart from a
[Rigger bundle](/docs/rigger/glossary), the offline form of Rigger modules.

## What a package is

A package is a **self-contained [Rigger stack](/docs/rigger/writing-a-stack) directory**:

- `stack.hcl`, its modules and its lock file, as any stack;
- **vendored:** every module and part source that points at a registry, OCI or Git is fetched when the
  package is published and rewritten to a local child directory. The stack digest then covers
  everything that is applied, and a region fetches nothing when it applies a package. A remote source
  left in a package is refused by the servers;
- **one values file per region**, `regions/<region>.vars.hcl`, for the values that differ between regions.

```text
platform-config/
  stack.hcl
  rigger.lock
  modules/                 # vendored: the modules of registries, OCI and Git, copied in
    namespaces/
    acl/
    quotas/
  regions/
    eu.vars.hcl
    us.vars.hcl
    ap.vars.hcl
```

**The region file.** A region applies the package with its own file as the values of the stack run. A
package without a file for a region applies its defaults there. A `Tenant`'s quota has a `region "<r>"`
block per region: a package writes the block of every region it serves, or takes the limit from the
region file.

## What a package may hold

A package carries **data, never workload** (the [first boundary](/docs/federation/boundaries)). Its
resources must be of these Rigger resource kinds:

| Allowed | Refused |
| --- | --- |
| `namespace`, `node-pool`, `quota`, `acl-policy`, `acl-role`, `acl-auth-method`, `acl-binding-rule`, `admin-network-policy`, `network-policy`, `service-intention`, `admission-policy`, `object-kind`, `scheduler-config` (without its emergency switches) | `job`, `volume`, hooks, `variable`, `kv-entry`, `external-service`, `autopilot-config` |
| `object` of every built-in kind that holds configuration: `Tenant`, `CertificateIssuer`, `Certificate`, `NodeProvider`, `NodeGroup`, `Registry` | `object` of the built-in record kinds: `Release`, `ReleaseRevision`, `Operation`, `CertificateOrder` |
| `object` of an operator's own kind **when the region's `federation` block lists it** in `allowed_kinds` | `object` of an operator's kind that is not listed |

Also refused in a package:

- the stack's `secret` and `generate` blocks, and the secrets of a release;
- a non-empty secret field of an allowed kind, for example the OIDC client secret of an auth method.
  **Each region sets those itself:** an empty field keeps the live value of the region;
- the `scheduler-config` fields that stop work in a region: rejecting job registration and pausing the
  evaluation broker.

**Why an operator's kind must be listed.** Norca can't tell from an object whether the operator of a kind
it does not know starts jobs. A kind listed in `allowed_kinds` must have an operator that writes data
only. The built-in kinds are allowed by default; their changes that stop work wait for a person in each
region ([deletions that stop work](/docs/federation/applying#deletions-that-stop-work)).

**Where it is checked.** The check is a function of Rigger over the rendered stack. The servers of every
region call it when they render the plan and again when they render the apply, and `norca-federation
publish` calls the same function for each region file to refuse early. **The servers' check is the
authority:** a package that a modified publisher let through is still refused in every region.

## Format and signature

- **Digest:** the package is digested with the stack digest of Rigger, which covers every file,
  vendored modules and region files included.
- **Signature:** a [cosign-format ECDSA P-256 key](/docs/rigger/publishing#keys-and-signatures) signs the
  digest, with `module = "federation"` and `version = "<epoch>.<version>"` in the signed payload. A
  region refuses a package whose signed epoch and version differ from the pointer it acts on, so **an
  old signed package can't be replayed as a new version.** Several signatures are allowed.
- **Name:** the object is named by its content, `<epoch>.<version>-<digest>`, and the pointer names it,
  so two publishers can't overwrite each other's archive.
- **Size:** at most 8 MiB. The object store splits it into chunks; the `max_payload` of the bus (1 MiB)
  is unchanged.

## Publishing a version

A version is published **once, at the origin**; every region sees it through its mirror.

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operator
    participant F as norca-federation
    participant S as Origin servers (leader)
    participant O as fed-packages (object store)
    participant K as fed-config (KV bucket)
    Op->>F: publish #lt;dir#gt; -key #lt;cosign key#gt; -message "..."
    F->>F: vendor the remote sources into the directory
    F->>F: check the kinds and fields for every region file
    F->>F: digest the stack, sign {federation, epoch.version}
    F->>S: PUT /v1/federation/package (a publish token)
    S->>S: check size, names, vendoring, kinds and fields
    S->>K: read the pointer current
    Note over S,K: the new pair must be the current one plus one version
    S->>O: write the object #lt;epoch#gt;.#lt;version#gt;-#lt;digest#gt;
    S->>K: write current = {epoch, version, digest, object}, with the revision check
    S->>K: write history.#lt;epoch#gt;.#lt;version#gt; (signer, message, time)
    S-->>F: the new pointer
    Note over K: the mirrors of every region receive the object and the pointer within seconds
```

1. **Vendor and check locally.** `publish` fetches every remote source into the directory, checks the
   kinds and fields for each region file and refuses early.
2. **Sign.** The digest of the stack and the pair `(epoch, version)` are signed with the cosign key. The
   key stays on the publisher's machine: no region and no deployer holds it.
3. **Send.** The archive goes to `PUT /v1/federation/package` of an origin server, with a token whose
   `federation` rule is `publish`.
4. **Check on the servers.** The leader of the origin checks the size, the names, the vendoring and the
   kinds again. It requires the new `(epoch, version)` to be the current pair plus one version, and
   serializes publishes, so two publishers racing for the same version can't both win.
5. **Write.** The object first, then the pointer `current` with the revision check of the KV bucket, then
   the history entry. A pointer never names an object that was not written.

**Where the directory comes from** (a Git checkout, a CI pipeline, an editor) is the operator's choice.
Git is not on the path from the publish to the regions.

## The pointer and the history

The KV bucket `fed-config` holds:

- the key **`current`**: the pointer `{epoch, version, digest, object}` of the version every region should
  apply;
- the keys **`history.<epoch>.<version>`**: who signed the version, its message and when.

**Pointers are ordered by `(epoch, version)` as a pair.** The epoch rises by one when the origin moves
([moving the origin](/docs/federation/origin#moving-the-origin)); the version rises by one with every
publish. A region never applies a pair that is not greater than the last pair it applied.

**Retention:** every region keeps the 10 newest objects and history keys, and always the object that
`current` names ([retention](/docs/federation/architecture#retention-and-storage)).

## Server endpoints and ACL

No token connects to the bus account that carries the packages. The servers expose it:

| Endpoint | Who | What |
| --- | --- | --- |
| `PUT /v1/federation/package` | `federation { policy = "publish" }`, origin only | publishes a version, as above |
| `GET /v1/federation/current`, `/v1/federation/history` | `read` | the pointer and the history from the region's own bucket |
| `GET /v1/federation/package/<name>` | `read` | the archive from the region's own store |
| `GET /v1/federation/capacity` | `read` | the capacity summaries of every region ([advice](/docs/federation/advice)) |
| `POST /v1/federation/origin/check` | `publish` | the pointer of this region, for `origin check` |

- **A new ACL policy block:** `federation { policy = "read" | "publish" }`. A management token has
  `publish`.
- **A new event topic `Federation`:** the leader of each region follows its `fed-config` and emits
  `FederationPointerChanged` with the pointer when `current` changes, and `FederationOriginPromoted`
  when its region becomes the origin. A token with `federation { policy = "read" }` reads it from the
  [event stream](/docs/features/event-stream).

## The commands of norca-federation

```text
norca-federation publish <dir> -key <cosign key> [-message <text>]
norca-federation status [-region <r>]
norca-federation history
norca-federation origin check -to <region>
norca-federation place <job file> [-not-region <r>] [-label <k=v>] [-write <region> -out <file>]
norca-federation propose -out <dir>
```

| Command | What it does |
| --- | --- |
| `publish` | Vendors, checks, signs and publishes a directory as the next version, at the origin |
| `status` | The pointer of a region. With `-region r`, the binding status of region `r`, read with a token of that region: one region at a time, nothing kept |
| `history` | The history entries: version, signer, message, time |
| `origin check -to <r>` | Prints the pointer of every mirror it can reach and warns when `<r>` is not the most advanced ([moving the origin](/docs/federation/origin#moving-the-origin)) |
| `place` | Ranks the regions where a job fits, and with `-write` writes the job's variant for one region ([advice](/docs/federation/advice#placing-a-job)) |
| `propose` | Writes changed region files from the capacity of the regions, for a person to review and publish ([advice](/docs/federation/advice#proposals)) |

`norca-federation` **distributes configuration and gives advice only.** It submits no job, applies no
package into a region, and reads no job, deployment or allocation.
