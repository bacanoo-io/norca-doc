---
title: "ACL Policy Specification"
description: "Learn about Norca's ACL policy specification."
upstream:
  path: "website/content/docs/other-specifications/acl-policy.mdx"
---

The [ACL concepts](/docs/concepts/acl) page describes Norca's Access Control
List (ACL) system. This document is a detailed reference of the expected
policy structure and available options.

ACL policies are written using [HashiCorp Configuration Language
(HCL)][hcl]. The HCL interpreter can also parse JSON to facilitate
machine-generated configuration. A detailed syntax specification for HCL can be
found at [HCL Native Syntax Specification][hcl_syntax_spec].

**All content of an ACL policy is case-sensitive.**

An ACL policy contains one or more **rules**. Each rule block contains a
combination of `policy` and `capabilities` fields. The specific values permitted
are described for each rule definition below. An example structure of an ACL
policy is as follows:

```hcl
# this is a namespace rule for the "foo" namespace
namespace "foo" {
  policy = "write"                # this is a policy field
  capabilities = ["alloc-exec"]  # this is a capabilities list

  # this block controls access to variables in this namespace
  variables {
    path "project/*" {
      capabilities = ["read", "write"]
    }
  }
}

# this is a namespace rule, with a wildcard label
namespace "*" {
  policy = "read"
}

node {
  policy = "read"
}

agent {
  policy = "read"
}

operator {
  policy = "read"
}

quota {
  policy = "read"
}

# this is a host_volume rule, with a wildcard label
host_volume "*" {
  policy = "read"
}

plugin {
  policy = "write"
}
```

## Namespace Rules

Namespace rules are defined with a `namespace` block. An ACL policy can include
zero, one, or more namespace rules.

Namespace rules control access to APIs in Norca that are namespaced:
[Jobs][api_jobs], [Allocations][api_allocations],
[Deployments][api_deployments], [Evaluations][api_evaluations], [Scaling
Policies][api_scaling_policies], [Services][api_services], and [CSI
Volumes][api_volumes]. Namespace rules also filter items related to the above
APIs from the [Event Stream][api_events] and [Search][api_search] APIs.

Each namespace rule is labeled with the namespace name it applies to. If no
namespace label is specified, **the rule will apply to the `"default"`
namespace.** You may use wildcard globs (`"*"`) in the namespace label, to apply a
rule to multiple namespaces.

### Rule selection

**Only one namespace rule can apply.** When an action is checked against the ACL
Policy, the namespace rule is selected by first checking for an _exact match_,
before falling back to a glob-based lookup. When looking up the namespace by
glob, **the matching rule with the greatest number of matched characters will be
chosen.**

For example the following policy will evaluate to deny for `production-web`,
because it is 9 characters different from the `"*-web"` rule, but 13 characters
different from the `"*"` rule.

```hcl
namespace "*-web" {
  policy = "deny"
}

namespace "*" {
  policy = "write"
}
```

**Among equally close globs a deny wins.** With `namespace "*-prod" { policy =
"deny" }` and `namespace "team-*" { policy = "write" }` the namespace
`team-prod` matches both rules with the same number of characters, and is
denied. A closer glob still wins over a deny that is further away. The same
holds wherever a rule is looked up by glob: node pools, host volumes,
variable paths, object kinds and secret paths.

### Policy and capabilities

Each namespace rule can include a coarse-grained `policy` field, a fine-grained
`capabilities` field, a `variables` block, or all three.

The `policy` field for namespace rules can have one of the following values:
- `read`: allow the resource to be read but not modified
- `write`: allow the resource to be read and modified
- `deny`: do not allow the resource to be read or modified. Deny takes
  precedence when multiple policies are associated with a token.

In addition to the coarse-grained `policy`, you can provide a fine-grained list
of `capabilities`. This includes:

- `deny` - When multiple policies are associated with a token, deny will take
  precedence and prevent any capabilities.
