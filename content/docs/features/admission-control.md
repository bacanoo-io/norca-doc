---
title: "Dynamic admission control"
linkTitle: "Admission control"
weight: 21
description: "Validate and modify jobs and Variables writes at submission with CEL policies stored in the cluster and with admission webhooks."
---

## What and why

Every job submitted to Nomad v1.6.5 passes through a fixed chain of built-in
mutators and validators in the server code. A company rule such as "no
privileged containers in production" or "every job needs an owner label" can
only be enforced by changing that code or by a gate in front of the API.

Norca makes the chain configurable in two ways:

- **Admission policies** are cluster objects stored in Raft. Each holds rules
  written as [CEL](https://cel.dev/) expressions over the submitted job (or a
  Variables write, or a release). A violated rule rejects the submission
  (`action = "deny"`) or only adds a warning (`action = "warn"`). Policies are
  managed with `norca admission-policy` and need no external service.
- **Admission webhooks** are HTTP services configured in the server
  configuration. A validating webhook accepts or rejects a job; a mutating
  webhook can also change it with a JSON Patch. The request and response
  documents follow the structure of an admission review.

**Both run for `norca job run` and for `norca job plan`**, so a user sees a
rejection, a warning or a modification already when planning.

The idea comes from Kubernetes (ValidatingAdmissionPolicy with CEL rules, and
validating and mutating admission webhooks). The design and implementation are
Norca's own: the controllers plug into the admission chain of the Nomad v1.6.5
job endpoint, policies are Raft objects with their own ACL rule and event
topic, and webhooks can only be configured by the operator of the servers.

## How it works

```mermaid
flowchart TB
  S["norca job run / job plan"] --> L["Leader"]
  L --> M1["Built-in mutators<br/>(canonicalize, connect, ...)"]
  M1 --> MW["Mutating webhooks<br/>(configured order)"]
  MW --> QD["Quota task_defaults"]
  QD --> V["Built-in validators<br/>(quota task_max, scaling, ...)"]
  V --> A{"ACL check<br/>(submit-job)"}
  A --> CEL["CEL admission policies"]
  CEL --> VW["Validating webhooks<br/>(configured order)"]
  VW --> OK["Accepted:<br/>job written to Raft"]
  MW -- "denied or failed" --> D["Rejected,<br/>JobAdmissionDenied event"]
  CEL -- "deny rule violated" --> D
  VW -- "denied or failed" --> D
  CEL -. "warn rule violated" .-> W["Warning in the response"]
```

- **Order.** Job registration and planning are forwarded to the leader, which
  runs the built-in mutators, the mutating webhooks, the quota `task_defaults`,
  and the built-in validators. After the submitter is authorized, the CEL
  admission policies and then the validating webhooks see the final job.
  Mutators run before validators, so validators see the job as it will be
  stored.
- **Policies.** A policy applies to the namespaces of its `match` block (glob
  patterns allowed, all namespaces if empty). Every rule is a CEL expression
  that must evaluate to `true`; a rule that fails to evaluate (for example
  because it reads a missing field without `has()`) counts as violated, so **a
  broken `deny` rule fails closed.** The expressions are compiled when the policy
  is applied, and a policy that does not compile is not stored. A rule may cost
  at most a bounded amount of CEL work, also in a single call of a function. Each
  policy has 2 seconds, and all policies of a submission have 6 seconds together.
- **CEL variables.** `job` is the job in its API JSON form (`job.ID`,
  `job.TaskGroups`, `t.Driver`, `t.Config`, ...). `request` holds `resource`
  (`job`), `operation` (`register`, `plan`, `scale` or `dispatch`),
  `namespace`, `user` (the
  submitter: `accessor_id`, `name`, `type`, `roles`, `policies`) and `secrets`
  (every secret the job references, see
  [secret delivery](/docs/features/secrets/delivery)). The CEL standard library
  is extended with the string, set and list extensions.
