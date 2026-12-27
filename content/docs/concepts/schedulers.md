---
title: "Schedulers"
description: "Learn about Norca's various schedulers."
upstream:
  path: "website/content/docs/schedulers.mdx"
---

Norca has four scheduler types that can be used when creating your job:
`service`, `batch`, `system` and `sysbatch`. Here we will describe the differences
between each of these schedulers.

## Service

The `service` scheduler is designed for scheduling long lived services that
should never go down. As such, the `service` scheduler ranks a large portion
of the nodes that meet the job's constraints and selects the optimal node to
place a task group on. The `service` scheduler uses a best fit scoring algorithm
influenced by Google's work on [Borg]. Ranking this larger set of candidate
nodes increases scheduling time but provides greater guarantees about the
optimality of a job placement, which given the service workload is highly
desirable.

**Service jobs are intended to run until explicitly stopped by an operator.** If a
service task exits it is considered a failure and handled according to the job's
[restart] and [reschedule] blocks.

## Batch

Batch jobs are much less sensitive to short term performance fluctuations and
are short lived, finishing in a few minutes to a few days. Although the `batch`
scheduler is very similar to the `service` scheduler, it makes certain
optimizations for the batch workload. The main distinction is that after finding
the set of nodes that meet the job's constraints it uses the power of two
choices described in Berkeley's [Sparrow] scheduler to limit the number of nodes
that are ranked.

**Batch jobs are intended to run until they exit successfully.** Batch tasks that
exit with an error are handled according to the job's [restart] and [reschedule]
blocks.

**Norca runs the work of each instance at least once.** Each index of a task group
([`NORCA_ALLOC_INDEX`](/docs/runtime/environment)) is a piece of work of its own.

- The work is done when the allocation is complete and its main tasks, or the leader task,
  ended with exit code 0 by themselves.
