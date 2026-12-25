---
title: "Preemption"
description: "Learn about how preemption works in Norca."
upstream:
  path: "website/content/docs/concepts/scheduling/preemption.mdx"
---

**Preemption allows Norca to kill existing allocations in order to place allocations for a higher priority job.**
The evicted allocation is temporarily displaced until the cluster has capacity to run it. This allows operators to
run high priority jobs even under resource contention across the cluster.

> [!WARNING]
> **Advanced Topic!** This page covers technical details of Norca. You do not need to understand these details to effectively use Norca. The details are documented here for those who wish to learn about them without having to go spelunking through the source code.

## Preemption in Norca

Every job in Norca has a priority associated with it. Priorities impact scheduling at the evaluation and planning
stages by sorting the respective queues accordingly (higher priority jobs get moved ahead in the queues).

### The problem: priority inversion

Without preemption, when a cluster is at capacity, any allocations that result from a newly scheduled or updated
job remain in the pending state until sufficient resources become available - regardless of the defined priority.
This leads to **priority inversion**, where a low priority task can prevent high priority tasks from completing.

### The solution: evicting lower priority allocations

Norca has preemption capabilities for **service, batch, and system jobs**. The Norca scheduler can be configured to evict lower priority running allocations
to free up capacity for new allocations resulting from relatively higher priority jobs, sending evicted allocations back
into the plan queue.

## Details

