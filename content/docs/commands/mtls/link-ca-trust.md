---
title: "Command: mtls link-ca trust"
linkTitle: "link-ca trust"
description: "The mtls link-ca trust command sets the next link root of a region, or removes its next or previous link root: the steps of a rotation of the link root."
weight: 10
---

The `mtls link-ca trust` command changes the link roots the region trusts besides its link root, the
steps of a [rotation of the link root](/docs/networking/region-links#rotating-the-link-root) without
an interruption of the links:

1. With a file, the region trusts the link root in it as its **next root**: it enters the link bundle
   of the region (`link-bundle.pem` of every task with a link certificate) at once and signs nothing.
   Do this in every linked region.
2. Once every linked region trusts the next root, install in each region an intermediate the next root
   signed ([`norca mtls link-ca install`](/docs/commands/mtls/link-ca-install)): the region switches
   to it, and its old root stays trusted as its **previous root**, so the peers that have not switched
   yet keep their links.
3. Once every region switched and the link certificates of the old root can have expired (a link
   certificate lasts at most 24 hours), remove the previous root with `-remove-previous`.

A next root replaces an earlier one, and the same next root again changes nothing. The file holds one
self-signed CA certificate in PEM, valid now, that is neither the root nor the previous root of the
region; the region must have a link root already. `-remove-next` gives up a rotation before the switch.
[`norca mtls link-ca status`](/docs/commands/mtls/link-ca-status) shows the next and the previous root.

The deployer runs these steps by itself for a root it keeps
([Rotating the link root](/docs/deployer/multi-region#rotating-the-link-root)).

If ACLs are enabled, this command requires a token with the `operator:write` capability.

## Usage

```plaintext
norca mtls link-ca trust [options] [<next-root-file>]
```

The command takes the file of the next root, or `-remove-next`, or `-remove-previous`: exactly one of
them.

## General Options

The general options of the CLI (`-address`, `-region`, `-token`, the TLS and color options); see
[Commands](/docs/commands#environment-variables).

## Trust Options

- `-remove-next` - Remove the next root: the rotation is given up before the switch.

- `-remove-previous` - Remove the previous root after the switch.

## Examples

Trust the next root in region us-east, then remove the old root after the switch:

```shell-session
$ norca mtls link-ca trust ./link-ca/next-root.pem
The region trusts the next link root

$ norca mtls link-ca trust -remove-previous
Removed the previous link root of the region
```