- An instance that is stopped before that, because its node is drained or down or because it
  is preempted, runs again from the start. **So a batch task should be able to run twice.** For
  work that must not, see
  [`interrupted = "fail"`](/docs/job-specification/reschedule#work-that-must-not-run-twice).
- A task that ends with exit code 0 after its kill signal was stopped: its work is not done.
  With [`kill_exit_done`](/docs/job-specification/task#kill_exit_done) it is.
- **Work that is done stays done.** When an allocation ended its work just before it was
  stopped, preempted or lost, the servers learn it from the client afterwards. A replacement
  that was placed already is stopped.

[`norca job status`](/docs/commands/job/status) says for each group how much of its work is done, and
[`norca alloc status`](/docs/commands/alloc/status) why the work of an allocation runs again.

### A new version of a batch job

**Work that is done stays done when the new version does the same work:** when a running
allocation of the group would [go on without a restart](/docs/job-specification/update#changes-without-a-restart).
With another `count`, `priority`, `constraint` or `reschedule` block only the open work runs.

- **When the tasks change, all instances of the group run again,** also those that are done. Another
  image, command, environment or `meta` is such a change, also `meta` of the job. So are the
  `resources` of a task, and the `network` and the disk size of the group. Each group is judged for
  itself.
- **Work that failed and has no attempt left runs again in a new version,** also when only the
  `count` changed. With [`interrupted = "fail"`](/docs/job-specification/reschedule#work-that-must-not-run-twice)
  it does not.
- [`norca job run -rerun`](/docs/commands/job/run) does all work again without a change. Use it
  for example when the input of the job is new.
- [`norca job plan`](/docs/commands/job/plan) shows how many instances stay done and how many run again.
- [`norca job revert`](/docs/commands/job/revert) to a version with other tasks runs them all again, also
  when that version was done once.
- After `norca job stop`, a `norca job run` of the same file goes on with the open work.
- **The servers know what is done as long as they have the job,** also when it is stopped. After
  [`norca job stop -purge`](/docs/commands/job/stop), or when the job was garbage collected, all work
  runs. A job that is stopped or finished is collected when its last evaluation is older than
  [`job_gc_threshold`](/docs/configuration/server#job_gc_threshold), 4 hours by default.

For this the servers keep one allocation for each instance whose work is done or held, also of older
versions.

**A periodic or parameterized job starts a new job for each launch,** so each launch does all of its
work. To do the work once more, start another one:
[`norca job periodic force`](/docs/commands/job/periodic-force) for a periodic job, and
[`norca job dispatch`](/docs/commands/job/dispatch) with the same payload and `meta` for a parameterized
one. `-rerun` is refused for the parent job and for a dispatched job. A launch of a periodic job can be
registered with it, and then does its own work again.

## System

**The `system` scheduler is used to register jobs that should be run on all
clients that meet the job's constraints.** The `system` scheduler is also invoked
when clients join the cluster or transition into the ready state. This means
that all registered `system` jobs will be re-evaluated and their tasks will be
placed on the newly available nodes if the constraints are met.

This scheduler type is extremely useful for deploying and managing tasks that
should be present on every node in the cluster. Since these tasks are
managed by Norca, they can take advantage of job updating,
service discovery, and more.

The system scheduler will preempt eligible lower priority tasks running on a
node if there isn't enough capacity to place a system job.  See [preemption]
for details on how tasks that get preempted are chosen.

**System jobs are intended to run until explicitly stopped either by an operator
or [preemption].** If a system task exits it is considered a failure and handled
according to the job's [restart] block. **An allocation that failed is not moved to another
node:** it is replaced on its own one, after a wait that grows from 30 seconds to an hour. See
[an agent that must not stay down](/docs/features/system-jobs#an-agent-that-must-not-stay-down).

[System jobs](/docs/features/system-jobs) has examples, and shows which blocks work in a
`system` or `sysbatch` job, which have no effect and which are refused.

When used with node pools, system jobs run on all nodes of the pool used by the
job. The built-in node pool `all` allows placing allocations on all clients in
the cluster.

**A `system` or `sysbatch` job waits for a node that cannot take it now:** a node without
room, one that the quota of the namespace has no room for, one where a CSI volume is not
registered or is in use, or that has its largest number of volumes, and one that a [network
policy](/docs/api/network-policies) with required enforcement leaves out.

- The node counts as a failed placement with its reason for as long as that lasts, so
  [`norca job run`](/docs/commands/job/run) ends with exit code 2. The job runs on the
  other nodes.
- When the reason may be gone, the whole job is evaluated again on all its nodes: for
  example when an allocation ends on a node it waits for, or the quota has room.
- A node that a constraint refuses is left out. It is no failure when the group runs on
  another node.
- **An allocation of an older version keeps running on a node that it waits for** until the new
  one has its place. That is also so when only other old allocations of the job are in the
  way: stop the job first, or raise the quota. See
  [`update`](/docs/job-specification/update) for the rate of an update.

An allocation of a `system` job that is stopped with
[`norca alloc stop`](/docs/commands/alloc/stop) is replaced at once when its node still takes
new work.

## System Batch

**The `sysbatch` scheduler is used to register jobs that should be run to completion
on all clients that meet the job's constraints.** The `sysbatch` scheduler will
schedule jobs similarly to the `system` scheduler, but like a `batch` job once a
task exits successfully it is not restarted on that client.

This scheduler type is useful for issuing "one off" commands to be run on every
node in the cluster. Sysbatch jobs can also be created as [periodic] and [parameterized]
jobs. Since these tasks are managed by Norca, they can take advantage of service discovery,
monitoring, and more. A new version of the job replaces its allocations on all nodes at once; an
[`update`](/docs/job-specification/update) block is refused.

**Preemption is off by default for `sysbatch` jobs.** Only when the operator turns it on does the
scheduler preempt lower priority tasks on a node without enough capacity to place the job. See
[preemption].

Sysbatch jobs are intended to run until successful completion, explicitly stopped
by an operator, or evicted through [preemption]. Sysbatch tasks that exit with an
error are handled according to the job's [restart] block.

Task groups in system batch jobs may have a `count` greater than 1. **It is the number of
instances on each node**, not in the cluster: with `count = 3` each suitable node runs three.
Instances for which a node has no room yet are placed on that node when it has.

**A sysbatch job is finished when it had at least one allocation, all its allocations have
ended, and none waits for room on a node that can take it.** Its status is then `dead`.
[System jobs](/docs/features/system-jobs) shows which blocks work in such a job.

- Until then the job also runs on each node that joins the cluster, gets ready or
  eligible, or changes so that it fits.
- A job is `pending` and waits as long as no node can take any of its groups. Once one group
  ran, a group without a suitable node does not keep the job open: a
  [periodic](/docs/job-specification/periodic) job with `prohibit_overlap` starts its next
  launch.
- **A finished job does not start again:** not for a new node, and not with
  `norca job eval` or with `norca job run` of an unchanged job. Register a changed job to run
  it again on all nodes.
- An allocation that failed, was stopped, or was lost with its node is not repeated on
  that node by the same version.

[borg]: https://research.google.com/pubs/pub43438.html
[parameterized]: /docs/job-specification/parameterized/
[periodic]: /docs/job-specification/periodic/
[preemption]: /docs/concepts/scheduling/preemption/
[restart]: /docs/job-specification/restart/
[reschedule]: /docs/job-specification/reschedule/
[sparrow]: https://cs.stanford.edu/~matei/papers/2013/sosp_sparrow.pdf
