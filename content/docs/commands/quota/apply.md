---
title: "Command: quota apply"
linkTitle: "quota apply"
description: "The quota apply command is used to create or update quota specifications."
upstream:
  path: "website/content/docs/commands/quota/apply.mdx"
---

The `quota apply` command is used to create or update quota specifications.

## Usage

```plaintext
norca quota apply [options] <input>
```

The `quota apply` command requires the path to the
[specification file](/docs/other-specifications/quota). The specification can be
read from stdin by setting the path to "-".

A quota is written in the region of the request only; apply it in every region
whose namespaces it limits, each time with the limit of that region. The servers
validate the specification and reject it if, for example, two limits are for the
same region or `task_defaults` exceeds `task_max`. **A limit of another region is
refused:** every region is its own cluster and applies only its own limit
(`invalid quota specification "<name>": the limit of region "<b>" is not applied
here: this is region "<a>", and every region is its own cluster; apply the limit
in region "<b>"`).

If ACLs are enabled, this command requires a token with the `quota:write`
capability.

## General Options

- `-address=<addr>`: The address of the Norca server. Overrides the `NORCA_ADDR`
  environment variable if set. Defaults to `http://127.0.0.1:4646`.

- `-region=<region>`: The region the commands are for. It must be the region of
  the agent at `-address`: every region is its own cluster, and a request for
  another region is refused. Overrides the `NORCA_REGION` environment variable
  if set. Defaults to the Agent's local region.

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


## Apply Options

- `-json`: Parse the input as a JSON quota specification.

## Examples

Create a new quota specification:

```shell
$ norca quota apply my-quota.hcl
Successfully applied quota specification "my-quota"!
```
