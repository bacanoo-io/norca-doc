---
title: "Command: mtls link-ca install"
linkTitle: "link-ca install"
description: "The mtls link-ca install command installs the link intermediate of a region, signed by the link root for the pending request."
weight: 8
---

The `mtls link-ca install` command installs the link intermediate of the region, which the link root
signed ([`norca mtls link-ca sign`](/docs/commands/mtls/link-ca-sign)) for the CSR of the pending
request ([`norca mtls link-ca request`](/docs/commands/mtls/link-ca-request)). From then on the
region issues link certificates to the tasks of its
[region links](/docs/networking/region-links#the-link-ca).

The servers check, and refuse the intermediate naming the check that failed
(`the link CA intermediate was refused: <check>`):

- it carries the key of the pending request;
- it chains to the given root, and is valid now: the root and the intermediate start 5 minutes
  before they were made, so a signer whose clock is further ahead of the servers' gets
  `the intermediate is not yet valid` (or `the link root is not yet valid`) with both times;
- it carries exactly the name constraint of the region (the one permitted URI domain
  `<lowered region>.link`, critical), is a CA with path length 0 and may sign certificates.

Both files hold one certificate in PEM, each at most 64 KiB.

- **The installed intermediate replaces the previous one**; the pending request is then done. A new
  intermediate under the same root changes nothing for the peers: new link certificates come from it,
  and those of the old one stay valid until they expire.
- **Installing the installed intermediate again changes nothing**, also without a pending request.
- Without a pending request any other intermediate is refused: `no link CA request is pending`.
- **The root must be the link root of the region, or its next root**
  ([`norca mtls link-ca trust`](/docs/commands/mtls/link-ca-trust)); the first install of a region
  takes any root. An intermediate of the next root **switches the region** to it, and the old root
  stays trusted as the previous root, for the peers that have not switched yet. An intermediate of
  another root is refused, naming both roots.

If ACLs are enabled, this command requires a token with the `operator:write` capability.

## Usage

```plaintext
norca mtls link-ca install [options] <intermediate-file> <root-file>
```

## General Options

The general options of the CLI (`-address`, `-region`, `-token`, the TLS and color options); see
[Commands](/docs/commands#environment-variables).

## Install Options

- `-replace-root` - Install an intermediate of any link root and make that root the only one the
  region trusts: the old root, and a next or previous root, leave the link bundle at once. This is the
  one-step rotation of a **compromised** link root. **The links with every region that still uses the
  old root fail until that region is moved to the new root too**; the command warns so.

## Examples

```shell-session
$ norca mtls link-ca install us-east-intermediate.pem ./link-ca/link-root.pem
Installed the link CA intermediate of the region
```

The tasks of link groups that waited for the link CA get their link certificates at their next
attempt. [`norca mtls link-ca status`](/docs/commands/mtls/link-ca-status) shows the installed
intermediate and the fingerprint of its root.
