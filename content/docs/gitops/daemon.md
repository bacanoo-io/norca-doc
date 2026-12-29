---
title: "The GitOps daemon"
linkTitle: "The GitOps daemon"
weight: 3
description: "gitops daemon runs the bindings of a plan continuously: webhooks authenticated with HMAC, filters, debounce, polling of the Git hosts, its HTTP API with logs and status, the check of the nodes, Prometheus metrics, and outgoing notifications to JSON, Slack or Mattermost."
---

`norca-deployer gitops daemon` runs the bindings of a deployment plan continuously. It listens for the
webhooks of the Git hosts, polls the heads of the bindings' branches, checks drift, and runs each binding
when its repository changes. It is a foreground process: run it under the supervisor of your system
(systemd, a Windows service wrapper, a container, or a Norca job). **The deployer installs no services**,
and `apply` does not install the daemon into the cluster. A controller that runs as a job of the cluster is a
different program, [the GitOps operator](/docs/gitops/operator).

```shell
export NORCA_ADDR=https://10.0.0.11:4646 NORCA_TOKEN=... NORCA_GITOPS_API_TOKEN=...
norca-deployer -c cluster-deploy.hcl gitops daemon --addr :9095 \
  --tls-cert daemon.pem --tls-key daemon-key.pem
```

