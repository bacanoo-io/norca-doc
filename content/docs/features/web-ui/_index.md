---
title: "Web UI"
weight: 60
description: "The new Norca web UI: an overview dashboard, a page for every Norca feature, live updates over the event stream, light and dark mode."
---

## What and why

The web UI of Nomad v1.6.5 is built on Ember.js 3.28, an unsupported major version, with Bulma and parts of
a vendor design system. It has no overview page (the root redirects to the jobs list), shows one region at
a time, updates through blocking queries, and its flat menu has no room for the features Norca adds.

Norca ships a new UI, served by every agent at `/ui/`. It is built on **Ember 6.12** (an LTS release) with
**[Tabler](https://tabler.io/)** (MIT) as the visual base, through Norca's own component layer, and
**Apache ECharts** for charts. The landing page is an overview **dashboard**, the menu is grouped by task,
and open views update live from the [event stream](/docs/features/event-stream). Every page meets the
WCAG 2.1 AA contrast requirements in light and in dark mode and can be operated by keyboard.

## How it works

### Frame

- **Top bar:** the command palette (`Ctrl K`: navigation, search and actions, including switching the
  theme), the region, the namespace selector, notifications from the event stream, the light/dark
  switch, and the token. **The UI manages the region of the agent that serves it, and that region
  only**: every region is its own cluster with its own tokens, and the UI links to no other region.
  The top bar and the page title name the region.
- **Left menu:** grouped, collapsible.
- **Page header:** title, the namespace in scope, and the page's main action.

### Pages

| Menu group | Pages |
| --- | --- |
| Overview | **Dashboard**: the health card of the region (leader, servers alive, seal, last backup, allocations), health numbers, warnings with what to do, deployments in progress, the latest events |
| Workloads | Jobs (with allocations, deployments, versions, scaling, services, placement and events per job), Packages (releases, stacks, the catalog of the registries of the cluster with install and upgrade forms, the registries), Objects (custom objects of the operator framework), Deployments |
| Services and networking | Services (catalog with per-instance health), Intentions and rules (service intentions and network rules) |
| Capacity | Clients, Topology, Storage, Quotas, Scaling |
| Configuration | Variables, Secrets, Admission policies, Type definitions |
| Operations | Servers, Evaluations, Backups |
| Access | Tokens, policies, roles |

Lists share filtering and column selection; objects, rules and policies are edited in a unified
HCL/JSON editor. Highlights per feature:

- **Secrets:** the secrets of a namespace with versions, metadata, the jobs that reference a path and recent
  audit records; **values are read only on an explicit *Reveal*** (an audited read), kept only in the page and
  dropped on Hide or navigation. A secret's page shows its expiry, its rotation interval with the time
  the rotation of the current version is due, and its rotation job, and warns when the value expired or
  the rotation is due. The seal status of every server is shown here and in the health card of the
  dashboard. **Unsealing stays in the CLI.** See [secret store](/docs/features/secrets).
- **Backups:** backup list, browsing, comparison, restore with an age identity, schedules. See
  [backup and restore](/docs/features/backup-restore).
- **Objects and type definitions:** object pages with lifecycle, webhook approval and limits. See the
  [operator framework](/docs/features/operator-framework).
- **Deployments that wait for approval:** a job with an
  [approval gate](/docs/job-specification/gate) shows an "Approval gate" badge, and a deployment that
  waits shows "waiting for approval" in the lists and a "Waiting for approval" panel (since when, and
  that nothing of the version is placed) on the deployment page, the Deployments tab of the job and
  the job overview. **Approve** opens the gate; **Reject** asks first, then fails the deployment and
  the job returns to the version that ran before. The buttons appear only with `submit-job` in the
  namespace. After the decision the panel shows it, who decided (the accessor ID of the token, or
  `alloc:<allocation ID>` for a workload identity) and when.
- **Batch jobs:** the page of the job says for each task group how much of its
  [work is done](/docs/concepts/schedulers#a-new-version-of-a-batch-job), such as "4 of 6 done", and how much
  was interrupted, or failed, and does not run again. **Run again** asks first and then does all work again,
  with the counts that the job has now. It is not there for a launch of a periodic or parameterized
  job. The page of an allocation says why its work runs again, or that it does not.
- **Rebalancer:** the Servers page has a **Rebalancer** card with the status of the
  [rebalancer](/docs/features/rebalancer), from the leader of the region. It needs
  `operator:read`; without it the card is hidden. It shows the mode (Off,
  Supervising, Dry run, Active), the server, trigger, scope, interval, threshold and
  maximum of concurrent drains, the last pass with its age, duration and error,
  and tables of the fragmentation (a value at or above the threshold is marked),
  the [blocked work](/docs/features/rebalancer#why-does-my-job-still-wait) with
  `trigger = "blocked"` (each work with its job, group, priority, since when it waits, its
  state with the reason, its node and until when it is held; the first 10, then
  *Show all*), the plans (with the work each makes room for, and the change of the
  [score](/docs/configuration/rebalancer#what-max_score_loss-means)), the
  rebalance drains (linked to their client, with who requested a
  manual move, `rebalancer` for a drain of the loop), the cooldowns (with the
  accessor of the last drain, *an earlier drain* when the node's own shutdown
  drain came after the drain the cooldown runs from, marked *backed off* when
  the rebalancer canceled its own drain), the allocations
  [moved to another datacenter](/docs/features/rebalancer#replacements-in-another-datacenter)
  (with both clients, only when there are any) and the skips (the first 10, then
  *Show all*). The card loads the status when the page renders and on its
  *Refresh* button; it does not refresh by itself. On the client page, the
  drain card has a *Started by* item:
  the rebalancer with the reason, the fragmentation, the scope, who requested a
  manual move and the cancel reason; the node itself for its shutdown drain; or
  the accessor of the caller. A node that does not drain shows its *Last drain*:
  the status, its age and who started it. Forcing a drain of the rebalancer warns
  that it takes the drain over. The placement panel of a job has a
  *Rebalancing* row per group: `allowed`, `allowed (scope: <rebalance_scope>)` or
  `not allowed`. With `trigger = "blocked"` the threshold is marked *not used*. The states
  of blocked work are *Planned*, *Held*, *Fits now*, *Fits a drained node*, *No fit* and
  *Not checked*. Without a row the table says *No blocked work waits for room.*, or
  *Blocked work was not looked at in this pass.* when the pass cannot tell. The UI starts no move; use
  [`norca operator rebalancer move`](/docs/commands/operator/rebalancer/move) for a node and
  [`norca alloc move`](/docs/commands/alloc/move) for one allocation.
- **Quotas, Admission policies, Scaling, Services, Intentions and rules:** see
  [quotas](/docs/features/quotas), [admission control](/docs/features/admission-control),
  [autoscaler](/docs/features/autoscaler), [service discovery](/docs/features/service-discovery),
  [network rules](/docs/features/network-rules).

### Live updates

The UI keeps one connection to the event stream (`/v1/event/stream`). The dashboard refreshes when the
stream reports a change and falls back to polling while the stream is not connected.

### Building the UI into the binary

The UI is embedded into the `norca` binary when it is built with the `ui` Go build tag. `make` sets the tag
unless the `NORCA_NO_UI` environment variable is set, and `make prerelease` builds the UI before embedding
it. **A binary built without the tag serves no UI.** At run time the UI is
controlled with the agent's [`ui`](/docs/configuration/ui) block.

## Example

```hcl {filename="norca.hcl"}
ui {
  enabled = true
}
```

Open `https://<agent address>:4646/ui/` and sign in with an ACL token. With ACLs enabled, the pages show
what the token's policies allow; see
[Configuring ACLs for the web UI](/docs/other-specifications/acl-policy#configuring-acls-for-the-web-ui).

The design mockup, with fictional data, shows the layout of the main pages:
[ui-mockup.html](/design/mockups/ui-mockup.html).

## Configuration reference

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `ui.enabled` | bool | `true` | Serve the UI. |

The other keys of the `ui` block (Consul and Vault links, a label, the content security policy) are
described in the [`ui` block reference](/docs/configuration/ui).

## CLI and API

| Command | Description |
| --- | --- |
| [`norca ui`](/docs/commands/ui) | Open the UI in a browser, optionally at a job, allocation or node |

**The UI uses the public [HTTP API](/docs/api) only.**

## Limits and status

- Available (UI phases 1–4): the frame, the dashboard, all pages listed above, light and dark mode.
- English only; there is no translation layer.
- The previous UI of Nomad v1.6.5 (formerly at `/ui/legacy`) has been removed; its links open the
  not-found page of the UI.
- The Secrets page takes the last access from the `SecretAccess` event stream (there is no audit query
  endpoint), and finds the jobs that reference a path by reading the first 50 job specifications of the
  namespace.

## Design

[Web UI and Tabler migration – plan](/docs/design/ui-plan): information architecture, global frame, pages,
UX patterns, visual direction and the migration method.

The next step is the [Web UI v2 plan](/docs/features/web-ui/plan): names instead of raw IDs, conditions
coloured by meaning, a menu grouped by relationship, a dashboard and a region map on the internal
metrics, and a Related card on every detail page. Its [preview](/docs/features/web-ui/preview) is a
clickable mockup with example data.
