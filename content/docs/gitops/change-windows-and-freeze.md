---
title: "Change windows and freeze"
linkTitle: "Change windows and freeze"
weight: 6
description: "When a binding may apply: a change window (policy.window) outside which runs only plan, and a freeze file committed to the repository that stops applies and heals from Git. Both keep the binding watching and reporting."
---

Three things stop the applies of a binding while it keeps watching, planning and reporting:

| | How | Set by | Ends |
| --- | --- | --- | --- |
| **Pause** | `gitops pause` / `workbook pause` | a person with a token of the cluster | `gitops resume` / `workbook resume` |
| **Change window** | `policy.window` | the configuration of the binding | each time the window opens |
| **Freeze** | a file named `freeze` in the repository | anyone who can commit | a commit that removes the file |

Pause is described in [Status and lifecycle](/docs/gitops/status-and-lifecycle#pause-and-resume). This
page is about the other two.

## How a run decides to apply

```mermaid
flowchart TD
    Start["A run of the binding"] --> Paused{"Paused?"}
    Paused -- "yes" --> Skip["Skipped"]
    Paused -- "no" --> Mode{"policy.mode"}
    Mode -- "plan-only" --> Plan["Plan only"]
    Mode -- "apply" --> Win{"Inside the change window,<br/>or gitops sync?"}
    Win -- "no" --> PlanWait["Plan only, record when the window opens,<br/>arm a run at the opening"]
    Win -- "yes" --> Frozen{"Does the commit<br/>have a freeze file?"}
    Frozen -- "yes" --> PlanFrozen["Plan only, record the reason"]
    Frozen -- "no" --> Apply["Apply"]
```

## Change windows

```hcl
policy {
  mode   = "apply"
  window = "Mon-Fri 07:00-19:00 Europe/Budapest"
}
```

With `policy.window`, a binding **applies only inside the window**:

- **A run outside it only plans.** The status says when the window opens (`Window:` in `gitops status`,
  `windowWait` in the status), and the binding is `OutOfSync` when the plan has changes.
- **A run when the window opens applies the head** of the branch. The daemon arms a timer for the opening;
  a daemon restarted outside the window arms it again from the status.
- **`gitops sync` applies outside the window too**: a person asked for it.
- **Drift is not healed outside the window**; the first drift check inside it heals it.
- A binding without a window applies at any time.

### The syntax

A window is one or more **spans** separated by `;`, each `DAYS HH:MM-HH:MM [ZONE]`:

- `DAYS` is `*`, or a comma-separated list of days and ranges of days: `Mon`, `Tue`, `Wed`, `Thu`, `Fri`,
  `Sat`, `Sun` (any case). A range may wrap: `Fri-Mon` is Friday to Monday.
- `HH:MM-HH:MM` is the time of day, in two digits each. `24:00` ends a day. A span whose end is not after
  its start **runs over midnight** and belongs to the day it starts on. A span whose start and end are equal is
  refused as empty.
- `ZONE` is an IANA time zone name (`UTC`, `Europe/Budapest`, `America/New_York`). Without one, the local
  time of the daemon.

| Window | Applies |
| --- | --- |
| `Mon-Fri 07:00-19:00 Europe/Budapest` | Weekdays during office hours in Budapest |
| `* 22:00-06:00 UTC` | Every night from 22:00 to 06:00 UTC; Friday's span runs into Saturday morning |
| `Mon-Fri 07:00-19:00 Europe/Budapest; Sat 10:00-12:00 Europe/Budapest` | Weekdays, and two hours on Saturday |
| `Sat,Sun 00:00-24:00 UTC` | Weekends only |
| `Fri-Mon 20:00-04:00` | Friday to Monday evenings, until 04:00 the next morning, in the daemon's local time |

An invalid window is an error of the plan (`validate`), with the span and the reason:

```text
gitops binding platform: policy window "Mon-Fri 7:00-19:00": "7:00" is no time HH:MM
gitops binding platform: policy window "Weekdays 07:00-19:00": "Weekdays" is no day (Mon, Tue, Wed, Thu, Fri, Sat, Sun or *)
```

**Workbook watch** reports a binding that waits for its window as `waiting` in `GET /v1/workbook/status`, and a
restarted watcher applies at the opening too ([workbook watch](/docs/gitops/workbook-watch#the-api)).

## Freeze

A file named **`freeze`** at the root of the stack directory (of the workbook, for a workbook binding) **freezes the
binding while a commit has it**:

- its runs only plan, `gitops sync` and `workbook sync` included;
- no drift is healed (the heal is marked pending);
- the first line of the file is the reason, shown in the log and in the status (`Frozen:` in `gitops
  status`, `frozen` in `GET /v1/workbook/status`);
- a commit that removes the file ends the freeze.

```shell
echo "INC-4711: database failover in progress, do not deploy" > stacks/platform/freeze
git add stacks/platform/freeze
git commit -S -m "freeze platform during INC-4711"
git push
```

The freeze is **the way to stop the controller from Git**, during an incident or an upgrade, without
access to the daemon or a token of the cluster. `gitops pause` is the way without a commit.

- The file must be in the commit the run fetches: on the branch of the binding, inside its `subpath`.
- A person's `workbook apply` stops for neither a window nor a freeze; it warns about a `freeze` file.
- A binding with a `verify` block needs signed commits, so the freezing commit is signed as any other; a
  `plan-only` binding plans anyway.

## Combining them

- A window and a freeze together: a run inside the window still only plans while the commit is frozen.
- A pause wins over both: a paused binding runs nothing, inside the window or not.
- `gitops sync` overrides the window, never a pause or a freeze.
