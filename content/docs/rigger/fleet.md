---
title: "One fleet, many regions"
linkTitle: "Stacks of a fleet"
weight: 5
description: "Run the same platform in every region: one repository with a fleet layer and a directory per region, the fleet taken as a local part, the order of the values, the region files, GitOps bindings with ${region}, and workbook layers with _ignore.hcl."
---

**Every region is its own cluster**: its servers apply only what is sent to them, and a stack is
always of one region. What all regions share is written once, as a **fleet layer**, and each region
takes it and adds or leaves out its own. This page shows the layout for Rigger stacks and for the
deployer's [platform workbook](/docs/gitops/platform-workbook).

## The layout

One repository holds the fleet and a directory per region:

```plaintext
platform/
├── stacks/
│   ├── fleet/                      # what every region runs: a stack of its own
│   │   ├── stack.hcl
│   │   ├── variables.hcl
│   │   ├── reader.acl.hcl          # a plain file: the release "fleet"
│   │   ├── modules/api/            # the fleet's own modules
│   │   ├── rigger.lock.hcl         # its modules of registries and git: rigger stack sync in stacks/fleet
│   │   └── regions/eu.vars.hcl     # values of the fleet in eu
│   └── regions/
│       ├── eu/
│       │   ├── stack.hcl           # part "fleet" { source = "../../fleet" }
│       │   ├── regions/eu.vars.hcl # values of the region stack in eu
│       │   └── rigger.lock.hcl
│       └── us/
│           └── stack.hcl
└── workbook/
    ├── fleet/                      # the objects every region has
    └── regions/
        ├── eu/workbook.hcl         # layers = ["../../fleet", "."]
        └── us/workbook.hcl
```

- **The fleet is a stack directory** with its own `stack.hcl` (`rigger { name = "fleet" }`): a region
  stack takes it as a local part, and `rigger stack validate stacks/fleet` checks it alone.
- **A region stack is small**: a `part` block for the fleet, the modules only that region has, and its
  values.
- **The workbook has the same shape**: a fleet layer, and a workbook per region that takes it.

## The fleet as a part

```hcl {filename="stacks/regions/eu/stack.hcl"}
rigger {
  name = "platform"
}

part "fleet" {
  source = "../../fleet"
  values = { api_replicas = 6 }
}

module "billing" {                     # eu only
  source     = "./modules/billing"
  depends_on = [stack.fleet]
}
```

