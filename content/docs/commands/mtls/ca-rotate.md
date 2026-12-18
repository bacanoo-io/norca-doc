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
  certificates it signs**. [`norca mtls ca prepare`](/docs/commands/mtls/ca-prepare) and
  [`norca mtls ca activate`](/docs/commands/mtls/ca-activate) give them the time.
  [Region links](/docs/networking/region-links) are not touched: they trust the link CA, not the
  workload CA.
- **It is the recovery of a CA whose key is lost** (after a restore that lost the root key of the
  keyring that encrypted it): it never needs the key of the active CA, and a prepared CA whose key the
  leader can't decrypt is deleted, not activated; a new CA is created and activated instead. See
  [After a restore that lost a root key](/docs/features/native-mtls#after-a-restore-that-lost-a-root-key).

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
