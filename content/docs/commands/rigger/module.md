---
title: "Command: rigger module"
linkTitle: "rigger module"
description: "The rigger module command validates, tests and renders a module without a cluster, and publishes it."
---

The `rigger module` command works on one **module**: a directory of HCL files with its variables, its
jobs and other resources, and its tests. `validate`, `test` and `render` need no cluster. See
[the module language](/docs/rigger/module-language).

## Usage

```plaintext
norca rigger module validate [dir]
norca rigger module test [dir]
norca rigger module render [dir] [-f values.vars.hcl] [--var name=value] [--release name] [--namespace ns] [--region region]
norca rigger module publish [dir] [--key name.key]
norca rigger module publish [dir] --to oci://host/repository
```

`dir` defaults to the current directory.

| Command | What it does |
| --- | --- |
| `module validate` | Checks the files of the module, its icon and its tests, and renders its example values, also in the region of each file of [`regions/`](/docs/rigger/module-language#values-per-region), each file first checked alone against the variables. A resource the host would refuse in a release is an error ("Resource not taken by the host"), as in `test` and `render`. |
| `module test` | Runs the tests of the module (`tests/*.riggertest.hcl`): values in, assertions over its resources. |
| `module render` | Evaluates the module and prints its resources and outputs as JSON. **Secret items are named, not shown.** |
| `module publish` | Validates the module as the commit of `HEAD` has it, signs it, commits the signature and tags the version in its git repository with the `git` program (the tag is not pushed). With `--to`, validates the module and pushes it to an OCI repository instead, with its child modules and signatures, tagged with its version: inside a git repository the commit of `HEAD` (uncommitted changes are refused), outside one the files on disk. A tag is never moved: a version the repository holds with other content is refused, the same content again pushes nothing. |

## Render Options

- `-f`, `--values`: A file of values (`*.vars.hcl`). May be given more than once; a later one wins.

- `--var`: A value, `name=value`; wins over the files. May be given more than once. The value of a
  string, number or bool variable is the text as it is; the value of a list or an object is HCL:
  `'tags=["a", "b"]'`. An environment variable `RIGGER_VAR_<name>` gives a value the same way; a
  `--var` wins over it.

- `--release`: The name of the release. Defaults to the name of the module.

- `--namespace`: The namespace of the release. Defaults to `NORCA_NAMESPACE`, else `default`.

- `--region`: The region of the release. Defaults to `global`.

## Publish Options

- `--key`: The private key the version is signed with, for a version tagged in git. Its password is
  read from `RIGGER_KEY_PASSWORD`.

- `--to`: The OCI repository, `oci://<host>/<repository>`. Without it the version is tagged in git.
  `--key` is refused with `--to`: sign the module before with `rigger key sign` and commit the
  signature.

## Examples

```shell
$ norca rigger module validate ./example/modules/test-app
$ norca rigger module test ./example/modules/test-app
$ norca rigger module render ./example/modules/test-app -f values.hcl --release web --namespace apps
```

Publish a version with a key, then push its tag:

```shell
$ norca rigger key generate --out acme
$ norca rigger module publish modules/redis --key acme.key
$ git push origin redis/v1.0.0
```
