---
title: "Controllers"
linkTitle: "Controllers"
weight: 2
description: "Writing controllers with the Norca Go controller SDK, running them as jobs with workload identity, and scaffolding a project with norca operator init."
---

A controller watches the objects of a kind and reconciles them: it compares the
spec with the world, creates or changes what is missing, and writes the result
to the status. Any program that uses the [objects HTTP API](/docs/api/objects)
can be a controller. For Go, Norca ships a controller SDK that implements the
watch, queue, retry and leader election parts, so an operator only writes the
`Reconcile` function.

## The Go controller SDK

The SDK is the Go module in the `norca/controller` directory of the
[Norca repository](https://github.com/bacanoo-io/norca) (module path
`github.com/bacanoo-io/norca/norca/controller`, MPL-2.0). It depends only on the API
module (`norca/api`), never on the server code. It is not published as a
separate module: projects use `replace` directives to a Norca checkout
(`rigger operator init -sdk` writes them).

| Building block | Purpose |
| --- | --- |
| `Informer` | Lists the objects of a kind, follows the `CustomObject` event topic and keeps a local cache; lists again when the server answers `410 Gone`. |
| `Queue` | Deduplicating work queue with per-key exponential backoff and an overall rate limit. A key is never reconciled by two workers at once. |
| `Controller` | Runs the `Reconciler` for the keys the informer, the owned jobs watch and extra `Source`s put on the queue, with periodic resynchronization. |
| `LeaderElector` | Leader election over a lease Variable written with check-and-set. `Leading` (also on `Controller`) is the [fence](#fencing-side-effects) of a side effect that no check-and-set protects. |
| `Objects` | Reads and writes objects: spec, status (with check-and-set retries), finalizers, event log. |
| `EventRecorder` | Writes the object event log and drops repetitions. |
| `CommonStatus`, `Condition` | Status conventions: `observedGeneration` and the `Ready`, `Progressing`, `Degraded` conditions. |
| Owner helpers | `SetOwner`, `ListOwnedJobs`, `AdoptJobs`, `SetObjectOwner`, `SetManagedBy`, `PreserveScaledCounts`. |
| `Backend` | The calls to the servers (`controller.NewBackend` over an API client): Variables, objects, events and jobs. `RegisterJob` registers a job unconditionally; `EnforceRegisterJob(ctx, job, modifyIndex)` registers it only while the stored job's `JobModifyIndex` is `modifyIndex` (`0`: the job must not exist) and otherwise returns an error wrapping `ErrConflict`. |
| `controller/webhook` | Serves the [type-bound webhooks](/docs/features/operator-framework/ecosystem#type-bound-webhooks) of a kind. A client has 10 seconds for the headers of a request and 2 minutes for all of it. |
| `controller/envtest` | Starts a real dev agent from the `norca` binary for tests. |
| `controller/fake` | In-memory backend for unit tests without an agent. |

### Storage

`Options.Storage` selects where the objects live:

- `controller.StorageNative`: native objects of a kind registered with
  `norca object-kind apply`. This is the normal mode and the one this section
  describes.
- `controller.StorageVariables` (the default value of the field): the prototype
  storage, Variables under `crd/<path group>/<Kind>/<name>` with `spec`
  and `status` items. The path group is the group with its dashes doubled and
  its dots replaced with dashes (`db.example.com` is `db-example-com`,
  `my-db.example.com` is `my--db-example-com`), so distinct groups never share
  a path. It has no schema, finalizers, owners or event log; the
  controller records a hash of the spec instead of a generation. Reconcilers
  see the same `Object` type with both storages. `SetOwner` writes the same
  job meta with both, and registering a job with it
  [takes a right on the owner](/docs/features/operator-framework/lifecycle#owners-and-garbage-collection):
  with this storage the token of the controller needs an
  `object "<group>/<Kind>"` rule with `manage-finalizers` (or `write`) in the
  namespace of the Variable, although no such kind is registered.

### The reconcile function

```go
type Reconciler interface {
	Reconcile(ctx context.Context, key ObjectKey) (requeueAfter time.Duration, err error)
}
```

A non-nil error retries the key with backoff; a positive `requeueAfter`
reconciles it again after the delay (for example to poll an external system).
**The object may no longer exist when `Reconcile` runs, so it reads the current
state from the cache instead of relying on what triggered it.** A simplified
version of the LoadBalancer reconciler (`ensure` and `cleanup` stand for the
provider calls of the sample):

```go
func (r *reconciler) Reconcile(ctx context.Context, key controller.ObjectKey) (time.Duration, error) {
	obj, ok := r.ctrl.Get(key)
	if !ok {
		return 0, r.cleanup(ctx, key) // gone: remove what it owned
	}
	if obj.Deleting() {
		if !obj.HasFinalizer(Finalizer) {
			return 0, nil
		}
		if err := r.cleanup(ctx, key); err != nil {
			r.ctrl.Recorder().Event(ctx, key, controller.EventTypeWarning, "CleanupFailed", err.Error())
			return 0, err
		}
		_, err := r.ctrl.Objects().RemoveFinalizer(ctx, obj, Finalizer)
		return 0, err
	}
	if !obj.HasFinalizer(Finalizer) {
		next, err := r.ctrl.Objects().AddFinalizer(ctx, obj, Finalizer)
		if err != nil {
			return 0, err
		}
		obj = next
	}

	var status Status // embeds controller.CommonStatus
	_ = obj.DecodeStatus(&status)
	status.Observe(obj) // observedGeneration = generation

	var spec Spec
	if err := obj.DecodeSpec(&spec); err != nil {
		return 0, err
	}
	res, err := r.ensure(ctx, obj, spec) // create or update the proxy job
	if err != nil {
		return 0, err
	}
	status.Addresses = res.Addresses
	status.SetCondition(controller.Condition{
		Type: controller.ConditionReady, Status: controller.ConditionTrue, Reason: "Ready",
	}, time.Now())

	_, err = r.ctrl.Objects().UpdateStatus(ctx, obj, status)
	return time.Minute, err
}
```

### Starting a controller

```go
client, err := controller.NewAPIClient() // NORCA_ADDR, NORCA_TOKEN; unix:// sockets allowed
if err != nil {
	return err
}
rec := &reconciler{}
ctrl, err := controller.New(controller.NewBackend(client), rec, controller.Options{
	Name:      "loadbalancer",
	Kind:      controller.Kind{Group: "norca.io", Kind: "LoadBalancer"},
	Storage:   controller.StorageNative,
	Namespace: "default", // "*" for every namespace the token can access
	Workers:   2,
	OwnsJobs:  true,      // reconcile the owner when its jobs or allocations change
	LeaderElection: &controller.LeaderElectionConfig{
		Namespace:       "default",
		ReleaseOnCancel: true,
	},
	Metrics: controller.NewTextMetrics(),
})
if err != nil {
	return err
}
rec.ctrl = ctrl
return ctrl.Run(ctx)
```

| Option | Default | Description |
| --- | --- | --- |
| `Name` | required | Used in logs, metrics and the default lease path. |
| `Kind` | required | `controller.Kind{Group, Kind}`. |
| `Storage` | Variables | `controller.StorageNative` for native objects. |
| `Namespace` | `default` | Namespace to watch; `*` for all. |
| `Workers` | `1` | Concurrent reconciles. |
| `ResyncPeriod` | 10 minutes | Reconciles every object and lists again periodically; negative disables it. |
| `WatchMode` | stream with fallback | Event stream, blocking queries, or the stream with fallback to blocking queries. |
| `OwnsJobs` | `false` | Watches the jobs owned by the objects and maps their changes back to the owner. It falls back to blocking queries as well when the token may not read the event stream. Jobs whose owner was deleted while no controller ran are found at the start. |
| `Sources` | none | Extra change sources, for example an `EventSource` on another topic. |
| `Predicate` | `SpecChanged` | Filters object updates; status-only changes (the controller's own writes) are skipped. `AnyChange` reconciles every update. |
| `LeaderElection` | none | Runs reconciles only on the elected leader; the informer runs on every candidate, so a new leader starts with a warm cache. |
| `RateLimiter`, `Metrics`, `Logger` | defaults | Retry backoff, metrics sink, `slog` logger. |

**The numbers in `Spec` and `Status` of an `api.CustomObject` are `json.Number`**,
so that integers up to 64 bits keep all their digits. Decoding into a struct
with `DecodeSpec` needs nothing special.

A request of the SDK that is not answered within 2 minutes ends with an error
and is tried again; a blocking query has about 5 minutes more.

### Leader election

Controllers usually run as a job with `count = 2`, and only the elected leader
reconciles. The lease is a Variable at `controller-lease/<controller name>`
(configurable with `LeaderElectionConfig.Path`) written with check-and-set. The
leader renews it every 4 seconds; candidates take over a lease that has not
changed for 20 seconds, measured with their own clock, so clock skew does not
matter. A leader that has not renewed it for 15 seconds, counted from the start
of its last successful renewal, stops leading (the renew deadline, 5 seconds
before another candidate may take the lease). `ReleaseOnCancel` releases the
lease on shutdown so the other instance takes over at once. The three times are
`LeaseDuration`, `RenewDeadline` and `RetryPeriod` of `LeaderElectionConfig`.

What happens when the leader is in trouble (checked in the lab with the node
scaling operator):

- **The identity of a candidate is its allocation ID** (`NORCA_ALLOC_ID`). A
  leader whose task crashes and is restarted in the same allocation takes its
  own lease back at once: there is no handover to the other instance, and none
  is needed.
- **A leader that stops without exiting** (a long pause, a frozen VM, a
  partition) stops renewing; the other instance takes the lease 20 seconds after
  the last renewal and goes on from the state in the cluster. When the old
  leader comes back it reads the lease, sees another holder and does not lead
  again; only one instance reconciles. A reconcile that was already running
  when it stopped can go on, though: its calls outside the servers are
  guarded by [`Leading`](#fencing-side-effects).
- **A lease write answered after the renew deadline does not make the
  candidate the leader.** The other candidates count the 20 seconds from a
  moment soon after the write started, so a candidate whose write took 15
  seconds or more to be answered tries again after the retry period instead
  of leading. The lease names it then: the next attempt renews it if nobody
  wrote it since, and otherwise another candidate takes it over, as after
  any leader that stopped renewing.
- **Which instance leads:** the item `holder` of the lease Variable is the
  allocation ID of the leader
  (`norca var get -namespace <ns> controller-lease/<controller name>`), and
  `norca_controller_leader` is `1` on the leader and `0` on the others.

### Fencing side effects

A write to the servers that carries a check-and-set index fails by itself
when another leader wrote in between. **A call outside the servers has no
such check**: a cloud API that creates a machine, a DNS service that changes
a zone, a certificate authority. A leader that was paused, or whose
goroutines were starved, notices late that its term ended, and a reconcile
of that term could still make the call after the lease passed to another
instance. `Controller.Leading(ctx)` is the fence for it: call it with the
context of the reconcile right before the side effect, and make the side
effect only if it returns `nil`.

```go
if err := r.ctrl.Leading(ctx); err != nil {
	return 0, err // wraps controller.ErrNotLeader
}
_, err := r.cloud.CreateMachine(ctx, req)
```

- **What it checks:** the controller leads, the context is not done (the
  context of a reconcile ends with its term), and less than the renew
  deadline less a tenth of it has passed since the start of the last
  successful renewal: 13.5 seconds with the defaults. It reads the clock
  itself, so it refuses also while the renewal loop has not yet noticed the
  deadline. Otherwise it returns an error wrapping `controller.ErrNotLeader`.
- **The margin** (`RenewDeadline/10`) is for the time between the check and
  the moment the call leaves the process. A call allowed at the last moment
  still has `LeaseDuration - RenewDeadline` (5 seconds with the defaults) to
  arrive before another candidate can lead.
- **What it does not bound:** a call that takes longer than that to arrive,
  and a pause of the process after the check. Make the side effects
  idempotent as well (a request ID the other system keeps, for example), so
  that a call that still arrives late does no harm.
- **A reconcile that returns an error wrapping `ErrNotLeader` is not a
  failure:** the controller logs it at info level, counts it as `requeue` in
  `norca_controller_reconcile_total`, and tries the object again with
  backoff while it leads.
- **Without leader election** `Leading` returns `nil`.

`LeaderElector.Leading(ctx)` is the same check for a program that runs a
`LeaderElector` without a `Controller`; there, `ctx` is the context the
elector passed to the function that runs while it leads, or one derived
from it.

### Reporting values for scaling

A controller often knows what the allocations of a group cannot report: the
length of a shared queue, the lag of a consumer group. `ReportMetrics` hands
such values to the servers, and the scaling policy of the group reads them as
[`reported.<name>`](/docs/features/autoscaler#values-reported-by-an-operator).
**The controller reports, the policy decides the count.**

```go
err := r.ctrl.ReportMetrics(ctx,
	controller.MetricsTarget{Namespace: "prod", Job: "orders", Group: "worker"},
	map[string]float64{"queue_depth": depth},
	controller.WithTTL(time.Minute))
if controller.IsThrottled(err) {
	// A target takes one report per second: report again on the next pass.
}
```

- **The token** needs the `submit-metrics` capability in the namespace of the
  target, or `write`. A controller that runs as a job gets it from a policy bound
  to the job; `scale-job` is not enough, and a token without `submit-metrics`
  gets a `403` error.
- **`WithTTL`** sets how long the values stay current; without it the policy
  that reads them decides (three evaluation intervals). A time to live above the
  `reported_ttl_max` of the servers is refused with `400`.
- **A value must be a finite number.** A `NaN` or an infinity given to
  `ReportMetrics` is an error and is not sent. A reporter that writes the JSON
  itself and sends a `null` (what many encoders write for a `NaN`) gets a `400`;
  the `null` is never taken for 0.
- **A report that returned no error was published, not stored:** the bus can
  still lose it (see [a report that is lost](/docs/api/reported-metrics#a-report-that-is-lost)),
  and the next report makes up for it. A `503` error means the report was not
  published, or that the servers cannot tell; report again on the next pass.
- **A throttled report** returns an error that wraps `controller.ErrThrottled`
  (the servers answered `429`: the target was reported a moment ago, or the
  caller is over its budget of 50 reports per second per server). Report again on
  the next pass; the value that is current in the meantime is the last one.
- **A target is a task group or a custom object.** The limits and the status
  codes are in the [API](/docs/api/reported-metrics).
- **In tests,** the in-memory backend of `controller/fake` records the reports
  (`Reports()`), and `FailNext("ReportMetrics", err)` makes the next one fail
  with `err`.

#### A custom object as the target

`MetricsTarget.Object` is an `*ObjectRef`, the kind and the name of a custom
object. It replaces `Job` and `Group`; **giving both is an error:**
`ReportMetrics` returns it without sending anything, and `ReportMetricsShare`
does the same. A policy that scales the object reads the values as
`reported.<name>`:

```go
err := r.ctrl.ReportMetrics(ctx,
	controller.MetricsTarget{
		Namespace: "prod",
		Object: &controller.ObjectRef{
			Kind: controller.Kind{Group: "db.example.com", Kind: "PostgresCluster"},
			Name: "billing",
		},
	},
	map[string]float64{"replication_lag_seconds": lag})
```

- **The token** needs `submit-metrics` in the namespace **and `read` on the
  kind** (in the namespace `*` for a cluster-scoped kind, whose `Namespace` is
  ignored). Without `read` the report is refused with `403`, before the servers
  say whether the object exists; a missing object is `404`.
- **The kind of a release** is refused with `400`.
- The error of a throttled report names the target, as
  `metrics prod/db.example.com/PostgresCluster/billing`.

#### A backlog shared by regions

A backlog that several regions share is split by the operator, which runs in
every region and reports **its own region's share to its own region only.**
`BacklogShare` computes the share, and `ReportMetricsShare` reports it:

```go
weights := map[string]float64{"eu": 3, "us": 1} // the operator's own configuration

// 1000 items, the share of this operator's region "eu": 750.
share, err := controller.BacklogShare(1000, weights, "eu")

// Or in one call: every value is a total, and each is multiplied by the share.
err = r.ctrl.ReportMetricsShare(ctx, target,
	map[string]float64{"queue_depth": 1000}, weights, "eu",
	controller.WithTTL(time.Minute))
```

- **`BacklogShare(total, weights, region)`** returns `total` times the weight of
  `region` over the sum of the weights. **It validates every weight:** the total
  and each weight must be finite and not negative, and the weight of `region`
  must exist and be above 0. A region outside the share, or with weight 0, gets
  an error and **not a zero**, so a configuration mistake is not read as an
  empty queue. The errors name the region.
- **`ReportMetricsShare(ctx, target, values, weights, region, opts...)`** checks
  the weights and the region once, then makes one `ReportMetrics` call, through
  the client of the controller. **The report goes to the region of that client;
  the helper routes nowhere else.** It reports nothing and returns the error when
  the region has no share, and wraps a failed report with `%w`, so
  `IsThrottled` still works.
- **Each region scales within its own bounds** (the `min` and `max` of the job of
  that region). A region whose operator is silent has no data and holds its
  count; no other region takes over its share. See
  [regions](/docs/features/autoscaler#regions).

### Metrics

`controller.NewTextMetrics()` serves Prometheus text metrics (for example on
`/metrics`): `norca_controller_reconcile_total` (by `result`, including
`throttled`), `norca_controller_reconcile_seconds`,
`norca_controller_queue_depth`, `norca_controller_resync_total`,
`norca_controller_events_total` and `norca_controller_leader`.

## Running a controller as a job

A controller runs as an ordinary Norca job. It reaches the API on the task API
socket with its workload identity, so it needs no static token:

```hcl {filename="loadbalancer.norca.hcl"}
job "loadbalancer-controller" {
  group "controller" {
    count = 2

    task "controller" {
      driver = "exec"

      config {
        command = "/usr/local/bin/norca-loadbalancer"
        args    = ["controller", "-objects", "native", "-namespace", "default"]
      }

      identity {
        env = true
      }

      env {
        NORCA_ADDR = "unix://${NORCA_SECRETS_DIR}/api.sock"
      }
    }
  }
}
```

Bind an ACL policy to the job, so the workload identity gets the capabilities
it needs: the object capabilities for its kind, job permissions for the jobs it
creates, and Variables access for the leases:

```hcl {filename="loadbalancer-policy.hcl"}
namespace "default" {
  capabilities = ["list-jobs", "read-job", "submit-job"]

  variables {
    path "controller-lease/loadbalancer*" {
      capabilities = ["list", "read", "write"]
    }
    path "nomad/jobs/lb-*" {
      capabilities = ["list", "read", "write", "destroy"]
    }
  }

  object "norca.io/LoadBalancer" {
    capabilities = ["read", "write", "write-status", "write-events", "manage-finalizers"]
  }
}

# The nodes of the instances: an instance on a node marked as leaving is not
# a target, and node events reconcile the load balancers.
node {
  policy = "read"
}
```

```shell
$ norca acl policy apply -namespace default -job loadbalancer-controller \
    loadbalancer-controller loadbalancer-policy.hcl
```

> [!NOTE]
> The event stream accepts only ACL tokens, not workload identities. With ACLs
> enabled, a controller that runs with its workload identity falls back to
> blocking queries, which work the same way but with more requests. To use the
> event stream, give the controller an ACL token of the same policy.

The [operator module](/docs/features/operator-framework/ecosystem#operator-modules)
of an operator installs the kind, this policy and the job together.

## Where to run a controller

A controller keeps something else running: jobs, load balancers, databases,
and, for an operator that scales nodes, the nodes themselves. It has to be
there when the thing it keeps is gone or changing, so **it must not depend on it.**
These rules hold for every controller and for the provider applications it
calls:

- **Run it on nodes that nothing scales or drains for its sake.** Put the job in
  a node pool whose nodes are added by hand or by the deployer, not by a node
  scaling operator and not by an autoscaler policy. If the pool is shared,
  keep the job off scaled nodes with a constraint on the marker of the node
  scaling operator, `${meta.norca.instance}` `is_not_set`. A controller on a node that its own
  operator removes would delete itself.
- **Keep two instances on different nodes.** Use `count = 2` with
  `distinct_hosts`, and a `spread` on the datacenter if the pool has several;
  the leader election of the SDK lets one of them work, so the loss of a node
  does not stop it.
- **Do not scale the controller.** The job has no `scaling` block, and a
  priority above ordinary jobs so that it is not the first to be preempted.
- **One controller (or one set) per region** that has the objects it serves:
  objects belong to a region, and so does the controller.
- **Give it the least privilege**: the policy bound to the job, as above.
- **Keep it in a namespace of its own, off `raw_exec` nodes.** Put the job where only the
  operators of the cluster write (the operator modules use `norca-system`), and
  keep it off nodes with the `raw_exec` driver with the constraint
  `${attr.driver.raw_exec}` `is_not_set`: a `raw_exec` task on the same node
  can read the workload identity token of the controller, and with it the
  policy bound to its job ([`raw_exec` isolation](/docs/drivers/raw_exec#resource-isolation)).
- **A provider application runs outside the failure domain it serves**: not on
  the nodes of the group it creates, not behind the load balancer it manages;
  it is reachable from the controller at the address it registered.

The [node scaling plan](/docs/design/cluster-scaling-plan#where-the-operator-and-the-providers-run)
makes the rules checkable for its operator (conditions such as
`RunsOnScaledNode`). The load balancer operator follows the same rules: run
the operator and the providers in a pool that is not scaled, because a node
group that removes the node of the operator or of a provider also removes the
load balancers it keeps.

## Testing

- **Unit tests** use the in-memory backend of `controller/fake`
  (`fake.New()`), which implements Variables, native objects (with a
  generation and a separate status, but without schema validation or default
  values), jobs and the event stream without an agent.
- **Integration tests** use `controller/envtest`, which starts a real dev agent
  from the `norca` binary (`NORCA_BINARY`, or `norca` on the `PATH`), on
  loopback ports with a temporary data directory, killed after
  `MaxLifetime` (default 30 minutes) at the latest. `envtest.StartT` skips the
  test when no binary is found, and ends the agent before the time limit of
  `go test`; `Options.ACL` bootstraps ACLs and hands out the management token.
  The client of the agent takes no `NORCA_*` settings from the environment of the
  developer, as they are for another cluster.

```go
func TestReconcile(t *testing.T) {
	agent := envtest.StartT(t, envtest.Options{})
	client := agent.Client
	// register the kind, run the controller, apply objects, assert the status
	_ = client
}
```

## Scaffolding an operator

`rigger operator init` writes a complete operator project without contacting
the servers. It is a command of the `rigger` program, the package manager
([Rigger](https://github.com/bacanoo-io/norca/tree/main/rigger)), not of
`norca`:

```shell
$ rigger operator init -sdk ~/norca/norca db.example.com/PostgresCluster
$ cd postgres-cluster-operator && go mod tidy && go test ./...
```

```plaintext
rigger operator init [-name n] [-module path] [-cluster-scoped] [-sdk dir] [-force] <group>/<Kind> [dir]
```

The group is a lower case DNS name with at least one dot (`db.example.com`),
the kind a CamelCase name that starts with an upper case letter
(`PostgresCluster`). The project is written to the directory, by default the
operator name.

- `-name`: name of the operator: binary, controller, job and module (default:
  `<kind in kebab case>-operator`, for example `postgres-cluster-operator`).
- `-module`: Go module path (default: `example.com/<name>`).
- `-cluster-scoped`: make the kind cluster-scoped instead of namespaced.
- `-sdk`: the `norca` directory of a Norca checkout. `go.mod` then replaces the
  SDK and API modules with its `controller` and `api` directories; without it
  the replace directives are left for you to fill in, and the command prints a
  warning.
- `-force`: overwrite existing files.

The project contains:

- the kind (`postgrescluster.kind.hcl`) with a JSON Schema, a CEL rule,
  columns, a schema version and limits, and a sample object in `examples/`;
- the Go module of the controller (`main.go`, `types.go`, `reconcile.go`): a
  reconciler with a finalizer (`<group>/<kind>-cleanup`), status conditions and
  the event log, leader election and metrics;
- a validating webhook (`webhook.go`, the `webhook` subcommand);
- tests against the fake backend and against a dev agent (`envtest`);
- an operator module in `module/<name>/` that installs the kind, the ACL
  policy of the controller (bound to its job) and the controller job as one
  release (`norca rigger install ./module/<name> -name <name>`, or `norca rigger
  install`), with `examples/dev.vars.hcl` for a dev agent;
- a `README.md` with the local workflow.

Check the generated kind with `norca object-kind lint` before you change it.

## Reference

- [Controller SDK source](https://github.com/bacanoo-io/norca/tree/main/norca/controller)
  and the [LoadBalancer operator](https://github.com/bacanoo-io/norca-platform/tree/main/loadbalancer/operator)
- [Objects HTTP API](/docs/api/objects)