- `list-jobs` - Allows listing the jobs and seeing coarse grain status.
- `parse-job` - Allows parsing a job from HCL to JSON.
- `read-job` - Allows inspecting a job and seeing fine grain status. (Norca) It
  is also the right a job needs in another namespace to read it through a
  [scaling policy](/docs/features/autoscaler#other-namespaces-and-the-rights-they-need).
- `submit-job` - Allows jobs to be submitted, updated, or stopped. (Norca) A job
  whose scaling policies read or scale another namespace needs `read-job` there
  too, and `scale-job` there for a `target` block that names a group of it; a
  token that can steer the automatic revert of a job needs those rights for the
  version the revert goes to (see
  [other namespaces and the rights they need](/docs/features/autoscaler#other-namespaces-and-the-rights-they-need)).
- `dispatch-job` - Allows jobs to be dispatched
- `read-logs` - Allows the logs associated with a job to be viewed.
- `read-fs` - Allows the filesystem of allocations associated to be viewed.
- `alloc-exec` - Allows an operator to connect and run commands in running
  allocations. (Norca) An allocation of a job with ACL policies bound to it
  also needs a token that holds them, or a management token
  ([exec into a job with associated policies](/docs/concepts/workload-identity#exec-into-a-job-with-associated-policies)).
- `alloc-node-exec` - Allows an operator to connect and run commands in
  allocations running without filesystem isolation, for example, `raw_exec` jobs.
  **Such a command runs with the task's user, by default the user of the agent,
  and can read the `secrets/` directory of every allocation on the node**,
  including the workload identity tokens of jobs with ACL policies bound to
  them (see [`raw_exec` isolation](/docs/drivers/raw_exec#resource-isolation)).
- `alloc-lifecycle` - Allows an operator to stop individual allocations
  manually.
- `csi-register-plugin` - Allows jobs to be submitted that register themselves
  as CSI plugins.
- `csi-write-volume` - Allows CSI volumes to be registered or deregistered.
- `csi-read-volume` - Allows inspecting a CSI volume and seeing fine grain
  status.
- `csi-list-volume` - Allows listing CSI volumes and seeing coarse grain status.
- `csi-mount-volume` - Allows jobs to be submitted that claim a CSI volume.
- `list-scaling-policies` - Allows listing scaling policies.
- `read-scaling-policy` - Allows inspecting a scaling policy.
- `read-job-scaling` - Allows inspecting the current scaling of a job.
- `scale-job`: Allows scaling a job up or down.
- `submit-metrics` (Norca) - Allows reporting
  [metric values](/docs/api/reported-metrics) for the task groups of the
  namespace, which their scaling policies read as `reported.<name>`. A report for
  a custom object needs `read` on the kind of the object too. It is part
  of the `write` policy and **not of `read` or `scale`: a reporter cannot scale.**
  A job that reports with its workload identity needs a policy with this
  capability [bound to the job](/docs/api/reported-metrics#access).
- `sentinel-override` - Accepted so that existing policies keep loading; it has
  no effect.
- `register-external-service` (Norca) - Allows registering, renewing and
  deregistering [external services](/docs/features/service-discovery/external-services).
  It is not part of any policy shorthand and **must be granted explicitly**.
- `write-intention` (Norca) - Allows creating, updating and deleting the
  [service intentions](/docs/features/native-mtls/intentions) of the namespace.
  It is not part of any policy shorthand and **must be granted explicitly**; reading
  intentions requires `read-job`.
- `read-network-policy`, `write-network-policy` (Norca) - Allow reading and
  managing the [network policies](/docs/features/network-rules) of the namespace;
  see [Network policies](#network-policies-norca) below.
- `list-secrets`, `read-secret`, `write-secret`, `destroy-secret` (Norca) - The
  capabilities of the [built-in secret store](/docs/features/secrets); see
  [Secrets](#secrets) below.
- `read-secret-engine`, `write-secret-engine` (Norca) - Read, and manage, the
  [dynamic secrets engines](/docs/features/secrets/dynamic) and their leases;
  see [Secrets](#secrets) below.

The coarse-grained policy permissions are shorthand for the following fine-
grained namespace capabilities:

<!-- markdownlint-disable -->

| Policy  | Capabilities                                                                                                                                                                                                                                                    |
| ------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `deny`  | deny                                                                                                                                                                                                                                                            |
| `read`  | list-jobs<br />parse-job<br />read-job<br />csi-list-volume<br />csi-read-volume<br />list-scaling-policies<br />read-scaling-policy<br />read-job-scaling                                                                                                      |
| `write` | list-jobs<br />parse-job<br />read-job<br />submit-job<br />dispatch-job<br />read-logs<br />read-fs<br />alloc-exec<br />alloc-lifecycle<br />csi-write-volume<br />csi-mount-volume<br />list-scaling-policies<br />read-scaling-policy<br />read-job-scaling<br />scale-job<br />submit-metrics |
| `scale` | list-scaling-policies<br />read-scaling-policy<br />read-job-scaling<br />scale-job                                                                                                                                                                             |

<!-- markdownlint-enable -->

**If you provide both a `policy` and `capabilities` list, the capabilities are
merged.** For example, the policy below adds the `submit-job` capability to the `read`
policy disposition, which provides the `list-jobs` and `read-job` capabilities:

```hcl
# Allow reading jobs and submitting jobs, without allowing access
# to view log output or inspect the filesystem
namespace "default" {
  policy       = "read"
  capabilities = ["submit-job"]
}
```

A similar policy could also be expressed as:

```hcl
# Allow reading jobs and submitting jobs, without allowing access
# to view log output or inspect the filesystem
namespace "default" {
  capabilities = ["submit-job","list-jobs","read-job"]
}
```

### Network policies (Norca)

The namespace capabilities `read-network-policy` and `write-network-policy`
control the [network policies](/docs/features/network-rules) of the namespace.
`read-network-policy` is included in the `read` and `write` policies;
**`write-network-policy` must be granted explicitly**, either in `capabilities` or
with a `network_policy` block, whose `policy` is `read` or `write`:

```hcl
namespace "prod" {
  policy = "read"

  network_policy {
    policy = "write"
  }
}
```

Admin network policies are cluster-wide and need the `operator` rule: `read`
to list and show them, `write` to apply and delete them.

### Custom objects (Norca)

`object` blocks in the `namespace` rule control access to the
[custom objects](/docs/features/operator-framework/object-kinds#permissions) of
an object kind. The block label is the kind reference `<group>/<Kind>`; both
parts may contain globs (`norca.io/*`, `*`). When several blocks match, the most
specific one applies. Each block has a `policy` (`deny`, `read` or `write`), a
list of `capabilities`, or both:

| Capability | Notes |
|------------|-------|
| read | Read, list and watch objects; read their event log and scale. |
| write | Create, update and delete objects (spec and metadata); set the scale. |
| write-status | Write the status of objects. |
| write-events | Write the event log of objects. |
| manage-finalizers | Add and remove finalizers. It does not cover adding or removing `norca.io/operators`, which only the servers or a management token can do; an apply leaves it out. |
| deny | No permissions on objects of the kind. |

`policy = "read"` grants `read`, and `policy = "write"` grants `read` and
`write`. Objects of cluster-scoped kinds are authorized with the `object` blocks
of the `namespace "*"` rule. Registering and changing object kinds needs the
`operator` rule with `write`.

**A `deny` of the namespace denies its objects too.** When the namespace rule
that applies to a namespace is `policy = "deny"`, no `object` block of any
policy of the token gives access to the objects of that namespace. Objects of
cluster-scoped kinds are denied by a deny of `namespace "*"` only.

**Naming an owner takes a right on the owner.**
Writing an object with a new [owner](/docs/features/operator-framework/lifecycle#owners-and-garbage-collection)
that is a custom object needs `write`
or `manage-finalizers` on the kind of the owner in the owner's namespace
(`namespace "*"` for a cluster-scoped owner): a dependent holds back the
foreground deletion of its owner. It holds for an owner in the namespace of
the object too, of another kind or of the object's own. Registering a job
with a new or changed owner mark, or with the mark of a job that is
stopped (the meta `norca.owner`), needs the same on
the owner the mark names, besides `submit-job`; for the jobs of a controller
that keeps its objects in Variables this is an `object` rule for a kind that
is not registered, since the rule is matched by its `<group>/<Kind>` label
alone.

```hcl
namespace "prod" {
  object "db.example.com/PostgresCluster" {
    capabilities = ["read", "write"]
  }
}

namespace "*" {
  object "db.example.com/*" {
    capabilities = ["read", "write", "write-status", "write-events", "manage-finalizers"]
  }
}
```

### Variables

The `variables` block in the `namespace` rule controls access to
[Variables][]. The variables block is optional, but you can specify only one
variables block per namespace rule.

A `variables` block includes one or more `path` blocks. Each `path` block is
labeled with the path it applies to. You may use wildcard globs (`"*"`) in the
path label, to apply the block to multiple paths in the namespace.

Each path has a list of `capabilities`. The available capabilities for Variables
are as follows:

| Capability | Notes                                                                                                                 |
|------------|-----------------------------------------------------------------------------------------------------------------------|
| write      | Create or update Variables at this path. Includes the "list" capability but not the "read" or "destroy" capabilities. |
| read       | Read the decrypted contents of Variables at this path. Also includes the "list" capability                            |
| list       | List the metadata but not contents of Variables at this path.                                                         |
| destroy    | Delete Variables at this path.                                                                                        |
| deny       | No permissions at this path. Deny takes precedence over other capabilities, also over those another policy grants at the same path. |

For example, the policy below allows full access to variables at all paths in
the `"dev"` namespace that are prefixed with `"project/"`, but only read access to
paths prefixed with `"system/"`.

> [!NOTE]
> Note that the glob can match an empty string but
> all other characters are strictly matched. This policy grants read access to
> paths prefixed with `"system/"` but not a path named `"system"` (without a trailing
> slash).

This policy does not grant any other coarse-grained policy or
fine-grained capabilities.

```hcl
namespace "dev" {

  variables {

    # full access to secrets in all "project" paths
    path "project/*" {
      capabilities = ["write", "read", "destroy", "list"]
    }

    # read/list access within a "system/" path belonging to administrators
    path "system/*" {
      capabilities = ["read"]
    }
  }
}
```

### Secrets

(Norca) Four namespace capabilities control the secrets of the
[built-in secret store](/docs/features/secrets). **None of them is included in
the `read`, `write` or `scale` policies.** They can be granted for the whole
namespace in `capabilities`, or for secret paths in `secret` blocks, whose label
is a path that may contain globs, with a list of `capabilities`.

| Capability       | Notes                                                                     |
|------------------|---------------------------------------------------------------------------|
| `list-secrets`   | List secret paths and read their metadata, never values.                  |
| `read-secret`    | Read secret values. Includes `list-secrets`.                              |
| `write-secret`   | Create and update secrets and metadata, soft delete and undelete versions. |
| `destroy-secret` | Destroy versions and whole secrets permanently.                           |
| `deny`           | No permissions at this path. Deny takes precedence.                       |

```hcl
namespace "prod" {
  capabilities = ["list-secrets"]

  secret "db/*" {
    capabilities = ["read-secret"]
  }

  secret "admin/*" {
    capabilities = ["deny"]
  }
}
```

Two further namespace capabilities (not valid in `secret` rules) control the
[dynamic secrets engines](/docs/features/secrets/dynamic):

| Capability            | Allows                                                                   |
|-----------------------|--------------------------------------------------------------------------|
| `read-secret-engine`  | List and read engines and leases (never credentials).                    |
| `write-secret-engine` | Create, update and delete engines, revoke leases. |

A task requests a credential with `read-secret` on the virtual path
`engines/<engine>/creds/<role>`, granted like any secret read.

**Tasks have no implicit access to secrets.** A task reads a secret through a
[`secret_access`](/docs/job-specification/secret_access) grant of its job, or a
policy bound to its job. Submitting a job with `secret_access` requires
`read-secret` on each granted pattern.

## Node rules

The `node` rule controls access to the [Node API][api_node] such as listing
nodes or triggering a node drain. The node rule is optional, but you can specify
only one node rule per ACL Policy.

```hcl
node {
  policy = "read"
}
```

The `policy` field for the node rule can have one of the following values:
- `read`: allow the resource to be read but not modified
- `write`: allow the resource to be read and modified
- `deny`: do not allow the resource to be read or modified. Deny takes
  precedence when multiple policies are associated with a token.

## Node Pools rules

Node pool rules are defined with a `node_pool` block. An ACL policy can
include zero, one, or more node pool rules.

Node pool rule controls access to the [Node Pools API][api_node_pool] such as
create, update, and list node pools.

Each node pool rule is labeled with the node pool name it applies to. You may
use wildcard globs (`"*"`) in the label to apply a rule to multiple node pools.

Similarly to [namespace rules](#namespace-rules) only one `node_pool` rule can
be applied. First an _exact match_ is tried before falling back to a glob-based
lookup, where the rule with the greatest number of matched characters is
chosen.

Each node pool rule can include a coarse-grained `policy` field and a
fine-grained `capabilities` field.

The `policy` field for node pool rules can have one of the following values.

- `read` allows node pools to be listed and read but not modified.
- `write` allows node pools to be read, created, updated, and deleted.
- `deny` forbids node pools to be read or modified. Deny takes precedence when
  multiple policies are associated with a token.

In addition to the coarse-grained `policy`, you can provide a fine-grained list
of `capabilities`.

- `deny` forbids node pools to be read or modified. Deny takes precedence when
  multiple policies are associated with a token.
- `delete` allows node pools to be deleted.
- `read` allows node pools to be listed and read.
- `write` allows node pools to be created and updated.

The coarse-grained policy permissions are shorthand for the following
fine-grained capabilities.

| Policy  | Capabilities              |
| ------- | ------------------------- |
| `deny`  | `deny`                    |
| `read`  | `read`                    |
| `write` | `delete`, `read`, `write` |

If you provide both a `policy` and `capabilities` list the capabilities are
merged. For example, the policy below adds the `write` capability to the `read`
policy, thus allowing `read` and `write` permission but no `delete`.

```hcl
node_pool "dev-*" {
  policy       = "read"
  capabilities = ["write"]
}
```

## Agent rules

The `agent` rule controls access to the [Agent API][api_agent] such as join and
leave. The agent rule is optional, but you can specify only one agent rule per
ACL Policy.

```hcl
agent {
  policy = "read"
}
```

The `policy` field for the agent rule can have one of the following values:
- `read`: allow the resource to be read but not modified
- `write`: allow the resource to be read and modified
- `deny`: do not allow the resource to be read or modified. Deny takes
  precedence when multiple policies are associated with a token.

## Operator rules

The `operator` rule controls access to the [Operator API][api_operator] such
as raft or scheduler configuration. The operator rule is optional, but you can
specify only one operator rule per ACL Policy.

```hcl
operator {
  policy = "read"
}
```

The `policy` field for the operator rule can have one of the following values:
- `read`: allow the resource to be read but not modified
- `write`: allow the resource to be read and modified
- `deny`: do not allow the resource to be read or modified. Deny takes
  precedence when multiple policies are associated with a token.

In the example above, the token could be used to query the operator endpoints
for diagnostic purposes but not make any changes.

## Quota rules

The `quota` rule controls access to the [Quota API](/docs/api/quotas) such as quota
creation and deletion. The quota rule is optional, but you can specify only one
quota rule per ACL Policy.

```hcl
quota {
  policy = "read"
}
```

The `policy` field for the quota rule can have one of the following values:
- `read`: allow the resource to be read but not modified
- `write`: allow the resource to be read and modified
- `deny`: do not allow the resource to be read or modified. Deny takes
  precedence when multiple policies are associated with a token.

## Backup rules

(Norca) The `backup` rule controls access to the
[backups](/docs/features/backup-restore) of the region. The backup rule is
optional, but you can specify only one backup rule per ACL Policy.

```hcl
backup {
  policy = "read"
}
```

The `policy` field for the backup rule can have one of the following values:
- `read`: list, inspect, browse and compare backups (without Variables
  values), list restores, and subscribe to the `Backup` event topic. A
  selective restore needs `read` and the normal write permissions of the
  restored objects.
- `write`: the above, plus manual backups, pinning, labeling, deleting
  backups and download URLs.
- `deny`: do not allow the resource to be read or modified. Deny takes
  precedence when multiple policies are associated with a token.

**Full restores, their approval and the keyring restore need a management token.**

## Federation rules

(Norca) The `federation` rule controls access to the
[federation](/docs/federation) endpoints of the region (`/v1/federation/*`) and
to the `Federation` event topic. The rule is operator-level, not scoped to a
namespace, and optional.

```hcl
federation {
  policy = "read"
}
```

The `policy` field for the federation rule can have one of the following values:
- `read`: read the pointer, the history and the configuration packages of the
  region's copy, and subscribe to the `Federation` event topic.
- `publish`: the above, plus [publishing](/docs/federation/packages#publishing-a-version)
  a package at the origin and the origin check.
- `deny`: do not allow the federation to be read or published. Deny takes
  precedence when multiple policies are associated with a token.

A management token has `publish`. The ACL policy of the operator `norca-gitops`
(the module `norca/norca-gitops`) has `read` when its release serves `*` or
`norca-system`, so the `Federation` events start the runs of the region's
[configuration binding](/docs/federation/applying).

## Bus rules

(Norca) The `bus` rule allows a token to connect to the
[system bus](/docs/configuration/bus) of the servers and lists the NATS
subjects it may use **outside the change streams and outside JetStream**.
**The changes of the region are read
with the [`cdc` rule](#cdc-rules)**, not with this one. Without a `bus` or
`cdc` rule a token can't connect; management tokens may use every subject.

```hcl
bus {
  publish = ["app.orders", "app.orders.>"]
}
```

- `subscribe` `(array<string>: [])` - Subjects the token may subscribe to.
- `publish` `(array<string>: [])` - Subjects the token may publish to. To
  answer requests, the list names the inboxes the token may answer into
  (see [Answering requests](#answering-requests)).

Subjects may use the NATS wildcards `*` (one token) and `>` (the remaining
tokens, last only). The lists of all policies of a token are combined. **A
`bus` rule never reaches the subjects of the servers**: a subject of the rule,
to subscribe or to publish, that reaches the change streams, JetStream and
its buckets (`$JS.>`, `$JSC.>`, `$KV.>`, `$NRG.>`), the deliveries to the
leaf nodes (`_R_.>`), the telemetry of the nodes (`norca.telemetry.>`), the
logs of the Rigger operations (`norca.rigger.oplog.>`), the
NATS system account (`$SYS.>`) or the subjects of the servers themselves
(`$NORCA.>`, their inboxes `_NORCA_INBOX.>`) is left out, with a
warning in the server log. **Unknown keys are refused**,
also the former `leafnode`. **When the token or its policies change, its
connections are closed and reconnect with the new rights.** No token may
create or change a stream on the bus. A task connects with its workload
identity, with the rules of the policies bound to its job, group or task; its
connections are closed when its allocation has ended.

Some subjects can't be granted, in a `bus` or a `cdc` rule:

- **Subjects starting with `$SYS`**, the NATS system account.
- **Subjects starting with a wildcard** (`>`, `*.events.>`): a subject
  starts with a name.
- **Subjects starting with `_INBOX` in `subscribe`** (and in a `cdc` rule):
  such a rule would cover the replies of other connections. A `publish`
  list may name inboxes, to answer requests.

**A connection with a `bus` rule receives the replies to its own requests
under its own inbox prefix, `_INBOX.<accessor id of the token>`**, and under
no other. A client that makes requests sets this prefix:

```shell-session
$ nats --server tls://server1:4649 --tlsca ca.pem --user "$TOKEN"     --inbox-prefix "_INBOX.$ACCESSOR_ID" request app.status ''
```

In Go: `nats.CustomInboxPrefix("_INBOX." + accessorID)`. With the default
inbox of NATS (`_INBOX.<random>`) a request gets no reply and times out. A
plain subscriber makes no request and needs no prefix. **The inbox prefix of
a task that connects with its workload identity is
`_INBOX.<allocation id>.<task name>`** (`_INBOX.$NORCA_ALLOC_ID.$NORCA_TASK_NAME`;
a task name with a dot or a space is
[written differently](/docs/features/change-data-capture#reading-in-go)).

### Answering requests

**A connection answers a request only by its `publish` subjects.** The reply
subject of a request is an inbox of the requester, so a responder needs the
inboxes in its `publish` list: `_INBOX.>` for any requester, or
`_INBOX.<accessor id>.>` for the token of one requester (for a task that
asks with its workload identity, `_INBOX.<allocation id>.<task name>.>`).
Without such a subject the answer is refused. No rule lets a connection
subscribe to the inboxes of others.

```hcl
# A service that answers the requests on app.status
bus {
  subscribe = ["app.status"]
  publish   = ["_INBOX.>"]
}
```

**A connection without a token** (ACLs on, a `bus` or `cdc` rule in the
anonymous policy) **has no inbox**: it keeps the subjects of the rule, and
the replies of its own requests do not arrive. A connection that sends
requests needs a token. A reader of the changes sets no prefix, see
[CDC rules](#cdc-rules).

## CDC rules

(Norca) The `cdc` rule lets a token, or a task by a policy bound to its job,
**read the changes of the region** ([change data
capture](/docs/features/change-data-capture)): the events of the namespaces,
the admin events and the Consul KV notices on the system bus.

```hcl
cdc {
  receive = ["norca.eu.games.Job", "norca.eu.games.Allocation"]
  leaf    = false
}
```

- `receive` `(array<string>: <required>)` - The subjects of the change
  streams the reader may receive, live and through its consumer. A subject
  outside the change streams is left out; the telemetry of the nodes and the
  logs of the Rigger operations are never received, so `norca.>` gives the
  changes only.
- `leaf` `(bool: false)` - Whether a NATS server may attach to the bus as a
  leaf node with the token, the way the changes leave the cluster
  ([through a leaf node](/docs/features/change-data-capture#through-a-leaf-node)).
  The leaf receives the subjects of `receive` and reads the consumers
  `leaf-<accessor id>` the servers make for it; it sends nothing else into
  the bus. A management token may attach a leaf too.

The subjects follow the rules of the `bus` rule (wildcards, no `$SYS`, no
`_INBOX`, no leading wildcard). **The admin events reach a reader only with
the right the event stream API asks for them** (management, `node`,
`quota`, `admission`, `operator` or `backup` read), whatever `receive`
covers. **A subscription can't be wider than a subject of `receive`**: with
`norca.eu.games.>` a reader subscribes to `norca.eu.games.>` or narrower,
not to `norca.eu.>`.

**A reader does not make JetStream consumers itself.** The servers keep one
consumer per reader and stream, named after the reader (the accessor ID of
the token, or `<allocation id>_<task name>`), with filters inside `receive`
([`/v1/cdc/consumer`](/docs/api/cdc), [`norca cdc consumer
apply`](/docs/commands/cdc/consumer-apply)). On the bus a reader may only ask
for the information of its own consumers and of their streams (the
configuration and the state of a stream, without its subjects), fetch from
them (a fetch waits at
most 30 seconds) and acknowledge. When the reader loses its right (a deleted
token, a policy without the rule, an ended allocation), the leader removes
its consumers.

**A reader connects into a NATS account of its own**, which holds the
subjects of `receive`, the reader's consumers and the replies of its own
requests; it sets no inbox prefix, and it publishes nothing into the bus.

- A token with a `cdc` rule and no `bus` rule is a reader as it connects.
- A token with both rules has the subjects of its `bus` rule and the
  changes live on its plain connection, without JetStream, and reads its
  consumers over a second connection that logs in as the user `cdc` with
  the token (or the workload identity) as the password.
- Subjects of `receive` that overlap without one containing the other
  (`norca.eu.*.Job` with `norca.eu.games.>`) are refused for a reader, as
  for a leaf node: it can't connect until the rule is changed.

## Host Volume rules

The `host_volume` rule controls access to mounting and accessing [host
volumes][host_volumes]. An ACL Policy can include zero, one, or more host volume
rules.

```hcl
host_volume "*" {
  policy = "write"
}

host_volume "prod-*" {
  policy = "deny"
}

host_volume "prod-ca-certificates" {
  policy = "read"
}
```

Host volume rules are labeled with the volume names that they apply to. As with
namespaces, you may use wildcards to reuse the same configuration across a set
of volumes.

The `policy` field for host volume rules can have one of the following values:
- `read`: allow the resource to be read but not modified
- `write`: allow the resource to be read and modified
- `deny`: do not allow the resource to be read or modified. Deny takes
  precedence when multiple policies are associated with a token.

In addition to the coarse grained policy, host volume rules can include a list
of fine-grained `capabilities`. These include:

- `deny` - Do not allow a user to mount a volume in any way.
- `mount-readonly` - Only allow the user to mount the volume as `readonly`
- `mount-readwrite` - Allow the user to mount the volume as `readonly` or
  `readwrite` if the `host_volume` configuration allows it.

The coarse-grained policy permissions are shorthand for the fine grained
capabilities:

<!-- markdownlint-disable -->

| Policy  | Capabilities                        |
|---------|-------------------------------------|
| `deny`  | deny                                |
| `read`  | mount-readonly                      |
| `write` | mount-readonly<br />mount-readwrite |

<!-- markdownlint-enable -->

When both the policy short hand and a capabilities list are provided, the
capabilities are merged.

> [!WARNING]
> Host Volume policies are applied when attempting to _use_ a volume.
> Regardless of this configuration, users with access to the Node API will be able
> to list available volumes using the `norca node status` command or API call.

## Plugin rules

The `plugin` rule controls access to [CSI plugins][api_plugins], such as listing
plugins or getting plugin status. The plugin rule is optional, but you can
specify only one plugin rule per ACL policy.

```hcl
plugin {
  policy = "read"
}
```

The `policy` field for the plugin rule can have one of the following values:
- `read`: allow the resource to be read but not modified
- `list`: allow the resource to be listed, but not inspected in detail
- `write`: allow the resource to be read and modified
- `deny`: do not allow the resource to be read or modified. Deny takes
  precedence when multiple policies are associated with a token.

## Configuring ACLs for the web UI

The Norca web UI uses the API endpoints `/v1/agent` and `/v1/node` for nearly
every page. **ACL policies for users who will use the Norca UI should include the
following rules.**

```hcl
node {
  policy = "read"
}

agent {
  policy = "read"
}
```

[hcl]: https://github.com/hashicorp/hcl
[hcl_syntax_spec]: https://github.com/hashicorp/hcl/blob/main/hclsyntax/spec.md
[api_jobs]: /docs/api/jobs/
[api_allocations]: /docs/api/allocations/
[api_deployments]: /docs/api/deployments/
[api_evaluations]: /docs/api/evaluations/
[api_scaling_policies]: /docs/api/scaling-policies/
[api_services]: /docs/api/services/
[api_volumes]: /docs/api/volumes/
[api_events]: /docs/api/events/
[api_search]: /docs/api/search/
[api_agent]: /docs/api/agent/
[api_node]: /docs/api/nodes/
[api_node_pool]: /docs/api/node-pools/
[api_operator]: /docs/api/operator/
[host_volumes]: /docs/configuration/client#host_volume-block
[api_plugins]: /docs/api/plugins/
[Variables]: /docs/concepts/variables/
