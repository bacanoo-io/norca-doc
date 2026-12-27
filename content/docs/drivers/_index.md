---
title: "Task Drivers"
description: "Task Drivers are used to integrate with the host OS to run tasks in Norca."
upstream:
  path: "website/content/docs/drivers/index.mdx"
weight: 11
---

Task drivers are used by Norca clients to execute a task and provide resource
isolation. By having extensible task drivers, Norca has the flexibility to
support a broad set of workloads across all major operating systems.

Task drivers are pluggable. This gives users the
flexibility to introduce their own drivers without having to recompile Norca.
You can view the [plugin block][plugin] documentation for examples on how to
use the `plugin` block in Norca's client configuration.

> [!NOTE]
> Note that we have
> introduced new syntax when specifying driver options in the client configuration
> (see [docker][docker_plugin] for an example). Keep in mind that even though all
> built-in drivers are now plugins, **Norca remains a single binary** and maintains
> backwards compatibility except with the `lxc` driver.

The list of supported task drivers is provided on the left of this page. Each
task driver documents the configuration available in a [job
specification](/docs/job-specification/), the environments it can be
used in, and the resource isolation mechanisms available.

For details on authoring a task driver plugin, please refer to the [plugin
authoring guide][plugin_guide].

Task driver resource isolation is intended to provide a degree of separation of
Norca client CPU / memory / storage between tasks. Resource isolation
effectiveness is dependent upon individual task driver implementations and
underlying client operating systems. Task drivers do include various
security-related controls, but **the Norca client to task interface should not be
considered a security boundary.** See the [ACL concepts](/docs/concepts/acl) and
the [security model](/docs/concepts/security) for how to protect Norca cluster
operations.

## Interrupted Starts

A client that is killed while it starts a task does not know the process or the
container that was started. It saves that it is about to start the task, so
after its restart it looks for what was left, stops it with the `kill_signal`
and the `kill_timeout` of the task, and only then starts the task again. **The
task does not run twice.** The task event `Start Interrupted` says what became of
the first process. It does not count against the
[`restart`](/docs/job-specification/restart/) policy.

This works with `raw_exec`, `exec`, `exec2`, `java`, `qemu` and `docker`. With
another driver the client logs a warning and starts the task. When the process
cannot be stopped, the task fails, so that it does not run beside the old one.

`raw_exec` has a limit: when the helper process of the task (`norca executor`) is
gone too, its processes are found only on Linux with cgroups v2. On Windows they
end with the helper process.

**A task does not start when the client cannot save its state**, for example
because the disk is full. The task event `Setup Failure` names the cause, and the
`restart` policy decides on the next try.

## Interrupted Stops

A task of `exec`, `java`, `raw_exec` or `qemu` is stopped by its helper process
(`norca executor`). **When the helper process does not answer, the client ends it** one
minute after the `kill_timeout` of the task, and stops the task without it.

[plugin]: /docs/configuration/plugin/
[docker_plugin]: /docs/drivers/docker#client-requirements
[plugin_guide]: /docs/concepts/plugins/
