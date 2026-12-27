---
title: "Prometheus APM Plugin"
linkTitle: "Prometheus"
description: "The \"prometheus\" APM plugin queries a Prometheus server."
upstream:
  path: "website/content/tools/autoscaling/plugins/apm/prometheus.mdx"
---

The `prometheus` APM plugin allows querying for metrics stored in a
[Prometheus][prometheus_io] server, or in a server that implements the
Prometheus query API. It is built into Norca and runs on the leader.

## Server Configuration Options

Configure a named instance in the [`autoscaler` block](/docs/configuration/autoscaler)
of every server. The label is the name checks use as their `source`:

```hcl
server {
  autoscaler {
    enabled = true

    apm "prometheus" {
      driver = "prometheus"

      config {
        address = "http://prometheus.my.endpoint.io:9090"

        ca_cert = "/path/to/ca.crt"

        basic_auth_user     = "user"
        basic_auth_password = "secret"

        header_X-Scope-OrgID   = "my-org"
        header_X-Custom-Header = "custom-header"
      }
    }
  }
}
```

- `address` `(string: <required>)` - The address of the Prometheus endpoint used
  to perform queries.

- `basic_auth_user` `(string: "")` - The HTTP basic auth user to use when
  making requests to Prometheus.

- `basic_auth_password` `(string: "")` - The HTTP basic auth password to use
  when making requests to Prometheus.

- `ca_cert` `(string: "")` - Path to a PEM encoded CA cert file to use to
  connect to the Prometheus server. A file without a certificate is an error.

- `header_*` `(string: "")` - Additional HTTP headers to set when making
  requests to Prometheus. Several headers may be specified and the final header
  name will be set as the key with the `header_` prefix removed.

  **The headers and the basic auth are sent to the scheme, host and port of `address`
  only**, not to another one that a redirect names. Set `address` to where Prometheus
  answers itself.

- `skip_verify` `(bool: false)` - Do not verify TLS certificates when
  connecting to the Prometheus server. **This is strongly discouraged.**

Several instances, for example for two Prometheus servers, are configured with
several `apm` blocks with different labels.

## Policy Configuration Options

```hcl
check "sessions" {
  source = "prometheus"
  query  = "avg((haproxy_server_current_sessions{backend=\"http_back\"}))"
  # ...
}
```

**The query must return a single time series;** one that returns several is an
error, for an instant query as for a range query. The time range is the
check's `query_window`; with `query_window = "instant"` an instant query is
made, which gives one data point. A range query has a step of 1 second; a window that would have more than
11000 points, the most Prometheus answers for a series, gets a wider step in
whole seconds.

**A series whose newest point is older than
[`query_max_age`](/docs/features/autoscaler/reference/policy#check-options)** (`5m` by
default) gives no value.

**A point that is not a finite number**, such as a ratio in a moment without requests,
is left out when a newer point has a value. When the newest point is none, the check has
failed.

An answer of Prometheus is read up to 2 MiB; a larger one is an error.

**The value is taken as a load per instance** unless the check says
`metric_scope = "group"`, as it should for a latency; see
[what a value is about](/docs/features/autoscaler#what-a-value-is-about).

[prometheus_io]: https://prometheus.io/
