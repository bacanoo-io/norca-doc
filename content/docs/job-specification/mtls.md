---
title: "mtls Block"
linkTitle: "mtls"
description: "The mtls block of a service enables Norca's native mTLS: workload certificates, or an Envoy sidecar with upstreams in the region."
---

**Placement:**

- `job -> group -> service -> mtls`
- `job -> group -> task -> service -> mtls` (app mode only)

The `mtls` block (Norca) enables [native mTLS](/docs/features/native-mtls) for a service of the `nomad`
provider. Every task of the group then receives a short-lived workload certificate with a SPIFFE ID and
the DNS names of the group's mtls services, and the service is protected by
[service intentions](/docs/features/native-mtls/intentions) according to its mode. Native mTLS is
region-local: a certificate is trusted, and an upstream is reached, in the job's region only.

```hcl
job "web" {
  group "web" {
    network {
      mode = "bridge"
    }

    service {
      name     = "web"
      port     = "8080"
      provider = "nomad"

      mtls {
        mode = "sidecar"

        upstream "api" {
          service    = "api"
          local_port = 9001
        }
      }
    }

    task "web" {
      driver = "docker"
      config {
        image = "example/web:1"
      }
    }
  }
}
```

## `mtls` Parameters

- `mode` `(string: "app")` - How the workload certificate is used:

  - `app` - the application uses the certificate itself (see
    [app mode](/docs/features/native-mtls/app-mode));
  - `sidecar` - the servers inject an Envoy sidecar task that terminates mTLS in front of the service
    port, enforces the intentions and exposes the upstreams on local ports.

  Any other mode is refused; `gateway` with `mtls mode "gateway" is not supported: workload mTLS is
  region-local`.

