---
title: "Command: mtls ca rotate"
linkTitle: "ca rotate"
description: "The mtls ca rotate command replaces the native mTLS CA of a region in one step."
weight: 4
---

The `mtls ca rotate` command replaces the certificate authority of
[native mTLS](/docs/features/native-mtls) in the region in one step: it activates the prepared CA, or
a new one if none is prepared.

- The clients issue the certificates of their tasks again with the new CA.
- The previous CA **retires** and stays in the trust bundle until the certificates it signed have
  expired.
- **Peers that trust the bundle of the region but have not taken the new CA yet refuse the
  certificates it signs**, for example the peers of a [region link](/docs/networking/region-links):
  new links fail until their values hold it. [`norca mtls ca prepare`](/docs/commands/mtls/ca-prepare)
  and [`norca mtls ca activate`](/docs/commands/mtls/ca-activate) give them the time.

## Usage

```plaintext
norca mtls ca rotate [options]
```

If ACLs are enabled, this command requires a management token.

## Examples

```shell-session
$ norca mtls ca rotate
Rotated to certificate authority 8b0d6e1f-3c4a-4f5e-9a7b-0c2d1e3f4a5b
```
