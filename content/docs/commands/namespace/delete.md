---
title: "Command: namespace delete"
linkTitle: "namespace delete"
description: "The namespace delete command is used to delete a namespace."
upstream:
  path: "website/content/docs/commands/namespace/delete.mdx"
---

The `namespace delete` command is used to delete a namespace.

## Usage

```plaintext
norca namespace delete [options] <namespace>
```

The `namespace delete` command requires the name of the namespace to be deleted.

If ACLs are enabled, this command requires a management ACL token.

**You cannot delete a namespace that has non-terminal jobs.** In federated clusters,
you cannot delete a namespace that has non-terminal jobs in any of the federated
regions.

(Norca) When a namespace deleted in the authoritative region still holds something
in another region, that region keeps it and deletes the others deleted with it.
Its leader tries the deletion again at least once every
[`replication_backoff`](/docs/configuration/server#replication_backoff) (30 seconds by
default), until what holds the namespace there is gone.

(Norca) A namespace that still holds CSI volumes, variables or custom objects is
not deleted either. The command fails and says what holds the namespace, for
example `contains at least one variable`. Deleting a namespace that does not
exist fails with `namespace "<name>" not found`.

(Norca) **The operations of Rigger stacks that have ended go with the namespace.**
They are the history of stacks whose releases were uninstalled (a
[stack destroy](/docs/api/rigger-stacks) leaves its last operations), so they
don't keep it; their logs are purged within a minute. Each is published in the
[event stream](/docs/api/events) as a `CustomObjectDeleted` event of its namespace, as any
deleted object is, and so reaches the [event export](/docs/operations/event-export). A release does keep it:
uninstall it first. A running operation keeps it too, until it has ended
(`has the running operation <name> of the stack <stack>`).

## General Options

- `-address=<addr>`: The address of the Norca server. Overrides the `NORCA_ADDR`
  environment variable if set. Defaults to `http://127.0.0.1:4646`.

- `-region=<region>`: The region of the Norca server to forward commands to.
  Overrides the `NORCA_REGION` environment variable if set. Defaults to the
  Agent's local region.

- `-no-color`: Disables colored command output. Alternatively,
  `NORCA_CLI_NO_COLOR` may be set. This option takes precedence over
  `-force-color`.

- `-force-color`: Forces colored command output. This can be used in cases where
  the usual terminal detection fails. Alternatively, `NORCA_CLI_FORCE_COLOR`
  may be set. This option has no effect if `-no-color` is also used.

- `-ca-cert=<path>`: Path to a PEM encoded CA cert file to use to verify the
  Norca server SSL certificate. Overrides the `NORCA_CACERT` environment
  variable if set.

- `-ca-path=<path>`: Path to a directory of PEM encoded CA cert files to verify
  the Norca server SSL certificate. If both `-ca-cert` and `-ca-path` are
  specified, `-ca-cert` is used. Overrides the `NORCA_CAPATH` environment
  variable if set.

- `-client-cert=<path>`: Path to a PEM encoded client certificate for TLS
  authentication to the Norca server. Must also specify `-client-key`. Overrides
  the `NORCA_CLIENT_CERT` environment variable if set.

- `-client-key=<path>`: Path to an unencrypted PEM encoded private key matching
  the client certificate from `-client-cert`. Overrides the `NORCA_CLIENT_KEY`
  environment variable if set.

- `-tls-server-name=<value>`: The server name to use as the SNI host when connecting
  via TLS. Overrides the `NORCA_TLS_SERVER_NAME` environment variable if set.

- `-tls-skip-verify`: Do not verify TLS certificate. This is highly not
  recommended. Verification will also be skipped if `NORCA_SKIP_VERIFY` is set.

- `-token`: The SecretID of an ACL token to use to authenticate API requests with.
  Overrides the `NORCA_TOKEN` environment variable if set.


## Examples

Delete a namespace:

```shell
$ norca namespace delete api-prod
Successfully deleted namespace "api-prod"!
```