- **Webhooks.** A webhook is called once per submission, without retries, with
  the job (without its Vault and Consul tokens) and the submitter. A mutating
  webhook may return an RFC 6902 JSON Patch; the patched job is brought back to
  its canonical form, and a patch must not change the job ID, namespace or
  region. If a webhook cannot be called, times out or answers incorrectly, its
  `failure_policy` decides: `fail` rejects the submission, `ignore` admits it
  with a warning. Mutating webhooks are not called for a submitter that may not
  submit jobs to the namespace. A patch must not put a `null` into a list of
  the job (a task group, a task, a service); a `null` value for a member is
  allowed. The `copy` operations of one patch may copy at most 16 MiB together. A
  patch cannot set the fields that only the servers write, such as `Stable` and
  `Version`. After a patch the built-in mutators run again, so what a webhook
  adds (a task with a `vault` block, a mesh service, a `secret`, a `scaling`
  block) gets its sidecars, implied constraints and defaults like the rest of
  the job. The policies and the validating webhooks decide before the job
  writes anything outside the cluster (a gateway configuration entry in
  Consul).
- **Scaling and dispatch.** A new count of a group (`norca job scale`, the
  scaling API, the autoscaler) and the child of a parameterized job
  (`norca job dispatch`) are written without a registration. The policies and
  the validating webhooks decide on them too: they see the stored job with the
  new count and `request.operation == "scale"`, or the child job with
  `request.operation == "dispatch"`. Mutating webhooks do not run for them.
  **A policy that is not met refuses a scaling up, by hand or by the autoscaler.
  A scaling down always goes**, with a warning while the policy is still not met.
  A webhook decides on both itself. The launches of a periodic job are not checked
  again.
