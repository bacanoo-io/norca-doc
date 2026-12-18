---
title: "App mode and the Go library"
linkTitle: "App mode"
weight: 1
description: "Applications use their workload certificate themselves, with any TLS library or with the api/mtls Go package."
---

## What and why

A sidecar proxy adds a hop, a container and resources to every instance. Applications that can do TLS
themselves don't need it: in app mode (`mtls { mode = "app" }`, the default mode) Norca only issues and
renews the workload certificate and the trust bundle, and the application uses them for its server and
client connections. Most languages' TLS libraries handle this. For Go, the `api/mtls` package of the
Norca API module does the Norca-specific parts: reloading the files after a renewal, verifying peers by
their SPIFFE ID per trust domain, and enforcing the [service intentions](/docs/features/native-mtls/intentions).

## How it works

For every task of a group that has a service with an `mtls` block, the client writes into the task's
secrets directory:

| File | Environment variable | Content |
| --- | --- | --- |
| `secrets/mtls/cert.pem` | `NORCA_MTLS_CERT_FILE` | The workload certificate (default lifetime 24 hours) |
| `secrets/mtls/key.pem` | `NORCA_MTLS_KEY_FILE` | Its private key, generated on the client |
| `secrets/mtls/bundle.pem` | `NORCA_MTLS_CA_FILE` | The trust bundle: the CAs of the region |
| – | `NORCA_MTLS_SPIFFE_ID` | The SPIFFE ID of the certificate |

