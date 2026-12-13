---
title: "Configuration packages"
linkTitle: "Configuration packages"
weight: 5
description: "The configuration package of a federation: a vendored, signed Rigger stack of configuration kinds, what it may and may not hold, the values of each region, its format and signature, how it is published at the origin, the pointer and the history, the endpoints, the ACL rule, the event topic and the commands of norca-federation."
---

> [!NOTE]
> A package is checked, signed and published at the origin; every region mirrors it within seconds and
> **applies it by itself** ([applying in a region](/docs/federation/applying)). The capacity endpoint and
> the advice commands `place` and `propose` are planned.

A **configuration package** is what a federation distributes: one version of the platform configuration
for every region. It is called a configuration package to keep it apart from a
[Rigger bundle](/docs/rigger/glossary), the offline form of Rigger modules.

## What a package is

A package is a **self-contained [Rigger stack](/docs/rigger/writing-a-stack) directory**:

- `stack.hcl` and its modules, as any stack. **The stack is the stack `federation` of the namespace
  `norca-system`, and it names no region**: each region applies it with a federation run of its own
  region, which runs only that stack;
- **vendored:** every module and part of a source (a registry, OCI or Git) is fetched when the package is
  published and copied into the files of the stack. The stack digest then covers everything a region
  would apply, and a region fetches nothing. A source left in a package is refused by the servers;
- **one values file per region**, `regions/<region>.vars.hcl`, for the values that differ between regions.

You write the stack with its sources and sync it (`rigger stack sync`, which writes its lock file);
`norca-federation publish` vendors it. The vendored form, which is what the servers receive, looks like
this:

```text
platform-config/
  stack.hcl
  variables.hcl
  modules/                     # local modules, kept where they are
    team/
  vendor/modules/              # the modules of sources, one directory per <source>@<version>
    <source>@<version>/
  parts/                       # the published parts, one directory per part
    <part>/
  regions/
    us.vars.hcl                # the values of region us
```

**What vendoring does:**

- it fetches every module and part of a source as the lock file `rigger.lock.hcl` pins it, and rewrites its
  block to the local copy: `./vendor/modules/<slug>` for a module, `./parts/<name>` for a part, where the
  slug is `<source>@<version>` with every other character than letters, digits, `.`, `_` and `-` replaced
  by `_`;
- it leaves out the lock files and every file or directory whose name starts with a dot;
- **it refuses** a local module or part outside the stack directory (the package could not carry it), a
  stack with a `metadata.hcl` (a published stack: take it as a part instead), and a file that would
  overwrite another, such as a stale `vendor/`.

**The region file.** Each region of the federation is checked with its own file as the values of the
stack, and a region without a file with the defaults. **Every variable therefore needs a default**:
`publish` also checks the stack once without values. A file in `regions/` that no region of the federation
reads, such as a misspelled region name, is a warning of the publish. A `Tenant`'s quota has a
`region "<r>"` block per region: a package writes the block of every region it serves, or takes the limit
from the region file.

The `rigger` block of `stack.hcl`:

```hcl
rigger {
  name      = "federation"
  namespace = "norca-system"   # write it out: a block without a namespace is of default
}
```

`norca-federation publish` refuses another name or namespace before it sends anything, and the origin
refuses it too, and a stack that names a region (`a federation stack names no region`).

> [!NOTE]
> A region file changes values only. It can't make something exist in one region and not in the others.

## What a package may hold

A package carries **data, never workload** (the [first boundary](/docs/federation/boundaries)). Its
releases may render only these Rigger resource kinds:

