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
| Applying | Every region keeps applying and healing the **last version it has** |
| Capacity and registry exchange | Stops too, because it passes through the hub: after 5 minutes the [advice](/docs/federation/advice) shows the other regions as stale, and registry notices stop |
| Jobs, tokens, secrets | Unchanged: they never depended on the origin |

**Nothing moves by itself.** When the origin comes back, the links are dialed again and the mirrors catch
up from where they stopped. When it does not come back, an operator moves the origin.

## Moving the origin

Moving the origin re-roots the tree. The order:

1. **Pick the region.** Choose the region whose mirror of `fed-config` is the most advanced. With the
   [planned commands](/docs/federation/packages#the-commands-of-norca-federation),
   `norca-federation origin check -to us` prints the pointer of every mirror it can reach and warns when
   `us` is not the most advanced. Until packages are published, the mirrors hold no pointer, and any
   region with a mirror can take the role.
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
    US->>US: write epoch e+1 into FED_CAPACITY_us metadata
    AP->>US: dial the new hub, recreate the mirrors of us
    loop every pass
        EU->>US: STREAM.INFO FED_CAPACITY_us
        alt epoch in FED_CAPACITY_us greater than eu's own pointer epoch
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

**A new origin with no mirror at all** creates empty sources at epoch 1. Move only to a region that has a
mirror.

### The old origin waits for the new one

While a region still holds the sources of `fed-config` and its block names another origin, it keeps its
sources **until the new origin proves that it promoted**:

- every region writes the epoch of its `fed-config` into the metadata of its own `FED_CAPACITY_<region>`
  while its `fed-config` is a source;
- the old origin discards its sources and mirrors the new origin **only when** the new origin's
  `FED_CAPACITY_<new>` answers over the links with an epoch **above the epoch of the old origin's own
  pointer**.

Until then it logs, once per change:

```text
[ERROR] federation: the new origin has not promoted the config above the epoch of this region, keeping the sources of the old origin
```

So **a mistyped origin, or a move to a region without a mirror, never destroys the only copy.** When it
discards, it logs `federation: discarding the source of the old origin`.

**Limit:** the wait does not cover a new origin whose mirror lags within the same epoch. It promotes to a
higher epoch, and the tail it never received is dropped, as in a failover. Check the pointers before a
move (step 1).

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
