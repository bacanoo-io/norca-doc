---
title: "Expressions, functions and runtime references"
linkTitle: "Expressions and functions"
weight: 6
description: "What a module and a stack can refer to (var, local, module, stack, rigger, each, count), the functions of Rigger, the encoders that write configuration files, templates, sensitive values, and the runtime references that the cluster resolves on the node: runtime, runtime_env, secret_ref, variable_ref, service_address, service_addresses."
---

Modules and stacks are written in HCL: the expressions, operators, conditionals (`a ? b : c`),
`for` expressions, splats and string templates (`"${...}"`, `%{ if }`, `%{ for }`) of HCL all work.
`dynamic` blocks write repeated nested blocks. This page lists what Rigger adds.

## References

| Reference | In | Is |
| --- | --- | --- |
| `var.<name>` | module, stack | The value of a variable. |
| `local.<name>` | module, stack | A local of `locals.hcl`. |
| `module.<name>.<output>` | module | An output of a child module of `modules.hcl`. |
| `module.<release>.<output>` | stack | An output of a release of the stack; the release is installed first. |
| `stack.<part>.<output>` | stack | An output of a part (a published stack taken as a part). |
| `rigger.release`, `rigger.namespace`, `rigger.region` | module | The release being installed: its name, namespace and region. |
| `rigger.module.name`, `rigger.module.version` | module | The module being installed. |
| `rigger.stack`, `rigger.namespace`, `rigger.region` | stack | The stack: its name, default namespace and region. |
| `each.key`, `each.value` | resource with `for_each` | The key and the element of the copy. |
| `count.index` | resource with `count` | The index of the copy. |
| `resource.<block>.<name>`, `output.<name>` | test | The evaluated resources and outputs. |

**Install time and run time.** These references are resolved by Rigger when it evaluates the module.
Everything else in a job is the cluster's and passes through as it is written: `${NORCA_PORT_http}`,
`${attr.kernel.name}`, `${meta.rack}` in an attribute, the `{{ }}` of a task template. `$${...}` writes
a literal `${...}`, `%%{` a literal `%{`.

## Functions

The functions of HCL's standard library, under the names module authors know from other HCL tools.
**None reads the environment or the network**, and `file()` and `templatefile()` read only the
module's own files.

| Group | Functions |
| --- | --- |
| Numbers | `abs`, `ceil`, `floor`, `log`, `max`, `min`, `parseint`, `pow`, `signum` |
| Strings | `chomp`, `format`, `formatlist`, `indent`, `join`, `lower`, `regex`, `regexall`, `regex_replace`, `replace`, `split`, `strlen`, `strrev`, `substr`, `title`, `trim`, `trimprefix`, `trimsuffix`, `trimspace`, `upper` |
| Collections | `chunklist`, `coalesce`, `coalescelist`, `compact`, `concat`, `contains`, `distinct`, `element`, `flatten`, `index`, `keys`, `length`, `lookup`, `merge`, `range`, `reverse`, `setintersection`, `setproduct`, `setsubtract`, `setunion`, `slice`, `sort`, `values`, `zipmap` |
| Encoding | `csvdecode`, `jsondecode`, `jsonencode`, `yamlencode`, `tomlencode`, `natsconf` |
| Time | `formatdate`, `timeadd` |
| Logic and errors | `alltrue`, `anytrue`, `can`, `try` |
| Types | `tobool`, `tonumber`, `tostring`, `tolist`, `toset`, `tomap`, `issensitive` |
| Files of the module | `file(path)`, `templatefile(path, vars)` |
| Images | `image_ref(image, digest)` |
| Run time | `runtime`, `runtime_env`, `secret_ref`, `variable_ref`, `service_address`, `service_addresses` |
| Service references | `service_ref(name, options)` |

Notes:

- `coalesce` skips empty strings as well as nulls; `length` counts the attributes of an object too.
- `file("files/backup.sh")` returns the content of a file of the module; `templatefile("files/x.tftpl",
  { ... })` renders a file in HCL's template syntax with the variables given. A template can't call
  `templatefile` itself. The path is inside the module; a hidden file is never read.
