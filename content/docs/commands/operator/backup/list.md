---
title: "Command: operator backup list"
linkTitle: "list"
description: "The operator backup list command lists the backups of a region and the state of the schedule."
weight: 2
---

The `operator backup list` command lists the backups of the region, newest
first, and the state of the backup schedule: the schedule, the destinations,
the last successful backup, the last error and the next due time. It warns when:

- the last successful backup is older than two intervals;
- the last scheduled backup lacks a key that its state needs, with the ID of the key and
  what it is needed for;
- the time of a backup is still to come, because the clock of a server is or was
  wrong;
- the server that answers has no key to sign backups, but others were signed in
  the last 30 days.

## Usage

```plaintext
norca operator backup list [options]
```

If ACLs are enabled, this command requires the `read` capability of the [`backup` policy](/docs/other-specifications/acl-policy#backup-rules).

## General Options

- `-address=<addr>`: The address of the Norca server. Overrides the
  `NORCA_ADDR` environment variable if set. Defaults to
  `http://127.0.0.1:4646`.

- `-region=<region>`: The region the commands are for. It must be the region of
  the agent at `-address`: every region is its own cluster, and a request for
  another region is refused. Overrides the `NORCA_REGION` environment variable
  if set. Defaults to the agent's local region.

- `-namespace=<namespace>`: The target namespace for queries and actions bound
  to a namespace. Overrides the `NORCA_NAMESPACE` environment variable if set.
  If set to `'*'`, subcommands which support this functionality query all
  namespaces authorized to user. Defaults to the "default" namespace.

- `-no-color`: Disables colored command output. Alternatively,
  `NORCA_CLI_NO_COLOR` may be set. This option takes precedence over
  `-force-color`.

- `-force-color`: Forces colored command output. This can be used in cases
  where the usual terminal detection fails. Alternatively,
  `NORCA_CLI_FORCE_COLOR` may be set. This option has no effect if `-no-color`
  is also used.

- `-ca-cert=<path>`: Path to a PEM encoded CA cert file to use to verify the
  Norca server SSL certificate. Overrides the `NORCA_CACERT` environment
  variable if set.

- `-ca-path=<path>`: Path to a directory of PEM encoded CA cert files to verify
  the Norca server SSL certificate. If both `-ca-cert` and `-ca-path` are
  specified, `-ca-cert` is used. Overrides the `NORCA_CAPATH` environment
  variable if set.

- `-client-cert=<path>`: Path to a PEM encoded client certificate for TLS
  authentication to the Norca server. Must also specify `-client-key`.
  Overrides the `NORCA_CLIENT_CERT` environment variable if set.

- `-client-key=<path>`: Path to an unencrypted PEM encoded private key matching
  the client certificate from `-client-cert`. Overrides the `NORCA_CLIENT_KEY`
  environment variable if set.

- `-tls-server-name=<value>`: The server name to use as the SNI host when
  connecting via TLS. Overrides the `NORCA_TLS_SERVER_NAME` environment
  variable if set.

- `-tls-skip-verify`: Do not verify TLS certificate. This is highly not
  recommended. Verification will also be skipped if `NORCA_SKIP_VERIFY` is
  set.

- `-token`: The SecretID of an ACL token to use to authenticate API requests
  with. Overrides the `NORCA_TOKEN` environment variable if set.


## List Options

- `-json`: Output the backups in JSON format.

- `-t`: Format and display the backups using a Go template.

## Examples

List the backups of the region `eu-2`, through an address of that region (every region is its own
cluster):

```shell
$ NORCA_ADDR=https://10.0.1.11:4646 norca operator backup list
```

The list has the columns `ID`, `Started`, `Trigger` (`schedule`, `manual` or
`pre-restore`), `Status` (`complete`, `partial`, `failed` or `deleting`), `Raft Index`,
`Size`, `Destinations` (with their status), `Pinned` and `Labels`.
