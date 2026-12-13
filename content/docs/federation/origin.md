---
title: "The origin region"
linkTitle: "The origin"
weight: 3
description: "The origin region of a federation: what it holds, what happens when it is lost, moving it to another region with a raised epoch, the old origin's wait for the new one, a lost store, and a single-server region that becomes clustered."
---

The **origin** is the region that holds the **sources** of the packages (`fed-packages`) and of the pointer
(`fed-config`), and the **hub** of the leaf node tree. It is named by `federation { origin }`, the same in
every region. Every other region mirrors it.

The origin is **not an authority over the other regions**: they schedule, keep their tokens and apply
their configuration by themselves. Only publishing a new version needs the origin.

## The origin is lost

| What | While the origin is down |
| --- | --- |
| Publishing | **No new version** can be published |
| Reading | Every region still answers `status`, `history` and the packages from its own mirror |
| Applying | Every region keeps applying and healing the **last version it has** |
| Capacity and registry exchange | Stops too, because it passes through the hub: after 5 minutes the [advice](/docs/federation/advice) shows the other regions as stale, and registry notices stop |
| Jobs, tokens, secrets | Unchanged: they never depended on the origin |

**Nothing moves by itself.** When the origin comes back, the links are dialed again and the mirrors catch
up from where they stopped. When it does not come back, an operator moves the origin.

## Moving the origin

Moving the origin re-roots the tree. The order:

1. **Pick the region.** Choose the region whose mirror of `fed-config` is the most advanced, and check it
   with [`norca-federation origin check`](/docs/federation/packages#the-commands-of-norca-federation)
   (below). Before the first publish no region holds a pointer, and any region with a mirror can take the
   role.
2. **Change the block in every region.** Set `federation { origin = "us" }` on every server of every region
   and reload (SIGHUP) or apply the deployer plans. The block must name the same origin everywhere.
3. **The leaders do the rest:**
   - the leader of `us` **promotes** its mirrors: `fed-packages` first, then `fed-config`. A promotion
     removes the mirror configuration and adds the subjects of a source in one update;
   - with the same update it **records the epoch of the promotion**, one above the epoch of the pointer
     (or of the highest history entry), and then writes the pointer `current` again with that epoch:
     `{epoch+1, version, digest, object}`;
   - every other spoke dials `us` and **recreates its mirrors** of the new origin (NATS can't re-point a
     mirror).

```mermaid
sequenceDiagram
    autonumber
    actor Op as Operator
    participant US as Leader of us (new origin)
    participant EU as Leader of eu (old origin)
    participant AP as Leader of ap (spoke)
    Op->>US: federation { origin = "us" } (reload)
    Op->>EU: federation { origin = "us" } (reload)
    Op->>AP: federation { origin = "us" } (reload)
    US->>US: promote OBJ_fed-packages (mirror to source)
    US->>US: promote KV_fed-config, record epoch = e+1
    US->>US: rewrite current = {e+1, v, digest, object}
    US->>US: write epoch e+1, version v and the lineage into FED_CAPACITY_us metadata
    AP->>US: dial the new hub, recreate the mirrors of us
    loop every pass
        EU->>US: STREAM.INFO FED_CAPACITY_us
        alt same lineage, epoch greater than eu's own and version not lower than eu's own
            EU->>EU: discard the old sources, mirror us
        else not yet, or us not reachable
            EU->>EU: keep the sources, log an error
        end
    end
```

**The promotion runs once, whatever fails in between.** The target epoch is recorded in the stream
metadata before the pointer is rewritten. A leader that takes over after a crash compares the pointer's
epoch with the recorded one and raises it until they match. A mirror that never received a pointer is
promoted without one; the epoch is still recorded, and the first publish there uses it.

**A new origin with no mirror at all** creates empty sources at epoch 1, with a new
[lineage](#the-lineage-of-the-configuration). The old origin never discards its sources for it. Move only
to a region that has a mirror.

**After the move, publish on the new origin.** Its next pair is the version after its pointer in the
recorded epoch, never below the history it holds ([the next pair](/docs/federation/packages#the-next-pair)).
A publish that reaches the new origin before its leader finished the promotion is refused with `503`.

### Checking the region first

`origin check` asks every region it has a token for, because a token is valid only in its own region.
**Each `-region-token` file is read as plain text:** the deployer's token files are encrypted when it
has a master key, and then each region's token has to be put into a file of its own first.

```shell
norca-federation origin check -to us \
  -region-token eu=.norca-deployer/management-token-eu \
  -region-token us=.norca-deployer/management-token-us \
  -region-token ap=.norca-deployer/management-token-ap
```

```text
ap: 1.8 mirror
eu: 1.8 origin
us: 1.7 mirror
warning: us holds 1.7, below the highest pointer 1.8 (ap, eu); the origin would lose versions
```

- Each region answers with its own pointer through `POST /v1/federation/origin/check`, which needs the
  `federation` rule `publish` in that region.
- A region that is down or refuses its token is printed as `<region>: error: <error>` and does not fail
  the check.
- **It warns, and exits with `1`,** when `-to` holds a pointer below the highest one among the answers,
  holds no pointer, answered with an error, or when no region answered. Without a warning it exits with
  `0`.
- The warnings of a region's own answer (a value on `current` that is no pointer, a next pair that would
  overflow) follow its line as `warning: <region>: ...`.

### The old origin waits for the new one

While a region still holds the sources of `fed-config` and its block names another origin, it keeps its
sources **until the new origin proves that it promoted**:

- every region writes the epoch of its `fed-config` (`norca.federation.epoch`) and the version of its
  valid pointer (`norca.federation.version`) into the metadata of its own `FED_CAPACITY_<region>` while
  its `fed-config` is a source, and the [lineage](#the-lineage-of-the-configuration) of its `fed-config`
  (`norca.federation.lineage`), source or mirror;
- the old origin discards its sources and mirrors the new origin **only when** the new origin's
  `FED_CAPACITY_<new>` answers over the links with **the same lineage**, an epoch **above the epoch of the
  old origin's own pointer** and a version **at least the version of that pointer**. No pointer counts as
  `(0, 0)`, and a missing version as version 0.

Until then it logs, once per change, one of:

```text
[ERROR] federation: the new origin holds another federation lineage, keeping the sources of the old origin
[ERROR] federation: the new origin has not promoted the config above the epoch of this region, keeping the sources of the old origin
[ERROR] federation: the new origin is at a version below this region's: publish on the new origin until it reaches this region's version
```

So **a mistyped origin, a move to a region without a mirror, a move to a region whose configuration is
not a copy of this one, or a move to a mirror that lags never destroys the only copy.** When it discards, it logs `federation: discarding the source of the old origin`.

**A new origin that lags.** When the new origin promoted a mirror behind the old origin (for example
`1.7` while the old origin was at `1.8`), the old origin keeps its sources until the new origin has
published up to its version: publish on the new origin until then. The versions the new origin never
received are not carried over; the new origin's own versions take their place. Check the pointers before
a move ([checking the region first](#checking-the-region-first)).

### Moving the origin back

The origin may move back to a region that still keeps its sources, for example because it was down or cut
off while the others moved, and never saw the move. **Its configuration is still a source, at the epoch it
had**, below the epoch of the region that took the role and now waits for it as an old origin. So on every
pass, the leader of an origin whose `fed-config` is a source already:

1. reads the epoch and the lineage that every other listed region reports on its own
   `FED_CAPACITY_<region>`, over the links;
2. when a region **of the same lineage** reports an epoch **strictly above** the one it records, records
   an epoch one above the highest reported, with the same check-and-set as a promotion;
3. writes the pointer `current` again with that epoch and emits `FederationOriginPromoted`, as for any
   promotion.

The region it took the role back from then sees an epoch above its own and, once the version gate opens,
discards its sources and mirrors the origin again. Versions published there that the origin never received
are not carried over, as for [a new origin that lags](#the-old-origin-waits-for-the-new-one).

- **An equal epoch raises nothing**: a region that took the role on fresh sources at the same epoch keeps
  waiting.
- **A configuration without a lineage is never raised**, and a region of another lineage does not count.
- A region that does not answer is left out: the epoch is raised above the epochs that answered, with the
  warning `federation: the epoch of a listed region is unknown, raising above the epochs that answered`.
  A raise logs `federation: raised the epoch of the origin above the epochs of the listed regions`.

### The lineage of the configuration

The epochs alone can't tell whether two copies of `fed-config` descend from one configuration. **A
region that makes `fed-config` fresh writes a lineage into it:** the key `lineage`, a random ID written
once, and recorded in the stream metadata, so a write that failed is done again with the same ID.

- The mirrors carry the key, and a promotion keeps it, so every copy of one configuration holds the same
  lineage. A promoted mirror that never received anything gets a new one.
- Every region reports the lineage of the copy it holds, source or mirror, on its capacity source as
  `norca.federation.lineage`.
- **An old origin discards its sources only for a new origin of its own lineage**, and an origin moving
  back raises its epoch only above regions of its own lineage. A new origin of another lineage, or one
  without a lineage, leaves the old origin's sources in place; the old origin logs both lineages.
- A value on the key `lineage` that is not the recorded lineage is overwritten with it, and the server
  warns: `federation: the lineage key of the config held another value, wrote the recorded lineage over it`.

### Why the epoch

Pointers are ordered by `(epoch, version)`. After a move, the new origin may be behind a version that some
regions applied under the old epoch. The raised epoch makes its next versions greater anyway, and the old
origin's last pointer, with the lower epoch, is never applied by a region that has seen the new one.

```mermaid
flowchart LR
    A["eu publishes<br/>(1, 7)"] --> B["eu publishes<br/>(1, 8)<br/>us mirror has only (1, 7)"]
    B --> C["origin moves to us<br/>us rewrites (2, 7)"]
    C --> D["us publishes<br/>(2, 8)"]
    D --> E["a region that applied (1, 8)<br/>applies (2, 8): greater"]
```

## The origin's store is lost

A disk, a region rebuilt, or a region restored from a [backup](/docs/features/backup-restore): **the
sources are not in the backup.** A source rebuilt with sequences that start at 1 would be ignored by
every mirror (a mirror drops what is not above the last sequence it holds) and would publish versions
lower than the applied ones.

**The way back is always a move:** move the origin to the region whose mirror is the most advanced. The
restored region rejoins as a spoke and may become the origin again by another move.

## A single-server region becomes clustered

When a second server joins a region that ran one server, the bus restarts clustered and moves the
standalone store aside:

```text
[WARN] another server joined the region: restarting the system bus clustered; the Consul KV and the FEDERATION streams of the standalone bus are carried over, its other streams are rebuilt
```

- The streams of `FEDERATION` are **carried over with a JetStream snapshot and restore**, which keeps
  their sequences, so the mirrors in the other regions keep following.
- A stream the cluster already has is replaced when the standalone copy has a higher last sequence, and
  kept otherwise. The leader then raises the replicas of the restored streams.
- The durables are not carried over; the next pass of the leader makes them again.
- Until the carry-over is done, the leader keeps no federation stream and prunes nothing.
- When it is done: `system bus: carried the FEDERATION streams of the standalone bus over`, and a marker
  file `federation-carried-over` in the standalone store.

**When the carry-over keeps failing**, the server warns with the path of the standalone store and of the
marker. To give the streams up, remove the standalone store or create the marker file. **This drops the
region's copy:**

- in a spoke, the leader makes the mirrors again and they follow the origin from the start;
- its own capacity and registry sources are made again with a new generation, which the other regions
  follow from the start;
- in the origin it drops the only sources: move the origin first ([the origin's store is
  lost](#the-origins-store-is-lost)).