- `file()`, `templatefile()` and `jsondecode()` refuse a text that holds the characters U+E000 or
  U+E001, which Rigger uses to mark [runtime values](#runtime-values-are-not-read).
- `image_ref("ghcr.io/example/web:1.4.2", "sha256:...")` is `ghcr.io/example/web@sha256:...`; with an
  empty digest the image as it is.
- In a stack, `file()` reads the stack's own files (`file("keys/example-registry.pub")`).

## Encoders: configuration files from data

A configuration file of a task is built from data, not from text with holes. From the `nats` module
of the Norca repository's examples
([rigger/examples/registry/modules/nats](https://github.com/bacanoo-io/norca/tree/main/rigger/examples/registry/modules/nats),
abbreviated):

```hcl {filename="locals.hcl"}
locals {
  # null values are left out by the encoder.
  config = {
    server_name = runtime_env("NORCA_ALLOC_NAME")
    listen      = "0.0.0.0:${var.ports.client}"
    http        = "0.0.0.0:${var.ports.monitor}"

    tls      = local.tls ? local.tls_block : null
    accounts = local.auth ? local.accounts_block : null

    cluster = !local.clustered ? null : {
      name      = rigger.region
      listen    = "0.0.0.0:${var.ports.cluster}"
      advertise = runtime_env("NORCA_ADDR_cluster")
      # The other servers, found in the native catalog when the task
      # template renders.
      routes = service_addresses("${local.job}-cluster", { scheme = "nats-route", exclude_self = true })
      tls    = local.tls ? merge(local.tls_block, { verify = true }) : null
    }
  }
}
```

```hcl {filename="nats.norca.hcl"}
template {
  destination   = "secrets/nats.conf"
  perms         = "0600"
  change_mode   = "signal"
  change_signal = "SIGHUP"
  data          = natsconf(local.config)
}
```

The users of `local.accounts_block` carry `password = secret_ref("${var.users_secret_prefix}/${u.name}", "password")`:
the password is read from the secret store when the template renders, quoted for the NATS
configuration.

- `jsonencode`, `yamlencode`, `tomlencode` and `natsconf` (the configuration format of a NATS server)
  write a value. A `null` attribute is left out by `natsconf`. `yamlencode` quotes every string, so
  that no value reads as another type.
- **A runtime reference in the data is quoted for where it sits**: a whole string by the template, a
  part of a string escaped inside the quotes the encoder writes. The escapes are those of the format:
  a certificate with line breaks from `variable_ref()` is a valid JSON, YAML, TOML or NATS string. An
  encoder inside another (`yamlencode({ x = jsonencode({ ... }) })`) escapes the value for both, and a
  runtime value as a key of JSON, YAML or TOML is quoted too.
- `service_addresses()` in a list is written as the last items of the list, one per instance of the
  service when the task starts.

## Sensitive values

A variable with `sensitive = true`, a value of `"!generate:<name>"`, and anything computed from them
are **sensitive**. A sensitive value:

- is shown as `(sensitive)` in a plan and never stored in a revision of a release;
- may only become an item of a Variable resource, where it is a secret item; anywhere else the
  evaluation fails with "A sensitive value can't be used in ...";
- can't be a meta-argument (`enabled`, `count`, `for_each`) or a hook setting, nor the `enabled` or
  `namespace` of a release of a stack.

An index by a sensitive key gives a sensitive value: `local.table[var.token]` is sensitive.

`issensitive(value)` tells whether a value is sensitive.

## Runtime references

Some values exist only on the node, when the task starts: an environment variable of the task, a
node attribute, an item of a secret or of a Variable, the address of a service. The runtime functions
return a placeholder that the job decoder writes for where it lands:

- in an attribute of a job, as `${NAME}`, which the client interpolates;
- in the `data` of a task template, as a template action that the template renders when the task
  starts and again when the value changes (a service list follows the catalog).

| Function | Gives | Where |
| --- | --- | --- |
| `runtime("<attribute>")` | A node attribute or another value the client fills in: `runtime("node.datacenter")`, `runtime("attr.driver.raw_exec")`, `runtime("meta.rack")`. | Job attributes and templates |
| `runtime_env("<NAME>")` | An environment variable of the task: `runtime_env("NORCA_TASK_DIR")`, `runtime_env("NORCA_ADDR_metrics")`. | Job attributes and templates |
| `secret_ref(path, item, { quote, trim })` | An item of a secret of the built-in secret store. The task fails when the secret has no such item. | Templates only |
| `variable_ref(path, item, { quote, trim })` | An item of a Norca Variable. | Templates only |
| `service_address(service, { scheme, port, wait, min, datacenters, namespace, tag, timeout })` | The address of one instance of a service of the native catalog, `host:port` (`port = false`: the host alone; `scheme = "nats"`: `nats://host:port`). `service` is a name or a [`service_ref`](#service-lookups). | A task template, or a task's `env`, `args` and `config` |
| `service_addresses(service, { scheme, exclude_self, wait, min, datacenters, namespace, tag, timeout })` | The addresses of all instances, as a list (`exclude_self = true` leaves out the task's own allocation). | A task template, in an encoder or a string; or a task's `env`, `args` and `config`, [joined](#service-lookups) into one string |

Options:

- `quote = "conf"` writes the value as a double-quoted string with `\`, `"`, line breaks and tabs
  escaped; `quote = "sql"` as a single-quoted SQL string with `'` doubled; `quote = false` as it is.
  Without `quote` the place decides: as it is in a plain template, quoted for the format inside an
  encoder.
- `trim = true` trims white space around the value of a secret or a Variable.

- **`variable_ref()` of an item the Variable does not have fails the template**, so the task does not
  start with an empty token or certificate. **`secret_ref()` of an item that is there and empty
  renders it empty**; an item the secret does not have fails the template.
- The path and the item of `secret_ref()` and `variable_ref()` are known at install time: a runtime
  value there is an error.
- A task template with its own delimiters (`left_delimiter = "[["`) gets the references written with
  them.

A reference that only a template can resolve, written outside one, is an error of the job ("can be
used only in the data of a task template"). `service_address()` and `service_addresses()` are also
resolved in a task's `env`, `args` and `config`; elsewhere they are refused ("can be used only in a
task's env, args and config, or a task template").

### Service lookups

`service_address()` and `service_addresses()` land in one of two places, and the place decides what
they may do:

- **In a task template** they stay a dynamic `nomadService` range: the template renders again when the
  catalog changes, filtered by `datacenters` and `tag`. A template cannot wait, so the job decoder adds a
  `service_lookup` block, a **gate**, to the task: the task does not start before the gate is met. A call
  with a `service_ref` adds the gate unless it gives `wait = false`; a call with a plain service name adds
  it only when the call gives `wait = true`, `min` or `timeout` (its `datacenters` and `tag` alone only
  filter the list). A gate on a service that the task's own group registers is refused, as it could
  never be met, unless another group of the job registers the service too, without a wait for it. A `namespace` other than the job's is refused (a `service_ref` carries its namespace;
  one equal to the job's is fine). See
  [In a Rigger module](/docs/features/service-discovery/lookups#in-a-rigger-module).
- **In a job attribute** (a task's `env`, `args` or `config`) the job decoder writes a
  [`service_lookup`](/docs/job-specification/service_lookup) block on that task and puts the reference
  `${service.<label>.addresses}` (or `.address`) in the attribute. The client resolves it **once, when the
  task starts**, and waits for `min` healthy instances (default 1, up to 5 minutes). The result is
  frozen afterwards: a service with discovery of its own handles later changes. Two calls with the
  same options in one task share one block. See [Service lookups](/docs/features/service-discovery/lookups).

The options of both functions, besides `scheme` and the function's own (`port`, `exclude_self`) and `wait`:

| Option | Meaning |
| --- | --- |
| `min` | The number of healthy instances to wait for: a whole number of 1 or more. |
| `datacenters` | A list of glob patterns (`"dc-*"`): only the instances in a matching datacenter. |
| `namespace` | The namespace of the service. |
| `tag` | Only the instances that carry the tag. |
| `timeout` | How long the task waits, as a duration: `"5m"`. |
| `wait` | A bool. Default: waits for a `service_ref`; for a service name only when `wait = true`, a `min` or a `timeout` is given (`datacenters` and `tag` alone only filter a template's list). In a task template the wait is the gate of the task; `wait = false` leaves it out, so the task starts at once and the template follows the catalog. `wait = false` is an error with `min` or `timeout` in the same call, and in a job attribute, which always waits (`wait = true` is accepted there). |

**In a job attribute the addresses are one string**, so a list is joined first:

- `join(",", service_addresses(...))` sets the separator of the lookup (default `","`).
  `join("", ...)` is an error, and so is a separator that is a runtime value.
- A list that is one item among others, such as `concat(["--peers"], service_addresses(x))`, is refused
  with "join them first".
- `args = ["--peers", service_addresses(x)]` gives one argument that holds all the addresses.
- `env { A = service_addresses(x) }` without `join` fails with the type error of `env` (a string is
  expected); use `join()` or `service_address()`.
- A `service_ref` of another region is refused, in a job attribute and in a task template: a lookup reads its own region.

```hcl
env {
  NATS_SERVERS = join(",", service_addresses(var.nats_servers, { scheme = "nats" }))
}
```

**`service_ref(name, { min, datacenters, shared })`** names a service of the native catalog in the
namespace and region of the module that calls it, and returns a plain object:

```hcl
output "service" {
  value = service_ref(local.job, { min = 2, datacenters = ["dc-1"] })
}
```

| Attribute | Default | Meaning |
| --- | --- | --- |
| `service` | the name | The service name. |
| `namespace` | the module's namespace | Set by the function. |
| `region` | the module's region | Set by the function. |
| `min` | `1` | The minimum a lookup of it waits for. |
| `datacenters` | `[]` | The datacenters a lookup of it filters by. |
| `shared` | `false` | `true` turns off the [name check](#plan-checks-of-service-references) for a name that several releases register on purpose. |

A module gives a `service_ref` in an output and another takes it in a variable of
[`type = service_ref`](/docs/rigger/module-language); the consumer passes it to
`service_address()` or `service_addresses()` as the first argument. The task that looks it up gets the
reference's `min` and `datacenters`, and **an option in the call wins over the reference**. As the
reference is data, it crosses modules and revisions.

#### Plan checks of service references

With a cluster connection, a plan checks the services of the rendered jobs (offline the checks are
skipped):

- **`No such service`** (error): a `service_ref()` in an output names a service that no job of the module
  registers natively in the reference's namespace.
- **`Service name taken`** (error): unless `shared = true`, another release registers the same name
  natively in that namespace, whether another release of the plan or one in the cluster. A job that no
  release owns is a warning. So is a release that the plan removes: renaming a service leaves the old
  release registering the old name until an apply with `--prune`.
- **`Datacenters apart`** (warning): a job looks up a service that the plan registers, and runs in no
  datacenter where the service runs; with a `datacenters` filter, the filter names none of them.
  Patterns are not compared.

A module that gives in an output a reference it was *given* is not checked again: the checks are those of
the module the reference came from. A reference built in a stack, as in the
[stack example](/docs/rigger/writing-a-stack#wiring-a-service-between-releases), is not checked, and a
typo in it shows at task start as a lookup timeout.

### Runtime values are not read

A runtime value is not known at install time, so **the language does not read one**. It moves as it is:

- into a string, a list, a map or an object;
- through `concat`, `merge`, `lookup` (the map and the default), `join`, `replace` and
  `regex_replace` (the replacement), `templatefile` (the vars), the conversions (`tostring`,
  `tolist`, `toset`, `tomap`), the encoders, `try` and `can`, and the other functions that only move
  the elements of a collection (`element`, `flatten`, `slice`, `keys`, `values`, ...).

Every other use reads it and is an error that names the value and the reader:

```plaintext
runtime_env("NORCA_DC") is known only when the task runs, so == can't read it at install time; it can go as it is into a string, a list, a map or an encoder
```

- `==` and `!=` are refused when their answer depends on a runtime value
  (`runtime_env("NORCA_DC") == "dc1"`); the same reference on both sides is equal, and an object that
  holds one compared with `null` is false.
- The string functions (`upper`, `substr`, `format`, `regex`, ...), `coalesce`, `contains`, and
  `length` of a string refuse one.
- A secret item can't hold one ("a secret item is known at install time").
- The values a revision of a release records leave runtime values out, as they leave sensitive ones
  out.
- The assertions of a [test](/docs/rigger/module-language#tests) read what the module rendered, where
  a runtime value is a known text: they may compare it and pass it to any function. The module they
  test is still held to these rules.

```hcl
constraint {
  attribute = runtime("node.unique.name")
  value     = var.node
}

config {
  args = ["${runtime_env("NORCA_TASK_DIR")}/bootstrap.sh"]
}

template {
  destination = "secrets/pg.env"
  env         = true
  data        = <<-EOT
    PGHOST=${service_address(local.job, { port = false })}
    PGPASSWORD=${secret_ref(local.superuser_secret, "password", { quote = false })}
  EOT
}
```

(From the `consul` and `postgres-demo` modules of the [Norca registry](/docs/rigger/norca-registry).)
The secret and Variable a template reads must be readable by the job: `secret_access` in the group
for a secret, the job's own Variable path (`nomad/jobs/<job>`) or an ACL policy bound to the job for a
Variable.
