---
title: "Module language reference"
linkTitle: "Module language"
weight: 4
description: "Every file, block and attribute of a Rigger module: metadata.hcl with requirements and form tabs, variables with types, validation, form hints and secret paths, rules, locals and checks, child modules, resource files and their meta-arguments, hooks, outputs, example values, the values of each region and tests."
---

A module is a directory. **Every file is named after what it holds**, and a file or a directory that
is not in the table below is an error ("Unknown file", "Unknown directory"). Files and directories
whose name starts with a dot are not part of the module: the tree digest leaves them out and nothing
of the language reads them (`.rigger-signatures/` holds the signatures for that reason). A symbolic
link is refused ("not a regular file or directory: a symbolic link is not read, it may lead outside").

| File | Holds |
| --- | --- |
| `metadata.hcl` | The `module` block and the optional `ui` block. **Required.** |
| `variables.hcl` | `variable` and `rule` blocks. |
| `locals.hcl` | `locals` and `check` blocks. |
| `modules.hcl` | `module` blocks: calls of child modules. |
| `outputs.hcl` | `output` blocks. |
| `<name>.<kind>.hcl` | One resource (table below). |
| `files/...` | Data files, read with `file()`; `*.tftpl` files are templates for `templatefile()`. Any depth. |
| `examples/*.vars.hcl` | Values of variables, evaluated by `rigger module validate`. Any other file of `examples/`, at any depth, is kept and not read. |
| `tests/*.riggertest.hcl` | `test` blocks, run by `rigger module test`. Any other file of `tests/`, at any depth, is kept and not read. |
| `regions/<region>.vars.hcl` | The values of one region: see [values per region](#values-per-region). |
| `README.md`, `CHANGELOG.md`, `LICENSE`, `NOTICE` | Documentation. `rigger show --readme` and the catalog show the README. |
| `icon.png` | The icon of the catalog: a PNG of 64 by 64 pixels, at most 32 KiB. |

The resource files:

| File | Block | Object | Applied |
| --- | --- | --- | --- |
| `<name>.scheduler.hcl` | `scheduler_config` (no label) | Scheduler configuration of the region | 1st |
| `<name>.autopilot.hcl` | `autopilot_config` (no label) | Autopilot configuration of the region | 2nd |
| `<name>.quota.hcl` | `quota "<name>"` | Quota | 3rd |
| `<name>.pool.hcl` | `node_pool "<name>"` | Node pool | 4th |
| `<name>.namespace.hcl` | `namespace "<name>"` | Namespace | 5th |
| `<name>.acl.hcl` | `policy "<name>"` | ACL policy | 6th |
| `<name>.role.hcl` | `role "<name>"` | ACL role | 7th |
| `<name>.auth.hcl` | `auth_method "<name>"` | ACL auth method | 8th |
| `<name>.binding.hcl` | `binding_rule "<name>"` | ACL binding rule | 9th |
| `<name>.admin-network.hcl` | `admin_network_policy "<name>"` | Admin network policy | 10th |
| `<name>.network.hcl` | `network_policy "<name>"` | Network policy | 11th |
| `<name>.intention.hcl` | `intention "<name>"` | Service intention | 12th |
| `<name>.var.hcl` | `variable "<name>"` | Variable | 13th |
| `<name>.kv.hcl` | `kv_entry "<key>"` | Key of the built-in Consul KV | 14th |
| `<name>.volume.hcl` | `volume "<name>"` | CSI volume | 15th |
| `<name>.kind.hcl` | `kind "<name>"` | Object kind | 16th |
| `<name>.admission.hcl` | `admission "<name>"` | Admission policy | 17th |
| `<name>.external.hcl` | `external "<name>"` | External service | 18th |
| `<name>.object.hcl` | `object "<name>"` | Custom object | 19th |
| `<name>.norca.hcl` | `job "<name>"` | Job | 20th |

`<name>` is lower case letters, digits, `-` and `_`, starting with a letter or digit, at most 63. A
resource file holds **one** block, labelled with the name of the file ("One resource per file",
"Label and file name differ"). The scheduler and the autopilot configuration exist once in a region:
their blocks have no label, and the file name alone names them in the module. A `kv_entry` is
labelled with its key, which holds slashes and dots that no file name has; the file name names it in
the module.

## metadata.hcl

```hcl
module {
  name        = "redis"                 # required: lower case letters, digits, -; at most 63
  version     = "0.4.2"                 # strict semver; required to publish
  description = "One Redis server ..."
  url         = "https://redis.io"
  license     = "BSD-3-Clause"          # of the software the module installs
  category    = "database"
  keywords    = ["redis", "cache"]
  icon        = "icon.png"              # default icon.png
  library     = false                   # true: no resources, only called by other modules

  requires {
    norca    = ">= 0.3.0"               # a constraint on the Norca version of the servers
    features = ["releases", "secret-store"]

    module "s3" {                       # another module that must be installed
      source  = "example/rustfs"        # optional; else the label is the module's name
      version = ">= 0.2.0"
      when    = "backup.enabled"        # only when this variable is on
    }
  }
}

ui {
  tab "general" {
    label = "General"
    icon  = "sliders"
  }
  tab "security" {
    label = "Security & Secrets"
    icon  = "lock"
  }
}
```

- **`version`** must be a version Rigger reads back the same: `1.2.0`, `1.2.0-rc.1`; not `1.2` and
  not `v1.2.0`. A module of a stack's own needs none.
- **`category`** is one of `application`, `database`, `messaging`, `observability`, `platform`,
  `networking`, `security`, `storage`, `developer-tools`, `ai`, `other`.
- **`library = true`**: the module computes values for the modules that call it and has no
  resources; a stack can't install it ("Library module").
- **`requires.norca` and `requires.features`** are checked by the servers for every release and
  plan: "the module requires Norca >= 0.3.0, the servers run ..." or "the module requires the
  feature ..., which the servers don't provide". `requires.norca` is a
  [version constraint](/docs/rigger/versions#constraints), as `required_version` of a stack;
  `rigger module validate` refuses one that is not ("Invalid Norca requirement"). The features are `releases`, `release-hooks`,
  `custom-objects`, `admission-cel`, `admission-webhooks`, `admission-release-signatures`, `quotas`,
  `native-service-catalog`, `backups`, `secret-store`, `mtls`, `object-webhooks`,
  `object-migrations`, `object-limits`.
- **`requires { module "<name>" }`** is checked before a plan of a stack and of an install by the
  servers: a release of the stack, or one deployed in the namespace, must be of that module (by its
  name, or by `source`) at a version that meets `version`. `when` names a variable (`backup.enabled`
  or `var.backup.enabled`); the requirement counts only when it is not `false`, `null` or `""`.
  Otherwise: "Required module missing". The `version` and the `when` are checked when the module
  loads: a `version` that is no constraint, or a `when` that names no variable of the module, is
  "Invalid requirement".
- **`ui.tab`** blocks are the tabs of the install form, in order: `label` and `icon`. Variables name
  their tab in their own `ui` block.

## variables.hcl

```hcl
variable "<name>" {
  type        = <type>          # default any
  default     = <value>         # none: the variable is required
  description = "..."
  sensitive   = false

  validation { ... }            # at most one
  ui { ... }                    # at most one
  secret {                      # at most one
    path = "app/db"
    item = "password"
  }
}

rule "<name>" {
  condition     = <bool expression over var.*>
  error_message = "..."       # a string expression over var.*
}
```

The name of a variable, a rule or a local is lower case letters, digits and `_`, starting with a
letter or `_`.

**`type`** is an HCL type constraint: `string`, `number`, `bool`, `any`, `list(T)`, `set(T)`,
`map(T)`, `tuple([...])`, `object({ name = T, other = optional(T, default) })`. The default must have
the type. Values are converted to the type: a value that can't be is refused with
"`var.<name> must be a <type>`".

**`type = service_ref`** (the keyword alone; `list(service_ref)` is not supported) takes the value of
[`service_ref()`](/docs/rigger/expressions-and-functions#service-lookups): a reference to a service of
the native catalog, which another module gives in an output or the stack builds. The module passes it to
`service_address()` or `service_addresses()`, and the task waits for its `min` healthy instances in
its `datacenters`: in a job attribute through a lookup, in a task template through a gate, unless
the call gives `wait = false` (see
[In a Rigger module](/docs/features/service-discovery/lookups#in-a-rigger-module)).

**`sensitive = true`** marks the value: it is shown as `(sensitive)`, it can only become an item of a
Variable resource (where it is a secret item, never stored in a revision), the `oidc_client_secret` of
an auth method or a value of the `secrets` of a CSI volume, and the form shows a password field. The default of a sensitive variable is never shown by `rigger show`.

**`secret { path, item }`** says that the job reads the value from the secret store at run time.
It is a hint of the install form: the form takes no value for the variable and lists where the
secret is to be put. The variable itself is evaluated like any other.

### validation

Every attribute is optional; all that are given must hold.

| Attribute | For | Holds when |
| --- | --- | --- |
| `pattern` | string | the value matches the regular expression (RE2) |
| `min_length`, `max_length` | string | the length in characters is within the bounds |
| `min`, `max` | number | the number is within the bounds |
| `integer` | number | `true`: the number is whole |
| `min_items`, `max_items` | list, set, map | the number of items is within the bounds |
| `unique` | list | `true`: the items differ |
| `unique_by` | list of objects | the attribute of that name differs between the objects |
| `one_of` | any | the value is one of the list; a list, set or map value matches a candidate of its type |
| `item_of` | list | every item is one of the list (lists, sets and maps among the items too) |
| `key_pattern` | map | every key matches the regular expression |
| `attribute "<name>" { ... }` | object, list of objects | the attribute of the object (of each object) meets the nested rules |
| `item { ... }` | list, set, map | every item meets the nested rules |

```hcl
variable "databases" {
  type = list(object({
    name       = string
    owner      = optional(string, "")
    extensions = optional(list(string), [])
  }))
  default = []

  validation {
    unique_by = "name"
    attribute "name" { pattern = "^[a-z][a-z0-9_]{0,62}$" }
  }
}
```

A validation that does not fit the type is an error of the module. A value that fails is refused
before anything is evaluated, naming the variable.

### ui

The hints of the install form of the web UI. They change nothing of an install.

| Attribute | Meaning |
| --- | --- |
| `tab` | The tab of `metadata.hcl` the field is on. |
| `group` | A group of fields within the tab. |
| `order` | The order within the group (default: the order of `variables.hcl`). |
| `label` | The label (default: the name, humanized). |
| `help`, `placeholder` | Text under the field, and in it. |
| `widget` | `switch`, `segmented`, `select`, `number`, `slider` (a number with `min` and `max`), `tags`, `key-value`, `code`, `object-list` (a table, for a list of objects), `datacenter-multiselect`, `namespace-select`, `region-select`, `node-pool-select`, `storage-volume-select`, `secret`, `secret-path` (a string that is the path of a secret, never the secret: the form offers the secret paths of the namespace of the release, when the token may list them, and takes any other). Without one the field follows the type; another is a warning of `rigger module validate` ("Unknown widget"), and the field follows the type too: a choice of `one_of` is a segmented control (up to 3) or a select, a bool a switch, a list tags, a map key-value. |
| `unit` | A unit shown with a number (`"MHz"`). |
| `presets` | Values offered with one click. |
| `option_labels` | Labels of the values of `one_of`: `{ bridge = "Bridge (Isolated)" }`. |
| `show_if` | A condition over the other variables, written as a string: `"persistence_enabled"`, `"mode == \"cluster\""`. The field is shown only when it holds. `module validate` warns of a `show_if` that is no such condition, and the form then always shows the field. |

### rule

A `rule` checks the variables together, after each was checked on its own:

```hcl
rule "auth_needs_password" {
  condition     = !var.auth_enabled || var.redis_password != ""
  error_message = "auth_enabled = true needs redis_password: with an empty password Redis accepts every client."
}
```

The `error_message` of a rule, a `check` and a test `assert` is an expression, evaluated with the
condition when the condition is false, so it can name the value that is wrong:

```hcl
rule "peers_are_labels" {
  condition     = alltrue([for p in var.peers : can(regex("^[a-z0-9-]+$", p))])
  error_message = "the peers ${join(", ", [for p in var.peers : p if !can(regex("^[a-z0-9-]+$", p))])} are not DNS labels"
}
```

A rule's message reads `var.<name>` and calls the functions of the condition; the message of a check
or an assertion reads what its condition reads. A message that reads a sensitive value is not shown,
and one that can't be evaluated is replaced by a text that says so, with its place in the file: the
rule fails either way. A message that reads nothing must be a string when the module is loaded.

## locals.hcl

```hcl
locals {
  name      = rigger.release
  auth_path = "nomad/jobs/${var.job_name}"
}

check "memory_of_all_instances" {
  condition     = module.sizing.memory * var.count <= 16384
  error_message = "count instances of this size reserve more than 16 GiB of memory; lower count or size."
}
```

Locals are evaluated in the order of their references, whatever the order they are written in; a
cycle is an error. A `check` is like a rule over evaluated values (locals, the outputs of child
modules): when its condition is false the install stops with its message.

## modules.hcl: child modules

```hcl
module "placement" {
  source = "../lib/placement"

  datacenters  = var.datacenters
  node_pool    = var.node_pool
  constraints  = var.constraints
  image        = var.image
  image_digest = var.image_digest
}
```

- **The source is a directory relative to the module**, `./` or `../`, inside the files the module was
  loaded from (the repository of a registry, the directory of a stack): a child is read from the same
  source as its parent, at the same commit, and covered by its digest. A registry source is not
  allowed here.
- The other attributes are the values of the child's variables. The child's outputs are
  `module.<name>.<output>`.
- A child may have resources of its own; they are part of the parent's release. **A resource of a
  child module sets its own name** (`name`, `path` or `id` in its body).
- Children are at most 8 deep; modules may not call each other in a circle.

## Resource files

The body of a resource block is the object as Norca reads it, with Rigger's expressions in it:

- **`job`**: Norca's job specification (the body of a `job` block of a `.norca.hcl` file), decoded by
  Norca's own job decoder. `id` and `name` default to the label; name them after `rigger.release`.
- **`policy`**: an ACL policy: `name`, `description`, `rules { ... }` (the policy document as HCL),
  and `job_acl` to bind it to a job.
- **`role`**: an ACL role: `name`, `description`, `policies` (the names of its ACL policies). The
  release keeps the ID of the role, so the tokens linked to it keep it through an upgrade.
- **`auth_method`**: an ACL auth method: `name`, `type` (`OIDC` or `JWT`),
  `max_token_ttl` (required), `default`, and `config { ... }` with the fields of the configuration in
  snake case (`oidc_discovery_url`, `oidc_client_id`, `oidc_client_secret`, `oidc_scopes`,
  `bound_audiences`, `bound_issuer`, `allowed_redirect_uris`, `discovery_ca_pem`, `signing_algs`,
  `jwt_validation_pub_keys`, `jwks_url`, `jwks_ca_cert`, the leeways, `claim_mappings`,
  `list_claim_mappings`). **`oidc_client_secret` is always a secret**, sensitive or not: it is sent
  with the apply, never stored in the release, and an upgrade without it keeps the secret the servers
  have.
- **`binding_rule`**: an ACL binding rule: `description`, `auth_method`, `selector`, `bind_type`,
  `bind_name`. A binding rule has no name in Norca, so **its content is its identity**: auth method,
  bind type, bind name and selector. A change of one of them makes a new rule, created before the old
  one is deleted, so a login always finds a rule; the description changes in place.
- **`network_policy`** and **`admin_network_policy`**: a network policy of a namespace and an admin
  network policy of the cluster, in the file format of `norca network-policy apply` (and its `-admin`),
  decoded by the same parser; the name is the label (or `name`), and a network policy without
  `namespace` is in the namespace of the release. Both are stored per region.
- **`intention`**: a service intention: `source`, `source_namespace` (default: the namespace),
  `destination`, `action` (`allow` or `deny`), `description`, `namespace`. An intention has no name in
  Norca, so **its namespace, source namespace, source and destination are its identity**: a change of
  one of them makes a new intention, created before the old one is deleted; the action and the
  description change in place.
- **`variable`**: a Norca Variable: `path`, `namespace`, `items { ... }`. A sensitive value is allowed
  only here, as an item, as the `oidc_client_secret` of an auth method, and in the `secrets` of a CSI
  volume.
- **`kv_entry`**: a key of the **built-in** Consul KV of Norca, the KV that the
  [Consul-compatible API](/docs/features/service-discovery/consul-compatible-api) of the clients keeps on
  the servers: `value` (a text) or `value_base64` (any bytes in base64), one of the two; `namespace`,
  `path`, `backend`, `flags`, `create_only`. An external NATS (the `nats` backend of the clients) and a
  real Consul are not managed.
  - **The label is the key**: letters, digits, `.`, `_`, `/` and `-`, no leading `/`, no `..` segment.
    A copy of `count` or `for_each` sets its key in a `key` attribute.
  - **The key space** is `namespace` and `path`, the namespace and the Variables path of the `kv` block of
    the clients that read the key: the namespace of the release and `consul/kv` when left out. The release
    names the key `<path>/<key>` in that namespace.
  - **`backend`** is `auto` (the default: `bus` when the servers run a [system bus](/docs/features/system-bus),
    `variables` otherwise, as the clients resolve it), `bus` (the bucket of the system bus) or `variables`
    (the Variable `<path>/<encoded key>`). The backend is not part of the identity of the key, but a key
    the release owns keeps the backend it was written to: an apply that would write it to the other store
    is refused.
  - **No sensitive value.** The value is stored in the key and in the revisions of the release, so the
    evaluation refuses a sensitive one, without the value in the message. Secrets belong in a `variable`
    item or the secret store.
  - **Limits**, checked before anything is written: a value of at most 512 KiB on `bus`; a Variable of at
    most 64 KiB and a Variables path of at most 128 characters on `variables`. `flags` (a whole number,
    kept by the `variables` backend only) are refused on `bus`.
  - **`create_only = true`**: the key is created when missing and never written again, so an
    application may change it; its value and its absence are no drift. Leaving the release deletes it
    like any other key.
  - A key on the `variables` backend whose Variable is a `variable` resource of a release (or the other
    way round) is refused: two kinds never own one object.
- **`volume`**: a CSI volume in the file format of `norca volume register` (`id`, `name`, `namespace`,
  `type = "csi"`, `plugin_id`, `external_id`, `capacity_min`, `capacity_max`, `capability`,
  `mount_options`, `topology_request`, `parameters`, `context`, `secrets`), decoded by a parser of
  Norca that reads the file as the command does; an attribute or block the command does not read is
  refused, and so is a text with `${` (the format is HCL 1, as for a quota). The volume is named by its
  `id`, else the label (a copy of `count` or `for_each` needs an `id`), in the namespace of the release
  unless it names one.
  - **It is registered, never created**: the storage exists already, and a volume without
    `external_id` is an error of the plan. An upgrade registers it again, and the servers refuse what
    can't change with their message: the name, the plugin, the external ID and the parameters, the
    topology request of a volume that has a topology, and the mount options and the capability in use
    while allocations use it.
  - **Its plugin must run first.** A plan of a volume whose CSI plugin is not registered is an error
    that says so; the plugin job belongs to another release applied before (a release applies its
    jobs after its volumes).
  - **Leaving the release deregisters it, never forced**: the servers refuse a volume that
    allocations claim, the operation fails with their message (`volume in use: <id>`) and the release
    keeps the volume. The data in the storage is never touched.
  - **`secrets` are always secrets of the release**, sensitive or not, as the client secret of an
    auth method: a block or an object of texts (`var.NAME` of a sensitive variable, or a plain value).
    They are sent next to the volume, never stored in a revision or shown in a plan or an error, and an
    upgrade without them keeps the secrets the volume has; a change of them is drift. A sensitive value
    anywhere else in a volume is refused.
- **`scheduler_config`** and **`autopilot_config`**: the scheduler and the autopilot configuration of
  the region, blocks without a label, with the fields of the operator API in snake case.
  `scheduler_config`: `scheduler_algorithm`, `memory_oversubscription_enabled`,
  `reject_job_registration`, `pause_eval_broker`, `preemption_config { system_scheduler_enabled,
  sysbatch_scheduler_enabled, batch_scheduler_enabled, service_scheduler_enabled }`.
  `autopilot_config`: `cleanup_dead_servers`, `last_contact_threshold` and `server_stabilization_time`
  (durations as `"200ms"`), `max_trailing_logs`, `min_quorum`, and the standby settings
  `target_voters`, `standby_failover_after`, `standby_cooldown`; the options the autopilot of Norca
  does not support (`enable_redundancy_zones`, `disable_upgrade_migration`, `enable_custom_upgrades`)
  are refused when set.
  - **A release owns the fields its block sets, no others.** An apply reads the live configuration,
    sets those fields and writes it with a check-and-set; the other fields keep their values and are no
    drift. A null attribute is not set.
  - Each is known by the name `region`: at most one release of a region owns it, and a second one is
    the ownership conflict of any resource. A configuration no release owns becomes the release's
    without `-adopt`.
  - **Leaving the release writes nothing**: the plan shows the deletion with a warning, and the values
    stay as they are, after an uninstall too.
  - A plan checks the values as the servers do, over the live configuration (the scheduler algorithm,
    the standby rules).
- **`kind`** and **`object`**: an object kind and a custom object, decoded by the same parser as
  `norca object-kind apply` and `norca object apply`.
- **`node_pool`**: a node pool in the file format of `norca node pool apply`: `description` and
  `meta`; the name is the label (or `name`). The servers refuse `scheduler_config` ("node pool
  scheduler_config is not supported"), and a plan shows that refusal.
  The built-in pools `all` and `default` can't be in a release, and the servers delete a pool only
  when no node and no job is in it, so a pool leaves a release after its nodes and jobs.
- **`quota`** and **`external`**: a quota specification and an external service in Norca's own file
  formats, those of `norca quota init` and `norca service apply`, decoded by Norca's parsers. The text
  of a quota can't hold `${` or `%{` (its parser has no escapes for them).
- **`namespace`**, **`admission`**: the fields of the namespace and the admission policy, as their own
  files of Norca have them. Where a kind has one nested block (`job_acl` of a policy), a `dynamic`
  block of one item works as well, so the block can be written under a condition.

A CSI volume whose secret comes from a sensitive variable, and the part of the scheduler configuration a
module owns:

```hcl {filename="data.volume.hcl"}
volume "data" {
  id          = "data-${rigger.release}"
  type        = "csi"
  plugin_id   = "hostpath"
  external_id = "vol-0123"   # the storage exists already

  capability {
    access_mode     = "single-node-writer"
    attachment_mode = "file-system"
  }

  secrets {
    token = var.storage_token   # sent with the apply, never stored in the release
  }
}
```

```hcl {filename="cluster.scheduler.hcl"}
scheduler_config {
  scheduler_algorithm = "spread"

  preemption_config {
    service_scheduler_enabled = true
  }
}
```

A key of the Consul KV that a job of the module reads, and keys of the copies of a `for_each`:

```hcl {filename="db-config.kv.hcl"}
kv_entry "app/config/db.json" {
  value = jsonencode({ host = "db.${rigger.release}" })   # or value_base64 = "..." (any bytes)
  # namespace   = "default"     # the key space: the namespace and the Variables path
  # path        = "consul/kv"   # of the kv block of the clients that read the key
  # backend     = "auto"        # auto | bus | variables
  # create_only = false         # true: created when missing, then left to the application
}
```

```hcl {filename="features.kv.hcl"}
kv_entry "feature" {
  for_each    = var.features          # a map of feature name to "true" or "false"
  key         = "feature/${each.key}" # each copy sets its own key
  value       = each.value
  create_only = true                  # the application changes them
}
```

A `name` (`path` for a Variable, `id` for a job or a CSI volume, `key` for a key of the Consul KV) left out is the label of the block; a `namespace` left
out is the namespace of the release. A `job_acl` that names a job and no namespace binds the job in the
namespace of the release.

**Every evaluation checks each resource as the host takes it into a release**: `rigger module
validate`, `render`, `test`, `stack validate`, publishing and the index refuse a resource that a plan
would refuse ("Resource not taken by the host"), such as an unknown attribute of a Variable. ACL
policies are checked by the plan of a release as by its apply.

### Meta-arguments

Every resource block takes these, which Rigger removes before the object is decoded:

| Argument | Meaning |
| --- | --- |
| `enabled = <bool>` | `false`: the resource is not part of the release. |
| `count = <number>` | That many copies; `count.index` in the body. |
| `for_each = <map, object, or list/set of strings>` | One copy per key; `each.key` and `each.value` in the body. |
| `hook { ... }` | Jobs only: the job is a hook (below). |

`count` and `for_each` exclude each other. The value of a meta-argument must be known at install time
and not sensitive. **A copy of `count` or `for_each` sets its own name** (`name`, `path`, `id` or `key`),
since the label is the same for all. Two jobs of a release with one ID in one namespace are an error
("Duplicate job ID"): give each copy of a job its own `id`. In tests and outputs a resource with
`count` is a list, one with `for_each` an object by key.

### hook

```hcl
job "smoke-test" {
  type = "batch"

  hook {
    on      = ["post-install", "post-upgrade", "test"]
    weight  = 10           # hooks of a phase run by weight, then by job ID
    timeout = "2m"         # default 5m
    delete  = "on-success" # on-success (default), always, never
  }
  # ...
}
```

`on` takes `pre-install`, `post-install`, `pre-upgrade`, `post-upgrade`, `pre-delete`, `post-delete` and
`test`. `timeout` is a duration above zero. A hook is a batch or sysbatch job; a `hook` block on another
resource is an error. Rigger writes the block into the job's meta (`pack.hook`, `pack.hook_weight`,
`pack.hook_timeout`, `pack.hook_delete`), which the servers read. See [hooks and tests](/docs/rigger/releases#hooks-and-tests).

## outputs.hcl

```hcl
output "service" {
  value       = var.job_name
  description = "Name of the service in the catalog."
  sensitive   = false
}
```

Two `output` blocks of one name are an error ("Duplicate output"), and so are two `check` blocks of
`locals.hcl`.

Outputs are read by a stack (`module.<release>.<output>`), by a parent module, by tests
(`output.<name>`), and printed by `rigger module render`.

## Values files

A values file (`*.vars.hcl`) sets variables with attributes, nothing else:

```hcl
count     = 3
log_level = "debug"
database  = { service = "postgres", name = "shop" }
```

The same files are given with `-f` to `install`, `module render`, `stack plan` and `stack apply`.
The [install API](/docs/api/rigger-install) takes them as `Values`, or as JSON (`ValuesJSON`). A name
that is no variable of the module is an error with a hint for a misspelled name;
`RIGGER_VAR_<name>` of no variable is a warning.

## Values per region

`regions/<region>.vars.hcl` sets values of the module's variables in one region: the region the
release is installed in, which is the region of the stack, or that of the install request. The
precedence, from the weakest:

1. the default of the variable;
2. the module's file of the region;
3. the values the release is given: the `values` of the `module` block of a stack, the values files,
   `RIGGER_VAR_<name>` and `--var` of [`norca rigger install`](/docs/commands/rigger/install), the values of
   an install request to the servers.

```text
web/
  metadata.hcl
  variables.hcl          # variable "replicas" { default = 1 }
  web.norca.hcl
  regions/
    eu.vars.hcl          # replicas = 3
```

A release of this module has 3 instances in `eu` and 1 elsewhere; a stack that gives
`values = { replicas = 5 }` gets 5 in every region.

The rules are those of [a stack's `regions/`](/docs/rigger/stack-language#values-per-region):

- the name of the file is the name of the region, exactly, and the file of another region is never
  read;
- `regions/` holds only these files: any other entry is an error when the module is loaded ("Unknown
  file of regions/"), and a name that starts with a dot is ignored;
- a value of a variable the module does not declare is an error that names the file and the variable;
- `rigger module validate`, `rigger module publish` and a registry check every file of `regions/`, each
  alone against the variables, and evaluate the module in each region with its file under the values
  of each example.

`regions/` is part of the module: its tree digest and its signature cover it. A module of the stack
itself (`./modules/<name>`) and a part of the stack have their `regions/` read the same way; a part's
file goes under the `values` of its `part` block ([parts](/docs/rigger/stack-language#values-of-a-part)).

**A module called from `modules.hcl` takes only the values its parent gives it: its `regions/` is not
read.** Only the module of a release (the `module` block of a stack, or an install) and a part read
their region file. Put the values of a region of a child module in the parent's region file and pass
them down; a file in the child's `regions/` is neither applied nor checked against its variables.

## Tests

```hcl
test "<name>" {
  release   = "web"        # default: the name of the module
  namespace = "default"
  region    = "global"

  values = { ... }         # an object, one attribute per variable

  assert {
    condition     = resource.job.web.group.web.count == 2
    error_message = "the default is two instances"
  }

  expect_error = "database needs database_secret"   # instead of asserts: the evaluation must fail with this text
}
```

An assertion reads `var.*`, `rigger.*`, `resource.<block>.<name>` (the block as written: `job`,
`policy`, `variable`, `kind`, ...; a job as Norca decodes it) and `output.<name>`, and may call the
functions of a module. It reads what the module rendered, so a runtime value is a known text there: an
assertion may compare it (`contains(resource.job.web.group.web.task.web.config.args, "-leader")`)
although the module itself may not. `expect_error` is a text that one of the errors must hold; an empty
one is an error (leave it out to expect none). `rigger module test` runs every test of `tests/` without a
cluster and names each failed assertion with its message.

## Limits of a module

| Limit | Value |
| --- | --- |
| All files of a module | 16 MiB |
| One file | 1 MiB |
| Resources of an evaluated module | 1000 (a release has at most 256) |
| Nesting of child modules | 8 |
| Modules of one module or stack, children counted each time they are called | 1000 |
| Time of one evaluation | 30 seconds |
| Steps of one evaluation | 1,000,000 |
| Digits of a number | 1000 |
| Signature files of a module | 64, at most 64 KiB each |
