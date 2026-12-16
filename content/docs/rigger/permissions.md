---
title: "Permissions"
linkTitle: "Permissions"
weight: 14
description: "The ACL rights Rigger needs: releases, the resources of a release, jobs with bound policies, revisions, registries and their credentials, installs and stacks on the servers, operations and their logs, bundles; with example policies for a team and for an operator of the cluster."
---

With ACLs enabled, **Rigger grants nothing of its own: every resource of a release is written with the
caller's token**, through the normal endpoint of its type, with admission and quotas. Someone who can't
write ACL policies can't install a module that contains one. Releases, registries, operations and
revisions are custom objects of the group `rigger.norca.io`, so their rights are
[object capabilities](/docs/other-specifications/acl-policy) of their kind.

## What each operation needs

| Operation | Needs |
| --- | --- |
| `release list`, `release status`, `release history`, `stack status` | object `read` on `rigger.norca.io/Release` in the namespace |
| Read the content of a revision (`/revision/:n`) | object `read` on `rigger.norca.io/Release` and `read-job` in the namespace |
| `install`, upgrade, `release rollback`, `stack apply` (each release) | object `write` on `rigger.norca.io/Release`, **and the right to write every resource of the release**, hook jobs included (below) |
| A plan of a stack or a release (`stack plan`, the plan endpoint of a release) | object `read` on `rigger.norca.io/Release`, and the right to read each resource it compares: `read-job` for a job, `read` on the path of a Variable, `read-secret` for the stack's secrets and generated values (below) |
| The plan of `install` (`?plan=true`) | object `write` on `rigger.norca.io/Release` |
| `release uninstall`, `stack destroy` | object `write` on `rigger.norca.io/Release`, and the right to delete every resource |
| Run the tests of a release | object `write` on `rigger.norca.io/Release` |
| `--adopt`, taking resources from other releases | object `write` on `rigger.norca.io/Release` in the namespace of every release a resource is taken from |
| `--adopt`, taking an object no release owns | the right to read and write the object; an object the token may not read is not checked ([taking over](/docs/rigger/lifecycle#taking-over-adopt)) |
| `registry list`, `registry status`, `registry search`, a module or stack detail, an icon | object `read` on `rigger.norca.io/Registry` (namespace `*`); for a registry with an `authSecret`, also read on that Variable (but for listing and reading the object) |
| `registry sync`, `select`, `unselect`, writing a registry | object `write` on `rigger.norca.io/Registry`, and read on the Variable of its `authSecret` |
| `install` of a registry module | Release `write`, Registry `read`, and read on the Variable of the registry's `authSecret` |
| `install` of a directory | Release `write` only |
| `stack plan/status` | Release `read`; for a published stack also Registry `read` and read on the `authSecret` Variable of every private registry it uses. A stack sent as a package needs no right on the registries |
| `stack apply/destroy` | Release `write`; for a published stack also Registry `read` and read on the `authSecret` Variable of every private registry it uses |
| [The check of many stacks](/docs/api/rigger-stacks#check-which-stacks-changed) | Release `write` in the namespace of each stack, as its apply; a stack the token may not apply, also with `read`, is answered `send` without a reason |
| A subscription to the `RiggerStack` [events](/docs/api/events#norca-extensions) | Release `read` in the namespace |
| [`GET /v1/rigger/info`](/docs/api/rigger-info), how the servers evaluate | object `read` on `rigger.norca.io/Release` in the namespace of the request |
| `operation cancel` | object `write` on `rigger.norca.io/Release` in the namespace of the stack |
| `operation follow`, the log of an operation | object `read` on `rigger.norca.io/Operation` in the namespace |
| `bundle import`, deleting a bundle | object `write` on `rigger.norca.io/Registry` |
| Listing bundles | object `read` on `rigger.norca.io/Registry` |
| A stack's `secrets.hcl` and generated values | `read-secret` and `write-secret` in the namespace of the stack: the secrets of `secrets.hcl` and `rigger/stacks/<stack>/generated` are created in its secret store. A part that names a namespace of its own keeps its secrets and generated values there, so the token needs the same rights in that namespace. A plan only reads them (`read-secret`) |

**A plan needs only the right to read.** It writes nothing, and it compares only the resources the token may
read: a resource it may not read is shown as `update` with `not checked: the token may not read <type>`,
and nothing about it is answered. A resource it may read but not write is compared, and its change
carries `not checked: the token may not write <type>`: an apply with that token would be refused. A job
it may read but not submit is compared by its diff, without the placements of the scheduler. An object
it may not write is not compared (the dry run of an object applies the defaults and webhooks of its kind
and needs `write`): it shows as `create` or `update` with `not checked: the token may not write object`.

**A change that is not checked for a right of the token is no refusal**: the plan exits with 2 when it
has changes, as the plan of a token that may write does; only a change the servers would refuse exits
with 1. So a plan in a pull request, or a [GitOps binding](/docs/gitops/stack-bindings) that only plans,
works with a token that can't apply.

**Without the right to write every resource, an install, upgrade or rollback is refused with `403`
before anything is applied**: no release and no revision is created. There is one exception: a
resource other than a job, a custom object or a Variable that the release **owns already** and that the
new revision leaves **unchanged** needs no right (a CSI volume or an auth method is unchanged only when
the secrets the request sends match the ones the servers have; a key of the Consul KV created only is
unchanged once it exists), so a team can upgrade a release that an
operator installed with such resources as long as it leaves them as they are.

## The resources of a release

| Resource | Writing it needs |
| --- | --- |
| Namespace | a management token |
| ACL policy, role, auth method or binding rule | a management token |
| Quota | `quota { policy = "write" }` |
| Node pool | `node_pool "<name>" { policy = "write" }` (or a pattern that matches it); a plan needs `read` |
| Network policy | `write-network-policy` in its namespace; a plan needs `read-network-policy` |
| Admin network policy | `operator { policy = "write" }`; a plan needs `operator` read |
| Service intention | `write-intention` in its namespace; a plan needs `read-job` |
| Variable | `write` on its path (`read` too, when the release adopts it without writing) |
| Key of the Consul KV | `write` and `read` on its Variables path (`<path>/<key>`, `consul/kv/<key>` by default) in its namespace, as the [Consul-compatible API](/docs/api/consul-compatible#kv-endpoints) checks them; deleting it `destroy`; a plan needs `read` |
| Object kind | `operator { policy = "write" }` |
| Admission policy | `admission { policy = "write" }` |
| External service | `register-external-service` in its namespace; `operator:write` for a static one; `node` write for one with `checked_by` |
| Custom object | object `write` on its kind in its namespace (`namespace "*"` for cluster-scoped kinds) |
| CSI volume | `csi-write-volume` in its namespace and `plugin { policy = "read" }`; a plan needs `csi-read-volume` |
| Scheduler or autopilot configuration | `operator { policy = "write" }`; a plan needs `operator` read |
| Job | `submit-job` in its namespace |

**A job with ACL policies bound to it** (the `job_acl` of a policy) needs more than `submit-job` when
the release creates or changes it: the token must hold every policy bound to the job, by name or
through a role, or be a management token. The error names the missing policies. An upgrade that leaves
the job exactly as it is needs none of them.

**The release marks of a job are protected:** registering a job with new or changed `pack.release` or
`pack.release_namespace` meta needs release `write` in the namespace they name, so a job submitted with
`submit-job` alone can't pass for a hook or a job of a release.

## Example policies

A team that installs and upgrades the modules of its namespace, from the registries of the cluster:

```hcl
namespace "shop" {
  policy       = "write"                  # submit-job, read-job, ... for the jobs of the modules
  capabilities = ["read-secret", "write-secret"]   # secrets.hcl and generated values of stacks

  object "rigger.norca.io/Release" {
    capabilities = ["read", "write"]
  }
  object "rigger.norca.io/Operation" {
    capabilities = ["read"]
  }

  variables {
    path "*" {
      capabilities = ["read", "write", "list"]
    }
  }
}

namespace "*" {
  object "rigger.norca.io/Registry" {
    capabilities = ["read"]
  }
}
```

An operator of the cluster who keeps the registries and syncs them adds `write` on
`rigger.norca.io/Registry`, and read on the Variables the `authSecret` of each private registry names.
Modules that create namespaces or ACL policies (the operator modules of the
[Norca registry](/docs/rigger/norca-registry)) need a management token.

## Admission

Beyond ACLs, an [admission policy](/docs/features/admission-control) with `resources = ["release"]`
decides which releases are admitted in its namespaces: by their signatures (`trusted_keys`), and by CEL
rules over `release.pack.*` and `release.sources`. `release.pack.serverRendered` admits only releases the
servers evaluated (every Rigger endpoint; not a direct write of the release API);
`release.sources.all(s, s.kind == 'registry' && s.signed)` admits only signed modules of a registry
the servers vouch for ([the sources admission sees](/docs/api/rigger-stacks#the-sources-admission-sees)).
A module in a directory is a `local` source and never signed. See
[signatures in protected namespaces](/docs/rigger/releases#signatures-in-protected-namespaces).