The certificate carries the URI SAN `spiffe://<trust-domain>/ns/<namespace>/job/<job>/group/<group>`
and the DNS names `<service>.service.<namespace>.norca`, `<service>.service.<namespace>.<region>.norca`
(and `<service>.service.norca` in the `default` namespace) of the group's mtls services. The client
replaces the files at two thirds of the lifetime, after a CA rotation, and at once when an in-place
update changes those DNS names (an mtls service added, removed or renamed); **an application must re-read
them** (the Go library does so), or be signaled or restarted by the client with `change_mode` (see
[Reacting to renewals](#reacting-to-renewals)).

An application in app mode should:

1. present the workload certificate, both as a server and as a client;
2. verify the peer's chain against the trust bundle, by the SPIFFE trust domain of the peer rather than by
   host name, and trust a CA only for the trust domain in its own certificate;
3. as a server, authorize the peer with the intentions of its namespace; as a client, check that the
   server asserts the expected service.

Instances of app mode services are registered with the meta `norca-mtls = "app"`, so sidecar upstreams and
gateways can connect to them like to sidecars.

**The Go package** `github.com/bacanoo-io/norca/norca/api/mtls` depends only on the Go standard library and the
API client:

| API | Purpose |
| --- | --- |
| `NewFileSourceFromEnv()`, `NewFileSource(cert, key, ca)` | Load the files (from the `NORCA_MTLS_*` variables or `${NORCA_SECRETS_DIR}/mtls`) and reload them when they change |
| `(*FileSource).ServerConfig(authz, destination)` | A `tls.Config` for a server: requires a client certificate, verifies it against the bundle, authorizes it |
| `(*FileSource).ClientConfig(verify)` | A `tls.Config` for a client: presents the certificate, verifies the server by SPIFFE ID |
| `ExpectService(namespace, service)` | A `verify` function requiring the server to assert a service |
| `NewIntentionWatcher(client, namespace)` | Keeps the intentions of a namespace in memory with blocking queries |
| `Authorizer{Namespace, Intentions, DefaultAllow}` | Authorizes a verified peer for a destination service |
| `Evaluate(...)` | The evaluation of intentions, as used by sidecars and `norca service intention check` |
| `ParseID`, `IDFromCertificate`, `PeerFromConnectionState` | SPIFFE ID helpers |

```mermaid
flowchart LR
  files["secrets/mtls: cert, key, bundle"] --> src["mtls.FileSource"]
  api["Norca HTTP API: /v1/service-intentions"] --> w["mtls.IntentionWatcher"]
  w --> authz["mtls.Authorizer"]
  src --> sc["ServerConfig(authz, destination)"]
  authz --> sc
  src --> cc["ClientConfig(ExpectService(namespace, service))"]
```

## Example

The job: the service `api` in app mode, and the workload identity in `NORCA_TOKEN` so the application can
read the intentions of its namespace.

```hcl
job "api" {
  group "api" {
    network {
      port "https" {
        to = 8443
      }
    }

    service {
      name     = "api"
      port     = "https"
      provider = "nomad"

      mtls {
        mode = "app"
      }
    }

    task "api" {
      driver = "docker"

      identity {
        env = true
      }

      config {
        image = "example/api:1"
        ports = ["https"]
      }
    }
  }
}
```

The application, a TLS server that accepts only peers the intentions allow, and a client of another mTLS
service:

```go
package main

import (
	"context"
	"crypto/tls"
	"log"
	"net"
	"strconv"

	"github.com/bacanoo-io/norca/norca/api"
	"github.com/bacanoo-io/norca/norca/api/mtls"
)

func main() {
	ctx := context.Background()

	// The certificate, key and trust bundle written by the client.
	src, err := mtls.NewFileSourceFromEnv()
	if err != nil {
		log.Fatal(err)
	}
	namespace := src.ID().Namespace

	// The intentions of the namespace, read with the workload identity
	// (NORCA_TOKEN) from the agent at NORCA_ADDR.
	client, err := api.NewClient(api.DefaultConfig())
	if err != nil {
		log.Fatal(err)
	}
	watcher := mtls.NewIntentionWatcher(client, namespace)
	go watcher.Run(ctx)
	if err := watcher.WaitReady(ctx); err != nil {
		log.Fatal(err)
	}
	authz := &mtls.Authorizer{Namespace: namespace, Intentions: watcher}

	// Server: only peers allowed to connect to "api".
	ln, err := tls.Listen("tcp", ":8443", src.ServerConfig(authz, "api"))
	if err != nil {
		log.Fatal(err)
	}
	go serve(ln)

	// Client: a healthy instance of "db"; the server must assert the
	// service "db" of the same namespace.
	instances, _, err := client.Services().Get("db", &api.QueryOptions{
		Namespace: namespace,
		Params:    map[string]string{"healthy": "true"},
	})
	if err != nil || len(instances) == 0 {
		log.Fatal("no healthy db instance: ", err)
	}
	addr := net.JoinHostPort(instances[0].Address, strconv.Itoa(instances[0].Port))
	conn, err := tls.Dial("tcp", addr, src.ClientConfig(mtls.ExpectService(namespace, "db")))
	if err != nil {
		log.Fatal(err)
	}
	defer conn.Close()
}
```

Here `serve` stands for the application's accept loop. With the sidecar of another service as the client,
create the intention that allows it, for example `norca service intention create web api`.

## Reacting to renewals

The client renews the certificate at about two thirds of its lifetime (16 hours, minus up to 72 minutes
of jitter, with the default `leaf_cert_ttl` of 24 hours), re-issues it right after a CA rotation, and
rewrites the bundle when a CA is added or retired. The files are replaced atomically, and a certificate
changes together with its key: `cert.pem` and `key.pem` are symbolic links into a hidden directory of
`secrets/mtls` (`..cert`), which the client swaps for a new one in a single move, so a reader never sees a
new certificate with the old key. An Envoy that reads them through file-based SDS with `watched_directory`
on the mtls directory sees one change and reloads the pair. A tool that copies the files must follow the
links. On Windows clients they are plain files, the key replaced before the certificate. **An application
that reloads them itself (the Go library does) needs nothing else.** One that reads them only when it starts
tells the client with `change_mode` what to do with the running task:

```hcl
job "observe" {
  group "openobserve" {
    service {
      name     = "openobserve"
      port     = "http"
      provider = "nomad"

      mtls {
        # mode = "app" is the default
        change_mode = "restart"
      }
    }

    task "openobserve" {
      driver = "docker"
      config {
        image = "example/openobserve:1"
      }
    }
  }
}
```

An application that reloads its certificate on a signal, only after a renewal:

```hcl
mtls {
  change_mode   = "signal"
  change_signal = "SIGHUP"
  change_on     = "certificate"
}
```

The options (`change_mode`, `change_signal`, `change_on`) are described in the
[mtls block](/docs/job-specification/mtls#mtls-parameters). How they behave:

- **Which tasks:** the `mtls` block of a group service applies to every task of the group except the
  injected Envoy tasks (and Connect proxies); that of a task service only to its task. To restart one task
  of a group with several tasks, put the service into that task. When several services apply to a task, a
  restart wins over signals and different signals are all sent.
- **When:** after the new files are written: a renewal, the re-issue after a CA rotation or a change
  of the group's DNS names, a new [link certificate](#link-certificates), or a trust bundle (or link
  bundle) that gained a CA (the next CA of the region prepared, or a rotation in one step). Removing a
  retired CA from the bundle does not trigger it: the task can keep trusting it until it restarts for
  another reason. **A rotation in two steps triggers twice**: when the prepared CA joins the bundle, and
  when its activation ([`ca_activation_delay`](/docs/configuration/mtls#mtls-parameters) later) brings
  the re-issued certificate.
- **Once per burst:** changes within about a second, plus a random splay of up to 5 seconds, lead to one
  restart or signal. After a CA rotation in one step the new CA reaches the bundle first and the re-issued
  certificate follows a few seconds later; the client waits for the certificate (up to 2 minutes), so the task is
  restarted once, with the task event "mTLS certificate renewed and trust bundle rotated" (otherwise
  "mTLS certificate renewed" or "mTLS trust bundle rotated").
- **Only running tasks:** nothing happens while the task is starting, restarting or dead: it reads the
  current files when it starts. A restart for a renewal does not count against the
  [restart policy](/docs/job-specification/restart). If a signal can't be delivered to the running task,
  the task is killed and its restart policy applies, like with [templates](/docs/job-specification/template).
- **Client restarts:** a task restored after a client agent restart keeps its certificate while it is
  valid and signed by the active CA, so a client upgrade restarts nothing. If the CA rotated or the
  certificate reached its renewal time while the agent was down, the new files are written and the change
  mode applies.
- **Placement and updates:** the signals are added to the implied `${attr.os.signals}` constraint of the
  task, like template signals. Changing these options is an in-place update.

> [!WARNING]
> The renewals of the tasks are spread by the jitter, but **a CA rotation reaches every task of the region at
> once: all tasks with `change_mode = "restart"` restart within seconds of each other**, at the preparation
> and again at the activation of the next CA. Run more than one
> instance of such services, or use a signal if the application can reload its certificate.

### Templates

A [template](/docs/job-specification/template) of a task can read the files too: in templates the
variables `NORCA_MTLS_CERT_FILE`, `NORCA_MTLS_KEY_FILE` and `NORCA_MTLS_CA_FILE` name the files on the
client that renders them (the task itself sees its own paths, `/secrets/mtls/...` in a container), and the
certificate is issued before the templates are rendered. The client renders the template again when it
renews the certificate, after the template's `wait`, and its `change_mode` applies. This writes the
certificate into the configuration of an application that takes it as content, for example the
dynamic configuration of Traefik (the [traefik module](/docs/rigger/norca-registry#traefik) does so
with `mtls_backends`):

```hcl
template {
  destination = "secrets/client.yml"
  change_mode = "noop"
  perms       = "0600"
  data        = <<EOT
certificate: |
{{ file (env "NORCA_MTLS_CERT_FILE") | trimSpace | indent 2 }}
key: |
{{ file (env "NORCA_MTLS_KEY_FILE") | trimSpace | indent 2 }}
EOT
}
```

## Intentions for your own Envoy

An application that runs Envoy itself, such as the link Envoy of
[region links](/docs/networking/region-links), can enforce the intentions of its app mode services
without a sidecar: with `envoy_rbac = true` the client writes them as an Envoy RBAC filter, and the
job's Envoy loads it as a file.

```hcl
service {
  name     = "us-db"
  port     = "imports"
  provider = "nomad"

  mtls {
    mode       = "app"
    envoy_rbac = true
  }
}
```

- **The file** is `secrets/mtls/rbac.json` (`${NORCA_SECRETS_DIR}/mtls/rbac.json` in the task), in every
  task of the group. It is a discovery response with one extension configuration named
  `norca-intentions`: a network RBAC filter with the action `ALLOW` and the stat prefix
  `norca_intentions`.
- **Per `envoy_rbac` service**, its policies allow a connection when the SNI name it asks for is the
  name the consumers of the service send, `<service>.service.<namespace>.<region>.norca`, **and** the
  intentions of the service allow the caller. The intentions are evaluated as the sidecars evaluate
  them: the most specific decides, deny wins, and without a match the connection is denied. **A
  connection for a name that no service has matches no policy and is refused.**
- **Before the task starts** the client writes the file: the listener needs it when it loads. It waits
  up to 10 seconds for the first read of the intentions; until it has read them, the file allows no
  connection. It writes the file again, atomically, when the intentions or the services of the group
  change.
- **An intention change applies to new connections only.** Envoy applies a new filter configuration to
  the connections that open after it; a caller whose intention was removed or denied is refused at its
  next connection, but **its established connections stay open** until they close by themselves.
  **Restart the caller's allocation to cut them.** (An injected sidecar drains its listener instead:
  see [service intentions](/docs/features/native-mtls/intentions#how-it-works).)
- The service name must not be interpolated at runtime.

The listener of the job's Envoy terminates TLS with the workload certificate, requires a client
certificate that chains to the trust bundle, and has the filter as its first network filter, loaded
through extension config discovery from the file:

```json
{
  "name": "norca-intentions",
  "config_discovery": {
    "config_source": {
      "path_config_source": {
        "path": "<secrets dir>/mtls/rbac.json",
        "watched_directory": { "path": "<secrets dir>/mtls" }
      }
    },
    "type_urls": ["type.googleapis.com/envoy.extensions.filters.network.rbac.v3.RBAC"]
  }
}
```

The decisions are counted in Envoy's statistics `norca_intentions.rbac.allowed` and
`norca_intentions.rbac.denied`.

## Link certificates

With `link = true` on an app mode service, every task of the group also gets a **link certificate** for
[region links](/docs/networking/region-links), signed by the
[link CA](/docs/networking/region-links#the-link-ca) of the region:

| File | Content |
| --- | --- |
| `secrets/mtls/link-cert.pem` | The link certificate and the link intermediate of the region, the chain to present |
| `secrets/mtls/link-key.pem` | Its private key, generated on the client |
| `secrets/mtls/link-bundle.pem` | The link root, which the peers' link certificates chain to, and during a [rotation of the link root](/docs/networking/region-links#rotating-the-link-root) the next or the previous root |

There are no environment variables for them: they are in `${NORCA_SECRETS_DIR}/mtls`. `link-cert.pem` and
`link-key.pem` change together in one move, through the hidden `..link` directory, as the workload pair
does (see [Reacting to renewals](#reacting-to-renewals)).

- **The identity** is the group's under the link trust domain of the region, as the only SAN, a URI:
  `spiffe://<region>.link/ns/<namespace>/job/<job>/group/<group>`, with the region in lower case. It
  has no DNS name. The link intermediate can sign only identities under `<region>.link`, so a region
  can't issue another region's identity.
- **Its lifetime and renewal follow the workload certificate** (`leaf_cert_ttl`, renewed at about two
  thirds), but **never longer than 24 hours** and never past the end of the intermediate, and
  `change_mode` applies to it like to the workload certificate. A new intermediate under the same root
  changes nothing for the peers.
- **`link-bundle.pem` follows the link roots of the region**: the client watches it with the trust
  bundle and rewrites the file of a running task as soon as it changes, not only when the task renews
  its link certificate. A new root in it applies `change_mode` like a new CA in `bundle.pem`; a root
  that leaves only rewrites the file.
- **While the link CA of the region is not installed**, a task that starts waits in its prestart, with
  the task event `Waiting for an mTLS link certificate: the link CA of the region is not installed`,
  and starts once an intermediate is installed. A region whose name is not one DNS label of letters,
  digits and `-` can't have a link CA: the task fails.
- **No workload trusts the link CA**: it serves region links only. Any job may set `link = true`; the
  peers of a link admit only the exact link identities they are configured with.
- **Whoever may submit job `<job>` in namespace `<ns>` owns its link identities**: the servers sign
  the link certificate for any allocation of the job, also in a region that the peers list but that
  runs no such group (an export-only region of the
  [region-link module](/docs/networking/region-links) has no `outbound` group, yet the regions that
  export to it admit its `outbound` identity). Run the release in a namespace where only its operators
  have `submit-job`, and do not list a peer for an export before that peer's release exists.
- Removing the last link service of a group stops the renewals; the files stay until the task starts
  again.

**Clients that support link certificates, `envoy_rbac` and in-place sidecar upstream changes** set the
node attribute `norca.mtls.link` to `1`. Constrain a job that relies on them:

```hcl
constraint {
  attribute = "${attr.norca.mtls.link}"
  value     = "1"
}
```

## Configuration reference

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `service { mtls { mode } }` | string | `"app"` | `"app"`, `"sidecar"` or `"gateway"`. See [mtls](/docs/job-specification/mtls). |
| `service { mtls { change_mode } }` | string | `"noop"` | `"noop"`, `"signal"` or `"restart"`: what happens to the running task after new files were written. App mode only. |
| `service { mtls { change_signal } }` | string | – | The signal of `change_mode = "signal"`. |
| `service { mtls { change_on } }` | string | `"any"` | `"any"`, `"certificate"` or `"bundle"`: the changes that trigger `change_mode`. |
| `service { mtls { envoy_rbac } }` | bool | `false` | Write the intentions of the service as an Envoy RBAC file. App mode only. |
| `service { mtls { link } }` | bool | `false` | Give the tasks of the group a link certificate for region links. App mode only. |
| `server { mtls { leaf_cert_ttl } }` | duration | `"24h"` | Lifetime of the workload certificates. See [mtls](/docs/configuration/mtls). |

## CLI and API

| Task | CLI | HTTP API |
| --- | --- | --- |
| Read the intentions an application enforces | [`norca service intention list`](/docs/commands/service/intention/list) | [`GET /v1/service-intentions`](/docs/api/service-intentions#list-intentions) |
| Check a decision the library would make | [`norca service intention check`](/docs/commands/service/intention/check) | – |
| Read the trust bundle | – | [`GET /v1/mtls/roots`](/docs/api/mtls#read-trust-bundle) |
| Show the link CA that signs link certificates | [`norca mtls link-ca status`](/docs/commands/mtls/link-ca-status) | [`GET /v1/mtls/link-ca/status`](/docs/api/mtls#read-link-ca-status) |

## Limits and status

- App mode works on group and task services; sidecar and gateway modes only on group services.
- The application is responsible for re-reading renewed files; the Go library checks them every five
  seconds when a certificate or the bundle is used. Otherwise `change_mode` signals or restarts the task;
  there is no `script` change mode and no configurable splay.
- The module path of the Go package is `github.com/bacanoo-io/norca/norca/api`.
- **An `Authorizer` denies connections that no intention matches unless `DefaultAllow` is set.**

## Design

[Consul independence – plan, item 5](/docs/design/consul-independence-plan#5-native-mtls-and-service-authorization).