| Allowed | Refused |
| --- | --- |
| `namespace`, `node-pool`, `quota`, `acl-policy`, `acl-role`, `acl-auth-method`, `acl-binding-rule`, `admin-network-policy`, `network-policy`, `service-intention`, `admission-policy`, `object-kind`, `scheduler-config` (without its switches that stop work) | `job` (a hook is a job too), `volume`, `variable`, `kv-entry`, `external-service`, `autopilot-config`, and every kind not in the first column |
| `object` of a built-in configuration kind, matched by group and name: `norca.io/Tenant`, `norca.io/CertificateIssuer`, `norca.io/Certificate`, `norca.io/NodeProvider`, `norca.io/NodeGroup`, `rigger.norca.io/Registry` | `object` of a record kind (`Release`, `ReleaseRevision`, `Operation`, `CertificateOrder`) or a volume kind of one region (`VolumeSnapshotSchedule`, `CSIVolumeRequest`), refused by name in any group, **even when `allowed_kinds` lists it** |
| `object` of an operator's own kind **when the origin's `federation` block lists its name** in `allowed_kinds` | `object` of any other kind |

**How `allowed_kinds` matches.** An entry is a bare kind name, such as `DNSRecord`, and allows that name in
every group. A built-in name in another group, for example `example.io/Tenant`, is an operator's kind: it
passes only when `allowed_kinds` lists `Tenant`.

Also refused in a package:

- the stack's `secret` blocks, the secret items of a release, and every generated value: each region
  keeps its own secrets and would generate its own values;
- the OIDC client secret of an auth method (`oidc_client_secret`). **Each region sets its secrets itself;**
- the `scheduler-config` switches that stop work in a region: `reject_job_registration` and
  `pause_eval_broker`;
- a module or part of a source, which vendoring should have copied in.

**Why an operator's kind must be listed.** Norca can't tell from an object whether the operator of a kind
it does not know starts jobs. A kind listed in `allowed_kinds` must have an operator that writes data
only.

**Where it is checked.** The check is a function of Rigger over the evaluated stack:

1. `norca-federation publish` calls it once without values and once with each region file, and stops at
   the first refusal, naming the region.
2. **The servers of the origin call it again for every region of the federation**, with the region's file
   (or none), the region as `rigger.region` and the origin's `allowed_kinds`, and report the refusals of
   every region together, each with its region. The stack is evaluated in a process of its own, never in
   the server's process.
