---
title: "Command: rigger bundle"
linkTitle: "rigger bundle"
description: "The rigger bundle command packs the modules of a stack into one archive and imports it into a cluster, for an install without a network."
---

The `rigger bundle` command carries the modules of a stack to a machine or a cluster that can't
reach their git repositories. A **bundle** holds the modules of a stack from git sources, as its lock
file pins them, in one archive. Sync the stack (`rigger stack sync`) before its bundle is made.
**A bundle also holds the modules of its parts**: those of a published part, and those a local part's
own lock file pins (sync the part in its directory first).

## Usage

```plaintext
norca rigger bundle create [stack] -o file.riggerbundle
norca rigger bundle inspect <file>
norca rigger bundle import <file>
rigger cache import <file>
```

| Command | What it does |
| --- | --- |
| `bundle create` | Writes the bundle of a stack. A stack with a module of an OCI registry (`oci://`) is refused, naming its releases: a bundle does not carry them. |
| `bundle inspect` | Shows the stack a bundle was made of and the modules it holds, with their versions and digests. It reads only the manifest of the bundle. |
| `bundle import` | **`norca rigger` only.** Sends the bundle to the servers of the cluster, which check each module against the digest its manifest names and keep it for the whole cluster: they fetch from it what they fetch themselves (a published stack, an install by name). See [bundles for a cluster without a network](/docs/api/rigger-stacks#bundles-for-a-cluster-without-a-network). |
| `cache import` | Puts the modules of the bundle into the cache of this machine, all or none. A stack that uses them then syncs, validates and renders without a network, and `norca rigger` packs it from the cache. |

A stack in a directory needs no bundle on the servers: `norca rigger` packs its sources on the machine
it runs on, and the servers fetch nothing for it. On a machine without a network, import the bundle
into its cache with `rigger cache import` first.

## Bundle Options

- `-o`, `--output`: `create`: the bundle to write (`platform.riggerbundle`).

## Examples

```shell
$ norca rigger bundle create ./shop -o shop.riggerbundle
$ norca rigger bundle inspect shop.riggerbundle
$ norca rigger bundle import shop.riggerbundle      # into the cluster
$ rigger cache import shop.riggerbundle             # into the cache of this machine
```
