---
title: "Storage Plugins"
description: "Learn how Norca manages dynamic storage plugins."
upstream:
  path: "website/content/docs/concepts/plugins/csi.mdx"
---

Norca has built-in support for scheduling compute resources such as
CPU, memory, and networking. Norca's storage plugin support extends
this to allow scheduling tasks with externally created storage
volumes. Storage plugins are third-party plugins that conform to the
[Container Storage Interface (CSI)][csi-spec] specification.

**Storage plugins are created dynamically as Norca jobs**, unlike device
and task driver plugins that need to be installed and configured on
each client. Each dynamic plugin type has its own type-specific job
spec block; currently there is only the `csi_plugin` type. Norca
tracks which clients have instances of a given plugin, and
communicates with plugins over a Unix domain socket that it creates
inside the plugin's tasks.

## CSI Plugins

Every storage vendor has its own APIs and workflows, and the industry-standard
Container Storage Interface specification unifies these APIs in a way that's
agnostic to both the storage vendor and the container orchestrator. Each storage
provider can build its own CSI plugin. Jobs can claim storage volumes from AWS
Elastic Block Storage (EBS) volumes, GCP persistent disks, Ceph, Portworx,
etc. The Norca scheduler will be aware of volumes created by CSI plugins and
schedule workloads based on the availability of volumes on a given Norca client
node.

A list of available CSI plugins can be found in the [Kubernetes CSI
documentation][csi-drivers-list]. Spec-compliant plugins should work with Norca.
However, it is possible a plugin vendor has implemented their plugin to make
Kubernetes API calls, or is otherwise non-compliant with the CSI
specification. In those situations the plugin may not function correctly in a
Norca environment. **You should verify plugin compatibility with Norca before
deploying in production.**

A CSI plugin task requires the [`csi_plugin`][csi_plugin] block:

```hcl
csi_plugin {
  id                     = "csi-hostpath"
  type                   = "monolith"
  mount_dir              = "/csi"
  stage_publish_base_dir = "/local/csi"
}
```

There are three **types** of CSI plugins.

- **Controller Plugins**
  communicate with the storage provider's APIs. For example, for a job
  that needs an AWS EBS volume, Norca will tell the controller plugin
  that it needs a volume to be "published" to the client node, and the
  controller will make the API calls to AWS to attach the EBS volume to
  the right EC2 instance.
- **Node Plugins** do the work on each client
  node, like creating mount points.
- **Monolith Plugins** are plugins
  that perform both the controller and node roles in the same
  instance.

Not every plugin provider has or needs a controller; that's
specific to the provider implementation.

Plugins mount and unmount volumes but are not in the data path once
the volume is mounted for a task. Plugin tasks are needed when tasks
using their volumes stop, so **plugins should be left running on a Norca
client until all tasks using their volumes are stopped.** The `norca
node drain` command handles this automatically: it stops a plugin when
the volumes that need it are released, at the latest at the deadline of
the drain.

Typically, **you should run node plugins as Norca `system` jobs** so they
can mount volumes on any client where they are running. Controller
plugins can create and attach volumes anywhere they can communicate
with the storage provider's API, so they can usually be run as
`service` jobs. **You should always run more than one controller plugin
allocation for high availability.**

Norca exposes a Unix domain socket named `csi.sock` inside each CSI
plugin task, and communicates over the gRPC protocol expected by the
CSI specification. The `mount_dir` field tells Norca where the plugin
expects to find the socket file. The path to this socket is exposed in
the container as the `CSI_ENDPOINT` environment variable.

Some plugins also require the `stage_publish_base_dir` field, which
tells Norca where to instruct the plugin to mount volumes for staging
and/or publishing.

### Plugin Lifecycle and State

CSI plugins report their health like other Norca jobs. If the plugin
crashes or otherwise terminates, Norca will launch it again using the
same `restart` and `reschedule` logic used for other jobs. A plugin task
that does not become healthy within its
[`health_timeout`](/docs/job-specification/csi_plugin/) is restarted
too, and the restart counts against its `restart` policy. If plugins
are unhealthy, Norca will mark the volumes they manage as
"unschedulable".

