---
title: "env Block"
linkTitle: "env"
description: "The \"env\" block configures a list of environment variables to populate the task's environment before starting."
upstream:
  path: "website/content/docs/job-specification/env.mdx"
---

**Placement:** `job -> group -> task -> env`

The `env` block configures a list of environment variables to populate the
task's environment before starting.

```hcl
job "docs" {
  group "example" {
    task "server" {
      env {
        my_key = "my-value"
      }
    }
  }
}
```

## `env` Parameters

The "parameters" for the `env` block can be any key-value. The keys and values
are both of type `string`, but they can be specified as other types. They will
automatically be converted to strings. **Invalid characters such as dashes (`-`)
will be converted to underscores.**

(Norca) The variables that tell a task which one it is and where its directories are, such
as `NORCA_ALLOC_ID` and `NORCA_TASK_DIR`, can't be set here: the job is refused. The
[list](/docs/runtime/environment#job-related-variables) is in the reference of the
variables.

## `env` Examples

The following examples only show the `env` blocks. Remember that the
`env` block is only valid in the placements listed above.

### Coercion

This example shows the different ways to specify key-value pairs. Internally,
these values will be stored as their string representation. **No type information
is preserved.**

```hcl
env {
  key   = 1.4
  key   = "1.4"

  key = true
  key = "1"
  key = 1
}
```

### Interpolation

This example shows using [Norca interpolation][interpolation] to populate
environment variables.

```hcl
env {
  NODE_CLASS = "${node.class}"
}
```

(Norca) A value can use the attributes and the metadata of the node, the `NORCA_`
variables, and the variables that the task has without the block, such as
`PATH = "${PATH}:/app/bin"` for drivers that pass on the environment of the host. **It
can't use another variable of the same block**: the reference gets the value that the
variable has without the block, or stays as it is written. `norca job run`, `plan` and
`validate` warn about it. Use a value of a
[`locals` block](/docs/job-specification/hcl2/locals) for both variables:

```hcl
locals {
  data = "/srv/data"
}

job "docs" {
  group "example" {
    task "server" {
      env {
        DATA_DIR  = local.data
        CACHE_DIR = "${local.data}/cache"
      }
    }
  }
}
```

### Environment variables with dots

Environment variables that aren't valid HCLv2 identifiers, like ones containing `.`, require an alternative map assignment syntax.

```hcl
env = {
  "discovery.type" = "single-node"
}
```

### Dynamic Environment Variables

Norca also supports populating dynamic environment variables from data stored in
HashiCorp Consul and Vault. To use this feature please see the documentation on
the [`template` block][template-env].

[interpolation]: /docs/runtime/interpolation/ 'Norca interpolation'
[template-env]: /docs/job-specification/template#environment-variables 'Norca template Block'
