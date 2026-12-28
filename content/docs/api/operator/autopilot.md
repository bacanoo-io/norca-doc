---
title: "Autopilot Operator HTTP API"
linkTitle: "Autopilot"
description: "The /operator/autopilot endpoints provide tools for managing Autopilot."
upstream:
  path: "website/content/api-docs/operator/autopilot.mdx"
---

The `/operator/autopilot` endpoints allow for automatic operator-friendly
management of Norca servers including cleanup of dead servers, monitoring the
state of the Raft cluster, and stable server introduction.

## Read Autopilot Configuration

This endpoint retrieves its latest Autopilot configuration.

| Method | Path                                   | Produces           |
| ------ | -------------------------------------- | ------------------ |
| `GET`  | `/v1/operator/autopilot/configuration` | `application/json` |

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required    |
| ---------------- | --------------- |
| `NO`             | `operator:read` |

### Sample Request

```shell
$ curl \
    https://localhost:4646/v1/operator/autopilot/configuration
```

### Sample Response

```json
{
  "CleanupDeadServers": true,
  "LastContactThreshold": "200ms",
  "MaxTrailingLogs": 250,
  "ServerStabilizationTime": "10s",
  "EnableRedundancyZones": false,
  "DisableUpgradeMigration": false,
  "EnableCustomUpgrades": false,
  "TargetVoters": 3,
  "StandbyFailoverAfter": "1m0s",
  "StandbyCooldown": "5m0s",
  "CreateIndex": 4,
  "ModifyIndex": 4
}
```

For more information about the Autopilot configuration options, see the
[agent configuration section](/docs/configuration/autopilot/).

## Update Autopilot Configuration

This endpoint updates the Autopilot configuration of the cluster.

| Method | Path                                   | Produces           |
| ------ | -------------------------------------- | ------------------ |
| `PUT`  | `/v1/operator/autopilot/configuration` | `application/json` |

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required     |
| ---------------- | ---------------- |
| `NO`             | `operator:write` |

### Parameters

- `cas` `(int: 0)` - Specifies to use a Check-And-Set operation. The update will
  only happen if the given index matches the `ModifyIndex` of the configuration
  at the time of writing.

### Sample Payload

```json
{
  "CleanupDeadServers": true,
  "LastContactThreshold": "200ms",
  "MaxTrailingLogs": 250,
  "ServerStabilizationTime": "10s",
  "EnableRedundancyZones": false,
  "DisableUpgradeMigration": false,
  "EnableCustomUpgrades": false,
  "TargetVoters": 3,
  "StandbyFailoverAfter": "1m0s",
  "StandbyCooldown": "5m0s",
  "CreateIndex": 4,
  "ModifyIndex": 4
}
```

- `CleanupDeadServers` `(bool: true)` - Specifies automatic removal of dead
  server nodes periodically and whenever a new server is added to the cluster.

- `LastContactThreshold` `(string: "200ms")` - Specifies the maximum amount of
  time a server can go without contact from the leader before being considered
  unhealthy. Must be a duration value such as `10s`; a negative one is refused.

- `MaxTrailingLogs` `(int: 250)` specifies the maximum number of log entries
  that a server can trail the leader by before being considered unhealthy.

- `ServerStabilizationTime` `(string: "10s")` - Specifies the minimum amount of
  time a server must be stable in the 'healthy' state before being added to the
  cluster. Only takes effect if all servers are running Raft protocol version 3
  or higher. Must be a duration value such as `30s`; a negative one is refused.

- `EnableRedundancyZones` `(bool: false)` - **Not supported in Norca**: the
  request is rejected when this is `true`.

- `DisableUpgradeMigration` `(bool: false)` - **Not supported in Norca**: the
  request is rejected when this is `true`.

- `EnableCustomUpgrades` `(bool: false)` - **Not supported in Norca**: the request
  is rejected when this is `true`.

