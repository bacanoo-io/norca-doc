---
title: "Command: deployment fail"
linkTitle: "deployment fail"
description: "The deployment fail command is used to manually fail a deployment."
upstream:
  path: "website/content/docs/commands/deployment/fail.mdx"
---

The `deployment fail` command is used to mark a deployment as failed. Failing a
deployment will stop the placement of new allocations as part of rolling
deployment and if the job is configured to auto revert, the job will attempt to
roll back to a stable version.

(Norca) **On a deployment that waits for approval** (a job with an
[approval gate](/docs/job-specification/gate), `gate { approval = true }`),
`deployment fail` **rejects it**: the deployment fails with the description
`Deployment rejected`, the decision is recorded in the deployment, and the job
returns to the version that ran before: the latest stable version older than the
rejected one, else the version before it, never a version that was never
approved. **A job whose first version is
rejected is stopped**; nothing of it was placed. When the version right before
the rejected one is a stopped version, the job stays stopped.

## Usage

```plaintext
norca deployment fail [options] <deployment id>
```

The `deployment fail` command requires a single argument, a deployment ID or
prefix.

When ACLs are enabled, this command requires a token with the `submit-job`
and `read-job` capabilities for the deployment's namespace.
(Norca) For a job with ACL policies bound to it, the token must also hold
each of them, or be a management token, as failing the deployment starts its
automatic revert; see [changing a job with associated policies](/docs/concepts/workload-identity#changing-a-job-with-associated-policies).

## General Options

- `-address=<addr>`: The address of the Norca server. Overrides the `NORCA_ADDR`
  environment variable if set. Defaults to `http://127.0.0.1:4646`.

- `-region=<region>`: The region the commands are for. It must be the region of
  the agent at `-address`: every region is its own cluster, and a request for
  another region is refused. Overrides the `NORCA_REGION` environment variable
  if set. Defaults to the Agent's local region.

- `-namespace=<namespace>`: The target namespace for queries and actions bound
  to a namespace. Overrides the `NORCA_NAMESPACE` environment variable if set.
  If set to `'*'`, subcommands which support this functionality query all
  namespaces authorized to user. Defaults to the "default" namespace.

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


## Fail Options

- `-detach`: Return immediately instead of monitoring. A new evaluation ID
  will be output, which can be used to examine the evaluation using the
  [eval status] command.

- `-verbose`: Show full information.

## Examples

Manually mark an ongoing deployment as failed:

```shell
$ norca deployment fail 8990cfbc
Deployment "8990cfbc-28c0-cb28-ca31-856cf691b987" failed

==> Monitoring evaluation "a2d97ad5"
    Evaluation triggered by job "example"
    Evaluation within deployment: "8990cfbc"
    Evaluation status changed: "pending" -> "complete"
==> Evaluation "a2d97ad5" finished with status "complete"

$ norca deployment status 8990cfbc
ID          = 8990cfbc
Job ID      = example
Job Version = 2
Status      = failed
Description = Deployment marked as failed

Deployed
Task Group  Desired  Placed  Healthy  Unhealthy
cache       3        2       1        0
```

Reject a deployment that waits for approval:

```shell
$ norca deployment fail 3f2a91c4
Deployment "3f2a91c4-7b0e-2d51-96c8-1e0f4a6b3d27" rejected. The job returned to version 3.

==> Monitoring evaluation "5e1b07aa"
    Evaluation triggered by job "web"
    Evaluation status changed: "pending" -> "complete"
==> Evaluation "5e1b07aa" finished with status "complete"

$ norca deployment status 3f2a91c4
ID            = 3f2a91c4
Job ID        = web
Job Version   = 4
Status        = failed
Description   = Deployment rejected
Approval Gate = rejected
Waited Since  = 2026-12-05T10:02:10+01:00
Decided By    = 2c1d9a7e-55b0-4f6e-a1c2-9d3e8f7b6a40
Decided At    = 2026-12-05T10:14:52+01:00
```

[eval status]: /docs/commands/eval/status/