| Flag | Default | Description |
| --- | --- | --- |
| `--addr` | `:9095` | The listen address of the webhooks and the API |
| `--api-token-env` | `NORCA_GITOPS_API_TOKEN` | The environment variable with the token of the API; without a token the API answers on the loopback interface only |
| `--tls-cert`, `--tls-key` | | The TLS certificate and key of the daemon; both or neither |
| `--no-poll` | `false` | Do not poll the Git hosts: run on webhooks only |
| `--use-login-credentials` | `false` | Also fetch the sources of the stacks with the credentials of `rigger login` and the ssh agent of the person who runs the daemon ([credentials of the sources](/docs/gitops/security#credentials-of-the-sources)) |
| `--allow-local-sources` | `false` | Take sources of the stacks that are a `file://` URL, a local path or `dir://`; the binding's own repository may be a `file://` URL without it |
| `--workbook-config FILE` | | A startup configuration of the workbook commands: its placement and proxies, and the values and limits of [workbook bindings](/docs/gitops/workbook-watch#workbook-bindings-of-the-gitops-daemon) |
| `--server`, `--norca-token-env`, `--norca-ca-cert`, `--norca-insecure-skip-tls-verify` | | The cluster (default `NORCA_ADDR`, `NORCA_TOKEN`, `NORCA_CACERT`) |
| `--norca-client-cert`, `--norca-client-key` | `NORCA_CLIENT_CERT`, `NORCA_CLIENT_KEY` | The client certificate of a cluster that verifies its clients (`security.verify_https_client`); both or neither |
| `-c`, `--secret-key`, `--secret-key-file` | | The plan with the bindings, and the master key of its `!enc:` values |

On `SIGINT` or `SIGTERM` the daemon stops: it waits for the notifications under way, and leaves a
running operation of the servers running unless the binding's `policy.cancel_on_shutdown` is set.

**The daemon's runs are unattended.** A binding without a `verify` block that applies, or that a push or the
poll runs to plan, first asks the servers of its region [`GET /v1/rigger/info`](/docs/api/rigger-info), once
per run, and sends its stack only when they evaluate stacks in a process of their own. Otherwise the run fails
with the reason, which is the last error of the binding in `gitops status`; nothing is sent. A `gitops sync`
of a `plan-only` binding is a run by hand and asks nothing. See
[unsigned stacks](/docs/gitops/stack-bindings#unsigned-stacks).

## Webhooks

Point the webhook of the provider at `POST /v1/gitops/webhook` (`POST /webhook` works too).

```mermaid
sequenceDiagram
    participant G as Git host
    participant D as gitops daemon
    participant R as Run of the binding
    G->>D: POST /v1/gitops/webhook (payload, signature)
    D->>D: find the bindings whose secret_key signed it
    alt no binding verifies
        D-->>G: 401 Unauthorized, logged at most once a minute
    else signed
        D->>D: parse the event, match repository, events, branches, tags
        D-->>G: 200 accepted (or ignored)
        D->>D: wait debounce_duration for more pushes
        D->>R: one run of the head the branch or tag has now
    end
```

- **Authentication.** Each binding has its `webhook.secret_key`, and the kind of the signature must fit the
  provider of the binding; Forgejo and Gitea signatures fit a binding of either. The secrets never leave the
  memory of the daemon.

  | Provider | Header | Check |
  | --- | --- | --- |
  | Forgejo | `X-Forgejo-Signature` (Forgejo also sends the Gitea header) | HMAC-SHA256 of the body |
  | Gitea | `X-Gitea-Signature` | HMAC-SHA256 of the body |
  | GitHub | `X-Hub-Signature-256` (`sha256=...`) | HMAC-SHA256 of the body |
  | GitLab | `X-Gitlab-Token` | the secret token, compared in constant time |

- **A shared URL** finds the bindings by their secret: one webhook can serve several bindings of the same
  repository. `?binding=<name>` names one binding; a name that is not a binding answers `401`, as a wrong
  signature does, so that the names can't be probed without a secret.
- **Filters.**
  - `events` defaults to `push`; `release` counts published releases and needs `filter_tags`. Any other event
    is refused when the plan is loaded.
  - A branch push needs `filter_branches`, or the `branch` of the binding (by default `main`).
  - A tag needs `filter_tags`: without it no tag runs the binding.
  - Patterns are those of `path.Match`: `*` stops at a `/` (`release/*` matches `release/1.2`, not
    `release/1.2/fix`).
  - The repository of the event must have the path of the binding's `url` (a GitLab event that names it under
    `project`, as a release hook does, counts). An event that names no repository runs nothing and is logged
    (`WARN`), so one secret may serve the webhooks of several repositories; pings and deleted refs run nothing.
  - **A binding pinned by `ref`** follows no branch: only a push to the branch its `ref` names, or of the tag
    it names, runs it (`filter_tags` need not name that tag).
- **What runs.** An event is a trigger only: the run takes the head its branch, or its tag, has on the Git host
  when the run starts (as the poll reads it), never the commit named in the payload. A replayed or redelivered
  old push runs the current head, which is usually already in sync.
- **Limits.** A body may have 25 MiB. Too many webhook requests at once answer `503`;
  the poll catches up a push that was lost this way.

| Answer | Meaning |
| --- | --- |
| `200` `{"status":"accepted","matched_bindings":N,...}` | Verified; `N` bindings matched and are scheduled (`0` means ignored by the filters) |
| `400` | The payload could not be read as an event of the provider |
| `401` | No binding's secret verifies the signature, the provider of the signature does not fit, or `?binding=` names no binding |
| `413` | The body is larger than 25 MiB |
| `503` | Too many webhook requests at once |

**Setting up the provider.** Content type `application/json`, the secret of the binding, the push event
(and the release event when `events` has `release`). The URL is reached by the Git host, so it needs an
inbound path to the daemon; without one, set `placement.inbound = "none"` in the
[startup configuration](/docs/gitops/placement-and-proxies) and rely on polling.

```hcl
webhook {
  secret_key      = "!enc:v1:aes-gcm:..."    # required with a webhook block
  events          = ["push", "release"]
  filter_branches = ["main", "release/*"]
  filter_tags     = ["v*"]
}
```

| Key | Default | Description |
| --- | --- | --- |
| `secret_key` | | The secret of the provider's webhook; required |
| `events` | `push` | `push`, `release`; `release` needs `filter_tags` |
| `filter_branches` | the `branch` of the binding, else `main` | Patterns of the branches whose pushes run the binding |
| `filter_tags` | | Patterns of the tags that run the binding; without it no tag does |

## Debounce and serialization

- **Pushes within `debounce_duration`** (default `5s`; `watch.debounce` for `workbook watch`) become one run of
  the latest.
- **A push during a run** waits for it and runs after it.
- **Runs of a stack directory are serialized**, even when two bindings name the same one. The servers run one
  operation of a stack at a time too.
- Pending events are lost when the daemon stops; the poll of the next daemon catches them up.

## Polling

Next to the webhook the daemon asks the Git host for the head of each binding's branch or tag every
`poll_interval` (default `60s`, at least `10s`, with a jitter), the way `git ls-remote` does, with the
credentials of the binding. A head that is not the last good commit starts a run, as a push would. A poll
of a [published stack](/docs/gitops/stack-bindings#a-published-stack) resolves its version constraint
instead.

- `policy.poll_interval = "off"` turns the poll off for one binding, `--no-poll` for the whole daemon.
- A poll that fails is recorded in the status (`Poll:` in `gitops status`) and counted in the metrics; it does
  not fail the binding.
- Polling is the way when no webhook can reach the daemon: a workstation, a CI runner, a host behind NAT.

## The API

| Endpoint | Token | What it does |
| --- | --- | --- |
| `POST /v1/gitops/webhook`, `POST /webhook` | the HMAC of the provider | A push |
| `GET /healthz` | none | Liveness, for a health check or a watchdog |
| `GET /v1/gitops/status` | API token | The configuration of each binding with its binding status |
| `GET /v1/gitops/logs?tail=N&binding=NAME` | API token | The last entries of the log (default 50), as JSON |
| `GET /v1/gitops/logs?after=log-<n>` | API token | Every entry after that one (what `gitops logs -f` reads); [headers below](#logs) |
| `POST /v1/gitops/sync/<binding>` | API token | A run of the binding now (`202`) |
| `GET /metrics` | API token | Prometheus metrics |

**The API token.** The endpoints marked "API token" need `Authorization: Bearer <token>` with the token
of `NORCA_GITOPS_API_TOKEN` (`--api-token-env`). Without a token they answer only a program on the same
machine: a request from the loopback interface, addressed to a loopback name, and not sent by a web page
(a request with `Origin` or a cross-site `Sec-Fetch-Site` is refused, against cross-site requests and DNS
rebinding). Anything else answers `403`. **Behind a reverse proxy on the same host, set a token**: every
client of the proxy looks local.

The commands that talk to a running daemon:

```shell
norca-deployer gitops logs platform --tail 50          # --addr :9095, --api-token-env
norca-deployer gitops logs platform -f                 # follow: every new entry
norca-deployer gitops sync platform                    # POST /v1/gitops/sync/platform
```

`gitops status`, `pause`, `resume`, `cancel`, `rollback`, `destroy` and `images` talk to the cluster, not
to the daemon: they work while the daemon is down. See [Status and lifecycle](/docs/gitops/status-and-lifecycle).

## Logs

An entry of the log names the binding, the provider, the trigger, the commit and its author, and, once
the run knows them, the stack and the operation. A run's entries go through these phases:

| Phase | What |
| --- | --- |
| `TRIGGER` | Why the run started: `webhook`, `poll`, `manual` (`gitops sync`), `window` (the change window opened), `heal` (a drift) |
| `SKIPPED` | The run did not start, and why: paused, `Degraded`, a failed commit before its retry |
| `FETCH` | The repository was read |
| `VERIFY` | The signature verified, and who signed |
| `PLAN` | What the servers would do |
| `APPLY` | The apply started (and, for a heal, each release set back) |
| `OPERATION` | A record of the log of the operation (`INFO` and above) |
| `IMAGE` | A [pending image update](/docs/gitops/status-and-lifecycle#pending-image-updates) was cleared or failed |
| `WARN` | Something the run went on without, such as a status that could not be read |
| `SUCCESS`, `FAILED` | The end of the run, with its duration |
| `NODES` | A [check of the nodes](#check-the-nodes) and what it found; it names no binding |
| `MAINTAIN` | A pass of the [link CA of region links](#region-links) that changed something or warns; it names no binding |

The log is in memory (`log_buffer_size` entries, shared by the bindings) and is lost when the daemon
stops; the binding status is in the cluster and stays. Secrets are removed from every entry
([redaction](/docs/gitops/security#what-never-appears-in-a-log)).

- **`gitops logs -f`** prints every entry logged after the ones shown, however many came in between. It reads
  `GET /v1/gitops/logs?after=log-<n>`, which answers with the newest ID in the header `X-Gitops-Log-Last`.
- **Dropped entries.** When the log dropped entries before they were read (more than `log_buffer_size` in
  between), `-f` says how many (`X-Gitops-Log-Missed`).
- **A restarted daemon** numbers its entries from `log-1` again: `-f` says that the daemon restarted and prints
  the new log from its start (`X-Gitops-Log-Restarted`).
- **Refused webhook requests** (a wrong signature, an unknown `?binding=`) are logged at most once a minute,
  with the count of those refused in between, so that they can't push the runs out of the log. The metric
  `norca_deployer_gitops_webhook_deliveries_total{result="unauthorized"}` counts each.

## Check the nodes

The daemon can also compare the installed nodes with the plan, as
[`norca-deployer plan`](/docs/deployer/how-apply-works#see-the-changes-first-with-plan) does. So you hear of a
node that somebody changed by hand, or that an `apply` did not finish. The daemon only reports and changes
nothing on a node.

```hcl
rigger {
  gitops {
    enabled             = true
    node_drift_interval = "6h"

    notification "ops" {
      url    = "https://hooks.example/norca"
      events = ["node-drifted"]
    }
  }
}
```

Without `node_drift_interval` there is no check, and the shortest interval is `10m`. The first check starts with
the daemon. Each later one starts this long after the end of the one before, so two checks never run at the same
time. A check ends after 24 hours at the latest. The nodes that it did not get to by then count as not compared.

**What the check needs.** It needs more than the bindings do:

- the SSH keys of the nodes and of their [bastions](/docs/deployer/configuration#bastions),
- the master key, if the plan or the files of `apply` are encrypted with it,
- the directories `.norca-deployer/` and `certs/` beside the plan file. The key of the CA is not needed.

If a key is missing, the daemon does not start and names it. The check asks the servers nothing, so it needs no
ACL token. Because the machine of the daemon can then log in to each node, protect it like the machine where you
run `apply`. If a node has a host key that this machine does not know, the log shows the key, and the daemon does
not record it.

**Restart the daemon after each `apply` of a changed plan.** The daemon reads the plan file when it starts. If you
change the plan file or a file of its [inventory directory](/docs/deployer/inventory), each check fails with
`the plan changed since the daemon started; restart the daemon` until you restart the daemon. Until then the
[metrics](#metrics) of the nodes keep their old values and no event is sent. So nothing says that a node is well
again, even if the `apply` of the changed plan repaired it.

The daemon does not notice an `apply` from another machine with another plan file. Healthy nodes then differ from
the plan that the daemon has. What `plan` [cannot see](/docs/deployer/how-apply-works#what-plan-cannot-see), the
daemon does not see either.

**The result.** Each check is an entry of the log with the phase `NODES`, for example:

```text
4 nodes compared with the plan, 3 of them for the first time since the start: 1 differs, 1 not reached. Differs: norca-worker-01 (update /etc/norca.d/norca.hcl; the agent restarts: the configuration changes). Not reached: norca-worker-03 (connection error: failed to dial SSH target (10.8.0.22:22): dial tcp 10.8.0.22:22: i/o timeout)
```

A check that failed has the phase `FAILED`. The [metrics](#metrics) have the numbers of the last check that
ended well.

The event `node-drifted` goes to the [notifications](#notifications) when other nodes differ from the plan than at
the last event, when a node differs in another way, and once when no node differs any more. The same difference is
not sent again. A node that was not reached or not compared is no reason for an event, but if it differed before,
it still counts.

**An `apply` during a check** looks like an `apply` that left the restart of an agent open. So an open restart
counts as a difference only when the next check finds it too. It then counts by mistake if one `apply` takes
longer than the time between two checks, or if two `apply` runs meet two checks in a row. Choose an interval that
is longer than an `apply` usually takes. Other changes of an `apply` that runs during a check can cause an event
at once, and the next check corrects it.

**A file that changes during a check.** Some files are only named in the plan, for example the file with the
Consul token or the `config_file` of `docker`. A check reads them once, at its start. If one of them changes during
the check, the daemon does not use the result, and one more check begins at once. If a file changes during that one
too, an entry of the log names the file, and the next check begins after the usual interval. This is no failure. It
sends no event and leaves the metrics as they are. The daemon does not notice a change of a program, a module or a
script during a check.

**After a restart.** The daemon keeps these results in memory only. After a restart it sends an event again for a
node that still differs. It does not send one when the difference went away in the meantime, so close such an alert
by hand.

**The cost.** A check looks at 5 nodes at a time. A node that does not answer takes 15 to 30 seconds, and one that
hangs takes about 3 minutes. The connections stay open until the check ends. Each of them takes an open file and
about 0.2 MB of memory, so by calculation 1000 nodes need 0.2 GB and 10000 nodes 1.7 GB. If somebody lowered the
limit of open files (`LimitNOFILE` of systemd, `ulimit -n` of a shell), it must be higher than the number of nodes.
The SSH server of a bastion also has one open file for each node behind it.

Two daemons with this setting both send each event. [The GitOps operator](/docs/gitops/operator) does not have
this check.

## Metrics

`GET /metrics` serves Prometheus metrics, behind the API token as the status is (a scraper sends
`Authorization: Bearer <token>`).

| Metric | Type | Labels |
| --- | --- | --- |
| `norca_deployer_gitops_runs_total` | counter | `binding`, `result`: `applied`, `in-sync`, `planned`, `failed`, `skipped` |
| `norca_deployer_gitops_run_duration_seconds` | histogram | `binding` |
| `norca_deployer_gitops_last_applied_timestamp_seconds` | gauge | `binding` |
| `norca_deployer_gitops_drifted_releases` | gauge | `binding` |
| `norca_deployer_gitops_consecutive_failures` | gauge | `binding` |
| `norca_deployer_gitops_degraded`, `norca_deployer_gitops_paused` | gauge (0 or 1) | `binding` |
| `norca_deployer_gitops_polls_total` | counter | `binding`, `result`: `ok`, `error` |
| `norca_deployer_gitops_webhook_deliveries_total` | counter | `provider`, `result`: `accepted`, `ignored`, `unauthorized`, `invalid` |
| `norca_deployer_gitops_notifications_total` | counter | `notification`, `result`: `sent`, `failed` |
| `norca_deployer_node_checks_total` | counter | `result`: `ok`, `error` |
| `norca_deployer_nodes_drifted` | gauge | |
| `norca_deployer_nodes_unreachable` | gauge | |
| `norca_deployer_nodes_not_compared` | gauge | |
| `norca_deployer_certificate_expiry_timestamp_seconds` | gauge | `certificate` |

The gauges of the bindings come from the binding status whenever the daemon reads or writes it, so after a restart
they appear with the first poll or drift check.

The last five metrics are there only with the [check of the nodes](#check-the-nodes), and its gauges appear after
the first check that ended well. They count the nodes that differ from the plan, that were not reached, and that
were reached but not compared to the end. A check that fails leaves the gauges as they are, so also make an alert
on the failed checks. One node that is away can leave many others not compared, because the firewall rules of a
node can need an address that only another node knows.

`norca_deployer_certificate_expiry_timestamp_seconds` is the end of a certificate in Unix seconds. Its label is
`cluster_ca`, `node_ca`, `libvirt_ca`, `link_root`, `local/<file>` for a client certificate beside the plan, or
`node/<name>`. The machines of the node scaling operator are not here.
[`norca-deployer status`](/docs/deployer/status#certificates) shows them.

```yaml
# Prometheus alerting rules
groups:
  - name: norca-gitops
    rules:
      - alert: GitOpsBindingDegraded
        expr: norca_deployer_gitops_degraded == 1
        for: 5m
      - alert: GitOpsNoApplyForADay
        expr: time() - norca_deployer_gitops_last_applied_timestamp_seconds > 86400
      - alert: GitOpsDrift
        expr: norca_deployer_gitops_drifted_releases > 0
        for: 30m
      - alert: NodeCheckFails
        expr: increase(norca_deployer_node_checks_total{result="error"}[1d]) > 0
      - alert: CertificateEndsSoon
        expr: norca_deployer_certificate_expiry_timestamp_seconds - time() < 14 * 86400
```

## Notifications

The daemon posts an outgoing webhook when:

| Event | When |
| --- | --- |
| `applied` | A binding applied a commit |
| `failed` | A run failed (also a heal that failed) |
| `degraded` | A binding failed `max_failures` times in a row and waits for a new commit or `gitops sync` |
| `drifted` | The drift of its releases changed (not at every check) |
| `healed` | A drift was healed |
| `image-updated`, `image-failed` | A [pending image update](/docs/gitops/status-and-lifecycle#pending-image-updates) was applied and runs, or failed |
| `awaiting-approval` | An apply ended at the [approval gate](/docs/gitops/status-and-lifecycle#awaiting-approval) of a job, or the drift check found a gate that closed after the release was ready: its deployments wait for an operator (no failure); when they succeed, `applied` follows |
| `rejected` | A deployment that waited for approval was rejected (summary "was not approved"), or a newer version replaced it (summary "was replaced by a newer version"); a deployment that fails after its approval is `failed` |
| `node-drifted` | The [check of the nodes](#check-the-nodes) found other differences than at the last event, or no node differs any more; it belongs to no binding |

```hcl
rigger {
  gitops {
    enabled = true

    notification "ops" {
      url      = "!enc:v1:aes-gcm:..."                 # a secret: a Slack webhook URL holds its token
      format   = "slack"                               # json (default), slack or mattermost
      events   = ["failed", "degraded", "drifted"]     # default: all
      bindings = ["platform"]                          # default: all
    }
  }
}
```

| Key | Default | Description |
| --- | --- | --- |
| `url` | | Where the notification is posted: an `http` or `https` URL, a secret (`!enc:`, `!file:`) |
| `format` | `json` | `json`, `slack` or `mattermost` |
| `events` | all | Of the events above |
| `bindings` | all | The bindings whose events are sent. With this key the notification does not get `node-drifted` |

- `json` posts the notification as an object: `event`, `binding`, `commit`, `operation`, `summary`,
  `error`, `drifted` (the drifted releases and resources), `nodes` (of `node-drifted`, see below) and `time`.
  `slack` and `mattermost` post a text message.
- The `url` is never logged: a delivery that failed is logged with the name of the notification.
- A delivery never holds a run up. A network error, a `5xx` or a `429` is tried again twice; a `4xx` is not.
  The deliveries under way are waited for when the daemon stops. An event whose third try failed is lost. The
  metric `norca_deployer_gitops_notifications_total` counts it, and the log has an entry.
- A notification that names both `bindings` and the event `node-drifted` is refused. Use a notification of its
  own for the nodes. `validate` warns when a notification names the event and `node_drift_interval` is not set.

```json
{
  "event": "failed",
  "binding": "platform",
  "commit": "<the commit of the run>",
  "operation": "<the name of the operation>",
  "summary": "<what happened, in one line>",
  "error": "<the error of the run, secrets removed>",
  "time": "2026-11-28T10:15:42Z"
}
```

A `node-drifted` event as `json`, formatted for this page:

```json
{
  "event": "node-drifted",
  "binding": "",
  "summary": "1 of 4 nodes differs from the plan, 1 of 4 was not reached",
  "nodes": {
    "checked": 4,
    "drifted_count": 1,
    "drifted": [
      {
        "node": "norca-worker-01",
        "changes": ["update /etc/norca.d/norca.hcl", "the agent restarts: the configuration changes"]
      }
    ],
    "unreachable_count": 1,
    "unreachable": ["norca-worker-03"],
    "not_compared_count": 0,
    "not_compared": []
  },
  "time": "2026-12-29T09:38:37.4323114Z"
}
```

The counts are complete, but each list has at most 20 nodes, and a node at most 5 changes. `more_changes` of a
node is the number of the others. A node can be in `drifted` and in one of the other lists at the same time, when
an earlier check found the difference and the last one did not get to the node.

## Proxies

With `--workbook-config FILE`, the daemon (and `gitops run`) reaches the API through the `placement` of that
startup configuration, and the Git servers through its `git.proxy`: HTTP CONNECT, SOCKS5 or an SSH bastion.
The sources of a stack on the binding's Git host take the same hop; one over ssh there is refused (write it as
`https://`), and an OCI source there is fetched directly, not through the hop.
`placement.inbound = "none"` says no webhook can reach the daemon: the bindings poll. See
[Placement and proxies](/docs/gitops/placement-and-proxies).

## Region links

With `security.region_links` in the plan, the daemon keeps the link CA of
[region links](/docs/networking/region-links#the-link-ca) in its region: **when it starts and then every
hour**, whatever the bindings do and whatever their mode, also with `--no-poll`.

- It gives the region its first intermediate, and renews it when less than a third of its lifetime is
  left or a request is pending (`norca mtls link-ca request`): it requests, signs with the root of
  `ca_dir` and installs. A new intermediate chains to the same root, so the links notice nothing.
- **It never creates the link root**: the first `apply` does
  ([Region links](/docs/deployer/multi-region#region-links)). A region whose root is missing in
  `ca_dir`, or different without a rotation of `ca_dir` that led to it, stops the step with an error,
  and nothing changes.
- **It rotates an `AUTO_GENERATE` link root on its own**: when a third of its lifetime is left it
  prepares the next root in `ca_dir`, has the region trust it, switches the region after
  `activation_delay` and lets the previous root go a day and `previous_root_grace` after the switch
  ([Rotating the link root](/docs/deployer/multi-region#rotating-the-link-root)). **Commit `ca_dir`**
  after a pass that says it changed it, so that the plans of every region use the same roots.
- A pass that changed something, or whose warnings (a root key in the clear, the end of a root it does
  not rotate) differ from those of the pass before, is logged with the phase `MAINTAIN`, a failed one with
  `FAILED`. These entries name no binding, so `gitops logs` without a binding shows them.
- The token needs `operator:read` to check the intermediate and `operator:write` to install one; a
  root key encrypted with the master key needs the master key (`--secret-key`, `--secret-key-file`),
  only to sign.
- The daemon reads the plan and the master key when it starts: **restart it after adding or changing
  `security.region_links` or the master key**.

## Running it

```ini
# /etc/systemd/system/norca-gitops.service, an example; the deployer installs no unit
[Unit]
Description=Norca GitOps daemon
After=network-online.target
Wants=network-online.target

[Service]
User=norca-gitops
WorkingDirectory=/etc/norca-gitops
EnvironmentFile=/etc/norca-gitops/env           # NORCA_ADDR, NORCA_TOKEN, NORCA_GITOPS_API_TOKEN
ExecStart=/usr/local/bin/norca-deployer -c cluster-deploy.hcl --secret-key-file /etc/norca-gitops/master.key \
  gitops daemon --addr :9095 --tls-cert daemon.pem --tls-key daemon-key.pem
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

- Run **one** daemon for a set of bindings. Two would both apply; a second one is safe only if it is
  `plan-only`. **High availability with a leader is [the GitOps operator](/docs/gitops/operator)**, `norca-gitops`, a job of
  the cluster with `count = 2` whose bindings are `Binding` objects.
- The daemon keeps no state on disk: a restarted or moved daemon goes on from the binding status in the
  cluster.
- `GET /healthz` answers without a token, for the health check of the supervisor.

A workbook applied continuously has its own form of the daemon, with its own API: [workbook watch](/docs/gitops/workbook-watch).
