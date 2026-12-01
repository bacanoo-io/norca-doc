---
title: "Command: rigger index"
linkTitle: "rigger index"
description: "The rigger index command keeps a registry of the shape of the global registry: it lists the new versions of its namespaces and checks its files."
---

The `rigger index` command is for whoever keeps a registry **of the shape of the global registry**:
a git repository with entries that list, by namespace, the signed versions of modules and stacks.
Installing from a registry does not need it.

## Usage

```plaintext
norca rigger index update [--dir registry] [--namespace ns] [--replace url=path]
norca rigger index check [--dir registry] [--base revision] [--replace url=path]
```

| Command | What it does |
| --- | --- |
| `index update` | Lists, in the entries of the registry, the versions that the repositories of its namespaces have tagged, signed and checked. A namespace that fails does not stop the others; the command then exits with 1 and names each failed namespace, and a version of it is reported as not written. |
| `index check` | Checks the files of the registry. With `--base`, also that a change only adds, and the added versions against their sources. |

Both read the files strictly: a field they do not know is an error, while the program and the servers
ignore it (see [the global registry](/docs/rigger/registries#the-global-registry)). The repositories of
a namespace are read over https.

## Index Options

- `--dir`: The checkout of the registry. Defaults to the current directory.

- `--namespace`: `update`: a namespace to update. May be given more than once; without it all
  namespaces are updated.

- `--base`: `check`: the git revision the change is compared with. Without it every version is checked.

- `--replace`: Read the repository `url` from `path`, a clone (`url=path`). May be given more than
  once.

- `--today`: `update`: the day the versions are listed on. Defaults to the current day.

## Examples

```shell
$ norca rigger index update --dir . --namespace acme
$ norca rigger index check --dir . --base origin/main
```