- **Kept counts.** An update can keep the count that runs instead of the one in the
  job file: with [`-preserve-counts`](/docs/commands/job/run), and for each
  group that an enabled scaling policy scales. The policies, the validating webhooks
  and a quota with `enforce = "submit"` see the count that will run. See
  [a scaled job and a limit](#a-scaled-job-and-a-limit).
- **Variables.** Policies and validating webhooks that select the `variable`
  resource also run for Variables writes and deletes, after the writer is
  authorized and before the Raft write. With `schema_from = "crd-schema"` a
  policy also validates `crd/<group>/<kind>/<name>` Variables against a JSON
  Schema stored in `crd-schema/<group>/<kind>` (see the
  [operator framework](/docs/features/operator-framework)). **A Variable whose
  schema Variable does not exist is not validated**; protect the
  `crd-schema/*` paths with a rule of their own. The server's own
  re-encryption of the Variables after a full rotation of the root key
  changes no content and is not sent through the policies and webhooks.
- **Releases.** Policies that select the `release` resource run when a
  release is installed, upgraded or rolled back, with the variable `release`;
  their `trusted_keys` require a signed module (see
  [signatures in protected namespaces](/docs/rigger/releases#signatures-in-protected-namespaces)).
  **The servers evaluate every release of Rigger** (an
  [install](/docs/api/rigger-install) or a [stack](/docs/api/rigger-stacks)),
  and check its sources themselves: the digest and the signatures are those
  of what they evaluated. `release.pack.serverRendered` is false only for a
  direct write of the [release API](/docs/api/releases). `release.sources`
  lists the sources of the release, each `{kind, source, version, signed}`:
  `kind` is `registry` only for a version the servers vouch for (in the index
  of the global registry they synced, or their copy of a registry of the
  cluster at its last sync: a tag made after the sync counts from the next
  one, and a registry never synced gives `git`), and `signed` counts only
  keys the servers hold. A module of a
  directory is `local` and never signed, and so are **the plain files of a
  stack** (source `.`) and a local part with plain files: a rule that admits
  only signed registry sources refuses them. A local part's modules of
  registries and git, which its own lock file pins, keep their kind and
  signatures. The revisions keep their sources, so
  the rules hold for a rollback to such a revision too
  ([the sources admission sees](/docs/api/rigger-stacks#the-sources-admission-sees)).
  **A server trusts only its own render**: it sets the mark for a release it
  evaluated itself, on a call that is never passed on, and drops the mark any
  caller of the release API sends. So `serverRendered` is true for every
  apply of a Rigger endpoint, and for nothing else.
- **Denials.** A rejection publishes a `JobAdmissionDenied` (or
  `VariableAdmissionDenied`) event on the `AdmissionPolicy` topic of the
  [event stream](/docs/features/event-stream): namespace, job, operation, the
  submitter, the controller (`policy` or `webhook`), its name and the message.
  When a rule failed to evaluate, the event says which rule and what kind of error it
  was, such as `no such key`, without the values that the rule looked at. The writer
  of a Variable gets the same short text, because the error could quote a value that
  the writer may not read. The submitter of a job gets the whole error.
  The API answers a denial with the status `403`.
  **`-policy-override` of `norca job run` does not bypass admission policies.**
- **Where the checks run.** The admission policies and the webhooks run on the
  leader of the region, which publishes their denials. A follower or an
  [observer](/docs/configuration/server#role) that receives a job registration
  first runs only the static checks of the job (the built-in mutators without
  the webhooks, then the job validation) and rejects an invalid job without
  asking the leader; it skips this when a mutating webhook applies to the
  namespace, because the webhook may complete the job.

## Example

A CEL policy for the `apps` namespace of the [deployment examples](/docs/getting-started/examples)
(`example/policies/admission-apps.hcl`):

```hcl {filename="admission-apps.hcl"}
name        = "apps-baseline"
description = "Baseline rules for the jobs of the apps namespace"
action      = "deny" # or "warn": report the violations without rejecting

match {
  namespaces = ["apps"]
}

rule {
  expression = "!job.TaskGroups.exists(g, g.Tasks.exists(t, t.Driver == 'docker' && has(t.Config.privileged) && t.Config.privileged))"
  message    = "Privileged containers are not allowed in the apps namespace."
}

rule {
  expression = "job.TaskGroups.all(g, g.Count <= 10)"
  message    = "A task group of the apps namespace may have at most 10 instances."
}

# Secret blocks may only reference secrets below the name of their job.
rule {
  expression = "request.secrets.all(s, s.source != 'secret' || s.path.startsWith(job.ID + '/'))"
  message    = "Secret blocks may only read secrets below <job ID>/."
}
```

```shell
norca admission-policy apply admission-apps.hcl
norca admission-policy list
```

```plaintext
Name           Action  Resources  Namespaces  Rules  Description
apps-baseline  deny    job        apps        3      Baseline rules for the jobs of the apps namespace
```

A validating webhook in the server configuration, kept away from the namespace
the webhook service itself runs in:

```hcl {filename="norca.hcl"}
server {
  admission {
    webhook "image-policy" {
      url                = "https://admission.internal:8443/validate"
      mode               = "validate"
      timeout            = "5s"
      failure_policy     = "fail"
      namespaces         = ["prod", "staging"]
      exclude_namespaces = ["admission-system"]
      ca_file            = "/etc/norca.d/admission-ca.pem"
    }
  }
}
```

The webhook receives a `POST` with an `AdmissionReview` document and answers
with the same `uid`:

{{< tabs >}}
{{< tab name="Request" >}}
```json
{
  "api_version": "admission.norca.io/v1",
  "kind": "AdmissionReview",
  "request": {
    "uid": "3f1c1c8e-6f0a-4d0e-9a51-0d5f8a3b2c11",
    "resource": "job",
    "operation": "register",
    "dry_run": false,
    "namespace": "prod",
    "user": {
      "accessor_id": "b1d0c3c4-...",
      "name": "ci",
      "type": "client",
      "policies": ["deploy-prod"]
    },
    "job": { "ID": "web", "Namespace": "prod", "TaskGroups": [] }
  }
}
```
{{< /tab >}}
{{< tab name="Response" >}}
```json
{
  "api_version": "admission.norca.io/v1",
  "kind": "AdmissionReview",
  "response": {
    "uid": "3f1c1c8e-6f0a-4d0e-9a51-0d5f8a3b2c11",
    "allowed": true,
    "warnings": ["image tag 'latest' is discouraged"],
    "patch": [
      { "op": "add", "path": "/Meta", "value": { "owner": "team-a" } }
    ]
  }
}
```
{{< /tab >}}
{{< /tabs >}}

The `patch` is applied only for mutating webhooks; a validating webhook that
returns one gets a warning. The response must have status `200` and be at most
16 MiB; redirects are not followed.

## A scaled job and a limit

A web shop has 3 instances in its job file, each with 500 MB of memory. A policy allows a
group at most 30 GB. On Friday afternoon the autoscaler raises the count to 40, which takes
20 GB. What happens to the updates of the weekend:

1. **Friday evening, a fix: a new image, the same memory.** The new version starts with 40
   instances. Nobody has to scale the job down first.
2. **Saturday morning, a version that asks for 1 GB instead of 500 MB.** With 40 instances
   that is 40 GB, more than the limit, so **the version is refused** and the old one goes on.
   One new submission solves it, in one of these ways:
   - ask for at most 750 MB, which fits with 40 instances;
   - write the count that you want into the job file, for example 30, and submit it with
     `-reset-counts`, so that the count of the file is taken;
   - or an administrator raises the limit.
3. **Saturday afternoon, an administrator lowers the limit to 15 GB.** The 40 instances
   that run are left alone.
4. **Sunday, another fix with the same memory.** The job is over the limit, but not because
   of this version. **It starts with 40 instances, and the answer has a warning.**
5. **Sunday evening, scaling.** From 40 to 45 is refused. From 40 to 35 goes with a warning,
   although 35 instances are still over the limit.

The rule behind it: **a version that breaks a policy only because of a kept count goes with
a warning, if the version that runs breaks the same rule too, and the new one asks for no
more.** No more means: no new group, no higher count in another group, and no more CPU,
cores, memory, `memory_max`, disk, ports or devices for an allocation. **What the update
itself breaks is refused.** An example: a policy allows more than 3 instances only with a
trusted image. A job that runs with 10 instances of a trusted image can go to another
trusted one, but not to an untrusted one.

The error of a refused version names the policy, the group, the count and where it comes
from, what the version asks for against the one that runs, whether that one meets the
policy, and the ways out. [`norca job plan`](/docs/commands/job/plan) shows the same before
anything is submitted.

What this does not do:

- **It never stops a job that runs.** A stricter policy counts from the next submission or
  scaling up.
- **It does not start a stopped job over the limit.** Nothing runs then that could go on.
- **Over the limit, any growth is refused**, also one from 500 to 510 MB, and also in a
  group that does not keep its count.
- **It makes no exception for other rules.** A forbidden image is refused with every count,
  and so is a job with a rule that fails to evaluate.
- **A webhook has the last word.** It sees the count that will run, and its refusal stands,
  also for a scaling down.
- **A [quota](/docs/features/quotas) of the namespace is a limit of its own.** With
  `enforce = "submit"` it follows the same rule for kept counts. It also checks the job
  with the counts of its file, so a count in the file that is over the quota is refused,
  although the kept one is lower.

**Going back to an older version.** [`norca job revert`](/docs/commands/job/revert) keeps
the count of a group that an enabled scaling policy scales, and has no flag to change that.
If a policy or a quota refuses the older version with this count, lower the count first with
[`norca job scale`](/docs/commands/job/scale), or change the limit.

## Configuration reference

Admission policy (full reference: [admission policy specification](/docs/other-specifications/admission-policy)):

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `name` | string | required | Unique name (letters, digits, `-`, `_`, at most 128). |
| `description` | string | `""` | At most 256 characters. |
| `action` | string | `"deny"` | `deny` or `warn`. |
| `match.namespaces` | list | all | Namespaces (glob patterns). |
| `match.resources` | list | `["job"]` | `job`, `variable`, `release`. |
| `match.variable_paths` | list | all | Variable paths (glob patterns), with the `variable` resource. |
| `schema_from` | string | `""` | `crd-schema` to validate CRD-style Variables. |
| `trusted_keys` | list | `[]` | PEM public keys that must have signed the module of a release. |
| `rule.expression`, `rule.message` | string | required, `""` | A CEL rule (up to 64 rules, 8192 characters each). |

Webhooks, `server { admission { webhook "<name>" { ... } } }` (full reference:
[`admission` block](/docs/configuration/admission)):

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `url` | string | required | `http` or `https` URL the review is posted to. |
| `mode` | string | `"validate"` | `validate` or `mutate`. |
| `timeout` | duration | `"5s"` | Timeout of a call. |
| `failure_policy` | string | `"fail"` | `fail` or `ignore`. |
| `namespaces`, `exclude_namespaces` | list | all, none | Namespace filters (glob patterns). |
| `resources`, `variable_paths`, `include_variable_items` | list, list, bool | `["job"]`, all, `false` | Variables writes sent to a validating webhook. |
| `ca_file`, `cert_file`, `key_file`, `tls_server_name` | string | `""` | TLS settings, client certificate for mTLS. |

## CLI and API

| Task | CLI | HTTP API |
| --- | --- | --- |
| Create or update a policy | [`norca admission-policy apply`](/docs/commands/admission-policy/apply) | [`POST /v1/admission-policies`](/docs/api/admission-policies#create-or-update-admission-policy) |
| List policies | [`norca admission-policy list`](/docs/commands/admission-policy/list) | [`GET /v1/admission-policies`](/docs/api/admission-policies#list-admission-policies) |
| Show a policy | [`norca admission-policy inspect`](/docs/commands/admission-policy/inspect) | [`GET /v1/admission-policy/:name`](/docs/api/admission-policies#read-admission-policy) |
| Delete a policy | [`norca admission-policy delete`](/docs/commands/admission-policy/delete) | [`DELETE /v1/admission-policy/:name`](/docs/api/admission-policies#delete-admission-policy) |
| Follow changes and denials | | [`GET /v1/event/stream?topic=AdmissionPolicy`](/docs/api/events#norca-extensions) |

ACL: `admission { policy = "read" }` reads policies and subscribes to the
`AdmissionPolicy` topic, `admission { policy = "write" }` manages them. It is an
operator-level rule, not scoped to a namespace. **Webhooks cannot be managed
through the API**, so that a token cannot register a webhook that would see every
job.

Telemetry: `norca.server.admission.denied`, `norca.server.admission.webhook.calls`,
`.errors` and `.latency` (see [telemetry](/docs/features/autoscaler/reference/telemetry#admission-control-metrics)).

## Limits and status

- Available: CEL policies for jobs, Variables writes and releases,
  `deny` and `warn` actions, validating and mutating webhooks for jobs,
  validating webhooks for Variables writes, JSON Schema validation of
  CRD-style Variables, denial events.
- There is no mutating CEL; modifications are made by mutating webhooks only.
  Mutating webhooks do not apply to Variables writes.
- Admission policies are stored per region; apply them in every region.
  Webhooks are read when a server starts; configure them on every
  server and restart the servers to change them.
- A slow webhook slows down job submission (the chain runs on the leader for
  every `job run` and `job plan`; the validating webhooks also for every scale
  and dispatch), not the other operations of the cluster.
- If a webhook service runs as a Norca job, **exclude its own namespace with
  `exclude_namespaces`**, or its redeployment can be blocked by itself.
- Policy writes need every server of the region on a Norca version that
  supports admission policies.

## Design

[Kubernetes features: 2. Dynamic admission control](/docs/design/kubernetes-features-spec#2-dynamic-admission-control)
and the [common principles](/docs/design/kubernetes-features-spec#common-principles).