Preemption is enabled by default for system jobs and disabled for service, batch and sysbatch jobs. Operators can use the [scheduler config](/docs/api/operator/scheduler#update-scheduler-configuration) API endpoint to disable preemption.

### The priority delta rule

Norca uses the [job priority](/docs/job-specification/job#priority) field to determine what running allocations can be preempted.
In order to prevent a cascade of preemptions due to jobs close in priority being preempted, **only allocations from jobs whose priority
is at least 10 lower than that of the job needing placement are eligible for preemption.**

### Example: a node at capacity

For example, consider a node with the following distribution of allocations:

| Job             | Priority | Allocations | Total Used capacity                                                      |
| --------------- | -------- | ----------- | ------------------------------------------------------------------------ |
| cache           | 70       | a6          | 2 GB Memory, 0.5 GB Disk, 1 CPU                                          |
| batch-analytics | 50       | a4, a5      | <1 GB Memory, 0.5 GB Disk, 0.5 CPU>, <1 GB Memory, 0.5 GB Disk, 0.5 CPU> |
| email-marketing | 20       | a1, a2      | <0.5 GB Memory, 0.8 GB Disk>, <0.5 GB Memory, 0.2 GB Disk>               |

If a job `webapp` with priority `75` needs placement on the above node:

- only allocations from `batch-analytics` and `email-marketing` are considered
  eligible to be preempted because they are of a lower priority;
- allocations from the `cache` job will never be preempted because its priority `70` is
  only `5` lower, less than the required delta of `10`.

Allocations are selected starting from the lowest priority, and scored according
to how closely they fit the job's required capacity. For example, if the `75` priority job needs 1GB disk and 2GB memory, **Norca will preempt
allocations `a1`, `a2` and `a4`** to satisfy those requirements.

### Allocations that stay

A group with [`preemptible = false`](/docs/job-specification/group#preemptible) is never preempted,
whatever the priority of the other job is. Use it for work that is expensive to start again:

```hcl
job "training" {
  type     = "batch"
  priority = 30

  group "train" {
    preemptible = false

    task "train" {
      driver = "docker"
      config {
        image = "example/train:2"
      }
    }
  }
}
```

When only such allocations are in the way, the other job waits, and its placement failure says so:
`The room on 3 nodes is held by allocations that may not be preempted`.

**Such a job can block jobs of a higher priority, also `system` jobs.** To decide who may use it,
write an [admission policy](/docs/features/admission-control). This one allows it in one namespace
only. The value is always set when the policy sees the job:

```hcl
name   = "preemptible-only"
action = "deny"

rule {
  expression = "request.namespace == 'training' || job.TaskGroups.all(g, g.Preemptible)"
  message    = "Only the namespace training may use preemptible = false."
}
```

A policy judges registrations, not jobs that are there already. To make room where such a job runs:

- Register it with `preemptible = true`. **That counts at once and restarts nothing,** and the waiting job
  can preempt it then.
- Stop it with [`norca job stop`](/docs/commands/job/stop), or one allocation of it with
  [`norca alloc stop`](/docs/commands/alloc/stop).
- [Drain](/docs/commands/node/drain) the node, when only this node is needed. A drain does not look at
  `preemptible`.

### Between equal allocations

Between allocations that are equal in this, the newest is stopped. **An allocation that
a required [`colocate`](/docs/job-specification/colocate) rule of the job needs as a
neighbor is not stopped:** Norca looks for other allocations, or for another node.

An allocation that the servers have stopped already, and whose client has not reported its end yet,
goes before any running one. Norca looks in this way for all that the job needs on the node: ports,
bandwidth, devices, reserved `cores`, CPU, memory and disk. At the end it keeps each allocation
without which the job still fits.

### Several allocations of one group

**When more allocations of a group would go than the [`max_parallel`](/docs/job-specification/migrate#max_parallel)
of its `migrate` block, others of the same priority go first.** All allocations that one evaluation
preempts count together, on all nodes. Without a `migrate` block a service job has the default of `1`.

An example: 10 full nodes run a small allocation of the group `web` and a large one of the group
`api` each. Both have the same priority and `max_parallel = 1`. A system job needs the room of a
small one on every node. Norca stops 5 allocations of `web` and 5 of `api`, so half of each group
goes on. It frees more room than the job needs.

This is a preference and no limit: the job is placed also when a group loses more than
`max_parallel` allocations. To let the allocations go that fit best, set a higher `max_parallel` in
the jobs that may be preempted. With `10` for both groups of the example, the 10 small ones go.

### Between nodes

When several nodes would have room after a preemption, the priority counts between them too: the
lower the priority of the allocations that would be stopped, and the fewer they are, the higher the
score of the node. It is one score among the
[others](/docs/job-specification/affinity#example-placement-metadata), so a node that fits much
better can still be chosen.

## Preemption Visibility

Operators can use the [allocation API](/docs/api/allocations#read-allocation) or the `alloc status` command to get visibility into
whether an allocation has been preempted. **Preempted allocations will have their `DesiredStatus` set to “evict”.** The `Allocation` object
in the API also has two additional fields related to preemption.

- `PreemptedAllocs` - This field is set on an allocation that caused preemption. It contains the allocation ids of allocations
  that were preempted to place this allocation. In the above example, allocations created for the job `webapp` will have the values
  `a1`, `a2` and `a4` set.
- `PreemptedByAllocID` - This field is set on allocations that were preempted by the scheduler. It contains the allocation ID of the allocation
  that preempted it. In the above example, allocations `a1`, `a2` and `a4` will have this field set to the ID of the allocation from the job `webapp`.

## Integration with Norca plan

`norca plan` allows operators to dry run the scheduler. If the scheduler determines that
preemption is necessary to place the job, it shows additional information in the CLI output for
`norca plan` as seen below.

```shell
$ norca plan example.norca.hcl

+ Job: "test"
+ Task Group: "test" (1 create)
  + Task: "test" (forces create)

Scheduler dry-run:
- All tasks successfully allocated.

Preemptions:

Alloc ID                              Job ID    Task Group
ddef9521                              my-batch   analytics
ae59fe45                              my-batch   analytics
```

> [!NOTE]
> Note that, the allocations shown in the `norca plan` output above
> **are not guaranteed to be the same ones picked when running the job later.**
> They provide the operator a sample of the type of allocations that could be preempted.

[omega]: https://research.google.com/pubs/pub41684.html
[borg]: https://research.google.com/pubs/pub43438.html
