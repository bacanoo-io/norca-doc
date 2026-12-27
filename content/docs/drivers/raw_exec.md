---
title: "Raw Fork/Exec Driver"
linkTitle: "Drivers: Raw Exec"
description: "The Raw Exec task driver simply fork/execs and provides no isolation."
upstream:
  path: "website/content/docs/drivers/raw_exec.mdx"
---

Name: `raw_exec`

The `raw_exec` driver is used to execute a command for a task without any
isolation. Further, the task is started as the same user as the Norca process,
unless it sets a [`user`](/docs/job-specification/task#user) on Linux.
As such, **it should be used with extreme care and is disabled by default.**

## Task Configuration

```hcl
task "webservice" {
  driver = "raw_exec"

  config {
    command = "my-binary"
    args    = ["-flag", "1"]
  }
}
```

The `raw_exec` driver supports the following configuration in the job spec:

- `command` - The command to execute. **Must be provided.** If executing a binary
  that exists on the host, the path must be absolute. If executing a binary that
  is downloaded from an [`artifact`](/docs/job-specification/artifact/), the
  path can be relative from the allocation's root directory. The driver makes a
  binary in the task directory executable. It does not change the mode of any other.

- `args` - (Optional) A list of arguments to the `command`. References
  to environment variables or any [interpretable Norca
  variables](/docs/runtime/interpolation/) will be interpreted before
  launching the task.

## Examples

To run a binary present on the Node:

```
task "example" {
  driver = "raw_exec"

  config {
    # When running a binary that exists on the host, the path must be absolute/
    command = "/bin/sleep"
    args    = ["1"]
  }
}
```

To execute a binary downloaded from an [`artifact`](/docs/job-specification/artifact/):

```
task "example" {
  driver = "raw_exec"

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

The `raw_exec` driver implements the following [capabilities](/docs/concepts/plugins/task-drivers#capabilities-capabilities-error).

| Feature              | Implementation |
| -------------------- | -------------- |
| `norca alloc signal` | true           |
| `norca alloc exec`   | true           |
| filesystem isolation | none           |
| network isolation    | host, group    |
| volume mounting      | none           |

## Client Requirements

The `raw_exec` driver can run on all supported operating systems. For security
reasons, it is disabled by default. To enable raw exec, the Norca client
configuration must explicitly enable the `raw_exec` driver in the plugin's options:

```
plugin "raw_exec" {
  config {
    enabled = true
  }
}
```

The following client configuration also enables the driver, but it is deprecated in favor
of the plugin block:

```
client {
  options = {
    "driver.raw_exec.enable" = "1"
  }
}
```

## Plugin Options

- `enabled` - Specifies whether the driver should be enabled or disabled.
  **Defaults to `false`.**

- `no_cgroups` - Specifies whether the driver should not use
  cgroups to manage the process group launched by the driver. By default,
  cgroups are used to manage the process tree to ensure full cleanup of all
  processes started by the task. The driver uses cgroups by default on
  Linux and when `/sys/fs/cgroup/freezer/nomad` is writable for the
  Norca process. **Using a cgroup significantly reduces Norca's CPU
  usage when collecting process metrics.**

- `allowed_devices` `(list(string): [])` - Devices the tasks may use
  besides the default ones (`null`, `zero`, `full`, `random`, `urandom`,
  `tty`, `console`, `ptmx`, `pts`). With cgroups v2 every task is in a
  cgroup that only lets it open these devices, and the devices of its
  [`device`](/docs/job-specification/device/) requests, even when it runs as root;
  list more by path, e.g. `["/dev/fuse"]` for FUSE mounts (the SeaweedFS
  CSI driver), or `["*"]` for every device. Paths must be under `/dev`. With
  cgroups v1 or `no_cgroups = true` there is no device filter and the
  setting changes nothing.

  ```hcl
  plugin "raw_exec" {
    config {
      enabled         = true
      allowed_devices = ["/dev/fuse"]
    }
  }
  ```

## Client Options

> [!WARNING]
> Note: client configuration options will soon be deprecated. Please use
> [plugin options][plugin-options] instead. See the [plugin block][plugin-block] documentation for more information.

- `driver.raw_exec.enable` - Specifies whether the driver should be enabled or
  disabled. Defaults to `false`.

- `driver.raw_exec.no_cgroups` - Specifies whether the driver should not use
  cgroups to manage the process group launched by the driver. By default,
  cgroups are used to manage the process tree to ensure full cleanup of all
  processes started by the task. The driver only uses cgroups when Norca is
  launched as root, on Linux and when cgroups are detected.

## Client Attributes

The `raw_exec` driver will set the following client attributes:

- `driver.raw_exec` - This will be set to "1", indicating the driver is available.

## Resource Isolation

**The `raw_exec` driver provides no isolation.**

On Windows, the helper processes of the agent, such as the log collector, the
executor and external plugins, listen on a TCP port of the loopback address.
Every user who can log in to the host, and every task that runs there without
isolation, can reach these ports. **Do not let users you do not trust log in to a
Windows client, and do not run jobs you do not trust on it with `raw_exec`.**

A task runs as the user of the Norca agent, usually root, unless the job sets a
[`user`](/docs/job-specification/task#user); it then has the groups of that user
too. **On Windows `user` has no effect**: every task runs as the user of the agent.

A task sees the whole file system of the node. **As the user of the agent it can read
the `secrets/` directory of every allocation on the
node**: their workload identity tokens (`norca_token`), and with them the ACL
policies bound to their jobs, and the secrets delivered to them as files. A
command started with [`norca alloc exec`](/docs/commands/alloc/exec) in a
`raw_exec` task, which needs the `alloc-node-exec` capability, reaches the same.
Treat the right to run `raw_exec` tasks on a node, and `alloc-node-exec`, as
access to everything that runs on that node.

Keep operators and other privileged workloads, in particular jobs with
[ACL policies bound to them](/docs/concepts/workload-identity#workload-associated-acl-policies),
off the nodes where `raw_exec` is enabled, for example with a node pool of their
own or with this constraint, which holds on every node without the driver:

```hcl
constraint {
  attribute = "${attr.driver.raw_exec}"
  operator  = "is_not_set"
}
```

The operator modules of the [Norca registry](/docs/rigger/norca-registry#operator-modules)
carry this constraint by default.

> [!WARNING]
> If the launched process creates a new process group, it is possible that Norca
> will leak processes on shutdown unless the application forwards signals
> properly.

Norca will not leak any processes if cgroups are being used to manage
the process tree. Cgroups are used on Linux when Norca is being run with
appropriate privileges, the cgroup system is mounted and the operator hasn't
disabled cgroups for the driver.

[plugin-options]: #plugin-options
[plugin-block]: /docs/configuration/plugin/
