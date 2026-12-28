---
title: "Isolated Fork/Exec Driver"
linkTitle: "Drivers: Exec"
description: "The Exec task driver is used to run binaries using OS isolation primitives."
upstream:
  path: "website/content/docs/drivers/exec.mdx"
---

Name: `exec`

The `exec` driver is used to simply execute a particular command for a task.
However, unlike [`raw_exec`](/docs/drivers/raw_exec/) it uses the underlying isolation
primitives of the operating system to limit the task's access to resources. While
simple, since the `exec` driver can invoke any command, it can be used to call
scripts or other wrappers which provide higher level features.

## Task Configuration

```hcl
task "webservice" {
  driver = "exec"

  config {
    command = "my-binary"
    args    = ["-flag", "1"]
  }
}
```

The `exec` driver supports the following configuration in the job spec:

- `command` - The command to execute. **Must be provided.** If executing a binary
  that exists on the host, the path must be absolute and within the task's
  [chroot](#chroot) or in a [host volume][] mounted with a
  [`volume_mount`][volume_mount] block. The driver makes the binary executable when it
  is in a directory that the task can write to, never a binary of the host. It
  searches, in order:

  - The `local` directory with the task directory.
  - The task directory.
  - Any mounts, in the order listed in the job specification.
  - The `usr/local/bin`, `usr/bin` and `bin` directories of the task directory or
    of the [chroot](#chroot).

  If executing a binary that is downloaded
  from an [`artifact`](/docs/job-specification/artifact/), the path can be
  relative from the allocation's root directory.

- `args` - (Optional) A list of arguments to the `command`. References
  to environment variables or any [interpretable Norca
  variables](/docs/runtime/interpolation/) will be interpreted before
  launching the task.

- `pid_mode` - (Optional) Set to `"private"` to enable PID namespace isolation for
  this task, or `"host"` to disable isolation. If left unset, the behavior is
  determined from the [`default_pid_mode`][default_pid_mode] in plugin configuration.
  `"host"` needs [`allow_host_pid_mode = true`][allow_host_pid_mode] there, or
  `"host"` as the default mode. A job that sets `"host"` is placed only on nodes that
  allow it (see [Client Attributes](#client-attributes)). With a variable of the node in
  the value, the job is placed on any node, and where it is not allowed the task is
  refused, and not tried again.

> [!CAUTION]
> If set to `"host"`, other processes running as the same user will
> be able to access sensitive process information like environment variables.
>
> (Norca) **A task of `root` with the PID namespace of the host still reaches much of the
> node**, whatever its capabilities are.

- `ipc_mode` - (Optional) Set to `"private"` to enable IPC namespace isolation for
  this task, or `"host"` to disable isolation. If left unset, the behavior is
  determined from the [`default_ipc_mode`][default_ipc_mode] in plugin configuration.
  `"host"` needs [`allow_host_ipc_mode = true`][allow_host_ipc_mode] there, or
  `"host"` as the default mode. A job that sets `"host"` is placed only on nodes that
  allow it (see [Client Attributes](#client-attributes)). With a variable of the node in
  the value, the job is placed on any node, and where it is not allowed the task is
  refused, and not tried again.

> [!CAUTION]
> If set to `"host"`, other processes running as the same user will be
> able to make use of IPC features, like sending unexpected POSIX signals.

- `cap_add` - (Optional) A list of Linux capabilities to enable for the task.
  **A task with a user other than root, such as the default `nobody`, has only the
  capabilities listed here**, and none without this option. They must be among the
  allowed capabilities configured with [`allow_caps`][allow_caps]. A task that opens
  a port below 1024 needs `cap_add = ["net_bind_service"]`. `ping` may need
  `net_raw`, which `allow_caps` does not have by default.
  The rights to files are the ones of the user too: the task writes into a volume or a
  directory of the node only where their owner and mode let it. For a CSI volume, see
  [`mount_group`](/docs/job-specification/volume).

```hcl
config {
  cap_add = ["net_raw", "sys_time"]
}
```

- `cap_drop` - (Optional) A list of Linux capabilities to disable for the task. A
  task with a user other than root does not need it, as it has no capabilities but
  those of `cap_add`. `cap_add` wins over `cap_drop`.

(Norca) **A task of `root` has the capabilities `sys_admin`, `dac_read_search`,
`sys_module`, `sys_rawio` and `sys_boot` only when `cap_add` names them, or `"all"`**, and
`allow_caps` has them. The same holds for `sys_ptrace` where the task has the PID namespace
of the host, by its `pid_mode` or the `default_pid_mode` of the plugin. Without `sys_admin`
no mount works in the task. The log of the client names those that a task of `root` does
not have.

### User of the Task

The [`user`](/docs/job-specification/task#user) of a task can have a group,
such as `www:www` or `1234:1234`. Both are looked up in `/etc/passwd` and `/etc/group` of
the [chroot](#chroot), which are those of the node by default.

- **A number needs a group**, as `1234:1234`, unless the node has a user with that ID.
  `norca job validate` warns about a number without a group, and a client that
  [refuses `root`](/docs/configuration/client#options-parameters), as it does by default,
  refuses the task.
- The driver refuses a user that would have the group of `root` only because of a passwd
  or group file that the task brings, or because it is missing there.

## Examples

To run a binary present on the Node:

```hcl
task "example" {
  driver = "exec"

  config {
    # When running a binary that exists on the host, the path must be absolute.
    command = "/bin/sleep"
    args    = ["1"]
  }
}
```

To execute a binary downloaded from an
[`artifact`](/docs/job-specification/artifact/):

```hcl
task "example" {
  driver = "exec"

  config {
    command = "name-of-my-binary"
  }

  artifact {
    source = "https://internal.file.server/name-of-my-binary"
    options {
      checksum = "sha256:abd123445ds4555555555"
    }
  }
}
```

## Capabilities

The `exec` driver implements the following [capabilities](/docs/concepts/plugins/task-drivers#capabilities-capabilities-error).

| Feature              | Implementation |
| -------------------- | -------------- |
| `norca alloc signal` | true           |
| `norca alloc exec`   | true           |
| filesystem isolation | chroot         |
| network isolation    | host, group    |
| volume mounting      | all            |

## Client Requirements

**The `exec` driver can only be run when on Linux and running Norca as root.**
`exec` is limited to this configuration because currently isolation of resources
is only guaranteed on Linux. Further, **the host must have cgroups mounted properly
in order for the driver to work.**

### Troubleshooting

If you are receiving the error:

```
* Constraint "missing drivers" filtered <> nodes
```

and using the exec driver, check to ensure that you are running Norca as root.
This also applies for running Norca in `-dev` mode.

## Plugin Options

(Norca) The [Norca deployer](/docs/deployer/configuration#driver-options) writes the options
that give a job more rights from `driver_options` of its plan.

- `default_pid_mode` `(string: optional)` - Defaults to `"private"`. Set to
  `"private"` to enable PID namespace isolation for tasks by default, or `"host"` to
  disable isolation.

> [!CAUTION]
> If set to `"host"`, other processes running as the same user will
> be able to access sensitive process information like environment variables.

- `default_ipc_mode` `(string: optional)` - Defaults to `"private"`. Set to
  `"private"` to enable IPC namespace isolation for tasks by default,
  or `"host"` to disable isolation.

> [!CAUTION]
> If set to `"host"`, other processes running as the same user will be
> able to make use of IPC features, like sending unexpected POSIX signals.

- `allow_host_pid_mode` `(bool: false)` - Lets a task set `pid_mode = "host"`. Not
  needed when `default_pid_mode` is `"host"`. **A task of `root` with the PID namespace of
  the host still reaches much of the node**, such as its files, also without the capability
  `sys_ptrace`. Allow both only to jobs that you trust as the node itself.

- `allow_host_ipc_mode` `(bool: false)` - Lets a task set `ipc_mode = "host"`. Not
  needed when `default_ipc_mode` is `"host"`.

- `no_pivot_root` `(bool: optional)` - Defaults to `false`. When `true`, the driver uses `chroot`
  for file system isolation without `pivot_root`. This is useful for systems
  where the root is on a ramdisk.

- `allow_caps` - A list of allowed Linux capabilities. Defaults to

```hcl
["audit_write", "chown", "dac_override", "fowner", "fsetid", "kill", "mknod",
 "net_bind_service", "setfcap", "setgid", "setpcap", "setuid", "sys_chroot"]
```

  which is modeled after the capabilities allowed by [docker by default][docker_caps]
  (without `NET_RAW`). It limits which capabilities a task can ask for with
  [`cap_add`][cap_add]; a task with a user other than root gets none of them by itself.
  Supports the value `"all"` as a shortcut for allow-listing all capabilities supported
  by the operating system.

> [!CAUTION]
> Allowing more capabilities beyond the default may lead to
> undesirable consequences, including untrusted tasks being able to compromise the
> host system. With `sys_admin`, `dac_read_search`, `sys_module`, `sys_rawio` or
> `sys_boot`, and with `sys_ptrace` in the PID namespace of the host, a task can
> read or change more of the node than it sees: allow these only to jobs that you trust as
> the node itself.

## Client Attributes

The `exec` driver will set the following client attributes:

- `driver.exec` - This will be set to "1", indicating the driver is available.
- `driver.exec.host_pid_mode.enabled`, `driver.exec.host_ipc_mode.enabled` - (Norca) `true`
  when jobs may use the PID or the IPC namespace of the host. A node that does not allow it
  does not have the attribute. A job that asks for one is placed only on nodes with it.

## Resource Isolation

The resource isolation provided varies by the operating system of
the client and the configuration.

On Linux, Norca will use cgroups, and a chroot to isolate the resources of a
process and as such **the Norca agent must be run as root.** Some Linux
distributions do not boot with all required cgroups enabled by default. You
can see which cgroups are enabled by reading `/proc/cgroups`, and verifying
that all the following cgroups are enabled:

```
$ awk '{print $1 " " $4}' /proc/cgroups
#subsys_name enabled
cpuset 1
cpu 1
cpuacct 1
blkio 1
memory 1
devices 1
freezer 1
net_cls 1
perf_event 1
net_prio 1
hugetlb 1
pids 1
```

A task uses no swap above its memory limit, on cgroups v1 and v2. A kernel without
swap accounting cannot limit it.

### Chroot

The chroot has the following directories of the host machine:

```
[
  "/bin",
  "/etc",
  "/lib",
  "/lib32",
  "/lib64",
  "/run/resolvconf",
  "/sbin",
  "/usr",
]
```

**They are read-only mounts that only the task sees**; nothing is linked or copied.
What the host has mounted below such a directory is there too. The allocation
directory of the client is hidden, and so are
[the directories with the configuration of the agent](/docs/configuration/client#chroot_env-parameters).
Programs in these directories with the setuid or
setgid bit give no other rights, so `sudo` or `su` do nothing useful in a task.

**The files of a task can't be placed below these directories.** A template or an
artifact with a destination such as `etc/app.conf` fails the task before its start, and
so does a volume at a path there that the host does not have. Use a path in the task
directory, such as `local/app.conf`, or ask the operator for another list: it is set
with [`chroot_env`](/docs/configuration/client#chroot_env-parameters) in the agent client
configuration.

### CPU

**Norca limits exec tasks' CPU based on CPU shares.** CPU shares allow containers to
burst past their CPU limits. **CPU limits will only be imposed when there is contention
for resources.** When the host is under load your process may be throttled to stabilize
QoS depending on how many shares it has. You can see how many CPU shares are available
to your process by reading [`NORCA_CPU_LIMIT`][runtime_env]. 1000 shares are approximately equal to 1 GHz.

> [!IMPORTANT]
> Please keep the implications of CPU shares in mind when you load test workloads on Norca.

If resources [`cores`][cores] is set, the task is given an isolated reserved set of
CPU cores to make use of. The total set of cores the task may run on is the private
set combined with the variable set of unreserved cores. The private set of CPU cores
is available to your process by reading [`NORCA_CPU_CORES`][runtime_env].

[default_pid_mode]: /docs/drivers/exec#default_pid_mode
[default_ipc_mode]: /docs/drivers/exec#default_ipc_mode
[allow_host_pid_mode]: /docs/drivers/exec#allow_host_pid_mode
[allow_host_ipc_mode]: /docs/drivers/exec#allow_host_ipc_mode
[cap_add]: /docs/drivers/exec#cap_add
[allow_caps]: /docs/drivers/exec#allow_caps
[docker_caps]: https://docs.docker.com/engine/reference/run/#runtime-privilege-and-linux-capabilities
[host volume]: /docs/configuration/client#host_volume-block
[volume_mount]: /docs/job-specification/volume_mount/
[cores]: /docs/job-specification/resources#cores
[runtime_env]: /docs/runtime/environment#job-related-variables