A call to a plugin that is not ready yet, or that does not answer in time, is
made again, three times at most.

Storage plugins don't have any responsibility (or ability) to monitor
the state of tasks that claim their volumes. Norca sends mount and
publish requests to storage plugins when a task claims a volume, and
unmount and unpublish requests when a task stops.

The dynamic plugin registry persists state to the Norca client so that
it can restore volume managers for plugin jobs after client restarts
without disrupting storage.

### Volume Lifecycle

The Norca scheduler decides whether a given client can run an
allocation based on whether it has a node plugin present for the
volume. But before a task can use a volume the client needs to "claim"
the volume for the allocation. The client makes an RPC call to the
server and waits for a response; **the allocation's tasks won't start
until the volume has been claimed and is ready.**

If the volume's plugin requires a controller, the server will send an
RPC to any Norca client where that controller is running. The Norca
client will forward this request over the controller plugin's gRPC
socket. The controller plugin will make the requested volume available
to the node that needs it.

Once the controller is done (or if there's no controller required),
the server will increment the count of claims on the volume and return
to the client. This count passes through Norca's state store so that
Norca has a consistent view of which volumes are available for
scheduling. From its placement on, an allocation counts for the access
mode of its volumes, before its client has claimed them. So no second
job is placed on a volume that takes one writer.

A client node can claim a volume only for its own allocations, in the
access mode and attachment mode that their job asks for. A job that asks
for modes that no `capability` block of the volume allows is not placed,
and `norca job plan` shows the reason.

The client then makes RPC calls to the node plugin running on that
client, and the node plugin mounts the volume to a staging area in
the Norca data directory. Norca will bind-mount this staged directory
into each task that mounts the volume.

**The mount of a volume takes 5 minutes at most in all.** After that the
allocation fails, and the reason names the volume and the plugin. A stop of the
allocation ends the mount at once. An unmount that hangs is tried again in the
background, and the volume stays claimed until it is unmounted.

The staging and publish paths of a volume have the namespace of the
volume in them: `staging/<namespace>/<volume ID>` and
`per-alloc/<allocation ID>/<namespace>/<volume ID>`, each followed by
the usage mode. Two volumes of the same ID in two namespaces can so be
used on one client without sharing a path or a usage count. The namespace
and the ID are one directory each: a `/` in an ID is written as `%2F`
there. The client
runs one mount, unmount or expand of a volume at a time, so an
allocation that stops does not unstage a volume that another
allocation is mounting.

Beside the mounts, `claims/<namespace>/<volume ID>/<usage mode>/` has a
file for each allocation that uses the volume on this client. **The
volume is unstaged when the last one is gone**, also after a restart of
the client or an update of the plugin. Do not remove these files.

> [!IMPORTANT]
> **Drain a node before upgrading its client to a version whose paths
> have the namespace in them.** The volumes mounted before the upgrade
> stay at their old paths, where the upgraded client does not find them.

This cycle is reversed when a task that claims a volume becomes
terminal. The client frees the volume locally by making "unpublish"
RPCs to the node plugin. The node plugin unmounts the bind-mount from
the allocation and unmounts the volume from the plugin (if it's not in
use by another task). The client will then send an "unpublish" RPC to
the server, which will forward it to the controller plugin (if
any), and decrement the claim count for the volume. At this point the
volume’s claim capacity has been freed up for scheduling.

**A volume stays claimed until it is unmounted.** An allocation that has to
stop keeps its claim through its `shutdown_delay` and `kill_timeout` and
until its client has unmounted the volume. On a volume that takes one
writer, its replacement is `pending` until then, and another job waits to be
placed. When the unmount or the detach fails, the client and the servers try
it again, after one second at first and after one minute at most. The claims
of a node that is unreachable stay until the node is back or the servers mark
it `down`.

[csi-spec]: https://github.com/container-storage-interface/spec
[csi-drivers-list]: https://kubernetes-csi.github.io/docs/drivers.html
[csi_plugin]: /docs/job-specification/csi_plugin/
