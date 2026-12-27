---
title: "Command: node status"
linkTitle: "node status"
description: "The node status command is used to display information about nodes."
upstream:
  path: "website/content/docs/commands/node/status.mdx"
---

The `node status` command is used to display information about client nodes. A
node must first be registered with the servers before it will be visible in this
output.

## Usage

```plaintext
norca node status [options] [node]
```

If no node ID is passed, then the command will enter "list mode" and dump a
high-level list of all known nodes. This list output contains less information
but is a good way to get a bird's-eye view of things.

If there is an exact match based on the provided node ID or prefix, then that
particular node will be queried, and detailed information will be displayed,
including resource usage statistics. Otherwise, a list of matching nodes and
information will be displayed. If running the command on a Norca Client, the
`-self` flag is useful to quickly access the status of the local node.

If ACLs are enabled, this option requires a token with the 'node:read'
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


## Status Options

- `-self`: Query the status of the local node.

- `-stats`: Display detailed resource usage statistics.

- `-allocs`: When a specific node is not being queried, shows the number of
  running allocations per node.

- `-short`: Display short output. Used only when querying a single node.

- `-verbose`: Show full information, including the `Last Drain` section of a
  single node (below).

- `-per-page`: How many results to show per page.

- `-page-token`: Where to start pagination.

- `-filter`: Specifies an expression used to filter query results.

- `-os`: Display operating system name.

- `-quiet`:  Display only node IDs.

- `-json` : Output the node in its JSON format.

- `-t` : Format and display node using a Go template.

