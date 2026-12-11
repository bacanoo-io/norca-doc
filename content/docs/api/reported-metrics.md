---
title: "Reported Metrics HTTP API"
linkTitle: "Reported Metrics"
description: "The /v1/metrics/report endpoint takes the values an operator measured for a task group or a custom object, for its scaling policies to read."
---

The `/v1/metrics/report` endpoint (Norca) takes **values an operator measured
for a task group or a custom object**: the length of a shared queue, the lag of a
consumer group, the replication delay of a database. A [scaling policy](/docs/features/autoscaler#values-reported-by-an-operator)
of the group or the object reads them as `reported.<name>`. This is the **only way** to bring
such a value into scaling; the usage report of the clients and the plugins do not
carry it.

## Report Values

| Method        | Path                 | Produces           |
| ------------- | -------------------- | ------------------ |
| `PUT`, `POST` | `/v1/metrics/report` | `application/json` |

Any other method is answered with `405`.

The table below shows this endpoint's support for
[blocking queries](/docs/api#blocking-queries) and
[required ACLs](/docs/api#acls).

| Blocking Queries | ACL Required                                                         |
| ---------------- | -------------------------------------------------------------------- |
| `NO`             | `namespace:submit-metrics`; for an object also `read` on its kind    |

The capabilities are [described below](#access). Whatever way the call comes by
(the HTTP API of an agent, the [task API](/docs/api/task-api) of an allocation,
an RPC), the limits and the checks are the same.

### Parameters

- `namespace` `(string: "default")` - The namespace of the job. The query
  parameter overrides the `Namespace` of the body.
- `region` `(string: <agent region>)` - The region of the job. The values are
  published on the [system bus](/docs/features/system-bus#reported-values) of
  that region.

### Request Body

- `Target` `(object: <required>)` - What the values belong to, **a task group or
  a custom object, not both**:
  - `Job` `(string: <required for a group>)` - The ID of the job.
  - `Group` `(string: <required for a group>)` - The name of a task group of the
    job.
  - `Object` `(string: <required for an object>)` - A custom object, as
    `"<group>/<Kind>/<name>"`, for example `db.example.com/PostgresCluster/billing`.
    **At most 446 characters.** The namespace is that of the request, and is
    ignored for an object of a cluster-scoped kind, except that the token needs
    `submit-metrics` in it and in `*` (see [Access](#access)). An `Object` takes
    no `Job` and no `Group`. The kind of a release cannot be a target.

- `Values` `(map<string, number>: <required>)` - The values. A name is 1 to 64
  characters of `a-z`, `0-9` and `_`; a value is a finite number. **At most 16
  names per report**, and a group or an object keeps at most 16 reported names.

- `TTL` `(int: 0)` - How long the values stay current, **in nanoseconds** like
  every duration of the Go API client. `0` takes the default of the policy that
  reads them: three times its `evaluation_interval`. **A time to live of less
  than one second is refused**, so a value like `60`, which is meant as seconds,
  is an error and not a time to live of 60 nanoseconds. A time to live longer
  than the [`reported_ttl_max`](/docs/configuration/autoscaler#autoscaler-parameters)
  of the servers is refused; **a time to live is also capped at the metrics
  window.**

A value is a **gauge**: the state at the time of the report. It replaces the
previous value of the name, and it stops counting when its time to live ends.

### Sample Payload

```json
{
  "Namespace": "prod",
  "Target": { "Job": "orders", "Group": "worker" },
  "Values": { "queue_depth": 1240, "consumer_lag_seconds": 14.2 },
  "TTL": 60000000000
}
```

### Sample Request

```shell
$ curl \
    --request PUT \
    --header "X-Nomad-Token: <token>" \
    --data @payload.json \
    https://localhost:4646/v1/metrics/report
```

From an allocation, through the task API and the workload identity of the job:

```shell
$ curl \
    --unix-socket "${NORCA_SECRETS_DIR}/api.sock" \
    --header "Authorization: Bearer ${NORCA_TOKEN}" \
    --request PUT \
    --data '{"Target":{"Job":"orders","Group":"worker"},"Values":{"queue_depth":1240}}' \
    http://localhost/v1/metrics/report
```

For a custom object:

```json
{
  "Namespace": "prod",
  "Target": { "Object": "db.example.com/PostgresCluster/billing" },
  "Values": { "replication_lag_seconds": 3.5 }
}
```

A group or an object that no enabled scaling policy scales **is accepted, and
its values are dropped** by the servers (counted in
`norca.server.bus.telemetry.unscaled_values`): a reporter that starts before the
policy exists is not refused.

## Status Codes

- `200` - The values were published on the system bus.
- `400` - The request is not valid: no job, or neither a group nor an object, or
  both; an `Object` together with a `Job`; an `Object` that is longer than 446
  characters or not of the form `<group>/<Kind>/<name>`; the kind of a release;
  no value, more than 16, an invalid name or a value that is not a finite
  number; a `TTL` that is negative or under one second, or above
  `reported_ttl_max`; an empty body.
- `403` - The token lacks `submit-metrics` in the namespace, or, for an object,
  lacks `read` on its kind, or, for an object of a cluster-scoped kind, lacks
  `submit-metrics` in the namespace `*`. **The `403` comes before the `404`:** a
  token that cannot read the kind is not told whether the kind or the object
  exists.
- `404` - The job does not exist in the namespace, or has no such task group; or
  the kind or the object does not exist (or is being deleted).
- `413` - The body is larger than **1 MiB**.
- `429` - A limit was reached (see [the limits](#limits)). The answer has
  `Retry-After: 1`.
- `503` - `reported metrics need the system bus`: the servers run no
  [system bus](/docs/features/system-bus), which carries the values from the
  server that took the report to the leader.

## Limits

Two limits apply, **both per server**:

- **One report per target per second.** A second report of the same job and
  group, or of the same object, within the second is refused with `429`.
- **50 reports per second per identity, with a burst of 100.** The identity is
  the accessor of the ACL token or, for a workload identity, the job
  (`<namespace>/<job>`, shared by all its allocations).

Because every server counts for itself, **the limits are per server, not per
region**: a caller that is sent to another server by a load balancer gets the
budget of that server.

> [!NOTE]
> With ACLs off there is no token. The server then tells callers apart by the
> address of their connection, **and only when they reach a server agent
> directly.** A caller behind a proxy, and every caller of a client agent (which
> forwards over one connection), share one address and so one budget. A request
> forwarded from another region shares the budget of the connection of the
> forwarding server. The `X-Forwarded-For` header is never read.

A refused report is counted in `norca.server.metrics.report.refused`, with the label
`reason`: `acl`, `invalid`, `target`, `rate` or `bus`. A report that is not
published (`503`) gives its one-per-second slot back, so it can be sent again at
once.

## Access

The capability **`submit-metrics`** on the namespace of the job allows the call.
It is part of the namespace policy `write`, and **not** of `read` or `scale`:
**a reporter must not be able to scale**, so `scale-job` is not reused. See the
[ACL policy specification](/docs/other-specifications/acl-policy).

A job that reports with its [workload identity](/docs/concepts/workload-identity)
**has no capability of its own.** Bind a policy that grants `submit-metrics` to
the job:

```hcl
# reporter.policy.hcl
namespace "default" {
  capabilities = ["submit-metrics"]
}
```

```shell
$ norca acl policy apply \
    -namespace default -job reporter \
    reporter reporter.policy.hcl
```

The token that registers the job must hold the capability too, like for every
policy bound to a job.

**A report for a custom object needs one more right:** `read` on the object's
kind, in the namespace of the object (in the namespace `*` for a cluster-scoped
kind), given by an [`object` block](/docs/other-specifications/acl-policy#custom-objects-norca):

```hcl
namespace "prod" {
  capabilities = ["submit-metrics"]

  object "db.example.com/PostgresCluster" {
    capabilities = ["read"]
  }
}
```

> [!IMPORTANT]
> **An object of a cluster-scoped kind needs `submit-metrics` in the namespace
> `*` too,** not only in the namespace the request names, because its values
> steer an object of the whole cluster. Only the block `namespace "*"` counts:
> `submit-metrics` in one namespace, or in a glob such as `team-*`, does not,
> even together with `read` on the kind in `*`, and a `deny` in the `*` block
> denies. A token without it gets `403`, after the check of `read` on the kind,
> so it learns nothing about the object.
>
> ```hcl
> namespace "*" {
>   capabilities = ["submit-metrics"]
> }
> ```

## Reading the Values

The servers store the values in the [metrics store](/docs/configuration/metrics_store#application-values-and-scaling-series)
as the series `norca.group.reported.<name>.avg` and `.max` of the group, and the
[series list](/docs/api/metrics-store#list-series) names them in `Reported`.
The history is the metric `norca.group.reported.<name>` of the
[metrics API](/docs/api/metrics-store#read-history). Only the groups a policy
scales have these series.

The values reported for a custom object are the series
`norca.object.reported.<name>.avg` and `.max`, with the labels `ns`, `kind` (as
`<group>/<Kind>`) and `name`. **Their history needs `read` on the kind** in the
namespace of the object, or in the namespace `*` when the kind is cluster-scoped
(the label `ns` is then empty). Only the objects a policy scales have these
series, and they are not part of the `Reported` list of a group.
