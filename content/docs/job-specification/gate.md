---
title: "gate Block"
linkTitle: "gate"
description: "The \"gate\" block holds every submitted version of a job at an approval gate: its deployment waits, with nothing placed, until an operator approves or rejects it. Norca addition."
---

**Placement:** `job -> gate`

The `gate` block (Norca) asks for an **approval gate**. The deployment of every
version of the job that is submitted starts in the `pending` status and **places
nothing** until an operator approves it with
[`norca deployment run`](/docs/commands/deployment/run) or rejects it with
[`norca deployment fail`](/docs/commands/deployment/fail). The version that runs
keeps running in the meantime.

```hcl
job "web" {
  gate {
    approval = true
  }

  group "web" {
    count = 3

    update {
      max_parallel = 1
      auto_revert  = true
    }

    # ...
  }
}
```

The gate is a hold on one deployment of one job in its region. It knows
nothing of other jobs or other regions, and only an operator's decision opens
it. There is no timeout: a deployment waits until it is decided.

## What the gate does

**One gate in one region, in front of the job:** every newly submitted version
stops until an operator approves or rejects it. The gate knows nothing about
other regions or other jobs.

- **On submit** (`norca job run`): the deployment of the new version is
  `pending` ("Deployment is waiting for approval"); no allocation of the new
  version starts; the previous version keeps running untouched; the CLI prints
  the deployment ID and the command that approves it, and returns.
  [More](#submitting-a-version)
- **Approve** (`norca deployment run <id>`): the deployment becomes `running`
  and from then on is an ordinary deployment (canaries, `auto_revert`, health
  checks, `progress_deadline`); who (the token accessor, or the workload
  identity) and when are recorded. An approved version stays approved.
  [More](#approving)
- **Reject** (`norca deployment fail <id>`): `failed`, "Deployment rejected";
  the job returns to the latest stable version, else to the previous one,
  never to a version that was never approved; a rejected first version stops
  the job, and so does a rejection right after a stopped version.
  [More](#rejecting)
- **While it waits:** `pause`, `resume` and `promote` are refused (`resume`
  never opens the gate); `progress_deadline` does not run; scaling is refused
  and the autoscaler waits; a lost allocation is replaced, and a draining node
  is left, with the version the allocation ran; a newer submission replaces the
  waiting version (its deployment is cancelled, and the new version gets its
  own pending deployment). [More](#while-the-deployment-waits)
- **Not held:** `auto_revert`, `norca job revert` (to any version, also one
  never approved), a Rigger rollback or a deployer heal (any submission whose
  spec equals a stable version that was never gated or was approved),
  `norca job scale` and the autoscaler, and a version that changes no
  allocation (count 0 with nothing running), though a scale up of it waits.
  [More](#what-is-not-gated)
- **Turning it off:** the version that removes the `gate` block waits too, so it
  must be able to wait; only the versions after it are not gated.
  [More](#turning-the-gate-off)
- **Who decides:** `submit-job` in the namespace; the submitter may approve
  their own version: it is an operator's hold, not a separation of duties.
  [More](#who-decides)
- **Where it is allowed:** a `service` job whose every task group has an
  `update` strategy, since only such a job creates the deployment a version
  waits at. `gate {}` and `approval = false` are no gate and fit any job.
  [More](#gate-requirements)
- **Requiring it:** an admission policy, for example for a `prod` namespace:
  `job.Type != 'service' || (job.Gate != null && job.Gate.Approval)`.
  [More](#requiring-a-gate)

## `gate` Requirements

**A gated version must be able to wait:** it is accepted only in a `service`
job **whose every task group has an update strategy** (`max_parallel` above 0,
which is the default of a service job without an `update` block), so that the
version creates the deployment it waits at. It is refused, with the reason, in a
`batch`, `sysbatch` or `system` job, and in a service job with a task group that
sets `max_parallel = 0`
(`gate: task group "web" has no update strategy with max_parallel above 0, so its changes would not wait for approval`).

The rule holds for **every gated version**: one whose file has
`gate { approval = true }`, and also one submitted while the job's current
version has it, such as [the version that removes the gate](#turning-the-gate-off),
which is refused with `400` (`this version of job "web" waits for approval, as the
job or its current version has gate { approval = true }; every task group needs
an update strategy ...`). `norca job plan` refuses such a version the same
way.

**`gate {}` and `approval = false` are no gate** and are accepted in any job.

## `gate` Parameters

- `approval` `(bool: false)` - Holds the deployment of every submitted version of
  the job until an operator approves or rejects it. It is the block's only
  setting.

## Submitting a version

1. **`norca job run` registers the version** as for any job. When the version
   would place, update **or stop** allocations, the scheduler creates its
   deployment in `pending`, with the description
   `Deployment is waiting for approval`, and places, stops and updates nothing
   for this version. **The previous version keeps running untouched.** So a
   change to a lower count, also to `count = 0`, waits too, and nothing is
   stopped before the approval.
2. **`norca job run` returns once the deployment waits:** the monitor ends with
   the deployment ID and the commands that decide it, with exit code 0.
   `norca job run -detach` prints a hint when the server answers that the
   version is gated.
   [`norca job plan`](/docs/commands/job/plan) says beforehand that the version
   would wait.
3. **A newer version submitted while the deployment waits replaces it:** the
   waiting deployment is cancelled (it was never approved), and the new version
   gets a deployment of its own that waits.

```shell
$ norca job run web.norca.hcl
==> 2026-12-05T10:02:10+01:00: Monitoring evaluation "c41d8e02"
    2026-12-05T10:02:10+01:00: Evaluation triggered by job "web"
    2026-12-05T10:02:11+01:00: Evaluation within deployment: "3f2a91c4"
    2026-12-05T10:02:11+01:00: Evaluation status changed: "pending" -> "complete"
==> 2026-12-05T10:02:11+01:00: Evaluation "c41d8e02" finished with status "complete"
==> 2026-12-05T10:02:11+01:00: Monitoring deployment "3f2a91c4"
  Deployment "3f2a91c4" waits for approval since 2026-12-05T10:02:10+01:00.
  Approve it with "norca deployment run 3f2a91c4" or reject it with "norca deployment fail 3f2a91c4".

    2026-12-05T10:02:11+01:00
    ID            = 3f2a91c4
    Job ID        = web
    Job Version   = 4
    Status        = pending
    Description   = Deployment is waiting for approval
    Approval Gate = waiting since 2026-12-05T10:02:10+01:00
```

**A version that changes no allocation holds nothing**, for example one whose
task groups all have `count = 0` while nothing of the job runs: it becomes the
job's current version once its first evaluation ran. It keeps its mark, as only
an approval clears it. Scaling it is allowed, and the scaled version keeps the
mark: **a scale up from 0 waits for approval** like a submitted version, with a
pending deployment of its own.

## Approving

```shell
norca deployment run 3f2a91c4
```

[`norca deployment run`](/docs/commands/deployment/run) (or the **Approve**
button of the deployment in the [web UI](/docs/features/web-ui), or
[`POST /v1/deployment/run/:deployment_id`](/docs/api/deployments#run-deployment))
opens the gate. In one write the deployment moves from `pending` to `running`,
the decision is recorded in its gate, and an evaluation is created. **From then
on it is an ordinary deployment:** canaries, `auto_promote`, `auto_revert`,
health checks and `progress_deadline` work as for any job.

- **On a deployment that already runs after its approval** the command does
  nothing (`Deployment "..." was approved before and runs`).
- **An approved version stays approved.** The approval clears the mark of the
  version (`Gated`), so scaling its groups to zero and back, or the garbage
  collection of its deployment, does not gate it again.
- **On a deployment without a gate, or one that has finished,** it is refused.

## Rejecting

```shell
norca deployment fail 3f2a91c4
```

[`norca deployment fail`](/docs/commands/deployment/fail) on a deployment that
waits (or the **Reject** button in the web UI) rejects it: the deployment
becomes `failed` with the description `Deployment rejected`, and the decision is
recorded in its gate. In the same write **the job returns to the version that
ran before**, registered again as a new version the way an automatic revert
does it:

- the latest stable version older than the rejected one;
- else the version right before it;
- a version that was never approved (it still carries the mark) is skipped;
- **a rejected first version** has nothing to return to: nothing of it was
  placed, and the job is stopped;
- **when the version right before the rejected one is a stopped version**, the
  job stays stopped.

The job returns only while it is still at the rejected version: a version
registered in the meantime stays.

The version the job returns to is not gated. The command prints
`Deployment "..." rejected. The job returned to version <n>.` For a job with
[ACL policies bound to it](/docs/concepts/workload-identity#changing-a-job-with-associated-policies),
rejecting needs a token that holds them, as failing any of its deployments does.

## While the deployment waits

- **The previous version keeps running.** Nothing of the waiting version is
  placed.
- **`norca deployment pause`, `resume` and `promote` are refused**
  (`deployment "..." waits for approval: approve it with "norca deployment run" or reject it with "norca deployment fail"`).
  In particular `resume` does not open the gate.
- **`progress_deadline` does not run** before the approval.
- **Scaling is refused** while the deployment waits, as during any active
  deployment, and also a scale up that a policy allows during deployments:
  `job scaling blocked due to active deployment: the deployment waits for approval`.
  Right after the submission, before the first evaluation of the version ran,
  it is refused with `... the job version waits for approval`.
  The [built-in autoscaler](/docs/features/autoscaler) holds the group with the
  reason `gate` ("the deployment waits for approval") while the deployment
  waits.
- **A lost or failed allocation is replaced with the job version it ran**, not
  with the waiting one, and outside the deployment. **The allocations on a
  draining node migrate** the same way, with the version they run.
- **The previous version keeps its count and its groups,** also a count that was set by
  scaling, and also a group that the waiting version removes: what is lost, fails or
  migrates there is replaced up to that count. Nothing starts again that was stopped,
  removed or scaled down before, unless the count was raised again since.
- **A leader change loses nothing:** the gate is part of the deployment in the
  state of the region, and the new leader leaves the deployment waiting until an
  operator decides.
- **It is visible:** `norca job status` and `norca deployment status` show an
  `Approval Gate` row (waiting since when, or the decision with `Decided By` and
  `Decided At`), `norca deployment status -monitor` ends at a deployment that
  waits, and the web UI shows the deployment as "waiting for approval" with
  Approve and Reject.

## What is not gated

The gate holds **versions that are submitted**. The server marks such a version
when it registers it (`Gated` of the job version), and only a marked version gets
a deployment that waits. The `gate` block in the spec alone decides nothing, so
these versions are not held, although their spec may have the block:

- **The deployment of an [`auto_revert`](/docs/job-specification/update#auto_revert)**
  that brings back the last stable version: a failing job does not wait for an
  operator. It never goes to a version that was never approved.
- **[`norca job revert`](/docs/commands/job/revert), to any version:** the
  command is itself the operator's decision. **This includes a version that was
  never approved**, for example one that was rejected: the revert rolls it out
  at once, without a gate.
- **A submitted spec that equals a stable version of the job that was never
  gated or was approved:** `norca rigger release rollback`, the restore of a failed
  atomic release operation and the heal of the deployer's GitOps controller each
  bring back a version that already ran. **A version that was never approved,
  for example one that was rejected, is gated again** when its spec is submitted
  again. A version that still waits can't be marked stable by hand
  ([`POST /v1/job/:job_id/stable`](/docs/api/jobs#set-job-stability)):
  it becomes stable when its deployment succeeds.
- **Scaling** with `norca job scale` or by the autoscaler: it is not a new
  version of the job (see
  [scaling and the versions of a job](/docs/features/autoscaler#scaling-and-the-versions-of-a-job)).
  While a deployment waits, scaling is refused (above). **An approved version
  stays approved:** scaling it to zero and back does not gate it again. Only a
  version that is still marked, such as one that [held nothing](#submitting-a-version)
  at `count = 0`, waits again when it is scaled up.

## Turning the gate off

A version is gated when the submitted job **or the job's current version** has
`gate { approval = true }`. So **the version that removes the block waits for
approval too**, and only the versions after it are not gated. Nobody can skip the
gate by submitting the job without it.

That version must be able to wait, like any gated version: every task group
needs an update strategy (see the [requirements](#gate-requirements)).
`norca job run` (also with `-detach`), `norca job plan` and `norca job status`
show that it waits.

## Who decides

Approving and rejecting need **`submit-job`** in the namespace of the job (the
CLI reads the deployment with `read-job` too), the same capability that submits
it. **The gate is an operator's hold, not a separation of duties:** whoever may
submit a version may also approve it. Every decision records the accessor ID of
the token that made it (`DecidedBy`; `alloc:<allocation ID>` for a request made
with a [workload identity](/docs/concepts/workload-identity); empty when ACLs are
disabled) and its time (`DecidedAt`).

## Events

Opening and rejecting a gate are state changes of the deployment, so they are
published on the `Deployment` topic of the [event stream](/docs/api/events) like
every other change of it. The `Deployment` of each event carries its `Gate`:
`WaitingSince` while it waits, and the `Decision` (`approved` or `rejected`),
`DecidedBy` and `DecidedAt` in the `DeploymentStatusUpdate` event of the
decision.

## Releases and GitOps

- **A [Rigger release](/docs/rigger/releases#jobs-with-an-approval-gate)**
  operation ends at the gate: the release is `deployed`, with the `Ready`
  condition `Unknown` and the reason `AwaitingApproval`. A module with a gated
  job and a post-install or post-upgrade hook is refused.
- **A [GitOps binding](/docs/gitops/status-and-lifecycle#awaiting-approval)**
  whose apply ends at a gate is in the phase `AwaitingApproval`, and `InSync`
  once the deployments succeed.
- **A selective [backup restore](/docs/features/backup-restore)** of a gated
  job into a cluster that does not have it registers it as a gated first
  version: nothing of it runs until its deployment is approved, job by job.
  **A full restore and `restore-bootstrap`** bring back the state as it was: an
  approved version stays approved with the same allocations, and a version that
  waited still waits, with the same deployment.

## Requiring a gate

There is no setting that forces a gate; an
[admission policy](/docs/features/admission-control) does. This one refuses
every service job of the `prod` namespace without
`gate { approval = true }`:

```hcl {filename="require-gate.hcl"}
name        = "prod-require-gate"
description = "Every service job of prod waits for an operator's approval"
action      = "deny"

match {
  namespaces = ["prod"]
}

rule {
  expression = "job.Type != 'service' || (job.Gate != null && job.Gate.Approval)"
  message    = "Service jobs of the prod namespace need gate { approval = true }."
}
```

```shell
norca admission-policy apply require-gate.hcl
```

The rule leaves batch and system jobs alone: they can't have a gate, and the
short form `job.Gate != null && job.Gate.Approval` would refuse every one of
them in the namespace. As a service job without a gate is refused, the version
that would remove the gate is refused too.

## A job in several regions

**A job runs in one region, and so does its gate.** The `multiregion` block of
earlier builds is removed: a job file that still has it fails to parse with the
error `Unsupported block type`. What differed between the regions becomes
**job-file [variables](/docs/job-specification/hcl2/variables)**, and the job is
submitted to each region on its own.

Before (no longer accepted):

```hcl
job "web" {
  type = "service"

  multiregion {
    strategy {
      max_parallel = 1
      on_failure   = "fail_all"
    }
    region "eu-1" {
      count       = 3
      datacenters = ["eu-1a", "eu-1b"]
    }
    region "eu-2" {
      count       = 2
      datacenters = ["eu-2a"]
    }
  }

  update {
    max_parallel = 1
    auto_revert  = true
  }

  group "web" {
    count = 0
    # ...
  }
}
```

After:

```hcl
variable "region"      { type = string }
variable "datacenters" { type = list(string) }
variable "count"       { type = number }

job "web" {
  type        = "service"
  region      = var.region
  datacenters = var.datacenters

  gate {
    approval = true
  }

  update {
    max_parallel = 1
    auto_revert  = true
  }

  group "web" {
    count = var.count
    # ...
  }
}
```

Every region is its own cluster, so each job is run through an address of its region:

```shell
NORCA_ADDR=https://eu-1.example.com:4646 norca job run -var region=eu-1 -var 'datacenters=["eu-1a","eu-1b"]' -var count=3 web.hcl
NORCA_ADDR=https://eu-2.example.com:4646 norca job run -var region=eu-2 -var 'datacenters=["eu-2a"]'         -var count=2 web.hcl
```

- **The two jobs are independent.** Norca keeps no link between them: no
  shared order, no combined status.
- **Each has its own deployment**, and with the `gate` block each waits for its
  own approval in its own region: `norca deployment run <deployment id>` through
  an address of that region.
- **A value of a list type is given as an HCL expression** on the command line
  (`'datacenters=["eu-1a","eu-1b"]'`); a `string` or `number` value as it is.