- **A local part is any stack directory of the same repository**: `../../fleet` is read from the Git
  checkout the stack is in, and `norca rigger` sends it to the servers with the stack in the
  [package](/docs/api/rigger-stacks#the-package). A part outside the checkout is "Source outside the
  root".
- **A local part locks its own modules of registries and git.** The fleet names them in `module`
  blocks, as any stack does, and **its own `rigger.lock.hcl` pins them**: run `rigger stack sync` in
  `stacks/fleet` and commit the lock file there. A sync of a region stack does not write them into the
  region's lock file. A missing or stale entry names the part and the command:

  ```plaintext
  In the part "fleet": acme/api has no entry in ../../fleet/rigger.lock.hcl, the lock file of the part; run rigger stack sync in the part's directory (../../fleet), or copy a local module into its modules/.
  ```

- **Its local modules lie in its own `modules/`** ("Module outside the stack" otherwise).
- **The servers check the fleet's modules as the stack's own**: digest, signatures, the trust of the
  fleet and the trust of the region stack, and in `release.sources` they keep their kind (`registry`,
  `git`) and their signatures. **The region stack's trust takes a module of the fleet by its
  repository**, not by the name the fleet gives its registry: the rule of the region stack's registry of
  the same repository applies, whatever either calls it, else the region stack's default rule. A namespace that admits only signed registry modules admits a fleet of
  them. **The fleet's plain files and local modules are `local` sources**, which such a namespace, and a
  `trust` that requires a signature, refuse.
- **`rigger stack vendor` of a region stack refuses a part outside its directory**, such as
  `../../fleet`. It vendors a part only when the part lies inside the stack (`./parts/x`): the modules of
  sources of the part go into its `modules/vendor/`, and its lock file is left out.
- **The releases of the fleet are named `fleet-<release>`** in every region (`fleet-api`), and those of
  its plain files form the release `fleet`. The outputs are `stack.fleet.<output>`.
- **`enabled` switches the fleet off in a region**: `enabled = var.with_fleet`, with the variable set in
  the region file of the region stack.
- A part has no parts of its own: the fleet is one level deep.

See [part blocks](/docs/rigger/stack-language#part-blocks-parts) and
[plain files](/docs/rigger/stack-language#plain-files).

## The order of the values

A region stack and its fleet each read the file of the region, under the values given to them. From
the weakest:

| | The fleet (a part) | The region stack |
| --- | --- | --- |
| 1 | the defaults of its variables | the defaults of its variables |
| 2 | `stacks/fleet/regions/<region>.vars.hcl` | `stacks/regions/<r>/regions/<region>.vars.hcl` |
| 3 | the `values` of the `part "fleet"` block | the values of the run: `-f`, `--var`, `RIGGER_VAR_*`, the `values_files` of a binding |

**The caller wins.** A region stack sets in the part block what it wants of the fleet, and the fleet's
own region file fills in the rest. The values of the run reach the region stack only; pass them on to
the fleet in the part block.

`rigger stack render stacks/regions/eu --region eu` shows what eu would get, without a cluster.

## Region files

`regions/<region>.vars.hcl` of a stack, a part or a module holds its values in one region:

- **The name of the file is the name of the region**, exactly, and the file of another region is never
  read. A region without a file has no values of its own.
- **The region is that of the servers** the stack is applied by: a stack without `region` is of the
  region of the cluster `norca rigger` talks to, so one region stack could also serve several regions.
- `rigger stack validate` checks every file of `regions/` against the variables, each alone.

See [values per region](/docs/rigger/stack-language#values-per-region).

## Bindings with `${region}`

One GitOps binding, the same in the node plan of every region, can pick the directory of its region:

```hcl
binding "platform" {
  namespace = "platform"
  # no region: ${region} is the region of the servers of the plan

  forgejo {
    url     = "https://git.example.com/ops/platform.git"
    branch  = "main"
    subpath = "stacks/regions/${region}"
  }
}
```

- **A binding without `region` builds for the region of its servers**: the deployer reads it from the
  servers (`GET /v1/regions`) before it fetches the repository.
- In region `eu` the binding fetches `stacks/regions/eu`, and with it the fleet layer it names, at the
  same commit.
- A region without a directory fails the run, as a missing subpath does.
- `${region}` in a `values_files` entry works the same way; the region file of the stack needs no entry.

See [one repository for several regions](/docs/gitops/stack-bindings#one-repository-for-several-regions).

## Workbook layers

A platform workbook per region takes the fleet's objects as a lower layer:

```hcl {filename="workbook/regions/eu/workbook.hcl"}
workbook {
  name    = "eu"
  version = "norca.io/workbook/v1alpha1"
}

layers = ["../../fleet", "."]
```

- **A later layer wins per file**: a path the region has replaces the fleet's file whole.
- **Only the root has a manifest**: a layer with a `workbook.hcl` or an `_ignore.hcl` is refused.
- **A layer stays in the repository** (the Git checkout, or the fetched repository of a binding).
- A workbook binding with `subpath = "workbook/regions/${region}"` serves every region with one binding.

A region leaves out what it does not want of the fleet in `_ignore.hcl` at the root of its workbook:

```hcl {filename="workbook/regions/eu/_ignore.hcl"}
paths = [
  "cluster/quotas/apps.quota.hcl",   # one file
  "namespaces/legacy/",              # a directory and everything below it
]
```

> [!IMPORTANT]
> A file left out is a file removed. An object the workbook applied before is left over, and the next
> apply with `--prune` deletes it.

See [layers](/docs/gitops/platform-workbook#layers-one-fleet-many-regions).
