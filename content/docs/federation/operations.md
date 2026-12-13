---
title: "Operating a federation"
linkTitle: "Operations"
weight: 9
description: "Running a federation: the links and streams in norca operator bus status, the health checks of the mirrors, durables and storage with their remedies, the log messages, adding and removing a region, traffic between regions, and troubleshooting."
---

## Looking at the links and streams

```shell
norca operator bus status                 # the server you talk to
norca operator bus status -server eu-2    # another server of the region
norca operator bus status -json
```

The status is **local to the server** it is asked from (`GET /v1/operator/bus`, an `operator:read` token):

| Part | What to look at |
| --- | --- |
| `JetStream Domain` | `fed-<region>` on every server |
| `Leaf Node Port` | `4652` (or the configured port) on every server with the `federation` block |
| **Federation Links** | Columns `Region`, `Server`, `Address`, `Direction`, `RTT`. On a spoke's server: one `out` link to an origin server. On an origin server: the `in` links of the spokes' servers. `No federation links` when there are none |
| **Streams** | The column `Account` is `FEDERATION` for the federation streams: `OBJ_fed-packages`, `KV_fed-config`, `FED_CAPACITY_<r>`, `FED_REGISTRY_<r>` |
| `Connections`, `Leaf nodes` | Counts the leaf readers of change data capture only, not the federation links |

In the JSON form the links are `FederationLinks[]` with `Region`, `Server`, `Address`, `Outgoing` and `RTT`.
`Region` is the origin for an outgoing link and the region of the certificate for an incoming one; it can be
empty for a moment while a link is being set up.

## Health checks

The Raft leader of each region checks the federation streams on every pass (30 seconds) and **logs each
change of state once**: a warning when something goes wrong, an info message when it is healthy again.

