---
title: "Rigger Installs HTTP API"
linkTitle: "Rigger Installs"
description: "The servers install one module with Rigger: a module of a synced registry, fetched and verified by the servers, or a local module sent as files; and they answer what an install form needs of a version."
---

The servers can **evaluate and install a module themselves** with Rigger, the package manager: a module
of a [synced registry](/docs/api/rigger-registries), or a local module sent as files. The release is
applied through the [release API](/docs/api/releases) with the caller's token, so every check of a
release write holds (ACL, admission, the release lock). The Go client is `client.Rigger()` in
`github.com/bacanoo-io/norca/norca/api`.

**The servers evaluate the module in a process of their own**, one per install, bounded by the
[`rigger` block](/docs/configuration/rigger#the-process-of-the-evaluations). An evaluation past its memory
or its time fails the install with `the evaluation process ended: ...`, not the server;
[`GET /v1/rigger/info`](/docs/api/rigger-info) reports the limits.

## Install a module

| Method | Path | Produces |
| --- | --- | --- |
| `PUT` or `POST` | `/v1/rigger/install` | `application/json` |

| Blocking Queries | ACL Required |
| --- | --- |
| `NO` | object `write` on `rigger.norca.io/Release` in the namespace; for a module of a registry also object `read` on `rigger.norca.io/Registry`, and read on the Variable of its `authSecret` |

The install runs on the leader and **waits until the release is ready**. With the query parameter `plan=true` it returns what an apply would do and applies
nothing. An install of a module whose `requires { module }` no release installed in the namespace
meets is refused.

| Field | Meaning |
| --- | --- |
| `Release` | The name of the release. The namespace is the namespace of the request. |
| `Registry`, `Module`, `Version` | A module of a synced registry: `<namespace>/<name>` in the global registry, `<name>` in a registry repository; `Version` is a version constraint (`~> 1.2`), the newest when empty. |
| `Files` | A local module sent as files instead (base64 in JSON): the archive that `rigger` makes of a module directory (`Module.Archive` of the Go library). No registry then. |
| `Values`, `ValuesJSON` | The values of the variables: a values file (HCL), or the same as one JSON object, a member per variable, as a form sends them (`"ValuesJSON": {"count": 2}`). Both give the same values, so the same release. One of them at most. |
| `Adopt` | Take over a release that another manager applied or a stack owns, and the objects that exist and no release owns. Without it such an install is refused (409); a plan warns of it. |
| `PurgeSecrets` | Delete the secrets and the secret engines of the namespaces that the release no longer has. Without it such an install is refused (409) and nothing is changed. They can't be restored. |
| `Timeout` | How long to wait for the release to be ready (nanoseconds in JSON); 0 leaves it to the servers. The whole install is bounded by 10 minutes. |

**A module of a registry** is taken from the **last good sync** of the registry: the newest version
that meets the constraint and that the sync found. A newer version is not offered until the next sync,
and a registry never synced offers nothing (409). The servers fetch the version and verify it:

- **The global registry:** the tree digest its entry lists, and a signature by a key of the namespace.
  A version without them is refused.
- **A registry repository:** the commit its tag had at the sync and the tree digest. **With
  `trustedKeys` on the registry, a signature by one of them is required.** Without keys an unsigned
  version installs, and the answer warns that it is unsigned.

Its release is admitted as **rendered by the servers** (`release.pack.serverRendered` in the admission
input), with its source in `release.sources`: of the kind `registry` when the servers vouch for its
content, as for [a stack](/docs/api/rigger-stacks#the-sources-admission-sees).

**A `Module` without a `Registry` is refused** (400). The servers have no built-in modules: a `Module`
`builtin/<name>` is refused (400) with or without a `Registry`, and the error names where the module
is (`redis` is `norca/redis` of the global registry).

**A local module** installs with nothing more than a release write. It is evaluated by the servers too,
so admitted as rendered by the servers, with one source of the kind `local` in `release.sources`, which
is never signed. **A module signed with `rigger key sign` is refused where a signature is required**:
local files cannot be signed, and a signed install comes from a synced registry.

```shell-session
$ curl -X PUT -H "X-Nomad-Token: $TOKEN" "https://localhost:4646/v1/rigger/install?plan=true" \
    -d '{"Release": "web", "Registry": "acme", "Module": "web", "Version": "~> 1.0", "Values": "count = 2\n"}'
```

```json
{
  "Action": "install",
  "Module": {"name": "web", "source": "acme/web", "version": "1.0.0", "ref": "web/v1.0.0", "digest": "sha256:..."},
  "Changes": null,
  "Revision": 0,
  "Origin": {
    "source": "acme/web", "version": "1.0.0", "repository": "https://git.example.com/acme/rigger-modules",
    "ref": "web/v1.0.0", "commit": "fedcba98...", "digest": "sha256:...",
    "warnings": ["acme/web 1.0.0 is not signed: only its commit and tree digest are checked"]
  },
  "Warnings": ["acme/web 1.0.0 is not signed: only its commit and tree digest are checked"]
}
```

`Action` is `install`, `upgrade` or `unchanged`; after an apply `Revision` is the revision of the
release. `Warnings` holds what the servers say of the plan and of the apply.

A module of the global registry, planned:

```shell-session
$ curl -X PUT -H "X-Nomad-Token: $TOKEN" "https://localhost:4646/v1/rigger/install?plan=true" \
    -d '{"Release": "cache", "Registry": "global", "Module": "norca/redis", "Version": ">= 0.4"}'
```

The [`norca rigger install`](/docs/commands/rigger/install) command sends these requests. A refusal
with diagnostics is answered as for a stack ([refusals and diagnostics](/docs/api/rigger-stacks#refusals-and-diagnostics)).

## Read a version of a module

| Method | Path | Produces |
| --- | --- | --- |
| `GET` | `/v1/rigger/registry/:name/module?name=<module>&version=<constraint>` | `application/json` |

| Blocking Queries | ACL Required |
| --- | --- |
| `NO` | object `read` on `rigger.norca.io/Registry`, and read on the Variable of its `authSecret` |

Returns what an install form needs of the newest version that meets the constraint: `Metadata` (name,
version, description, url, license, category, keywords, requirements), `Readme`, `Variables`, `Tabs`,
`FormSchema` (the JSON Schema of the form, with the `x-ui-*` hints the web UI reads), `Versions` (all
versions of the module at the last sync, the newest first), `Meets` and `Unmet` (whether the cluster meets
the requirements of the version), `Icon` (whether it has one) and `Origin`. The version is fetched and
verified as an install verifies it.

## Read the icon of a version

| Method | Path | Produces |
| --- | --- | --- |
| `GET` | `/v1/rigger/registry/:name/icon?name=<module>&version=<constraint>` | `image/png` |

| Blocking Queries | ACL Required |
| --- | --- |
| `NO` | object `read` on `rigger.norca.io/Registry`, and read on the Variable of its `authSecret` |

The icon of the version, a PNG of 64x64 pixels; 404 when it has none.
