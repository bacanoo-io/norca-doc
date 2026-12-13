---
title: "metrics Block"
linkTitle: "metrics"
description: "The \"metrics\" block names the values a task group exposes on an HTTP endpoint, so that the client reads them and a scaling policy can scale the group on them. Norca addition."
---

**Placement:** `job -> group -> metrics`

The `metrics` block (Norca) declares the **application values** of a task
group: numbers the application exposes on an HTTP endpoint, such as the
requests in flight or the length of a local queue. The client of each node
reads the endpoint of every allocation of the group, and the
[built-in autoscaler](/docs/features/autoscaler#application-values) can scale
the group on the values, with the check metric `app.<name>`.

```hcl
job "api" {
  group "api" {
    network {
      mode = "bridge"
      port "http" {
        to = 8080
      }
    }

    metrics {
      port     = "http"
      path     = "/metrics"
      format   = "prometheus"
      interval = "10s"
      include  = ["http_requests_in_flight", "checkout_queue"]
    }
  }
}
```

**Only the names in `include` are read.** The client skips every other line of
the response without parsing it, so an application can expose any number of
values and the group declares the few that matter.

## `metrics` Parameters

- `port` `(string: <required>)` - The label of a port of the group's
  [`network`](/docs/job-specification/network) block. The client reads the
  endpoint on this port; see [Where the client connects](#where-the-client-connects).

- `path` `(string: "/metrics")` - The path of the request. It must start with
  `/`, and **it must not hold a query** (`?`) **or a fragment** (`#`): a path
  like `/metrics?format=json` is refused when the job is planned or submitted
  (`path must not hold a query`).

- `format` `(string: "prometheus")` - The format of the response:
  - `"prometheus"`: the Prometheus text format.
  - `"json"`: a flat JSON object of numbers, for example
    `{"checkout_queue": 180, "http_requests_in_flight": 42}`.

- `interval` `(string: the report interval)` - How often the client reads the
  endpoint of an allocation, at least `1s`. Without it the client reads once
  per report interval, the
  [`client_metrics_interval`](/docs/configuration/autoscaler#client_metrics_interval)
  of the servers (`10s` by default).

- `include` `(array<string>: <required>)` - The names of the values to read, at
  least one and **at most 16**. A name is 1 to 64 characters of `a-z`, `0-9` and
  `_`, and appears once.

A job that breaks one of these rules is refused when it is planned or
submitted, with the error `Task group metrics validation failed`, for example
`port "http" is not a port label of the group`.

## Where the client connects

The client reads only the endpoint of the allocation it measures, never the
address of another allocation. The address depends on the network mode of the
group:

- **`bridge` or `cni/...`:** the address of the allocation on its own network
  and the `to` value of the port. The application has to listen on that
  address.
- **Any other mode (`host`, the default):** the address of the node the port is
  allocated on and the port number allocated on the node. The client reads from
  the network of the node, so **a static port that is also used by another
  service of the node** (an agent, an exporter) **would be read from that
  service.** Reserve the ports of the agents in
  [`reserved_ports`](/docs/configuration/client#reserved-parameters) of the
  client, or use a dynamic port.

> [!NOTE]
> The request is plain HTTP and carries no credentials. **An application that
> listens only on `127.0.0.1` is not reachable by the client**, in either mode:
> listen on all addresses (`0.0.0.0`), or on the address of the allocation.

## What the client reads

- **Gauges** are taken as they are. In the Prometheus format a name without a
  `# TYPE` line is a gauge too.
- **Counters** (`# TYPE <family> counter`) become their **increase per second**
  between two reads. The first read of a counter, and the first read after the
  counter decreased (the application restarted), give no value.
  **The previous reading of a counter is kept for three intervals, at least 10
  seconds.** A read that follows an older one (the reads failed for longer than
  that) gives no rate and starts the counter over, so the mean increase over a
  long gap is never taken for the rate now.
- **Several series of one name** (the same name with different labels) are
  summed.
- **Histograms and summaries are ignored**: their `_bucket`, `_sum` and `_count`
  lines, and lines with a `le` or `quantile` label, give no value.
  **Without a `# TYPE` line too:** when the response has a series with a `le`
  or `quantile` label, the `_sum`, `_count` and `_created` of that name are
  not taken for gauges. A declared type decides, so a gauge that is declared
  with a name ending in `_count` is read.
- **A name with a sample line that cannot be read has no value for that read**,
  not the sum of its other series: a malformed line, a line of more than 8 KiB,
  a value that is not a number (`NaN`, infinity). A counter keeps its previous
  reading then, and the next read gives its rate over the longer time.
- The exemplars and the fractional timestamps of OpenMetrics are read, and so
  is a sample with a blank between its name and its label set.
- In the JSON format **an included member that is not a finite number** (`null`,
  a text, an object) **has no value for that read**, and a response that is not
  a flat JSON object is an error.

The client counts the names that had no value for this reason in
`norca.client.app_metrics.unreadable`, and logs them like a failed read (see
below): `values with a sample that cannot be read: <names>`.

**The limits of a read:**

| Limit | Value |
| --- | --- |
| Time | `2s` by default, set by [`usage { app_scrape_timeout }`](/docs/configuration/client) on the client; `app_metrics = false` stops the reads on a client |
| Size | 64 KiB (65536 bytes) of response; a larger one is an error |
| Headers | 16 KiB of status line and response headers; more is an error |
| Redirects and proxies | none; a redirect is an error |
| Concurrency | one read of an allocation at a time, and at most 8 reads at once on a client |

**The 8 read slots of a client are shared between the jobs.** A free slot goes
to the waiting read whose job runs the fewest reads, and among those to the one
that waits longest. No slot stays free while a read waits, so a job alone uses
all of them, and the read of another job gets the next slot that comes free.
**A read waits for a slot for at most its interval.** After that it is skipped:
the allocation gives no value for it, the client counts it in
`norca.client.app_metrics.read_skipped`, and the next read is due at once. The
interval of an allocation, and the time of a counter's rate, count from the
start of a read, which is when it got its slot.

**A failed read gives no value, not zero.** A timeout, an error status, a body
that is too large or cannot be read, and an application that does not answer
leave the allocation out of that interval: the average and the maximum are taken
over the allocations that did answer. The client counts the failures in
`norca.client.app_metrics.read_failed`, and logs the first read error of an
allocation, and each new error, at `WARN`; the same error again is logged at
`DEBUG`. A skipped read is logged at `WARN` the first time since a read of the
allocation succeeded, and at `DEBUG` after that.

## From the value to a decision

The values of the allocations of a group are combined, like the CPU and memory
usage, over the window of a report: the **average** and the **maximum**, with
the number of reads behind them. The values travel on the
[usage report](/docs/features/system-bus#task-group-usage) of the client, and
the autoscaler on the leader reads them with the check metric `app.<name>`. The
servers keep the values only for the groups a scaling policy scales:

- A group with a `metrics` block and **no scaling policy** is read by the
  clients, and the servers drop the values. Give the block to the groups that
  scale on it.
- Only the names the **current version of the job** includes are kept. A name
  removed from `include` stops at the next job version.
- A check on `app.<name>` that the group's own `metrics` block does not include
  is refused when the job is planned:
  `check "queue": the metrics block of group "api" does not include "queue"`.

The values are stored as the series `norca.group.app.<name>` and shown in the
web UI; see
[metrics store](/docs/configuration/metrics_store#application-values-and-scaling-series)
and [the metrics store API](/docs/api/metrics-store).

## `metrics` Examples

### In flight requests of a host mode group

```hcl
group "api" {
  network {
    port "http" {}
  }

  metrics {
    port    = "http"
    include = ["http_requests_in_flight"]
  }

  # ...
}
```

The application reads its port from `NORCA_PORT_http` and answers on
`/metrics`.

### A JSON endpoint

```hcl
group "worker" {
  network {
    mode = "bridge"
    port "stats" {
      to = 9100
    }
  }

  metrics {
    port     = "stats"
    path     = "/stats.json"
    format   = "json"
    interval = "5s"
    include  = ["checkout_queue"]
  }

  # ...
}
```

The endpoint answers `{"checkout_queue": 7}`.

### A counter

```hcl
metrics {
  port    = "http"
  include = ["http_requests_total"]
}
```

With `# TYPE http_requests_total counter` in the response, the value is the
number of requests per second. Scale on `app.http_requests_total` with a
`target-value` of the requests per second one instance should carry.
