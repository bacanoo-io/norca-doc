---
title: "Rigger Stacks HTTP API"
linkTitle: "Rigger Stacks"
description: "The servers plan, apply and destroy stacks of Rigger, sent as a package with every source or named as a published stack, and answer which stacks changed since their last apply; an apply or a destroy runs on the leader as an operation, with its full log on the system bus."
---

The servers run every **stack** of Rigger, the package manager: a published stack (of the global
registry or a git repository), which they fetch themselves, or a stack sent as a
[package](#the-package), with every source it uses. A plan and the status of a stack answer at once;
**an apply and a destroy run on the leader as an operation**, an object of the kind
`rigger.norca.io/Operation` in the namespace of the stack, and answer with it at once. The Go client is
`client.Rigger()` in `github.com/bacanoo-io/norca/norca/api`.

Every request is in the namespace of the stack (the `namespace` query parameter or
`X-Nomad-Namespace`); a stack of another namespace is refused. **A stack runs on the servers of its
region**: a stack of another region is refused with `400` and `region <b> is not served here: every
region is its own cluster; send the request to an address of region <b>`, and a stack without a region
is of the region of the servers, so the same stack serves every region. The servers take the
[values of that region](#the-values-of-a-region) from the stack. The releases are applied through the
[release API](/docs/api/releases) with the caller's token.

**The servers evaluate the stack in a process of their own**, one per plan, status, apply or destroy,
bounded by the [`rigger` block](/docs/configuration/rigger#the-process-of-the-evaluations). An evaluation
past its memory or its time fails that call or operation with `the evaluation process ended: ...`, not the
server; [`GET /v1/rigger/info`](/docs/api/rigger-info) reports the limits.

## The request

| Field | Meaning |
| --- | --- |
| `Source`, `Version` | A published stack: `<namespace>/<name>` of the global registry, or a git address; `Version` is a version constraint. A stack of the global registry needs a [sync](/docs/api/rigger-registries#sync-a-registry) of the registry `global`. |
| `Files` | A stack sent as a [package](#the-package) instead (base64 in JSON): the archive `norca rigger` makes of a stack directory and every source it uses (`Engine.Package` of the Go library). An upload that is not a package is refused: `the stack is not a package: send it with norca rigger`. |
| `Values`, `ValuesJSON` | The values of the variables: a values file (HCL), or the same as one JSON object, a member per variable, as a form sends them (`"ValuesJSON": {"count": 2}`). Both give the same values, so the same release. One of them at most. |
| `Prune` | An apply uninstalls the releases the stack no longer has: those it owns whose block is gone. A release that is written with `enabled = false` is still of the stack: if it was installed before, it **stays installed** and is not pruned. The plan shows it once, as `disabled` with the revision that stays, and warns when the stack has another version of its module than the one installed. |
| `Adopt` | An apply takes over what its plan shows as taken over: the releases another manager applied or another stack owns, the resources another release owns (the `owner` of a change), and the objects that exist and no release owns (the `owner` `(no release)`). A release that became another's after the plan is refused (409), not taken over. |
| `PurgeSecrets` | An apply or a destroy deletes the secrets and the secret engines of the namespaces that its releases delete. Without it such an operation is refused (409) with the names of the namespaces, before it starts. They can't be restored. The operation records it (`purgeSecrets` of its spec). |
| `Origin` | Where a stack sent as a package came from; only with `Files`. See [the origin](#the-origin-of-a-stack-sent-as-a-package). |

The token needs object `read` on `rigger.norca.io/Release` in the namespace for `plan` and `status`, and
object `write` for `apply` and `destroy`. A plan writes nothing and reads with the caller's token what it
compares (`read-job` for jobs, `read` on the paths of Variables, `read-secret` for the stack's secrets and
its generated values at `rigger/stacks/<stack>/generated`, and in the namespace of a part that names its
own); see the [plan of a release](/docs/api/releases#plan-release). **A package needs no right on the
registries**: the servers fetch nothing for it. For a published stack the token also needs:

- object `read` on `rigger.norca.io/Registry`;
- **read on the Variable of `authSecret`** of each private registry the stack uses, also when the
  content comes from the cache of the servers or from a bundle.

| Method | Path | Answers |
| --- | --- | --- |
| `PUT`, `POST` | `/v1/rigger/stack/plan` | the plan: its `region`, the `region_file` it took ([the values of a region](#the-values-of-a-region)), the action of each release (`install`, `upgrade`, `unchanged`, `remove`) with its `drift`, `warnings`, `takes_over` and `changes` (each with its `namespace`, its `owner` when another release owns it or `(no release)` when the object exists and no release owns it, the `error` of a change the servers would refuse, `not_checked` of one not checked for a right of the token, and `purge`, the counts of the secrets that go with a namespace that is deleted), the values an apply generates, the secrets with their `namespace` |
| `PUT`, `POST` | `/v1/rigger/stack/status` | the releases the stack owns, their current revision and their drift |
| `PUT`, `POST` | `/v1/rigger/stack/apply` | the operation of the apply, started |
| `PUT`, `POST` | `/v1/rigger/stack/destroy` | the operation of the uninstall of the releases of the stack, started |
| `PUT`, `POST` | `/v1/rigger/stack/check` | which of many stacks changed since their last apply; see [check which stacks changed](#check-which-stacks-changed) |

```shell-session
$ curl -X PUT -H "X-Nomad-Token: $TOKEN" "https://localhost:4646/v1/rigger/stack/apply?namespace=shop" \
    -d '{"Source": "acme/shop", "Version": "~> 1.2", "Values": "replicas = 3\n"}'
```

## The package

**A stack in a directory travels to the servers as one package.** The client (`norca rigger`, the
deployer, the GitOps operator) resolves the stack and every source it uses on its own machine, with its
own credentials, and packs the result. The servers evaluate exactly that package, in their region. The
archive (gzip, tar) holds:

- the files of the stack directory, its lock file included, and those of its local modules and parts,
  which may lie outside the stack directory (a region stack's `../../fleet` part); files and
  directories whose name starts with a dot are left out;
- every module and part of a source (a registry, a published stack, git, OCI) as it was fetched,
  unchanged, in `.rigger-sources/modules/<slug>/` or `.rigger-sources/parts/<slug>/`, where `<slug>` is
  `<source>@<version>` with every character outside `[A-Za-z0-9._-]` written as `_`; the modules that
  the lock file of a local part pins are among them;
- `rigger.package.json`, the manifest (`"format": "rigger.norca.io/package/v1"`): for each source the
  release or part it makes, its `kind` (`registry`, `published`, `git`, `oci`, `local`), `source`,
  `version`, tree `digest`, `signatures` and `dir`.

The same stack gives the same bytes, so the same package digest. **A package is at most 16 MiB
compressed, 64 MiB of files, and 4096 files.** One past a limit is refused before it is sent, with the
limit it exceeds and its five largest files:

```text
the package is 17.2 MiB compressed, over the limit of 16 MiB; the largest files: ...
```

**The servers fetch nothing for a package, and trust nothing the client says of it:**

- **Every digest is computed again** from the files in the package, and must be the digest the lock
  file and the manifest record. The manifest is matched release by release with the loaded stack.
- **Signatures are checked** where the `trust` block of the stack, the `trustedKeys` of a registry of
  the cluster, or the namespace of the global registry require them. **Local files can't be signed**: a
  local module or part, and the plain files of the stack, under a rule that requires a signature are
  refused, as an unsigned module is. The modules a local part's lock file pins are checked by the trust
  of the part and by the trust of the stack that takes it, whose rule is that of its registry of the
  same repository (not of the same name), else its default rule.
- **A version of the global registry** must be listed in the index the servers synced, with its digest,
  and not be blocked. **Servers whose global registry has no good sync yet refuse every global
  source** with `503`: `the global registry has no good sync yet; run norca rigger registry sync
  global`. A retry does not help; a sync does. A server that did not run the sync itself, such as a new
  leader, fetches the index at the commit of the last good sync, which every server knows. When that
  fetch fails, the `503` names the failure (`the index of the global registry at its last sync is not
  on this server, and fetching it failed: ...`). A caller that may not read the registries gets one
  sentence that names only the source and the version.
- **A module of a registry of the cluster** whose files differ from the registry's copy at the commit
  of its tag is refused: `<release>: the files of <source> <version> differ from the registry's copy at
  <commit>`.

### The sources admission sees

The servers record what they checked of each source, and an
[admission rule](/docs/other-specifications/admission-policy) reads it as `release.sources`: a list of
`{kind, source, version, signed}`, the source without credentials.

- **`kind` is `registry` only when the servers vouch for it**: a version the synced index of the global
  registry lists, or a version of a registry of the cluster that its **copy** holds, with the same
  files. Otherwise a source of a registry block, or of an unregistered repository, is `git`. The other
  kinds are `published` (a part of a published stack), `oci` and `local`.
- **The copy of a git registry is the registry at its last sync.** A version counts as the registry's
  only when its tag names the commit the lock file records, and that commit is the commit of the
  registry's last good sync or one before it. So **a tag made after the last sync is `git` until the next
  sync**, on every server alike, and **a git registry that was never synced gives `git` sources only**.
  - A server that did not run the sync fetches the commit of the last sync into its mirror first; when
    that fetch fails, the sources of the registry are `git`, with the warning `the copy of the registry
    <name> at its last sync could not be fetched, ...`.
  - A request checks at most 64 such copies; a source past them is `git`, with a warning.
- **The plain files of a stack are a `local` source**: the release `<stack>`, source `.`. A local
  module and a local part with plain files are `local` too. So a rule that admits only signed registry
  sources refuses plain files, as it refuses a local module. A published stack fetched by name signs
  its plain files as it signs the stack.
- **A local part without plain files is no source of its own**: its `stack.hcl` is a file of the stack.
  The modules its lock file pins keep their kind (`registry`, `git`), version and signatures, so a fleet
  of signed registry modules passes such a rule.
- **`signed` counts only keys the servers hold**: the `trustedKeys` of a registry of the cluster and the
  keys of the namespace of the global registry. A key of the stack's own `trust` block lets a source
  load where a signature is required, but never makes it signed: the client writes that block. A local
  source is never signed, unless a published stack holds it.
- **Every release a server evaluates is `serverRendered`** (`release.pack.serverRendered`): from a
  package, a stack fetched by name, or an install. Only a direct write of the
  [release API](/docs/api/releases) is not. Where the content came from is `release.sources`.
- **A revision keeps its sources**, so a rollback presents them to admission again, and a rule on
  `release.sources` admits a rollback as it admitted the apply. A revision without sources, and a
  direct write of the release API, present none: a rule that reads them fails, and the release is
  denied.

```hcl {filename="signed-registry-only.hcl"}
name   = "signed-registry-only"
action = "deny"
match {
  namespaces = ["prod-*"]
  resources  = ["release"]
}

rule {
  expression = "release.sources.all(s, s.kind == 'registry' && s.signed)"
  message    = "Only signed modules of a registry of the cluster"
}
```

## Refusals and diagnostics

A refusal of `/v1/rigger/stack/*` or `/v1/rigger/install` that comes from the stack or the module (a
file that does not load, a value of the wrong type, a source that fails its check) carries
diagnostics. A client that asks for JSON (`Accept: application/json`) gets them in the body, beside the
text of the error; other clients get the text as before.

```json
{
  "Error": "Stack not loaded; stack.hcl:3,1: Unsupported block type.",
  "Diagnostics": [
    {"Severity": "error", "Summary": "Unsupported block type", "Detail": "...",
     "Filename": "stack.hcl", "Line": 3, "Column": 1}
  ]
}
```

| Field | Meaning |
| --- | --- |
| `Severity` | `error` or `warning` |
| `Summary`, `Detail` | What is wrong, and the detail |
| `Filename`, `Line`, `Column` | Where it starts, as the package names the file; empty for a diagnostic of the servers |

`norca rigger` writes each as `file:line,col: summary` with its detail. The Go client returns such an
error as an `api.RiggerError`, an `UnexpectedResponseError` with its `Diagnostics`.

## Check which stacks changed

A client that runs many stacks, such as the [GitOps of the deployer](/docs/gitops/stack-bindings),
asks the servers in one request which of them changed since their last apply, and sends only those.
The servers keep a record of each stack (its namespace and name): the package digest, the hash of the
values, the digest of what the servers add to the evaluation (the version of their Rigger, their region
and the settings the evaluation reads), and the releases and secrets the last apply left. The record is
written in the same Raft apply as the start and the end of each operation of the stack, and deleted by
a destroy of the stack or the deletion of its namespace. Each write is a
[`RiggerStack` event](/docs/api/events#norca-extensions), without the hash of the values and the
modify indexes of the secrets: **no endpoint returns them**, and the check compares them inside the
servers.

| Method | Path | Produces |
| --- | --- | --- |
| `PUT`, `POST` | `/v1/rigger/stack/check` | `application/json` |

| Blocking Queries | ACL Required |
| --- | --- |
| `NO` | object `write` on `rigger.norca.io/Release` in the namespace of a stack for its answer, the right of an apply; any other token gets `send` without a reason |

```json
{
  "Stacks": [
    {"Namespace": "shop", "Stack": "shop", "PackageDigest": "sha256:...", "ValuesHash": "sha256:..."}
  ]
}
```

- **A request holds at most 1000 stacks**; a larger run sends several. More is refused (`400`), and so
  is a stack without a name or a namespace with `*`. An empty `Namespace` is that of the request.
- `PackageDigest` is the SHA-256 of the package archive (`Package.Digest` of the Go library), and
  `ValuesHash` the hash of the values (`api.RiggerValuesHash`). The servers render nothing for a check.
- **The answers** are in the order of the stacks, `{Namespace, Stack, Answer, Reason}`:

| Answer | Reason | Meaning |
| --- | --- | --- |
| `unchanged` | | The last apply succeeded in full, with this package and these values, on servers that evaluate as they did then, and everything it put in place is still as it left it. |
| `send` | `new` | The servers have no record of the stack: never applied, destroyed, or the record is lost. |
| `send` | `package` | The package differs from the one applied. |
| `send` | `values` | The values differ from those applied. |
| `send` | `servers` | The servers evaluate otherwise since: another version of Rigger, or another setting the evaluation reads. |
| `send` | `failed` | The last apply did not succeed in full, or still runs. A release to remove that an apply without `Prune` kept counts as failed, until an apply with `Prune` removes it. |
| `send` | `missing` | Something the last apply put in place is not as it left it: a release is gone, is another's, or has another revision (a rollback, a write by another); a secret of the stack is gone or was written since; the secret of its generated values is gone. |
| `send` | (none) | The token may not apply releases in the namespace of the stack: the answer tells nothing of it. |

- **Only a token that may apply gets the real answer**: object `write` on `rigger.norca.io/Release` in
  the namespace of the stack, the right of a stack apply. **A token that may only read gets `send`
  without a reason for every stack**, so a check can't test a guess of the values of a stack. A run
  with such a token (a plan token) sends and plans every stack, as with `--full`.
- **Drift is no change to a check**: it works from the stored revisions, not from uploads. A release
  whose resources drifted is seen by its status and its plan.
- **A release or a secret the token may not read counts as unchanged**, so that the answer tells
  nothing of it.
- A published stack has no package digest: its record holds none, and a client sends it every time.

```json
{
  "Results": [
    {"Namespace": "shop", "Stack": "shop", "Answer": "send", "Reason": "values"}
  ]
}
```

`norca rigger stack apply` of one stack sends its package without asking: skipping is for runs of many
stacks.

## The values of a region

A stack may hold a file of values for each region, `regions/<region>.vars.hcl`. The servers evaluate the
stack with the file of their region, and never read the file of another; a stack without one has no
values of its region.

1. The default of each variable is the lowest.
2. The file of the region goes over it.
3. `Values` or `ValuesJSON` of the request go over the file, variable by variable.

The plan names the file it took in `region_file` (`regions/eu.vars.hcl`), and has none when the region
has no file. A module of the stack takes `regions/<region>.vars.hcl` of its own directory the same way,
below the values the stack gives it; a module that a module calls from its `modules.hcl` does not: it takes
only the values its parent gives it. The rules of the files are those of the
[stack](/docs/rigger/stack-language#values-per-region).

```json
{
  "Plan": {
    "stack": "shop",
    "region": "eu",
    "region_file": "regions/eu.vars.hcl",
    "releases": ["..."]
  }
}
```

## The origin of a stack sent as a package

Whoever sends a stack as a package may say where its files came from. A GitOps controller, such as the
one of the [deployer](/docs/gitops/stack-bindings), fetches a stack directory from a repository and knows
the commit it applies; the servers can't know it.

```json
{
  "Files": "...",
  "Origin": {
    "repository": "https://git.example.com/acme/platform-env.git",
    "ref": "main",
    "commit": "fedcba9876543210fedcba9876543210fedcba98",
    "signer": "ops@example.com"
  }
}
```

| Field | Meaning |
| --- | --- |
| `repository` | The address of the repository, **without credentials**. At most 2048 bytes. |
| `ref` | The branch or the tag. At most 255 bytes. |
| `commit` | The commit: 7 to 64 hexadecimal digits. |
| `signer` | Who signed the commit or the tag, when the sender verified a signature. At most 255 bytes. |

- **The operation records the origin** (`spec.origin` of the `rigger.norca.io/Operation` object of an
  apply or a destroy).
- **The releases of the stack's own modules and plain files record the commit** (`spec.pack.commit`):
  they came with the files of the stack. A module of a git source or of the global registry records
  the commit it was fetched at.
- **The commit is no part of the digest of a release.** The same stack at a later commit changes
  nothing: the plan shows its releases as unchanged, and a release keeps the commit that last
  changed it.
- **The servers verify nothing of it.** It is what the sender says, like the files themselves.

An origin is taken with a plan, a status, an apply and a destroy. These are refused (400):

- an origin with a published stack (`Source`), which has its own source;
- a commit that is not 7 to 64 hexadecimal digits;
- a field that is too long or has a control character, and a space in the repository or the ref;
- a repository with credentials in its address (a password, or any user part of an http or https
  address): the operation is read by everyone who may read operations.

## Where the servers fetch from

**A package needs no fetch**: its sources are in it. **For a published stack the servers fetch only from
registered sources.** This holds for each module and part of it, also for a status and a destroy, which
load the stack:

| Source | What the servers read |
| --- | --- |
| `<namespace>/<name>` | The global registry at its last good sync. |
| A git repository, also `<registry>/<name>` | A registry of the type `git` with that source, at the commit of its last good sync. Its `trustedKeys` hold beside the `trust` of the stack; a repository registered twice is under the keys of both. |
| A [bundle](#bundles-for-a-cluster-without-a-network) | Only the repository, commit and digest the lock file of the stack records. |

Anything else is refused (400), and the error says how to register it. The servers read no `oci://` and
no `dir://` source by themselves: `norca rigger` reads them on the machine it runs on, into the
package.

**Hidden paths are no content.** A file or a directory whose name starts with a dot is outside the digest
of a module, so a module can't read it and it can't be the source of a module.

## What is checked before a plan

- **`required_version`** of the stack and of its parts, against the Norca version of the cluster.
- **`requires { module }`** of the modules of the stack: met by a release of the stack at a fitting
  version, or by one installed in the namespace. A requirement with `when` counts only when that
  variable turns it on.
- **The owner of each release and object.** A stack is the owner by its namespace and name. A plan
  shows a release it would take over (`takes_over`), a resource another release owns (the `owner` of the
  change), and an object that exists and no release owns (the `owner` `(no release)`); an apply without
  `Adopt` is then refused (409) before it starts. With `Adopt` the apply takes over each only where the
  plan showed it. See [taking over](/docs/rigger/lifecycle#taking-over-adopt).
- **A plan the servers would refuse is not applied.** An apply whose plan has a change the servers would
  refuse (the `error` of a change) is answered with 409 and starts no operation. A change not checked
  for a right of the token (`not_checked`) is no refusal.
- **The drift of each unchanged release.** A release that drifted is planned as an `upgrade`, with its
  `drift`, and the apply writes it again.

## Read a version of a published stack

| Method | Path | Produces |
| --- | --- | --- |
| `GET` | `/v1/rigger/registry/:name/stack?name=<stack>&version=<constraint>` | `application/json` |

| Blocking Queries | ACL Required |
| --- | --- |
| `NO` | object `read` on `rigger.norca.io/Registry`, and read on the Variable of its `authSecret` |

What a form needs of the newest version of a stack of a synced
[registry](/docs/api/rigger-registries) that meets the constraint. `name` is `<namespace>/<name>` in
the global registry and `<name>` in a registry repository. The version is fetched and verified as an
apply verifies it, its modules included, so the rules of the sources of the request hold also for
modules of other registries.

| Field | Meaning |
| --- | --- |
| `Source` | The address to apply it by: the `Source` of a [request](#the-request), with `Version`. `<namespace>/<name>` of the global registry, `<repository>//stacks/<name>` of a registry repository. |
| `Metadata` | The `stack` block of its `metadata.hcl`: name, version, description, license, category, keywords, requirements. |
| `Readme` | Its `README.md`. |
| `FormSchema` | The JSON Schema of the form of its `variables.hcl`, with the `x-ui-*` hints the web UI reads; the tabs come from the `ui` block of its `metadata.hcl`, as for a module. |
| `Versions` | The versions of the stack at the last sync, the newest first. |
| `Meets`, `Unmet` | Whether the cluster meets the requirements of the version, and what it lacks. |
| `Warnings` | The advisories of the version. |

## Operations

An operation is planned before it starts, so an invalid stack is an error of the call. Then the leader
runs it and records it:

| Status field | Meaning |
| --- | --- |
| `phase` | `Running`, then `Succeeded`, `Failed`, `Cancelled` or `Interrupted`. |
| `plan`, `outcomes` | The action of each release, and what was done to it (the revision, or skipped), each with the `warnings` of the servers on its plan and its apply. |
| `error` | The error of a failed operation. |
| `startedAt`, `finishedAt` | The times. |
| `logSubject`, `logStored`, `logDropped` | Where its log is on the bus, whether it was stored there, and how many records were not. |
| `cancelRequested` | A cancel was asked for. |

- **One operation of a stack at a time.** Another apply or destroy of the same stack is refused
  (409) and names the running one.
- **A cancel stops between two releases**: the release being applied finishes, the rest are skipped,
  the phase is `Cancelled`.
- **The token of the caller lives only in the memory of the leader**, never in the state of the
  cluster. When the leader changes, a running operation can't go on, and **it ends `Interrupted`, not
  `Failed`**: the new leader marks it so, and a server that lost its leadership for a moment and won it
  again ends its own operation so too, with `apply the stack again` and the error of the run. Apply the
  stack again; the releases already done come back unchanged. The record of the stack stays not
  applied, so a [check](#check-which-stacks-changed) answers `send` with `failed`. The deployer applies
  an interrupted stack again by itself.
- **The end is written until it is stored.** When that write fails, the leader tries again for up to a
  minute and the stack stays busy meanwhile; after that the operation is marked `Interrupted`.
- **The last 10 operations of a stack are kept**; the leader deletes older finished ones. **The log of
  an operation goes with it**, also of one deleted through the object API: the leader purges it within
  a minute, as it does the log of a start that failed at its plan.
- **The operations that have ended go with their namespace.** When the namespace of a stack is deleted
  (after its releases were uninstalled, for example by a destroy), its ended operations are deleted
  with it and their logs purged, each published as a `CustomObjectDeleted` event; a running operation
  keeps the namespace until it has ended.

Operations are written by the servers only; they are read (and deleted) with the
[Custom Objects HTTP API](/docs/api/objects): `/v1/objects/rigger.norca.io/Operation?namespace=shop`,
`/v1/object/rigger.norca.io/Operation/<name>?namespace=shop`.

### Cancel an operation

| Method | Path | ACL Required |
| --- | --- | --- |
| `PUT`, `POST` | `/v1/rigger/operation/:name/cancel` | object `write` on `rigger.norca.io/Release` in the namespace |

An operation that has ended can't be cancelled (409).

### Read the log of an operation

| Method | Path | ACL Required |
| --- | --- | --- |
| `GET` | `/v1/rigger/operation/:name/log` | object `read` on `rigger.norca.io/Operation` in the namespace |

**The full log of an operation is in a stream of the [system bus](/docs/configuration/bus)**, a
subject per operation, every record of Rigger at every level: what it fetched, verified, evaluated
and applied, as a tree of operations. It is followed while the operation runs and read in full
afterwards; it is kept within `bus.rigger_logs_max_bytes` and `bus.rigger_logs_max_age`. A server
without the bus keeps the log only in its own log. **Only the servers write these subjects, and they
are read through this endpoint only**: a [bus rule](/docs/other-specifications/acl-policy#bus-rules)
reaches neither side of `norca.rigger.oplog.>`, so no token writes into the log of an operation or
reads it past the right to read operations.

| Parameter | Meaning |
| --- | --- |
| `after` | The sequence of the last record read; the records after it. |
| `limit` | At most this many records (default 500, at most 1000). |
| `wait` | How long to wait for the first record (`10s`, at most `30s`). |

```json
{
  "Lines": [
    {"Seq": 41, "Line": {"time": "2026-11-22T12:00:01Z", "level": "INFO", "msg": "started", "op": "release.apply", "release": "db"}}
  ],
  "Phase": "Running",
  "Finished": false
}
```

To follow a running operation, read again with `after` set to the last `Seq` and a `wait`, until
`Finished` is true: the operation has ended and the page holds the rest of its log. **A full page
(`limit` records) is never `Finished`**, and neither is the page during which the operation ended when
it has records; read on. A wait ends with the first records, or within a second of the end of the
operation. Durations and times in the records are text (`"1.8ms"`).

**When the log can't be read** (a server without the bus), the answer is still 200: it has no lines,
the reason in `LogUnavailable`, and the phase, which a wait follows. `Finished` is then true once the
operation has ended.

## Bundles for a cluster without a network

A cluster that can't reach the git repositories of its modules installs from a **bundle** what the
servers fetch themselves: a published stack, an install by name. A stack sent as a package needs no
bundle. A bundle is the archive `rigger bundle create` makes of the modules of a stack, as its lock file
pins them. **A bundle imported into the cluster is kept in an object store of the
[system bus](/docs/configuration/bus)**, replicated between the servers, within
`bus.rigger_bundles_max_bytes`:

- **The server checks a bundle when it is imported**: each module and each stack of a part must have
  the digest its manifest names. A bundle is at most 64 MiB, has at most 1000 modules, and unpacks to
  at most 512 MiB, counted with a tree for each module.
- **The leader unpacks the bundles its cache lacks before it plans or applies anything**, so a bundle
  outlives a change of leader.
- **A bundle serves only what the lock file of the stack pins**: the repository, commit and digest. A
  synced registry that offers the version comes first. The stack must be synced (`rigger stack sync`)
  before its bundle is made.
- **A bundle needs no registered source**, but its use needs object `read` on
  `rigger.norca.io/Registry`, and read on the Variable when its repository is that of a private
  registry.
- **A module of the global registry installs from a bundle without the index.** The keys of its
  namespace come with the index, so then the digest of the lock file and the `trust` of the stack are
  what is checked.

| Method | Path | Answers | ACL Required |
| --- | --- | --- | --- |
| `PUT`, `POST` | `/v1/rigger/bundle` | the bundle, kept (the body is the archive) | object `write` on `rigger.norca.io/Registry` |
| `GET` | `/v1/rigger/bundles` | the bundles: name, stack, modules, size, time of the import | object `read` on `rigger.norca.io/Registry` |
| `DELETE` | `/v1/rigger/bundle/:name` | | object `write` on `rigger.norca.io/Registry` |

```shell-session
$ curl -X PUT -H "X-Nomad-Token: $TOKEN" --data-binary @shop.riggerbundle https://localhost:4646/v1/rigger/bundle
{"Name": "bundle-87267ca88bfae93bc3fc1a665c12e614", "Stack": "shop", "Modules": ["git.example.com/acme/modules//modules/web 1.0.0"], "Size": 544, "Imported": "2026-11-22T14:04:19Z"}
```

The same bundle imported again keeps its name. A deleted bundle stays in the caches of the servers it
was unpacked into until they are cleared.

## From the command line

`norca rigger stack plan`, `apply`, `status` and `destroy` send their requests here, to the servers of
`NORCA_ADDR`. The `rigger` program sends nothing: it prints the `norca rigger` command to run.

- **A stack in a directory is sent as its [package](#the-package)**, in its own namespace and region; a
  published stack names its namespace with `--namespace`. The values of `-f` and `--var` are sent as a
  values file.
- **An apply or a destroy follows the log of its operation** as it comes, then writes what it did.
  Where the log can't be read it says so and follows the phase. A read that fails (an election of the
  leader, a 5xx of a proxy) is tried again for up to 2 minutes; then the command ends with
  `lost the operation <name>` and the command that follows it again.
- **`stack apply --json`** writes one document after the operation: `{"operation", "plan",
  "outcomes"}`, with the warnings of each release; without `--json` the warnings go to standard error. A
  destroy writes `remove <namespace>/<name>: done` for each release.
- **A plan the servers would refuse exits with 1.**
- **Ctrl-C cancels the operation** before its next release and waits for its end; **a second Ctrl-C
  leaves it running**. `norca rigger operation follow <name>`, `cancel` and `status` reach it again.

```shell-session
$ norca rigger bundle import shop.riggerbundle
$ norca rigger stack apply ./shop --var replicas=3
operation shop-20261122-140938-a847 of the stack shop in default
  install default/db
  install default/web
...
install default/db: done (revision 1)
install default/web: done (revision 1)
```
