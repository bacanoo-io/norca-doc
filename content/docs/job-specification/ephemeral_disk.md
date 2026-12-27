---
title: "ephemeral_disk Block"
linkTitle: "ephemeral_disk"
description: "The \"ephemeral_disk\" block describes the ephemeral disk requirements of the group. Ephemeral disks can be marked as sticky and support live data migrations."
upstream:
  path: "website/content/docs/job-specification/ephemeral_disk.mdx"
---

**Placement:** `job -> group -> ephemeral_disk`

The `ephemeral_disk` block describes the ephemeral disk requirements of the
group. Ephemeral disks can be marked as sticky and support live data migrations.
**All tasks in this group will share the same ephemeral disk.**

```hcl
job "docs" {
  group "example" {
    ephemeral_disk {
      migrate = true
      size    = 500
      sticky  = true
    }
  }
}
```

- The ephemeral disk can be referenced under `alloc/data/`. More information can
  be found in the [filesystem internals][].
- Each job's logs will be written to ephemeral disk space. See the [logs
  documentation][] for more information.
- A change of `sticky` or `migrate` does not restart the tasks. It counts for the allocation
  that replaces the current one. A change of `size` replaces the allocations.

## `ephemeral_disk` Parameters

- <a id="migrate">`migrate`</a> `(bool: false)` - This specifies that the Norca client should make a
  best-effort attempt to migrate the data from the previous allocation, even if
  the previous allocation was on another client.
  - **Enabling `migrate` automatically enables `sticky` as well.**
  - During data migration, the task will block starting until the data migration has completed.
  - Migration is atomic and any partially migrated data will be removed if an error is encountered.
  - Unix sockets, fifos and devices are not moved to another node.
  - When the previous allocation was on another client, the data moves through
    the servers, over the RPC connections both clients keep with them, also when
    the two clients are in different datacenters of the region. The clients do
    not need to reach each other. Only the client of the new allocation can fetch
    the data: the servers check that the caller is the node of an allocation
    that replaces the previous one and migrates its data, and the previous
    client checks the migrate token the servers gave the new client.
  - Inside a datacenter, the data can also go **directly** from the previous
    client to the new one, over TLS with mutual authentication on the
    `alloc_migrate` port (default 4651). The new client chooses the path with
    [`alloc_migrate { mode }`][alloc_migrate]: `auto` (the default) copies
    directly when the previous node is in the same datacenter and falls back to
    the relay for the rest of the migration when the connection cannot be made
    or the previous node answers that it is busy, that the request is forbidden
    or that it has no such allocation. The previous client sends the data of 4
    allocations at a time; a further request waits up to one minute for one of
    them to end, in the order the requests came, before it is told that the
    client is busy, so in `auto` the fallback to the relay can come up to one
    minute later when the previous client is busy;
    `direct` never uses the relay, and does not migrate when the previous node
    is in another datacenter; `relay` always uses the servers. **There is never
    a direct path between datacenters**; there the data goes through the
    servers. The [migration metrics][] carry the path used as the label `path`,
    and the new client logs it at the `INFO` level (`migrated the data of the
    previous allocation`, with `path` and `bytes`).
  - **The client of the previous allocation must still be up and connected to
    the servers** on both paths until the data has moved: the data is read from
    its disk. A transfer that is cut off (for example by the restart of a
    server) is started again from the beginning, up to 5 attempts in about a
    minute. In `direct` mode a busy previous client is asked again for about 15
    minutes, while the new allocation waits to start; these retries do not
    count against the 5 attempts. Stopping the new allocation, or shutting down
    its client, ends the wait.
  - When the new client ends during the migration, or after it and before the
    first task starts, it migrates the data again after its next start.
  - When the data cannot be moved (the previous client is down or gone, its
    node was deleted, the snapshot failed, the attempts ran out, or in `direct`
    mode the previous client stayed busy for about 15 minutes), the new
    allocation starts without it, and each of its tasks gets a `Previous Data
    Not Migrated` event that gives the reason and the path of the last attempt
    ("Previous data not migrated: ... (path: relay)", or `(path: direct)`).
    The client emits the [migration metrics][] for each migration.

  > [!NOTE]
  > Note that **data migration will not take place** if a client garbage collects a failed
  > allocation or if the allocation has been intentionally stopped via `norca alloc stop`,
  > because the original allocation has already been removed.

  > [!WARNING]
  > A [node scaler][] that removes a node deletes its machine as soon as the
  > drain of the node is complete. A drain is complete when the allocations of
  > the node have stopped, which can be before their replacements have read
  > the data. Data that a replacement has not read by then is lost, and the
  > replacement starts without it. Run jobs with `migrate` on nodes that a
  > node scaler does not remove, or protect their nodes with the node meta
  > `norca.scale.protect = "true"`.

