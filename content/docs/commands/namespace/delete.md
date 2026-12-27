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

**You cannot delete a namespace that has non-terminal jobs.** The namespace is
deleted in the region of the request only, and only its jobs there count.

(Norca) **A namespace is deleted when nothing is left in it that holds it.** The
command changes nothing then, and its error names everything that is left at
once, with the count of each kind:

```plaintext
namespace "api-prod" can't be deleted, it still has 1 job(s) that are not dead, 2 secret(s), 1 secret engine(s);
-purge-secrets (purge_secrets in the API) deletes the secrets and the secret engines with the namespace
```

| In the namespace | Without an option | With `-purge-secrets` |
| --- | --- | --- |
| Jobs that are not dead, CSI volumes, variables, custom objects, a running operation of Rigger | hold it | hold it |
| External services (registered through the API) | hold it | hold it |
| Secrets, with all of their versions | hold it | go with it |
| Secret engines, with their roles and configuration | hold it | go with it |
| Leases of the engines that are not revoked | hold it | hold it |
| Service intentions and network policies of the namespace | go with it | go with it |
| Ended operations of Rigger, with their logs | go with it | go with it |

The check is part of the deletion itself: something that is written to the
namespace at the same moment either keeps the namespace or is refused. Deleting a
namespace that does not exist fails with `namespace "<name>" not found`.

(Norca) **Secrets are deleted only when you ask for it.** With `-purge-secrets` the
command deletes the secrets and the secret engines in one step with the namespace.
It asks before, and only `y` goes on; `-yes` skips the question, for scripts.
Nothing brings the secrets back except a [backup](/docs/features/backup-restore) or
a snapshot of the servers. If anything else still holds the namespace, neither the
namespace nor a secret is deleted. What an engine set up at its target, such as a
user in a database, stays there.

(Norca) **Leases have to be revoked first, also with `-purge-secrets`.** The
credentials that a secret engine handed out work until their lease is revoked, and
without the engine nobody could revoke them. List them with
`norca secret lease list -namespace <namespace>` and revoke them with
`norca secret lease revoke -namespace <namespace> -engine <engine>`.

**Intentions of other namespaces stay.** A
[service intention](/docs/features/native-mtls/intentions) of another namespace that names
the deleted one as its source belongs to that other namespace and is not deleted.
It counts again when a namespace of the same name is made, so delete such
intentions if the name will be used again.

(Norca) **The operations of Rigger stacks that have ended go with the namespace.**
They are the history of stacks whose releases were uninstalled (a
[stack destroy](/docs/api/rigger-stacks) leaves its last operations), so they
don't keep it; their logs are purged within a minute. Each is published in the
[event stream](/docs/api/events) as a `CustomObjectDeleted` event of its namespace, as any
deleted object is, and so reaches the [event export](/docs/operations/event-export). A release does keep it:
uninstall it first. A running operation keeps it too, until it has ended.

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


## Delete Options

- `-purge-secrets`: (Norca) Delete the secrets of the namespace, with all of their
  versions, and its secret engines together with the namespace, after a question.
  They can't be restored.

- `-yes`: (Norca) Automatic yes to prompts. Only `-purge-secrets` asks a question:
  without it this option changes nothing.

## Examples

Delete a namespace:

```shell
$ norca namespace delete api-prod
Successfully deleted namespace "api-prod"!
```

Delete a namespace and the secrets that are left in it:

```shell
$ norca namespace delete -purge-secrets api-prod
The secrets of the namespace "api-prod" are deleted with all of their versions, and its secret
engines with their roles and configuration. They can't be restored. The credentials that the
engines made have to be revoked before; what the engines set up at their targets, such as
databases, stays there.
Are you sure you want to delete the namespace "api-prod" and its secrets? [y/N] y
Successfully deleted namespace "api-prod"!
```