- `upstream` <code>([upstream](#upstream-parameters): nil)</code> - A service the sidecar exposes on a
  local port. May be repeated; the label is the name of the upstream (letters, digits, `.`, `-` and `_`,
  at most 64 characters, unique within the block). **Only allowed with `mode = "sidecar"`.**

- `change_mode` `(string: "noop")` - What happens to the running tasks that use the certificate when the
  client has written a renewed certificate or a trust bundle with a new CA (see
  [reacting to renewals](/docs/features/native-mtls/app-mode#reacting-to-renewals)):

  - `noop` - nothing; the application re-reads the files itself;
  - `signal` - send `change_signal` to the task;
  - `restart` - restart the task in place; this does not count against the restart policy.

  `signal` and `restart` are only allowed with `mode = "app"`: in sidecar mode, Envoy picks
  up renewed certificates and new CAs without a restart. The block of a group service applies to every
  task of the group except the injected Envoy tasks, the block of a task service to its task.

- `change_signal` `(string: "")` - The signal to send with `change_mode = "signal"`, for example
  `"SIGHUP"`; required there and not allowed with other change modes. It is upper-cased and added to the
  implied `${attr.os.signals}` constraint of the tasks.

- `change_on` `(string: "any")` - The changes that trigger `change_mode`: `any` (a renewed or re-issued
  certificate, or a new CA in the trust bundle), `certificate` (a renewed or re-issued certificate only)
  or `bundle` (a new CA in the trust bundle only, after a rotation of the CA). Only allowed with
  `change_mode = "signal"` or `"restart"`. Removing a retired CA from the bundle never triggers it.

- `envoy_rbac` `(bool: false)` - The client writes the [intentions](/docs/features/native-mtls/intentions)
  of the service as an Envoy RBAC filter into `secrets/mtls/rbac.json` of every task of the group, for
  an Envoy that the job runs itself and that loads the file through extension config discovery (see
  [intentions for your own Envoy](/docs/features/native-mtls/app-mode#intentions-for-your-own-envoy)).
  **Only allowed with `mode = "app"`** (`mtls envoy_rbac needs mode app`), and not on a service name
  interpolated at runtime.

- `link` `(bool: false)` - Every task of the group gets a **link certificate** for
  [region links](/docs/networking/region-links), signed by the link CA of the region, next to its
  workload certificate (see [link certificates](/docs/features/native-mtls/app-mode#link-certificates)).
  **Only allowed with `mode = "app"`** (`mtls link needs mode app`). The tasks wait while the link CA of
  the region is not installed.

### `upstream` Parameters

- `service` `(string: <required>)` - Name of the destination service.

- `namespace` `(string: "")` - Namespace of the destination service. Defaults to the namespace of the job.

- `local_port` `(int: <required>)` - Port the sidecar listens on for this upstream, on `127.0.0.1` in the
  network namespace of the group (1 to 65535). The application connects to `127.0.0.1:<local_port>`. The
  `local_port` values of all sidecar services of a group must differ.

The destination is a service of the job's region. An upstream with `region` or `gateway` is refused when
the job is parsed, validated or registered (HCL or JSON): `mtls upstream region is not supported: workload
mTLS is region-local`, `mtls upstream gateway is not supported: workload mTLS is region-local`.

## Requirements

- The service must use `provider = "nomad"`.
- Native mTLS must be enabled on the servers ([`server { mtls { enabled } }`](/docs/configuration/mtls),
  on by default), and **every server of the region must run Norca.**
- The namespace, the job ID and the name of the group must be valid SPIFFE path segments: letters,
  digits, `.`, `-` and `_`. Dispatched and periodic jobs use the ID of their parent job.
- `sidecar` mode:
  - only on group services, in a group with exactly one `network` block;
  - needs `mode = "bridge"` networking and the application port in `port` (a number or the label of a
    group port);
  - the service name must not be interpolated at runtime.

## Behaviour

- Adding or removing `mtls` on a group, adding, removing or renaming a sidecar service, and changing
  the port or any other field of the `mtls` block of a sidecar service, are **destructive updates**.
- **Changing only the upstreams of a sidecar service is an in-place update**: the running sidecar takes
  the new list, the listener of a removed upstream goes away, a new one is added, and the listeners of
  the other upstreams and their connections stay. A changed `local_port` replaces the listener of that
  upstream only. The application task is not restarted.
- Changing `change_mode`, `change_signal`, `change_on`, `envoy_rbac` or `link` of an app mode service,
  and adding or removing an app mode service in a group that already uses `mtls`, are in-place updates.
  When the DNS names of the group's mtls services change, the client issues the certificate again at
  once, not at the next renewal, and applies `change_mode`.
- For a `sidecar` service the servers inject a prestart sidecar task `mtls-proxy-<service>` (kind
  `mtls-proxy:<service>`) and a dynamic port `mtls-proxy-<service>`. It runs the Envoy image chosen by
  node meta, with 100 MHz and 128 MB, and is constrained to Norca clients. A task of the group with the
  same `kind` replaces the injected one.
- The service is registered with the address and port of the sidecar, and every registration of an mtls
  service carries the meta `norca-mtls` with its mode.

## `mtls` Examples

### App mode

```hcl
service {
  name     = "api"
  port     = "https"
  provider = "nomad"

  mtls {}
}
```

### App mode with a restart after renewals

For an application that reads its certificate only when it starts:

```hcl
service {
  name     = "openobserve"
  port     = "http"
  provider = "nomad"

  mtls {
    change_mode = "restart"
  }
}
```

With a signal, only for a renewed certificate:

```hcl
mtls {
  mode          = "app"
  change_mode   = "signal"
  change_signal = "SIGHUP"
  change_on     = "certificate"
}
```

### Upstream in another namespace

```hcl
mtls {
  mode = "sidecar"

  upstream "test-api" {
    service    = "test-api"
    namespace  = "apps"
    local_port = 9001
  }
}
```

See [sidecar and upstreams](/docs/features/native-mtls/sidecar) for the full description.