| Message | When | What to do |
| --- | --- | --- |
| `federation: the mirror reports an error` | NATS reports an error on a mirror | Check the link and the source region (`remedy` in the log). The leader resets the mirror's durable once per pass |
| `federation: the mirror makes no progress` | The mirror lags and its last sequence has not moved for 3 passes | Check the link and the source region. When the account storage is near its limit, the remedy says `raise bus.federation_max_bytes`: a full account shows only as a stall |
| `federation: the durable of a region makes no progress` | In the source region: messages are pending for a region and the ack floor has not moved for 3 passes | Check the region named in the log, its link and its mirror's errors. The durable is kept; it is removed only when that region leaves the list |
| `federation: the account FEDERATION stores more than its limit; NATS does not hold the mirrors of a clustered region to it` | The account stores more than `bus.federation_max_bytes` | Raise `bus.federation_max_bytes`, or find the mirror that grows |
| `federation: the mirror lacks messages its source holds, rebuilding it from the first sequence` | A caught-up mirror lacks messages its source holds, twice in a row | Nothing: the mirror is rebuilt. Look for the cause when it repeats |
| `federation: the mirror lacks messages its source holds; it was rebuilt within the heal interval, so it is kept as it is` | The same within 10 minutes of the last rebuild | Wait for `next_rebuild_after`; look at the link |
| `federation: the mirror lacks messages its source holds; it is kept as it is, since a rebuild would drop a package object this region keeps and its source holds no more` | The mirror of the packages lost a message of another version than the current one, and holds the object the region last applied, which the origin pruned ([lost messages heal](/docs/federation/architecture#lost-messages-heal)) | Apply the current version in this region: its pin then moves to an object the source holds, and the mirror is rebuilt. Publish a new version if the current one can't be applied here (`remedy` in the log) |
| `federation: the rebuild drops a package object this region keeps and its source holds no more: the mirror lacks messages of the current version, which this region can apply only from a rebuilt mirror` | The mirror lost a message of the current version, so it is rebuilt although the rebuild drops the objects named in `objects` | Apply the current version in this region, which moves its pin; the heal of drift can't apply a dropped object again |
| `federation: the mirror is healthy again`, `... makes progress again`, `... is within its limit again` | The state is back to `ok` | |

The fields of the warnings: `stream`, `state` (`ok`, `error:<code>`, `stalled`, `stuck`), `lag`, `last_seq`,
`account_store`, `account_max_store`, `remedy`, and for a durable `consumer`, `region`, `pending`,
`ack_floor`.

> [!NOTE]
> **The health of the links and mirrors shows in the log only:** watch the messages above. The packages
> have the [`Federation` event topic](/docs/federation/packages#server-endpoints-and-acl), whose
> `FederationPointerChanged` tells in every region that its copy holds a new version, and the endpoints
> report their timings as `norca.server.federation.publish`, `.current`, `.history`, `.package` and
> `.origin_check`.

## Looking at the published versions

```shell
norca-federation status                  # the region of NORCA_REGION, with NORCA_TOKEN
norca-federation status -region us       # region us, with a token of us
norca-federation history                 # the versions, newest first
```

- **`Region: us (mirror)`** is a region whose copy is a mirror of the origin. Any other copy shows
  `(origin)`: the origin's, but also that of a region whose stream does not exist yet, and that of an
  old origin that still keeps its sources after a move. A region
  whose stream is still a mirror while its block names it the origin has not finished its
  [promotion](/docs/federation/origin#moving-the-origin).
- **`Lineage`** is the [lineage](/docs/federation/origin#the-lineage-of-the-configuration) of the region's
  copy of the configuration, `none` without one. Every region of one federation shows the same ID.
- **`Pointer`** is the version the region holds, `none` before the first publish. A region whose pointer
  stays behind the origin's has a mirror that lags: see the health checks above.
- **`Next`** is the pair the next publish takes, as this region's copy computes it (at the origin, the
  pair the publish must take); `none` when no version can be published.
- **`warning:` lines** come from the server: a stream that does not exist yet, a value on `current` that
  is no pointer, a next pair that would overflow.
- **`Binding:`, `Applied:`, `Error:` and `Held:`** are the region's configuration binding: whether it
  applied the pointer's version (`Applied` names the revision `e<epoch>.v<version>-...`), why it failed,
  and what it holds for a person ([applying in a region](/docs/federation/applying#status-and-events)).
- **`Waiting:`, `Older:`, `Request:` and `Planned:`** are of the binding too: how many runs waited for a
  package the region does not hold yet, why the package of the pointer was only planned, why a sync or
  prune-guarded request ended without what it asked for, and the package the held resources are of.

## Other log messages

| Level | Message | Meaning |
| --- | --- | --- |
| Info | `federation remote set` (`origin`, `urls`) | A spoke's server dials the origin at these addresses |
| Info | `federation regions set; the clients of the bus reconnect` | The region list changed; every bus client reconnects once |
| Info | `federation: mirror created`, `federation: created the durable of a region` | The leader made a mirror or a durable |
| Info | `federation: deleted the mirror of a region no longer in the list`, `... the durable of a region no longer in the list` | A region was removed from `regions` |
| Info | `federation: promoted the mirror to the source of the origin`, `... wrote the pointer with the epoch of the promotion`, `... the promotion of the origin is done` | The steps of an [origin move](/docs/federation/origin#moving-the-origin) |
| Info | `federation: raised the epoch of the origin above the epochs of the listed regions` | The origin [moved back](/docs/federation/origin#moving-the-origin-back) and raised its epoch |
| Info | `federation: the bus took the region list it had refused` | A region list the bus refused on a reload was given again by the remote loop, and taken |
| Info | `federation: the pointer of this region's config no longer names a package object this region lacks` | The region reports its version again |
| Info | `federation: pruned old package versions` | The [pruning](/docs/federation/architecture#retention-and-storage) removed old objects and history keys |
| Warn | `bus federation link refused` (`remote`, `error`) | A leaf link was refused; the error says why. Logged at most once a minute per remote host |
| Warn | `federation: the stream is a source where a mirror belongs, leaving it` | A region holds a source where the configuration expects a mirror, for example after the block changed by hand. The leader does not delete it |
| Warn | `the federation block applies only after a restart` | The block was added or removed by a reload |
| Warn | `federation: the epoch of a listed region is unknown, raising above the epochs that answered` | An origin that moved back raised its epoch without the answer of the regions named |
| Warn | `federation: the lineage key of the config held another value, wrote the recorded lineage over it` | The key `lineage` of `fed-config` was repaired ([the lineage](/docs/federation/origin#the-lineage-of-the-configuration)) |
| Error | `federation: the new origin has not promoted the config above the epoch of this region, keeping the sources of the old origin` | The old origin waits for the new one ([the old origin and the spokes wait](/docs/federation/origin#the-old-origin-and-the-spokes-wait-for-the-new-one)) |
| Error | `federation: the new origin holds another federation lineage, keeping the sources of the old origin` | The new origin's configuration is not a copy of this one: for example it had no mirror. The old origin keeps its sources |
| Error | `federation: the new origin is at a version below this region's: ...`, `federation: the version the new origin reports was published in an epoch before that of this region's version, ...` | The new origin does not hold the versions this region holds: publish on the new origin |
| Error | `federation: the new origin ..., keeping the mirrors of the old origin`, `federation: the new origin is at a version below this region's copy: ...` | The same wait in a spoke, for the mirrors it has of the old origin; the `remedy` field says what to do |
| Error | `federation: the pointer of this region's config names a package object this region does not hold, so it reports no version and an old origin keeps its sources: ...` | A promoted origin whose packages never received the object of its pointer: publish the next version there, or move the origin back to a region that holds the object |
| Error | `federation: the bus did not take the region list of the block, the next pass of the remote loop tries again` | A reload changed `regions` and the bus refused the list; the loop gives it again on every pass (30 seconds) until the bus takes it |
| Error | `federation: setting the leaf remote of the bus failed` | The remote could not be set; the loop retries every 30 seconds |
| Error | `reloading the federation configuration failed` | A reload could not apply the block to the bus |
| Warn | `system bus: an operation failed, retrying` (`keeping the federation streams`, `pruning the federation packages`) | A pass of the leader failed; it retries with a back-off from 1 to 30 seconds |

## Adding and removing a region

**Adding region `sa`:**

1. Issue the certificates of `sa` from the federation's CA (`server.sa.norca`).
2. Add `"sa"` to `regions` in the block of **every server of every region**, and reload. Each reload makes
   the bus clients of that server reconnect once.
3. Start `sa` with the same block. Its servers dial the origin; the origin creates the durables
   `FEDM_<origin>_sa`, and every region mirrors `FED_CAPACITY_sa` and `FED_REGISTRY_sa`.
4. Open the leaf port of the origin to the servers of `sa`.

**With the deployer,** add `sa` to `federation.regions` and its network to `federation.cidrs` in every
plan, and write the plan of `sa` in the same directory: `validate` refuses plans whose sets of regions
differ. Apply the existing regions, then `sa`. From then on every publish checks the package for `sa`
too.

**Removing region `sa`:** remove it from `regions` everywhere and reload. The other regions delete their
mirrors of `sa` and the durables `FEDM_<r>_sa`. A region that is only down keeps all of these, so removal
from the list is the only way they are deleted.

> [!IMPORTANT]
> **A region in some lists but not in others** is refused by the servers that do not list it: their
> certificate check takes only regions of their own list. Change the list in every region in the same
> maintenance window.

## Traffic between regions

A federation shares configuration; **it moves no traffic.** For services across regions:

- **Between services:** an upstream in another region is reached through that region's
  [mTLS gateway](/docs/features/native-mtls/sidecar-and-gateway). Each region keeps its own workload CA;
  the servers exchange the public roots over RPC, so certificates of other regions are trusted. A private
  CA key never travels. A federation with one trust domain sets `mtls.trust_domain` the same in every
  region.
- **Planned:** an upstream may name several regions in a written order, and the sidecar uses the first
  whose gateway accepts connections.
- **From outside, planned:** each region keeps its own record of a shared DNS name in a weighted or
  multi-value set of the DNS provider, with the provider's health check taking a region out of the
  answers ([DNS records](/docs/features/dns-records)).

## Troubleshooting

| Symptom | Likely cause | What to do |
| --- | --- | --- |
| The agent does not start: `federation needs tls.rpc ...` | `tls { rpc = true }` is missing | Turn on the RPC TLS with a server certificate |
| The agent does not start: `federation needs acl.enabled ...` | ACLs are off | Turn on ACLs |
| The agent does not start: `server.federation needs the system bus ...` | `server.bus { enabled = false }` | Turn the bus on |
| `federation.regions: ... both join to ...` | Two region pairs make the same durable name (`a_b` + `c`, `a` + `b_c`) | Rename a region |
| `No federation links` on a spoke | The origin is not reachable on the leaf port, Serf does not know the origin's servers, or the link is refused | Check the firewall to port `4652` of the origin; check `norca server members` for the origin's servers; set `origin_servers`; look for `bus federation link refused` on the origin |
| `bus federation link refused: ... no certificate` | The dialing server has no certificate | Give every server its certificate (RPC TLS) |
| `... the certificate names no region of the federation other than <own>` | The spoke's region is missing from the origin's `regions`, or the certificate names the origin's own region | Align `regions` in every region; check the certificate's names |
| `... names more than one region of the federation` | A certificate with names of several regions | Issue one certificate per region |
| `a leaf node needs a token (a change data capture reader); a federation link needs the federation block, which this server has not` | A spoke dials a server without the block | Add the block to every server of the origin |
| A CDC leaf reader is refused with `... the leaf listener runs only for the federation` | The listener runs only because of the federation | Set `bus { leafnodes { enabled = true } }` for change data capture |
| `the mirror makes no progress` with the remedy `raise bus.federation_max_bytes` | The account is full | Raise `bus.federation_max_bytes` (a restart), or find the stream that grows |
| An old origin keeps its sources after a move, or a spoke keeps its mirrors of the old origin | The new origin has not promoted yet, is unreachable, was mistyped, lags behind, lacks the object of its pointer, or holds another lineage | Check the block in the new origin; check its leader's log for the promotion; fix the `origin` if it is wrong; publish on the new origin when it lags; read the log of the region that waits ([the old origin and the spokes wait](/docs/federation/origin#the-old-origin-and-the-spokes-wait-for-the-new-one)) |
| After a single server became clustered: `carrying the FEDERATION streams of the standalone bus over failed, retrying` | The snapshot or restore fails | See [a single-server region becomes clustered](/docs/federation/origin#a-single-server-region-becomes-clustered) |
| `publish`: `region us is not the origin eu of the federation` | The region asked (`NORCA_REGION`, else the region of the agent at `NORCA_ADDR`) is not the origin | Publish with `NORCA_REGION` set to the origin and a token of the origin |
| `publish` or `status` refused with `403` | The token is not valid in the region asked, or has no `federation` rule | Use a token of that region: a token is valid in its own region only. `publish` and `origin check` need `publish`, the reads `read` |
| `publish` refused with `409` | Another publish took the pair, or a reload changed the `federation` block during the checks | Publish again; nothing was published ([the answers](/docs/federation/packages#the-answers-of-a-publish)) |
| `publish` refused with `503` | The origin's leader changed, its promotion is not done, its configuration holds no lineage yet, or its bus can't be used now | Publish again later |
| `publish`: `no signature of the package by the public keys given signs its digest ... for the version ... of the lineage ...` | The package was signed for another lineage, or for none: the configuration was made again since it was signed | Publish again with `norca-federation publish`, which signs for the lineage the origin reports |
| `publish` with `-lineage`: nothing is signed | The origin reports another lineage than the one given | Check with `norca-federation status` whether the configuration was made again on purpose |
| `the package is refused: ...` names `reject_job_registration` or `pause_eval_broker` | The `scheduler-config` block of the package names an emergency switch, with any value | Remove both from the block ([what a package may hold](/docs/federation/packages#what-a-package-may-hold)) |
| `the package is refused: region <r>: ...` | The package holds a kind, field, secret, generated value or source that a package may not hold, with the values of region `r` | Fix the package; `publish` checks the same before it sends ([what a package may hold](/docs/federation/packages#what-a-package-may-hold)) |
| `warning: regions/<x>.vars.hcl is the file of no region of the federation` | A region file whose name is not a region of `regions` | Rename it to the region it is for |
| `publish`: `the stack of the package is "..." in the namespace "...": a federation stack is "federation" in the namespace "norca-system" ...` | The `rigger` block of `stack.hcl` names another stack or namespace, or no namespace | Write `name = "federation"` and `namespace = "norca-system"` ([what a package is](/docs/federation/packages#what-a-package-is)) |
| `Binding: not written yet` in `norca-federation status` | The deployer plan has no `federation.trusted_keys`, or `apply` did not reach the step | Add `trusted_keys` and the `norca/norca-gitops` module to the plan and apply it, or write the Binding ([the configuration binding](/docs/federation/deployer-and-rigger#the-configuration-binding)) |
| The Binding stays `OutOfSync` at a new version | Its first package, or `plan-only`: the run only plans | Review the plan, then `norca-deployer gitops sync --object norca-system/federation` ([the first apply](/docs/federation/applying#the-first-apply-and-take-overs)) |
| The run fails with `... takes over resources no release owns: ...` | The package writes resources of the region that no release owns, and the Binding has no `adopt` | Set `adopt = true` in the Binding's `federation` block, or remove the resources, then sync |
| The Binding is `Failed` and retries after the pointer changed, with a `Waiting:` line | The package object, or the lineage of the configuration, has not reached the region yet. These runs are counted in `waits`, never as failures | Nothing: the run is tried again after its back-off. When the count grows, look at the [health checks](#health-checks) |
| An `Older:` line, and the Binding stays `OutOfSync` | The package of the pointer was published below the applied one, or in a configuration of another lineage | Publish the missing versions again at the new origin; or, when the region is meant to take that package, sync after the status showed it ([a package the region does not apply by itself](/docs/federation/applying#a-package-the-region-does-not-apply-by-itself)) |
| A `Request:` line | A sync or prune-guarded request ended without what it asked for: the pointer names another package, or the status showed no plan of the package yet | Ask again after the plan ([requests](/docs/federation/applying#requests-stay-pending-until-a-run-ended-them)) |
| `Held:` lines stay | A run held deletions or changes that stop work | Move the work, then `norca-deployer gitops sync --object norca-system/federation --prune-guarded` ([deletions that stop work](/docs/federation/applying#deletions-that-stop-work)) |