- `size` `(int: 300)` - Specifies the size of the ephemeral disk in MB
  ([largest value](/docs/job-specification/resources#largest-values)). **The
  current Norca ephemeral storage implementation does not enforce this limit;**
  however, it is used during job placement.

- <a id="sticky">`sticky`</a> `(bool: false)` - Specifies that Norca should make a best-effort
  attempt to place the updated allocation on the same machine. This will move
  the `local/` and `alloc/data` directories to the new allocation. Whether its tasks
  can use the files depends on [their owner](#the-owner-of-kept-files).

## The Owner of Kept Files

(Norca) With `sticky` or `migrate`, the files keep their mode and their owner. Whether
the next task can use them depends on the user it runs as:

| Task | On the same node | On another node (`migrate`) |
| --- | --- | --- |
| With a `user` | The same user, if the new version names the same one | The same number. **The user must have the same ID on both nodes** |
| `exec`, `java` without a `user` | `nobody` | The same number, which is `nobody` on most systems |
| `exec2` without a `user` | The same [dynamic user][dynamic users] as the task of that name before | The dynamic user that the task has there. Its files are given to that one |
| `docker` | The user of the image, or the `user` of the task | The same number |

- **A task that changes its driver or its `user` between two versions** may not be
  able to read or change the files that are there. Change their owner or their
  mode in a prestart task, or keep the user.
- The directories `alloc/data` and `local` themselves are open to all users of the
  allocation. A program that wants a directory of its own, such as most
  databases, has to make one below them.
- On the way to another node the setuid, setgid and sticky bits are dropped, and
  sockets, pipes and device files are left out.

On the same node the new allocation waits until all tasks of the previous one have ended,
poststop tasks too, before it takes the data, and the data goes to one allocation only.

[How long a task has its ID][task ids] lists for the `exec2` driver what happens at an
update, a rollback, a reschedule and a drain, with an [example of a database][database]
that keeps its data.

## `ephemeral_disk` Examples

The following examples only show the `ephemeral_disk` blocks. Remember that the
`ephemeral_disk` block is only valid in the placements listed above.

### Sticky Volumes

This example shows enabling sticky volumes with Norca using ephemeral disks:

```hcl
ephemeral_disk {
  sticky = true
}
```

[resources]: /docs/job-specification/resources/ 'Norca resources Job Specification'
[filesystem internals]: /docs/concepts/filesystem#templates-artifacts-and-dispatch-payloads 'Filesystem internals documentation'
[logs documentation]: /docs/job-specification/logs/ 'Norca logs Job Specification'
[alloc_migrate]: /docs/configuration/client#alloc_migrate-block
[migration metrics]: /docs/operations/metrics-reference#data-migration-metrics
[node scaler]: /docs/features/node-scaling/nodegroup#the-removal-of-nodes
[dynamic users]: /docs/drivers/exec2#dynamic-users
[task ids]: /docs/drivers/exec2#how-long-a-task-has-its-id
[database]: /docs/drivers/exec2#example-a-database-that-keeps-its-data