3. **Each region checks it again** when it plans and applies the package, with its own `allowed_kinds`
   ([what the servers check](/docs/federation/applying#what-the-servers-check)).

**The servers' check is the authority:** a package that a modified publisher let through is still refused.

## Format and signature

- **Digest:** the stack digest of Rigger over the vendored stack, which covers every file, the vendored
  modules and the region files included.
- **Envelope:** an uncompressed tar with exactly one `stack.tar.gz` (the stack) and the signatures
  `signatures/0.json`, `1.json` and on, at most 64; no other entry, directory or link.
- **Signature:** a [cosign-format ECDSA P-256 key](/docs/rigger/publishing#keys-and-signatures) signs the
  digest, with `module = "federation"` and `version = "<epoch>.<version>"` in the signed payload. **A
  signature counts only for the pair it names**, so an old signed package can't be published again as a
  new version.
- **Name:** the object is named by its content, `<epoch>.<version>-<digest>`, and the pointer names it.
- **Size:** at most 8 MiB for the envelope; the body of the publish request at most 12 MiB (the envelope
  travels as base64). The object store splits it into chunks; the `max_payload` of the bus (1 MiB) is
  unchanged.

**What the origin checks of the signature.** The publish request carries the public keys of its signers.
The origin requires at least one signature by one of them over the digest, for the pair being published,
and records the key IDs (`sha256:` and the SHA-256 of the key) in the history. **Which keys a region trusts
is the region's own choice**, made in the `trusted_keys` of its [binding](/docs/federation/applying#the-federation-binding).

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
    F->>F: vendor the remote sources in memory
    F->>F: check the kinds and fields for every region file
    F->>F: digest the stack, sign {federation, epoch.version}
    F->>S: PUT /v1/federation/package (a publish token)
    S->>S: check size, names, vendoring, kinds and fields
    S->>K: read the pointer current
    Note over S,K: the new pair must be the next one: the current plus one version, never below the history
    S->>O: write the object #lt;epoch#gt;.#lt;version#gt;-#lt;digest#gt;
    S->>K: write current = {epoch, version, digest, object}, with the revision check
    S->>K: write history.#lt;epoch#gt;.#lt;version#gt; (signer, message, time)
    S-->>F: the new pointer
    Note over K: the mirrors of every region receive the object and the pointer within seconds
```

### What norca-federation does

1. **Reads the signing key** first, so a wrong password fails before anything else.
2. **Vendors the stack** in memory. The stack is read from the root of the Git repository that holds the
   directory, so a local module outside the directory is named as such. The directory is not changed;
   `-vendor-out <dir>` also writes the vendored stack into a new or empty directory, for review.
3. **Checks it** without values and with each region file. The program does not know the federation's
   `allowed_kinds`: give each with `-allowed-kind`.
4. **Reads the state** of the region it talks to (`NORCA_REGION`). It refuses when that region is not the
   origin, and when the server reports no next pair.
5. **Signs** the digest for the next pair `(epoch, version)`, with one key. The key stays on the
   publisher's machine: no region and no deployer holds it.
6. **Packs** the stack and the signature into the envelope, at most 8 MiB.
7. **Sends** it to `PUT /v1/federation/package` with the pair, the digest, the public key and the message,
   with a token of the origin whose `federation` rule is `publish`.

### What the origin does

The request goes to the Raft leader of the origin, which serializes its publishes and checks, in order:

1. the pair, the digest and the object name, a message of at most 4 KiB, at most 64 public keys;
2. the envelope, and that its stack loads at the root of its files, is the stack `federation` of
   `norca-system`, names no region, and has the digest of the request;
3. a signature for the pair by one of the keys given;
4. the package in **every region of the federation** ([where it is checked](#what-a-package-may-hold));
5. the pair is **the next pair** ([below](#the-next-pair)), read right before the writes;
6. that it still leads the region, and that the `federation` block was not changed by a reload meanwhile:
   the origin, the regions and the allowed kinds the package was checked for.

**Then it writes:** the object first, then the pointer `current` with the revision it read (a concurrent
publish loses with a conflict), then the history key of the pair. A pointer never names an object that
was not written. A history key written after the pointer is the last step: when it fails, the version is
published and the answer carries a warning.

**Where the directory comes from** (a Git checkout, a CI pipeline, an editor) is the operator's choice.
Git is not on the path from the publish to the regions.

### The answers of a publish

| Code | When | What to do |
| --- | --- | --- |
| `200` | Published: the pointer and the warnings | |
| `400` | Federation not configured, the region is not the origin, an invalid pair or digest, a message over 4 KiB, a package over 8 MiB, an invalid envelope or key, a stack that is not at the root, is not the stack `federation` of `norca-system`, names a region or has another digest, no signature for the pair, a package refused in a region | Fix the package or the request |
| `403` | The token has no `federation` rule `publish` | Use a token of the origin with `publish` |
| `409` | The pair is not the next pair; no next pair exists (the version would overflow); another publish wrote the pointer meanwhile; a reload changed the origin, the regions or the allowed kinds during the checks | Publish again: `norca-federation` reads the next pair anew. **Nothing was published** |
| `413` | The request body is over 12 MiB | Make the package smaller |
| `503` | The server no longer leads the region, the origin's `fed-config` is still a mirror (a [promotion](/docs/federation/origin#moving-the-origin) is not done), or the bus can't be used now | Publish again later. **Nothing was published** |

> [!NOTE]
> An object written by a publish whose pointer was then refused stays in the store. It carries the pair
> the publish tried, so the [pruning](/docs/federation/architecture#retention-and-storage) removes it once
> ten newer versions exist.

## The pointer and the history

The KV bucket `fed-config` holds:

- the key **`current`**: the pointer `{epoch, version, digest, object}` of the newest version;
- the keys **`history.<epoch>.<version>`**: who signed the version (the key IDs), its message and when;
- the key **`lineage`**: the [lineage](/docs/federation/origin#the-lineage-of-the-configuration) of the
  configuration, written once when a region makes the bucket fresh. It is no pointer and no history key.

**Pointers are ordered by `(epoch, version)` as a pair.** The epoch rises by one when the origin moves
([moving the origin](/docs/federation/origin#moving-the-origin)); the version rises by one with every
publish.

### The next pair

The pair a publish must take is computed by the origin:

- **with a pointer:** its version plus one, in the epoch of the pointer, or in the epoch a promotion
  recorded when that is higher;
- **without a pointer:** version 1 of the recorded epoch, or `(1, 1)` when none is recorded;
- **never at or below the history:** when that pair is not above the highest pair among the history keys,
  the next pair is that highest pair plus one version. **A pointer that is gone, invalid or lower than the
  history can't lead a publish below the versions already published.**

When the version to raise is already the highest number, no pair is next: every read reports the zero
pair with a warning, and every publish is refused with `409`.

### History keys are created once

- A history key is **created, never overwritten:** when an entry exists for the pair already, it is kept
  and the publish reports it as a warning.
- A value on a history key that is no valid history entry is not counted, not listed, and replaced by the
  next publish of that pair (the server logs it).
- A value on `current` that is no valid pointer is shown as no pointer with a warning, and replaced by the
  next publish.

**Retention:** every region keeps the 10 newest objects and history keys, and always the object that
`current` names and the object it last applied ([retention](/docs/federation/architecture#retention-and-storage)).

## Server endpoints and ACL

No token connects to the bus account that carries the packages. The servers expose it:

| Endpoint | Who | What |
| --- | --- | --- |
| `PUT /v1/federation/package` | `federation { policy = "publish" }`, origin only | Publishes a version, as above. Answers `Pointer` and `Warnings` |
| `GET /v1/federation/current` | `read` | The state of the region's copy: `Region`, `Origin`, `Regions`, `Pointer` (`null` without one), `Next` (the pair the next publish takes), `Mirror` (whether the copy is a mirror), `Warnings` |
| `GET /v1/federation/history` | `read` | The history entries, newest first: `Pair`, the signer, the message and the time |
| `GET /v1/federation/package/<name>` | `read` | The envelope, as `application/octet-stream`. `400` for a name that is not `<epoch>.<version>-<digest>`, `404` when the region's store does not hold it |
| `POST /v1/federation/origin/check` | `publish` | The region, its pointer, whether its copy is a mirror and the warnings, for `origin check` |
| `GET /v1/federation/capacity` | `read` | Planned, with the [capacity summaries](/docs/federation/advice) |

```json
{
  "Region": "us",
  "Origin": "eu",
  "Regions": ["eu", "us", "ap"],
  "Pointer": {"epoch": 1, "version": 3, "digest": "sha256:9f2c…", "object": "1.3-sha256:9f2c…"},
  "Next": {"epoch": 1, "version": 4},
  "Mirror": true,
  "Warnings": []
}
```

**Reading from any region.** The reads are answered by the server the request reaches, from **its own
region's copy**: the sources in the origin, the mirrors elsewhere. A region whose stream does not exist yet
answers no pointer, the next pair `(1, 1)` and a warning. A request for another region (`?region=`) is
forwarded there, but **a token is valid only in the region that made it** when every region has its own
ACLs: read a region with a token of that region.

**Other answers:** `400` on a server without the `federation` block (`federation is not configured`), `503`
when the bus or its federation streams can't be used now.

**The ACL rule.** A policy grants the federation with an operator-level block, not scoped to a namespace:

```hcl
federation {
  policy = "read"   # or "publish", "deny"
}
```

- `read` reads the pointer, the history and the packages, and the `Federation` event topic;
- `publish` includes `read`, and publishes and runs the origin check;
- `deny` wins over the others when several policies of a token name the block; a management token has
  `publish`.

**The event topic `Federation`.** The leader of each region watches its own copy of `fed-config` and
emits on the [event stream](/docs/features/event-stream):

| Type | Key | When |
| --- | --- | --- |
| `FederationPointerChanged` | The object of the pointer | The pointer changed: a publish, or a promotion that wrote it with a new epoch |
| `FederationOriginPromoted` | The region | The region became the origin: the epoch it recorded and the pointer it wrote |

The payload holds `Region`, `Epoch` and `Pointer`. The events are in no namespace; subscribing takes a
token whose `federation` rule is `read` or `publish`.

## The commands of norca-federation

`norca-federation` is a program of the [deployer](/docs/deployer): `make build` in its repository writes
`bin/norca-federation` beside `bin/norca-deployer`, as does
`go build -o bin/norca-federation ./cmd/norca-federation`.

```text
norca-federation publish <dir> -key <file> [-message <text>] [-allowed-kind <k>]... [-vendor-out <dir>]
norca-federation status [-region <r>]
norca-federation history
norca-federation origin check -to <r> -region-token <r>=<file>...
norca-federation version
```

| Command | What it does |
| --- | --- |
| `publish` | Vendors, checks, signs and publishes the stack directory as the next version, at the origin. `-key` is the encrypted private signing key; `-message` goes into the history entry; `-allowed-kind` (repeatable) gives the federation's `allowed_kinds` to the local check; `-vendor-out` also writes the vendored stack for review |
| `status` | The state of the federation as one region holds it. `-region r` asks region `r` with the token in use |
| `history` | The published versions, newest first |
| `origin check -to <r>` | Asks every region it has a token file for (`-region-token <region>=<file>`, repeatable, at least that of `-to`) for its pointer, and warns when `<r>` is not the most advanced ([moving the origin](/docs/federation/origin#moving-the-origin)) |
| `version` | The version of the program |

**The environment:**

- the Norca API as the `norca` command reads it: `NORCA_ADDR`, `NORCA_TOKEN`, `NORCA_REGION` and the TLS
  variables. **Every command needs a token of the region it asks;**
- `NORCA_FEDERATION_KEY_PASSWORD`: the password of the signing key (empty: the key has none);
- `RIGGER_CACHE_DIR` (default: `rigger` in the user's cache directory) and `RIGGER_GLOBAL_REGISTRY`, as for
  the `rigger` command. A Git repository over SSH is read with the keys of the SSH agent, any other
  anonymously.

**Exit codes:** `0` done, `1` failed (or `origin check` warned), `2` a command line that is not one.

### Output

`publish` prints the pointer it wrote; the warnings of the servers go to standard error as `warning: ...`:

```text
Published 1.4
  digest sha256:9f2c…
  object 1.4-sha256:9f2c…
```

`status` prints the region and its role (`origin`, or `mirror` for a copy that is a mirror), the regions
(sorted), the pointer or `none`, the next pair or `none`, and one `warning:` line per warning of the
server. Then it shows the region's [configuration binding](/docs/federation/applying#status-and-events),
the Binding `norca-system/federation`:

- `Binding:` its phase, `not written yet` in a region without it, or `no status yet` before
  `norca-gitops` ran it;
- `Applied:` the revision it applied last, `e<epoch>.v<version>-<digest prefix>`, or `none`;
- `Error:` its last error, when it has one;
- one `Held:` line per resource its runs hold.

```text
Region:  us (mirror)
Origin:  eu
Regions: ap, eu, us
Pointer: 1.4
  digest sha256:9f2c…
  object 1.4-sha256:9f2c…
Next:    1.5
Binding: InSync
Applied: e1.v4-9f2c0a7b31d8
Held:    namespace/team: namespace
```

**A Binding that cannot be read does not fail the command:** its one line says why, for example
`Binding: this token may not read gitops.norca.io/Binding objects in norca-system (the Binding norca-system/federation)`,
and the state of the federation is printed as always.

`history` prints one line per version: the pair, the time (UTC), the signers and the message, or `no
versions published`:

```text
1.4  2026-12-12T10:15:02Z  sha256:3b1e…  raise the quota of team
1.3  2026-12-11T16:40:51Z  sha256:3b1e…  first package
```

`origin check` prints one line per region in name order: `<region>: <epoch>.<version> origin|mirror`,
`<region>: no pointer origin|mirror`, or `<region>: error: <error>` for a region that is down or refused
its token; the warnings of a region follow its line as `warning: <region>: ...`. See
[moving the origin](/docs/federation/origin#moving-the-origin) for its warnings.

`norca-federation` **distributes configuration only.** It submits no job, applies no package in a region,
and reads no job, deployment or allocation. The advice commands `place` and `propose` are planned
([advice](/docs/federation/advice)).
