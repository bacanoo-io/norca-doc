---
title: "Command: deployment run"
linkTitle: "deployment run"
description: "The deployment run command approves a deployment that waits at the approval gate of its job."
---

The `deployment run` command (Norca) **approves a deployment that waits for
approval**: the deployment of a version of a job with an
[approval gate](/docs/job-specification/gate) (`gate { approval = true }`) waits
in `pending`, with nothing of the version placed, until it is approved with this
command or rejected with [`deployment fail`](/docs/commands/deployment/fail).
The approved deployment moves to `running` and goes on like any other
deployment; the decision, the accessor ID of the token that made it and its time
are recorded in the deployment.

- **A deployment that already runs after its approval** is left alone: the
  command says so and exits with 0.
- **A deployment without an approval gate, or one that has finished,** is
  refused.

**Whoever may submit the job may approve its deployments:** the gate is a hold
for an operator's decision, not a check that someone else approves.

## Usage

```plaintext
norca deployment run [options] <deployment id>
```

The `deployment run` command requires a single argument, a deployment ID or
prefix. Point the CLI at an address of the region of the deployment: every region
is its own cluster.

When ACLs are enabled, this command requires a token with the `submit-job`
and `read-job` capabilities for the deployment's namespace.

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
  Defaults to the "default" namespace.

- `-no-color`: Disables colored command output. Alternatively,
  `NORCA_CLI_NO_COLOR` may be set. This option takes precedence over
  `-force-color`.

- `-force-color`: Forces colored command output. Alternatively,
  `NORCA_CLI_FORCE_COLOR` may be set. This option has no effect if `-no-color`
  is also used.

- `-ca-cert=<path>`: Path to a PEM encoded CA cert file to use to verify the
  Norca server SSL certificate. Overrides the `NORCA_CACERT` environment
  variable if set.

- `-ca-path=<path>`: Path to a directory of PEM encoded CA cert files to verify
  the Norca server SSL certificate. Overrides the `NORCA_CAPATH` environment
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


## Run Options

- `-detach`: Return immediately instead of entering monitor mode. The
  evaluation ID is printed, which can be used to examine the evaluation using
  the [eval status] command.

- `-verbose`: Display full information.

## Examples

Approve a deployment that waits for approval:

```shell
$ norca deployment status -namespace apps 8990cfbc
ID            = 8990cfbc
Job ID        = web
Job Version   = 4
Status        = pending
Description   = Deployment is waiting for approval
Approval Gate = waiting since 2026-12-05T10:02:10+01:00

$ norca deployment run -namespace apps 8990cfbc
Deployment "8990cfbc-28c0-cb28-ca31-856cf691b987" approved

==> Monitoring evaluation "a2d97ad5"
```

Run it again on the same deployment:

```shell
$ norca deployment run -namespace apps 8990cfbc
Deployment "8990cfbc-28c0-cb28-ca31-856cf691b987" was approved before and runs
```

[eval status]: /docs/commands/eval/status/