(Norca) While a node has an open resync mark, the single-node view has a
`Resync` line, also without `-verbose`: the reason (`lineage` or `index`),
when the mark was made and the cluster history the client must adopt, and
`manual` for a client with `auto_resync = false`, which the servers leave
unchanged until it is reset by hand. A client that resyncs by itself shows the
node as `initializing`. See the
[disaster recovery runbook](/docs/operations/backup-restore#join-the-other-servers-and-the-clients).

(Norca) With `-verbose`, the single-node view has a `Last Drain` section after
the node events: the last drain of the node, running or done, and who started
it. It shows `No drain yet` for a node that was never drained.

- `Status`: `draining`, `complete` or `canceled`.
- `Started` and `Updated`: when the drain started, and its last change.
- `Counted Start`: only on the node's own shutdown drain (`Started By` is
  `node:<node ID>`) that followed another drain. It is the start of that drain,
  from which the
  [cooldown of the rebalancer](/docs/features/rebalancer#the-guards) still runs,
  since the node's own drain neither starts nor ends one. Once another caller
  took the drain over, the line no longer shows, and the cooldown runs from
  `Started`.
- `Started By`: the accessor of the drain: the accessor ID of a token,
  `rebalancer` for a drain of the rebalancer, `node:<node ID>` for the node's own
  shutdown drain ([`drain_on_shutdown`](/docs/configuration/client#drain_on_shutdown-block)),
  also when it took a running drain of the rebalancer over,
  the bare node ID when the node shut down during another drain that was not its own,
  `alloc:<allocation ID>` for a workload identity, and `-` without one (ACLs
  off, or the anonymous token). The bare node ID comes with ACLs on, and with
  ACLs off too when the other drain started after the server checked the
  shutdown drain and before it applied it; a shutdown during a drain that
  already ran at the check shows `-` with ACLs off.
- `Requested By`: on the drain of a
  [manual move](/docs/commands/operator/rebalancer/move), who asked for it.
- Then the meta of the drain, by key: the message of `norca node drain -m`, the
  `-meta` entries, and the `norca.rebalance.*` keys of a
  [rebalance drain](/docs/features/rebalancer#the-life-of-one-rebalance).

## Examples

A node that resyncs itself, in short mode:

```shell
$ norca node status -short 4d2ba53b
ID              = 4d2ba53b-0b5c-4c65-8e65-4c6ed7d1ee6a
Name            = node1
Node Pool       = default
Class           = <none>
DC              = dc1
Drain           = false
Eligibility     = eligible
Status          = initializing
CSI Controllers = <none>
CSI Drivers     = <none>
Resync          = lineage (requested 2026-10-24T14:12:09Z, cluster history 5b0f1c3e-8d2a-4a57-9a6e-1d7c3f0e8b42)
```

List view:

```shell
$ norca node status
ID        Node Pool  DC   Name   Class   Drain  Eligibility  Status
a72dfba2  default    dc1  node1  <none>  false  eligible     ready
1f3f03ea  dev        dc1  node2  <none>  false  eligible     ready
```

List view, with operating system name:

```shell
$ norca node status -os
ID        Node Pool  DC   Name   Class   OS      Drain  Eligibility  Status
a72dfba2  default    dc1  node1  <none>  ubuntu  false  eligible     ready
f73e3993  dev        dc1  node2  <none>  centos  false  eligible     ready
```

List view, with quiet:

```shell
$ norca node status -quiet
820561cf-830d-b089-cg03-f2cfc4cecff7
07949e3a-4c25-e1bf-3dbh-984c2e28fec2
8bc2c581-37ba-dj08-9f67-53bc217f36f8
f35be281-85a5-d1e6-d268-6e8a6f0684df
```

> [!NOTE]
> **NOTE**: `-quiet` cannot be used in conjunction with `-verbose` or `-json`.

List view, with running allocations:

```shell
$ norca node status -allocs
ID        Node Pool  DC   Name   Class   Drain  Eligibility  Status  Running Allocs
4d2ba53b  default    dc1  node1  <none>  false  eligible     ready   1
34dfba32  dev        dc1  node2  <none>  false  eligible     ready   3
```

Single-node view in short mode:

```shell
$ norca node status -short 1f3f03ea
ID        = c754da1f
Name      = nomad
Node Pool = default
Class     = <none>
DC        = dc1
Drain     = false
Status    = ready
Uptime    = 17h2m25s

Allocations
ID        Eval ID   Job ID   Task Group  Desired Status  Client Status
0b8b9e37  8bf94335  example  cache       run             running
```

Full output for a single node:

```shell
$ norca node status 1f3f03ea
ID        = c754da1f
Name      = nomad-server01
Node Pool = default
Class     = <none>
DC        = dc1
Drain     = false
Status    = ready
Uptime    = 17h42m50s

Drivers
Driver    Detected  Healthy
docker    false     false
exec      true      true
java      true      true
qemu      true      true
raw_exec  true      true
rkt       true      true

Node Events
Time                  Subsystem       Message
2018-03-29T17:24:42Z  Driver: docker  Driver docker is not detected
2018-03-29T17:23:42Z  Cluster         Node registered

Allocated Resources
CPU           Memory           Disk
500/2600 MHz  256 MiB/2.0 GiB  300 MiB/32 GiB

Allocation Resource Utilization
CPU           Memory
430/2600 MHz  199 MiB/2.0 GiB

Host Resource Utilization
CPU           Memory           Disk
513/3000 MHz  551 MiB/2.4 GiB  4.2 GiB/52 GiB

Allocations
ID        Eval ID   Job ID   Task Group  Desired Status  Client Status
7bff7214  b3a6b9d2  example  cache       run             running
```

Using `-self` when on a Norca Client:

```shell
$ norca node status -self
ID        = c754da1f
Name      = nomad-client01
Node Pool = default
Class     = <none>
DC        = dc1
Drain     = false
Status    = ready
Uptime    = 17h7m41s

Drivers
Driver    Detected  Healthy
docker    false     false
exec      true      true
java      true      true
qemu      true      true
raw_exec  true      true
rkt       true      true

Node Events
Time                  Subsystem       Message
2018-03-29T17:24:42Z  Driver: docker  Driver docker is not detected
2018-03-29T17:23:42Z  Cluster         Node registered

Allocated Resources
CPU            Memory           Disk
2500/2600 MHz  1.3 GiB/2.0 GiB  1.5 GiB/32 GiB

Allocation Resource Utilization
CPU            Memory
2200/2600 MHz  1.7 GiB/2.0 GiB

Host Resource Utilization
CPU            Memory           Disk
2430/3000 MHz  1.8 GiB/2.4 GiB  6.5 GiB/40 GiB

Allocations
ID        Eval ID   Job ID   Task Group  Desired Status  Client Status
0b8b9e37  8bf94335  example  cache       run             running
b206088c  8bf94335  example  cache       run             running
b82f58b6  8bf94335  example  cache       run             running
ed3665f5  8bf94335  example  cache       run             running
24cfd201  8bf94335  example  cache       run             running
```

You will note that in the above examples, the **Allocations** output contains
columns labeled **Desired Status** and **Client status**.

Desired Status represents the goal of the scheduler on the allocation with
the following valid statuses:

- _run_: The allocation should run
- _stop_: The allocation should stop

Client Status represents the emergent state of the allocation and include
the following:

- _pending_: The allocation is pending and will be running

- _running_: The allocation is currently running

- _complete_: The allocation was running and completed successfully

- _failed_: The allocation was running and completed with a non-zero exit code

- _lost_: The node that was running the allocation has failed or has been
  partitioned

Using `-stats` to see detailed to resource usage information on the node:

```shell
$ norca node status -stats c754da1f
ID        = c754da1f
Name      = nomad-client01
Node Pool = default
Class     = <none>
DC        = dc1
Drain     = false
Status    = ready
Uptime    = 17h7m41s

Drivers
Driver    Detected  Healthy
docker    false     false
exec      true      true
java      true      true
qemu      true      true
raw_exec  true      true
rkt       true      true

Node Events
Time                  Subsystem       Message
2018-03-29T17:24:42Z  Driver: docker  Driver docker is not detected
2018-03-29T17:23:42Z  Cluster         Node registered

Allocated Resources
CPU            Memory           Disk
2500/2600 MHz  1.3 GiB/2.0 GiB  1.5 GiB/32 GiB

Allocation Resource Utilization
CPU            Memory
2200/2600 MHz  1.7 GiB/2.0 GiB

Host Resource Utilization
CPU            Memory           Disk
2430/3000 MHz  1.8 GiB/2.4 GiB  3.9 GiB/40 GiB

CPU Stats
CPU    = cpu0
User   = 96.94%
System = 1.02%
Idle   = 2.04%

CPU    = cpu1
User   = 97.92%
System = 2.08%
Idle   = 0.00%

Memory Stats
Total     = 2.4 GiB
Available = 612 MiB
Used      = 1.8 GiB
Free      = 312 MiB

Disk Stats
Device         = /dev/mapper/ubuntu--14--vg-root
MountPoint     = /
Size           = 38 GiB
Used           = 3.9 GiB
Available      = 32 GiB
Used Percent   = 10.31%
Inodes Percent = 3.85%

Device         = /dev/sda1
MountPoint     = /boot
Size           = 235 MiB
Used           = 45 MiB
Available      = 178 MiB
Used Percent   = 19.17%
Inodes Percent = 0.48%

Allocations
ID        Eval ID   Job ID   Task Group  Desired Status  Client Status
0b8b9e37  8bf94335  example  cache       run             running
b206088c  8bf94335  example  cache       run             running
b82f58b6  8bf94335  example  cache       run             running
ed3665f5  8bf94335  example  cache       run             running
24cfd201  8bf94335  example  cache       run             running
```

To view verbose information about the node:

```shell
$ norca node status -verbose c754da1f
ID        = c754da1f-6337-b86d-47dc-2ef4c71aca14
Name      = nomad
Node Pool = default
Class     = <none>
DC        = dc1
Drain     = false
Status    = ready
Uptime    = 17h7m41s

Host Volumes
Name  ReadOnly  Source

CSI Volumes
ID        Name  Namespace  Plugin ID  Schedulable  Access Mode         Mount Options
402f2c83  vol   default    plug       true         single-node-writer  <none>

Drivers
Driver    Detected  Healthy  Message                        Time
docker    false     false    Driver docker is not detected  2018-03-29T17:24:42Z
exec      true      true     <none>                         2018-03-29T17:23:42Z
java      true      true     <none>                         2018-03-29T17:23:41Z
qemu      true      true     <none>                         2018-03-29T17:23:41Z
raw_exec  true      true     <none>                         2018-03-29T17:23:42Z
rkt       true      true     <none>                         2018-03-29T17:23:42Z

Node Events
Time                  Subsystem       Message                        Details
2018-03-29T17:24:42Z  Driver: docker  Driver docker is not detected  driver: docker,
2018-03-29T17:23:42Z  Cluster         Node registered                <none>

Last Drain
No drain yet

Allocated Resources
CPU            Memory           Disk
2500/2600 MHz  1.3 GiB/2.0 GiB  1.5 GiB/32 GiB

Allocation Resource Utilization
CPU            Memory
2200/2600 MHz  1.7 GiB/2.0 GiB

Host Resource Utilization
CPU           Memory           Disk
230/3000 MHz  121 MiB/2.4 GiB  6.5 GiB/40 GiB

Allocations
ID                                    Eval ID                               Job ID   Task Group  Desired Status  Client Status
3d743cff-8d57-18c3-2260-a41d3f6c5204  2fb686da-b2b0-f8c2-5d57-2be5600435bd  example  cache       run             complete

Attributes
arch                      = amd64
cpu.frequency             = 1300.000000
cpu.modelname             = Intel(R) Core(TM) M-5Y71 CPU @ 1.20GHz
cpu.numcores              = 2
cpu.totalcompute          = 2600.000000
driver.docker             = 1
driver.docker.version     = 1.10.3
driver.exec               = 1
driver.java               = 1
driver.java.runtime       = OpenJDK Runtime Environment (IcedTea 2.6.4) (7u95-2.6.4-0ubuntu0.14.04.2)
driver.java.version       = 1.7.0_95
driver.java.vm            = OpenJDK 64-Bit Server VM (build 24.95-b01, mixed mode)
driver.qemu               = 1
driver.qemu.version       = 2.0.0
driver.raw_exec           = 1
driver.rkt                = 1
driver.rkt.appc.version   = 0.7.4
driver.rkt.version        = 1.2.0
hostname                  = nomad
kernel.name               = linux
kernel.version            = 3.19.0-25-generic
memory.totalbytes         = 2094473216
nomad.revision            = '270da7a60ccbf39eeeadc4064a59ca06bf9ac6fc+CHANGES'
nomad.version             = 0.3.2dev
os.name                   = ubuntu
os.version                = 14.04
unique.cgroup.mountpoint  = /sys/fs/cgroup
unique.network.ip-address = 127.0.0.1
unique.storage.bytesfree  = 36044333056
unique.storage.bytestotal = 41092214784
unique.storage.volume     = /dev/mapper/ubuntu--14--vg-root
```

The last drain of a node that a manual move of the rebalancer emptied:

```shell
$ norca node status -verbose 5d2e7f1a
...
Last Drain
Status                        = complete
Started                       = 2026-12-21T11:16:41Z
Updated                       = 2026-12-21T11:24:03Z
Started By                    = rebalancer
Requested By                  = 7c1a5d2e-0b4f-4f43-9a51-3f0f9c2d6b10
norca.rebalance               = true
norca.rebalance.fragmentation = 0.583->0.479
norca.rebalance.reason        = pool default, datacenter dc1, fragmentation 0.583 -> 0.479, improvement 0.25, utilization 0.35, 2 allocations, score -1.00
norca.rebalance.requested_by  = 7c1a5d2e-0b4f-4f43-9a51-3f0f9c2d6b10
norca.rebalance.scope         = datacenter
...
```

The same node after its own shutdown drain: the cooldown of the rebalancer
still runs from the start of the drain before it.

```shell
$ norca node status -verbose 5d2e7f1a
...
Last Drain
Status           = complete
Started          = 2026-12-21T14:02:10Z
Updated          = 2026-12-21T14:03:55Z
Counted Start    = 2026-12-21T11:16:41Z
Started By       = node:5d2e7f1a-8c40-4b1e-9f62-0a7d3c1b9e44
message          = shutting down
norca_self_drain = 3b0d6c1e-52a4-4c6f-8e0b-91d7a2f4c3e8
...
```
