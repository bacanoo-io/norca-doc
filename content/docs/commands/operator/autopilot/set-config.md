---
title: "Command: operator autopilot set-config"
linkTitle: "operator autopilot set-config"
description: "Modify the current Autopilot configuration."
upstream:
  path: "website/content/docs/commands/operator/autopilot/set-config.mdx"
---

The Autopilot operator command is used to set the current Autopilot
configuration. See the [`autopilot` block](/docs/configuration/autopilot) for
more information about Autopilot.

## Usage

```plaintext
norca operator autopilot set-config [options]
```

If ACLs are enabled, this command requires a token with the `operator:write`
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


## Set Config Options

- `-cleanup-dead-servers` - Specifies whether to enable automatic removal of
  dead servers upon the successful joining of new servers to the cluster. Must be
  one of `[true|false]`.

- `-last-contact-threshold` - Controls the maximum amount of time a server can
  go without contact from the leader before being considered unhealthy. Must be a
  duration value such as `200ms`.

- `-max-trailing-logs` - Controls the maximum number of log entries that a
  server can trail the leader by before being considered unhealthy.

- `-min-quorum` - Controls the minimum number of servers required in a cluster
  before autopilot can prune dead servers.

- `-server-stabilization-time` - Controls the minimum amount of time a server
  must be stable in the 'healthy' state before being added to the cluster. Only
  takes effect if all servers are running Raft protocol version 3 or higher. Must
  be a duration value such as `10s`.

- `-disable-upgrade-migration` - Not supported in Norca: the servers reject the
  value `true`. Must be one of `[true|false]`.

- `-redundancy-zone-tag` - Not supported in Norca: redundancy zones are not
  available, the value has no effect.

- `-upgrade-version-tag` - Not supported in Norca: custom upgrade migrations are
  not available, the value has no effect.

- `-target-voters` - The number of voters autopilot keeps with
  [standby servers](/docs/configuration/server#role): `0`, `1`, `3`, `5` or
  `7`. `0` (the default): every server with the role `voter` votes and standby
  servers are never promoted. See
  [`target_voters`](/docs/configuration/autopilot#target_voters).

- `-standby-failover-after` - How long a voter must be unhealthy before a
  standby server replaces it. With `-target-voters` set, the dead server
  cleanup leaves a failed voter in the Raft configuration for the same time.
  `0` is the default, `1m`.

- `-standby-cooldown` - The minimum time between two changes of the voter set
  made for standby servers. `0` is the default, `5m`.

The output looks like this:

```plaintext
Configuration updated!
```

The return code will indicate success or failure.