- `TargetVoters` `(int: 0)` - The number of voters autopilot keeps with
  [standby servers](/docs/configuration/server#role): `0`, `1`, `3`, `5` or
  `7`; other values are rejected. With `0` every `voter`-role server votes and
  a standby is never promoted. See the
  [agent configuration](/docs/configuration/autopilot#target_voters).

- `StandbyFailoverAfter` `(string: "1m")` - How long a voter must be unhealthy
  before a standby replaces it. `0` is the default.

- `StandbyCooldown` `(string: "5m")` - The minimum time between two changes of
  the voter set made for standbys. `0` is the default.

## Read Health

This endpoint queries the health of the autopilot status.

| Method | Path                            | Produces           |
| ------ | ------------------------------- | ------------------ |
| `GET`  | `/v1/operator/autopilot/health` | `application/json` |

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required    |
| ---------------- | --------------- |
| `NO`             | `operator:read` |

### Sample Request

```shell
$ curl \
    https://localhost:4646/v1/operator/autopilot/health
```

### Sample response

```json
{
  "Healthy": true,
  "FailureTolerance": 0,
  "Servers": [
    {
      "ID": "e349749b-3303-3ddf-959c-b5885a0e1f6e",
      "Name": "node1",
      "Address": "127.0.0.1:4647",
      "SerfStatus": "alive",
      "Version": "0.8.0",
      "Leader": true,
      "LastContact": "0s",
      "LastTerm": 2,
      "LastIndex": 46,
      "Healthy": true,
      "Voter": true,
      "StableSince": "2017-03-06T22:07:51Z",
      "Role": "voter",
      "ClockAhead": "0s",
      "ClockDiffers": false
    },
    {
      "ID": "e36ee410-cc3c-0a0c-c724-63817ab30303",
      "Name": "node2",
      "Address": "127.0.0.1:4747",
      "SerfStatus": "alive",
      "Version": "0.8.0",
      "Leader": false,
      "LastContact": "27.291304ms",
      "LastTerm": 2,
      "LastIndex": 46,
      "Healthy": true,
      "Voter": false,
      "StableSince": "2017-03-06T22:18:26Z",
      "Role": "observer",
      "ClockAhead": "-1.204ms",
      "ClockDiffers": false
    }
  ]
}
```

- `Healthy` is whether all the servers are currently healthy.

- `FailureTolerance` is the number of redundant healthy servers that could
  fail without causing an outage (this would be 2 in a healthy cluster of 5
  servers).

- `Servers` holds detailed health information on each server:

  - `ID` is the Raft ID of the server.

  - `Name` is the node name of the server.

  - `Address` is the address of the server.

  - `SerfStatus` is the SerfHealth check status for the server.

  - `Version` is the Norca version of the server.

  - `Leader` is whether this server is currently the leader.

  - `LastContact` is the time elapsed since this server's last contact with the leader.
    A server that has not heard from a leader since its start is unhealthy, and has
    the longest duration here, `2562047h47m16.854775807s`.

  - `LastTerm` is the server's last known Raft leader term.

  - `LastIndex` is the index of the server's last committed Raft log entry.

  - `Healthy` is whether the server is healthy according to the current Autopilot configuration.

  - `Voter` is whether the server is a voting member of the Raft cluster.

  - `StableSince` is the time this server has been in its current `Healthy` state.

  - `Role` is the configured [role](/docs/configuration/server#role) of the server:
    `voter`, `standby` or `observer`.

  - `ClockAhead` is by how much the clock of the server is ahead of the clock of the leader,
    negative when it is behind. It is `0s` as long as it is not known.

  - `ClockDiffers` is whether that is more than one second, in two checks in a row. It does
    not count for `Healthy`. See [Synchronized clocks](/docs/operations/clocks).

  **The HTTP status code will indicate the health of the cluster.** If `Healthy` is `true`, then a
  status of `200` will be returned. If `Healthy` is `false`, then a status of `429` will be returned.
