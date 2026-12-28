---
title: "Command: operator autopilot health"
linkTitle: "operator autopilot health"
description: "Display the health of the servers."
---

(Norca) The `operator autopilot health` command shows the health of the servers of the
region, as the leader sees it, and whether their clocks agree with that of the leader. See
[Synchronized clocks](/docs/operations/clocks) and
[Autopilot](/docs/configuration/autopilot).

## Usage

```plaintext
norca operator autopilot health [options]
```

If ACLs are enabled, this command requires a token with the `operator:read`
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

## Health Options

- `-json`: Output the health in its JSON format.

- `-t`: Format and display the health using a Go template.

## Examples

```shell
$ norca operator autopilot health
Healthy           = true
Failure Tolerance = 1

Name             Status  Healthy  Leader  Voter  Last Contact  Last Index  Clock
server-1.global  alive   true     true    true   0s            121         ok
server-2.global  alive   true     false   true   35ms          120         2.5s behind
server-3.global  alive   true     false   true   22ms          121         ok

The clocks of 1 server(s) differ from that of the leader by more than one second. Synchronize the clocks of all servers and clients.
```

- `Healthy` - Whether all servers are healthy. **The exit code is 0 also when it is
  `false`**; use `-json` or `-t '{{.Healthy}}'` in scripts.

- `Failure Tolerance` - The number of healthy servers that can fail without an outage.

- `Last Contact` - The time since the last contact with the leader. A server that has not
  heard from a leader since its start is unhealthy, and shows `2562047h47m16.854775807s`.

- `Clock` - `ok`, or by how much the clock of the server is ahead or behind when that is more
  than one second. `unknown` for a server that is not alive. It does not count for `Healthy`.

The [health API](/docs/api/operator/autopilot#read-health) describes the other columns.
