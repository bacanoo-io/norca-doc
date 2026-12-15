---
title: Compatibility
description: How Norca relates to Nomad 1.6.5, its HTTP API, CLI environment, workloads and tools.
weight: 2
---

Norca is **not a drop-in replacement** for Nomad. It started from the Nomad v1.6.5 source code, and
**its HTTP API is Norca's own**: it grew out of the Nomad 1.6.5 API and many endpoints keep that shape,
but Norca has extended and changed it. Names around the API are Norca's own too, for example the
`NORCA_*` environment variables, the `.norca.hcl` job file suffix and the `.norca` DNS and TLS domain.

## Versions

Norca has its own product version, and `norca version` prints it:

```shell
$ norca version
Norca v0.3.0
```

| Version | Value | Used for |
| --- | --- | --- |
| Norca version | `0.3.0` | The product version; gates the Norca features |
| Nomad base version | `1.6.5` | The version of the Nomad code base Norca derives from; the feature gates inherited from that code compare against it. It is **not a compatibility promise** |

The agent reports both in [`/v1/agent/self`](/docs/api/agent) as `norca_version` and `nomad_version`.
Norca's HTTP clients identify themselves with the User-Agent `Norca/<version> (<go version>)`, for
example `Norca/0.3.0 (go1.27.5)`.


## Version gate of the Norca features

A Norca feature that writes new kinds of data to the Raft log is enabled only when every server of the
region runs a Norca version that supports it. Servers that do not advertise a Norca version never meet
the gate, so **the new features stay off until every server of the region supports them**. See [Upgrades](/docs/operations/upgrades).

## HTTP API

Norca's HTTP API grew out of the Nomad 1.6.5 API, and many endpoints keep that shape: the paths under
`/v1/`, blocking queries, the `X-Nomad-Token` request header and the `X-Nomad-Index` response header.
It is Norca's own API, extended and changed: the Norca features add endpoints and fields, and some
behaviour differs (see the [HTTP API](/docs/api) section). With ACLs enabled, two access checks are
stricter than in Nomad v1.6.5; see [Security differences from Nomad v1.6.5](/docs/security/nomad-differences).

> [!NOTE]
> **Clients written for the Nomad API are not tested with Norca.** They may work for endpoints that
> kept their shape. The Go client of Norca is its own `api` package; see
> [Libraries and SDKs](/docs/api/libraries-and-sdks).

## The `norca` binary and the `nomad` alias

Norca is one binary, `norca`, for the agent and the CLI. Help and usage texts always say `norca`.

A copy of the binary, or a symlink to it, named `nomad` (`nomad.exe` on Windows) behaves exactly like
`norca`: the same commands, the same output and no extra text, because the CLI does not look at the name
it was started under. Norca's commands and flags are its own, so scripts written for the Nomad CLI may
need changes. **The alias is not shipped or installed by default**; create it yourself if you need it:

```shell
ln -s "$(command -v norca)" /usr/local/bin/nomad
```

## Environment variables of the CLI

The CLI and the API client read their settings from `NORCA_*` environment variables.
**Command-line flags take precedence.**

| Variable | Meaning |
| --- | --- |
| `NORCA_ADDR` | Address of the HTTP API, default `http://127.0.0.1:4646` |
| `NORCA_TOKEN` | ACL token secret ID |
| `NORCA_REGION` | Region of the requests; it must be the region of the agent at `NORCA_ADDR`, another region is refused |
| `NORCA_NAMESPACE` | Target namespace |
| `NORCA_HTTP_AUTH` | HTTP basic auth, `user:password` |
| `NORCA_CACERT`, `NORCA_CAPATH` | CA certificate file or directory |
| `NORCA_CLIENT_CERT`, `NORCA_CLIENT_KEY` | Client certificate and key for mTLS |
| `NORCA_TLS_SERVER_NAME` | SNI server name |
| `NORCA_SKIP_VERIFY` | Skip TLS verification |
| `NORCA_CLI_NO_COLOR`, `NORCA_CLI_FORCE_COLOR` | Disable or force colored output |

The variables injected into workloads (`NORCA_ALLOC_ID`, `NORCA_TASK_DIR`, ...; see
[Environment variables](/docs/runtime/environment)) and the jobspec variable prefix `NORCA_VAR_`
use the same `NORCA_` prefix.

`norca rigger` talks to the cluster of `NORCA_ADDR` and `NORCA_TOKEN` and reads its own settings from
`RIGGER_*` variables: `RIGGER_VAR_<name>` (the value of a variable), `RIGGER_SERVER` (the servers
evaluate), and `RIGGER_GIT_*` and `RIGGER_OCI_*` (the credentials of git and OCI sources). See
[`norca rigger`](/docs/commands/rigger#environment).

## Names that stay Nomad

Some names inherited from the Nomad code base are unchanged:

- the `X-Nomad-Token` request header and the `X-Nomad-Index` response header,
- the service provider `provider = "nomad"`,
- the agent's configuration keys and Raft/Serf names.

The agent's metric names start with `norca.` (see the
[Metrics reference](/docs/operations/metrics-reference#metric-names)).

## Workloads and drivers

The task drivers inherited from Nomad 1.6.5 (Docker, exec, raw_exec, Java, QEMU) are built into the
agent. External driver and device plugins built against the Nomad 1.6.5 plugin packages, such as the
Podman driver, pass the plugin handshake: the agent starts every plugin with the handshake cookie
under their key too. Norca adds the [`exec2`](/docs/drivers/exec2/) driver (Landlock, cgroups v2,
anonymous users) on Linux. The Consul and Vault integrations of Nomad 1.6.5 are still available; Norca
adds [alternatives that need neither](/docs/features/service-discovery).
