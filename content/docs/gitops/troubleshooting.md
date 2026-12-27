---
title: "Troubleshooting GitOps"
linkTitle: "Troubleshooting"
weight: 14
description: "The common errors of stack bindings, the daemon, the platform workbook and workbook watch, with their messages, causes and fixes: configuration, fetch and signatures, webhooks, runs that are skipped or fail, value forms, guards, tokens, versions, saved plans and the API."
---

**Read the status and the log first.** `norca-deployer gitops status` shows the phase of each binding, the last
error, the failures in a row and when the commit is retried; `gitops logs <binding>` (or `GET /v1/workbook/logs` of
`workbook watch`) shows the phases of the last runs. An apply on the servers keeps its full log with its operation:
`norca rigger operation follow <name>`. For a workbook, `workbook status`, `workbook runs` and `workbook plan` show the live
state against the files.

| Exit code of a workbook command | Look at |
| --- | --- |
| 1 | the error printed (`[ERROR] ...`) |
| 2 | a wrong command line, or with `--detailed-exitcode` pending changes or drift: not an error |
| 3 | `blocked: ...`: a guard, mixed versions, or a stale saved plan |
| 4 | a rollback after a failure failed: run `workbook plan` to see the live state |

## Configuration of a binding

These are errors of `norca-deployer validate`, and of every command that reads the plan; `[WARN]` lines are
warnings of `validate` that refuse nothing.

**`[WARN] gitops binding <name>: mode apply needs a verify block with public_keys unless the servers evaluate stacks in a process of their own (GET /v1/rigger/info reports the evaluation mode "process"), checked when the binding runs`**
: A warning, not an error: the binding that applies has no `verify` block, and only its runs can ask the
  servers. On servers that evaluate stacks in a process of their own it runs; on others each run is refused
  ([below](#runs-that-fail)). Add a `verify` block with the keys of the people who may change the cluster
  ([signed commits](/docs/gitops/security#signed-commits-and-tags)) to run it on any servers, and to keep
  those who can push without a key from applying.

**`[WARN] gitops binding <name>: a plan-only binding that a webhook or the poll runs needs a verify block with public_keys unless ...`**
: The same for a plan that a push or the poll starts: a plan is an evaluation of the stack on the servers
  too. Add a `verify` block, or run the binding by hand only: no `webhook` block and
  `policy.poll_interval = "off"` (then `apply` and `gitops run` run it and ask nothing).

**`[WARN] gitops binding <name>: region <r> is not the region of the plan (<p>): every region is its own cluster, and the run refuses it`**
: The binding names a region other than the `metadata.region` of the plan, whose servers are of that region
  only. Its runs fail ([below](#runs-that-fail)). Put the binding in the plan of region `<r>`, or drop its
  `region`.

**`gitops binding <name>: needs exactly one of forgejo, gitea, github and gitlab`**
: The binding has no repository block, or two. A published stack has `source` and none.

**`gitops binding <name>: the webhook needs a secret_key`**
: A `webhook` block without its secret. Give the secret of the provider's webhook, as `!enc:` or `!file:`.

**`gitops binding <name>: the release event needs filter_tags: ...`**, **`gitops binding <name>: webhook event "<event>" is not push or release`**
: These settings would never run the binding. A release runs it only for the tags `filter_tags` matches; the
  daemon knows only `push` and `release`.

**`gitops binding <name>: branch and ref exclude each other: ...`**, **`gitops binding <name>: a binding pinned with ref takes no webhook.filter_branches: ...`**
: `ref` pins the binding to one revision, `branch` follows a branch. Keep one of them; a pinned binding runs on
  a push to the branch its `ref` names or of the tag it names, without branch filters.

**`gitops binding <name>: <setting>: "!generate:<name>": a generated value or NKey is made by apply for the values of a binding only: give this secret with !enc: or !file:`**
: A generated form in `auth_secret`, `ssh_private_key`, `known_hosts`, `ca_cert_pem`, `webhook.secret_key` or
  `verify.public_keys`. Give the secret with `!enc:` or `!file:`. In the `watch` block of a workbook they are refused
  in `values` too ([generated values](/docs/gitops/stack-bindings#generated-values)).

**`gitops: debounce_duration is <a> in rigger.gitops and <b> in gitops: the daemon has one`** (also `log_buffer_size`, and `gitops notification <name>: the name is given in rigger.gitops and in gitops`)
: Both blocks are enabled and set the same thing differently. Set it in one block only.

**`master key: ...`**
: A master key was named (`--secret-key`, `--secret-key-file`, `NORCA_DEPLOYER_SECRET_KEY`, or the default key
  file) but can't be used: a file that can't be read, or a key that does not parse. The command stops rather than
  run without the key.

**`binding "<name>" is not in the plan <file>`**
: `gitops run --binding` names a binding the plan does not have. Check the name with `gitops status`.

**`gitops binding <name>: policy poll_interval "5s": a duration of at least 10s, or "off"`**, **`policy drift_interval ...: a duration of at least 1m0s, or "off"`**
: The interval is too short. Polls and drift checks have lower bounds so that a binding can't hammer the Git
  host or the servers.

**`gitops binding <name>: policy heal is a key of a workbook binding: a stack binding has drift = "heal"`**, **`policy drift is a key of a stack binding: a workbook binding names the kinds it heals in heal`**, **`policy auto_apply is a key of a workbook binding`**
: Stack and workbook bindings have different keys for the same idea. See [Drift and heal](/docs/gitops/drift-and-heal).

**`gitops binding <name>: policy test and on_test_failure are keys of a stack binding: a workbook binding has limits.test and limits.on_failure in its workbook configuration`**
: Move the setting into the `limits` block of the startup configuration given with `--workbook-config`.

**`gitops binding <name>: policy on_test_failure needs test = "after-apply"`**
: `on_test_failure = "rollback"` only means something when tests run.

**`gitops binding <name>: a workbook binding has no namespace: each stack of the workbook has its own`**, **`a workbook binding takes no values_files: its written stacks have their values/`**
: Remove the key. `values` of a workbook binding are the values of its written stacks.

**`gitops binding <name>: a binding of a published stack has no verify block: the servers check the signatures of the stack (trusted keys of the registry)`** (also: `has no webhook`, `has no repository`, `takes values, not values_files`)
: A binding with `source` is fetched and verified by the servers. Remove the key.

**`gitops binding <name>: policy window "...": ...`**
: The change window does not parse; the message names the span and the reason, such as `"7:00" is no time
  HH:MM` or `"Weekdays" is no day (Mon, Tue, Wed, Thu, Fri, Sat, Sun or *)`. See the
  [syntax](/docs/gitops/change-windows-and-freeze#the-syntax).

**`gitops binding (line <n>): unknown key "<key>"`**, **`gitops binding policy (line <n>): unknown key "<key>"`**
: A binding and its `policy` take no other key. Check the spelling against the [keys of a binding](/docs/gitops/stack-bindings#the-keys-of-a-binding).

## Fetch and signatures

**`in-memory fetch failed for <url> (<ref>): archive: ...; clone: ...`**
: Neither the archive API nor a clone worked. The two causes name the problem: a wrong token (`auth_secret`), a
  branch that does not exist, a CA the deployer does not trust (`ca_cert_pem`), a proxy (`git.proxy` of the
  [startup configuration](/docs/gitops/placement-and-proxies)). A host that can't be reached is retried.

**`the repository has no branch main, which a binding without branch, ref or tag follows: set branch`**
: A binding that names no branch follows `main`, whatever the default branch of the repository is. Set `branch`
  (for example `branch = "master"`).

**`not generated yet: run apply first, which makes it`**
: A `values` entry of the binding is a generated form (`!generate:`, `!nkey-*`) that `apply` has not made yet.
  `gitops run` and the daemon only read generated values; run `apply` of the plan once.

**A `FETCH` entry: `the archive API of the host was not used (...): the repository was cloned`**
: The archive API failed, and the run went on with a clone. The cause names the problem: a token without the
  right, a wrong `api_url`, a forge under a path prefix the URL does not show.

**`no stack.hcl in "<subpath>" of the repository: ...`**
: The `subpath` is not the directory of the stack (for a workbook binding: of the workbook, its `workbook.hcl`).

**`host key of <host> is not in known_hosts`**, **`known_hosts: no host keys`**
: An SSH URL needs the host key of the Git host in `known_hosts` of the binding (or the user's). Hashed lines
  (`ssh-keyscan -H`) are found; a `@cert-authority` line trusts no host key, as host certificates are not
  supported: add the host key itself.

**`host key of <host> is revoked in known_hosts`**
: The key is under a `@revoked` line, which holds for every host. Check the host key of the Git host.

**`the stack directory has more than 4096 files`**, **`the stack directory is larger than 64 MiB`**, **`the archive of the stack is ... bytes compressed, more than ...`**
: Only the `subpath` is sent; keep large files out of it. Files starting with a dot are not sent.

**`the repository sent more than 512 MiB: a stack directory is fetched from a smaller repository, or from an archive of its host`**
: A verified binding clones (an archive has no signatures), and the clone is bounded. Keep the stack in a smaller
  repository.

**`commit <hash> has no signature`**, **`commit <hash> is not signed by a trusted key: ...`**
: The fetched commit is unsigned, or signed with a key `verify.public_keys` does not have. Sign the commit
  (`git commit -S`, `git verify-commit HEAD`), or add the signer's armored public key. SSH and X.509 signatures
  are refused. The commit is not retried: push a signed one.

## Webhooks

**The provider shows `401 Unauthorized`; the log has `Webhook verification failed from <addr>: invalid GitHub HMAC signature`**
: The secret of the webhook is not the `secret_key` of any binding. Set the same secret on both sides.

**`... a github signature for the forgejo binding <name>`**
: The signature's provider does not fit the binding's. Configure the webhook as the provider of the binding.
  Forgejo and Gitea signatures fit a binding of either.

**`Webhook verification failed from <addr>: ... (<n> more refused since <time>, not logged)`**
: Refused requests are logged at most once a minute; the count says how many came in between. Many of them
  from one address are a wrong secret at the provider, or someone probing the URL.

**`missing or unrecognized webhook signature headers`**
: The webhook has no secret configured at the provider, or a proxy strips the headers.

**`200` with `"matched_bindings":0`**
: Verified but ignored: the branch is not in `filter_branches` (or the binding's `branch`), a tag has no
  `filter_tags`, the event is not in `events`, or the repository of the event is not the binding's `url`. A
  `*` does not match a `/`. A binding pinned by `ref` ignores pushes to other branches. An event that names no
  repository runs nothing and logs a `WARN` entry (`A push event that names no repository was ignored`).

**`401` for a request whose secret is right**
: `?binding=` names a binding the daemon does not have: an unknown name is answered as a wrong signature.
  Check the name in the URL of the webhook.

**No webhook reaches the daemon at all**
: The daemon runs behind NAT or a firewall. Rely on polling (`placement.inbound = "none"`), or give the Git host
  an inbound path.

## Runs that do not start

These are `SKIPPED` entries of the log.

**`the binding is paused: <reason>`**
: `gitops pause` or `workbook pause`, or a `gitops destroy`/`gitops rollback` that paused it. `gitops resume`.

**`the binding is Degraded after 3 failed runs: it waits for a new commit or gitops resume`**
: Fix the cause in a new commit, or run `gitops resume` (clears the failures) or `gitops sync` (runs once) after
  the cause is gone.

**`the commit <hash> failed and is not retried until a new commit`**
: The failure was not transient: a stack the servers refused, a failed operation or test, a bad signature.
  Push a fix.

**`the commit <hash> is retried from <time>`**
: A transient failure: the backoff runs (1 minute, doubling up to 30).

**`a deployment of the commit <hash> was not approved: it is submitted again by a new commit or gitops sync`**, **`a deployment of the commit <hash> was replaced by a newer version: it is submitted again by a new commit or gitops sync`**
: An operator rejected a deployment of the commit at its
  [approval gate](/docs/job-specification/gate) (`norca deployment fail`; `Rejected:` in
  `gitops status`), or a newer version of the job replaced it (`Superseded`; `Replaced:`). The binding
  is `OutOfSync`, and a poll or a webhook does not submit the same version for approval again. Push a
  new commit, or run `gitops sync` to submit it once more.

**The binding stays `AwaitingApproval`, and `gitops status` shows `Approval: ... waits`**
: The apply ended at the approval gate of a job, or a scale up of a version at `count = 0` closed a
  gate after the release was ready: not an error. Approve the deployment it names with
  `norca deployment run <id>` (or reject it with `norca deployment fail <id>`). A release the daemon's
  token can't read stays waiting too, with a warning in the log at every look; give the token `read`
  on the release. The poll or the drift check
  sees the decision; with both off, the next run does. See
  [awaiting approval](/docs/gitops/status-and-lifecycle#awaiting-approval).

**A drift is not healed: `the deployments of the commit <hash> wait for approval`**, **`a deployment of the commit <hash> was not approved; a new commit or gitops sync applies it again`** (or `was replaced by a newer version; ...`), **`a deployment of the commit <hash> failed after the approval; a new commit or gitops sync applies it again`**
: No heal runs while deployments wait for approval, after a rejection or a replaced deployment, or
  while the binding is `Failed` after an approval: a rollback to the deployed revision would submit the
  version again. The drift after a rejection is the job back on its previous version, as the operator
  decided.

**A run only plans, and `gitops status` shows `Window:` or `Frozen:`**
: Outside the [change window](/docs/gitops/change-windows-and-freeze), or the commit has a `freeze` file. `gitops
  sync` applies outside the window; a freeze ends with a commit that removes the file.

## Runs that fail

**`... do not say how they evaluate stacks (GET /v1/rigger/info: HTTP 404, Norca before the evaluation in a process of their own): a stack that no signature vouches for (no verify keys) is sent to apply, or to plan unattended, only to servers that evaluate stacks in a process of their own: give the binding a verify block with public_keys`**
: A binding without a `verify` block ran against servers that evaluate stacks in their own process. Nothing
  was sent. Add a `verify` block and sign the commits, or upgrade the servers. `gitops run` adds
  `(flags: --verify-key-file, or --mode plan-only)`. See [unsigned stacks](/docs/gitops/stack-bindings#unsigned-stacks).

**`... evaluate stacks in the mode "<mode>", not in a process of their own (GET /v1/rigger/info): ...`**
: The servers answered with another evaluation mode. The same as above: a `verify` block, or servers that
  report `process`.

**`... were not asked how they evaluate stacks (GET /v1/rigger/info: ...): ...`**
: The question failed: the servers did not answer, or the token may not read releases in the namespace of
  the stack (`403`). The question needs object `read` on `rigger.norca.io/Release` in the namespace; give
  it to the binding's token, or add a `verify` block.

**`gitops binding <name>: region <r> is not the region of the servers (<s>): every region is its own cluster; run the binding against an address of region <r>`**
: The binding names a region, and the servers it reaches are of another one. Nothing was fetched or changed:
  a region is its own cluster and serves no other. Put the binding in the plan of region `<r>`, or drop its
  `region`. `... the region of the servers was not read (<err>)` means `GET /v1/regions` failed.

**`gitops binding <name>: a values file names ${region}, and the region of the servers was not read (<err>): set region on the binding`**
: An entry of `values_files` names `${region}`, and the servers did not answer `GET /v1/regions`.

**`another operation of the stack still runs after 10m0s: ...`**
: Another apply of the same stack (by a person, another binding, the web UI) held the stack for 10 minutes.
  Find it with `norca rigger operation list` or `workbook runs`; cancel it with `gitops cancel` or
  `norca rigger operation cancel <name>` if it hangs.

**`the registry "global" has not been synced: sync it first (norca rigger registry sync global)`**
: The servers read a registry only as they last synced it. Sync it, or name it in `sync_registries` of the
  binding (or the startup configuration of a workbook).

**A release another stack owns, or another tool applied**
: A binding never takes a release over. Run once with `gitops run --adopt`, after checking that the release
  should belong to this stack. The plan marks such a release `(takes over the stack <namespace>/<name>)`,
  and the run stops before its apply:
  - `the release <namespace>/<name> is of the stack <namespace>/<stack>: take it over with norca-deployer
    gitops run --adopt, for this run only`: the line names the flag of the command that ran (`norca-deployer
    workbook apply --adopt`, `norca-deployer apply --adopt`);
  - `... a run takes it over only with --adopt (gitops run --adopt, workbook apply --adopt; a binding never
    does)`: a binding's own run (the daemon, the operator, the GitOps stage of `norca-deployer apply`), which
    has no flag.

**`release <namespace>/<release> takes over <kind> <name>, which exists and no release owns: it is taken over only when asked to (adopt; the flag --adopt)`**
: The servers refuse the apply of the stack (HTTP 409): the object was made by hand, by `workbook import`, or
  by the node plan, before the stack declared it. **The plan showed it already**, as `(takes over: no
  release)` after its change. Check that the stack declares it as you want it, then run once with `--adopt`
  (`gitops run --adopt`, `workbook apply --adopt`, `norca-deployer apply --adopt`).
  - The kind is written as in the plan (`acl-policy developer`, `node-pool gpu`). A resource of another
    release reads `takes over job web of release apps/old`, and is marked `(takes over: apps/old)` in the
    plan.
  - **A command that has the flag adds a line that names it**:
    `take it over with norca-deployer workbook apply --adopt, for this run only`.
  - When the object is one the node plan declares, the refusal ends with
    `run once with --adopt: the plan created these objects before the workbook declared them`, or, after the
    line that names the flag, `the plan created these objects before the workbook declared them, so no
    release owns them yet`.
  - The [release API](/docs/api/releases) refuses a write of such an object with
    `acl policy developer exists and no release owns it; give --adopt to take it over`; a stack's apply never
    shows that text.

> [!NOTE]
> **A node pool the servers made for a client needs no `--adopt`.** A client that joins with a `node_pool`
> that does not exist makes the servers create the pool with its name only. A workbook or a stack that
> declares it takes it as it is, as long as the pool has no description, meta or scheduler configuration.

**`the servers cannot check stacks; every stack is sent`**
: The servers have no [check of the stacks](/docs/api/rigger-stacks#check-which-stacks-changed): every stack is
  sent and planned, as with `--full`. Upgrade the servers.

**`workbook plan` shows no drift**
: Without `--full`, a stack the servers answer unchanged is not planned, and a drifted release is no change to
  the check. Use `workbook diff`, or plan with `--full`.

**`the global registry has no good sync yet; run norca rigger registry sync global`** (503)
: A stack uses a module of the global registry, and the servers have never synced it, so they can't check
  it. **A retry does not help**: name `global` in `sync_registries`, or sync it once. A server that did not
  run the sync itself, such as a new leader, fetches the index at the commit of the last sync; when that
  fails, the 503 says so (`the index of the global registry at its last sync is not on this server, and
  fetching it failed: ...`).

**`... a release test failed: ...`**, **`...; the releases were rolled back`**
: A test hook of a release failed after the apply. The run fails and is not retried on the same commit; with
  `on_test_failure = "rollback"` the upgraded releases were set back. See `norca rigger release test`.

**`gitops binding <name> at commit <hash>: ...; the rollback failed: ...`**
: A test failed and the rollback failed too. Look at the releases with `gitops status --releases` and
  `norca rigger release status`.

**The heal fails: `the release <ns>/<name> has no deployed revision to restore`**
: The release never had a deployed revision (its first install failed). Fix the stack; a heal can only go back.

## Platform workbook

**`<path>: the extension names no kind (.norca.hcl, .namespace.hcl, ...)`**, **`<path>: a <kind> does not belong in <dir>/`**
: The extension decides the kind; `shared/` takes namespaces, quotas, node pools, the ACL kinds (policies, roles, auth
  methods, binding rules), admin network policies, admission policies, object kinds and the scheduler and autopilot
  configuration, `namespaces/<ns>/` the rest (jobs, Variables, CSI volumes, ...). The error lists every extension the workbook takes. See [the layout](/docs/gitops/platform-workbook#the-layout).

**`the directory global/ is now shared/`**, **`the directory cluster/ is now shared/`**
: The objects outside the namespaces are in `shared/`, which was `global/` and then `cluster/`. Rename the directory
  (`git mv global shared`, `git mv cluster shared`).

**`layers: ../../fleet is outside the repository`**, **`layers: ../../fleet is a symbolic link (the workbook has none)`**
: A layer stays in the Git checkout (or the fetched repository of a binding), and no link leads to it. See
  [layers](/docs/gitops/platform-workbook#layers-one-fleet-many-regions).

**`_ignore.hcl: <path> is in no layer`**
: An entry of `_ignore.hcl` matches no file. Remove it, or fix the path.

**`namespaces: apps is written in the plan; write it as shared/namespaces/apps.namespace.hcl of the workbook instead (moving it there needs --adopt once: the first apply of the workbook takes over what the plan made)`**
: A warning of `norca-deployer validate`: the node plan still declares an object the workbook should keep. Move
  it into the workbook, then apply once with `--adopt` (`norca-deployer apply --adopt` when the node plan's
  `workbook` block applies the workbook, else `workbook apply --adopt`).

**`<path>: namespace "<Name>": lower case letters, digits and -, at most 51, so that its stack workbook-ns-<name> is a stack name`**
: Rename the namespace directory.

**`<path>: a symbolic link (the workbook has none)`**, **`<a> and <b> differ only by case`**, **`<path>: the path is <n> characters long, at most 240`**
: The workbook must be the same on every system. Remove the link, rename one of the files, shorten the path.

**`layers are not supported yet`**, **`<path>: _ignore.hcl is reserved and not supported yet`**
: Not supported yet. Keep them out of the workbook; the deployer refuses them rather than ignoring them.

**`no workbook.hcl at the root of the workbook`**, **`workbook.version is missing: add version = "norca.io/workbook/v1alpha1"`**
: `-d` is not the root of a workbook, or the manifest has no format version.

**`the stack workbook-ns-<ns> has 257 objects, and its release workbook-<ns> can hold at most 256: move some of them into a written stack (stacks/)`**
: A namespace directory is one release. Move a group of objects into a written stack below `stacks/`
  ([size of a namespace](/docs/gitops/platform-workbook#guards-and-limits)).

**`stacks/<name>: value <var> is read with a value form (!enc:, @path, !env:): declare variable "<var>" with sensitive = true`**
: A written stack's variable gets a secret value: declare it sensitive in the stack's `variables.hcl`.

### Value forms

**`... !env:APP_DB_PASSWORD: the environment variable is not set`**
: Set the variable in the environment of the run (the daemon's service, the CI job).

**`... the environment variable is not allowed by the startup configuration`**
: Add the name or a pattern to `values.env` (or `--values-env`). The program's own credentials (`NORCA_TOKEN`,
  ...) are never allowed.

**`a file value (@path) needs the values directory of the startup configuration`**, **`@<path>: a file value is a path relative to the values directory`**
: Set `values.dir` and keep the files below it. A file value has 1 MiB at most.

**`<path>: oidc_client_secret: the servers can't generate the client secret of an auth method`**
: Give the secret of the provider as `!env:`, `@path` or `!enc:`.

**`<path>: the oidc_client_secret is in plain text in the workbook; ...`** (a warning)
: The secret is in the Git history of the workbook. Rotate it at the provider and give the new one as a value form.

**`<path>: secrets.<key>: the servers can't generate the secrets.<key> of a CSI volume`**
: `!generate:` does not work for the secrets of a volume: give them as `!env:`, `@path` or `!enc:`.

**`<path>: secrets.<key>: write the secrets of a CSI volume as a block (secrets { <key> = ... }) to give a value form`**
: The secrets are written as an attribute (`secrets = { ... }`), which takes only plain text. Write a `secrets`
  block.

**`<path>: the secrets.<key> is in plain text in the workbook; ...`** (a warning)
: As for a client secret: rotate it in the storage system and give the new one as a value form.

**`an encrypted value needs the master key (...)`**, **`decrypting a value: ...`**
: An `!enc:` value of the workbook needs the workbook's key (`values.key_file`, `--key-file`), which is not the master
  key of the node plan: a value encrypted for the plan does not decrypt in the workbook. Encrypt it again with the
  workbook's key, or rotate with `workbook rekey`.

### Startup configuration and tokens

**`the startup configuration has several regions (eu-1, us-1): give --region`**, **`no region: give --region or a region block in the startup configuration`**
: One run goes to one region.

**`--region <x>: the binding <b> is of the region <r>: every region is its own cluster; watch it with the region block of <r>`**
: `workbook watch` was given a `--region` other than the `region` of its binding (exit code 2). Leave
  `--region` out, or give the binding's region.

**`blocked: the scoped token <name> gives no token (it is empty): the stack is never applied with another token`**
: The variable or file of that token is empty or unreadable in the environment of the run. Fix the environment;
  the deployer never falls back to another token.

**`Generated values not read; namespace <ns>: Permission denied`**
: Every plan and apply reads the generated values of its stack, a secret of the stack's namespace: the token
  needs `read-secret` there ([example policies](/docs/gitops/runbook#1-tokens)).

**`the token may not write variable ...`**
: The `policy` of a namespace rule gives no right on Variables: the policy of the token needs a `variables`
  block with the paths of the stack.

**A change in the plan has `not checked: the token may not read <kind>` under it**
: No finding: the token of the run could not compare that object, so the plan shows it as an update. Plan with a
  token that may read it (the management token for `workbook-shared`) to see whether anything differs.

**`an encrypted token is not read by a workbook binding: use token_env or token_file`**
: A workbook binding of the daemon or the watcher reads tokens from variables or files only.

**`the policy prunes, and limits.prune of the workbook configuration does not allow it`**
: The binding has `policy.prune = true` while the startup configuration says `limits.prune = false`. Change one
  of them.

### Guards

**`blocked: the delete of the <kind> <name> of the release <ns>/<release> needs --prune`**
: A file was removed. Give `--prune` when the delete is meant, or restore the file.

**`... purges the job: it needs --prune-jobs`**, **`... needs --prune-data`**
: Deletes of jobs, Variables, CSI volumes and keys of the Consul KV, and of a namespace that still has secrets, need
  their own flag on top of `--prune`.

**`the <kind> <name> of the release ... is never deleted by a workbook`**
: The namespace `default` and the ACL policy `anonymous` are never deleted.

**`blocked: the release <ns>/<release> changes the <kind> <name>, a kind this run may not change`**
: `limits.kinds` or `--kind` does not name the kind. Apply that stack with a run that may, or widen the limit.

**`blocked: the run changes 80 resources, more than limits.max_changes (50); give --yes-really to apply it`**
: Check the plan; `--yes-really` when it is meant, or raise the limit.

**`blocked: stale plan: ...`** (exit code 3)
: The saved plan no longer matches: the workbook, the region, the changes, the versions or the flags differ, or it
  is older than `--max-plan-age`. Plan again; `workbook apply plan.json --replan` shows the differences.

### Versions

**`version preflight: a server of the region runs Norca 0.2.4, the workbook requires >=0.3.0 <0.5.0: upgrade the cluster first with norca-deployer apply`**
: Upgrade the cluster, or widen `requires` if the files really work with that version.

**`version preflight: the endpoint answers for the region eu-1, the run is for us-1`**
: The address or `--server` points at another region.

**`... the servers of the region <r> run <versions>: an upgrade runs, the workbook is applied after it`**
: Servers on different `major.minor` versions: `plan` warns, `apply` is blocked unless `--allow-mixed-versions`,
  a workbook binding retries later.

**A namespace delete is refused with `contains at least one custom object`**
: The ended operations of the namespace's stack are still there. Removing a namespace with a workbook needs a Norca
  build that deletes the ended operations of Rigger with their namespace.

### CSI volumes and the operator configuration

**`the CSI plugin "<plugin>" of the volume "<id>" is not registered: a release registers a volume only with a running plugin, so the job of the plugin must run before, in another release`**
: The plan of a volume needs its plugin registered. Run the plugin job first, in another stack applied before
  (`stack_order`) or in the cluster's own setup, then plan again.

**`the volume "<id>" has no external_id: a release only registers a volume that exists in its storage already, it never creates one`**
: Create the volume in its storage system and set `external_id` to its ID there.

**The apply of a removed volume fails with `volume in use: <id>`**
: Allocations still claim the volume, and a workbook never deregisters one by force. Stop the jobs that use it,
  wait until their allocations have stopped and released the volume (`norca volume status <id>`), then apply
  again. Until then the release keeps the volume.

**`... cannot be updated`**, **`can not update mount options while volume is in use`**
: The servers merge a registered volume with its new file and refuse what can't change: its name, plugin,
  external ID and parameters, and its mount options while it is in use. Put the old value back, or deregister the
  volume and register it again.

**`scheduler-config "region" belongs to release "<release>"`**, **`autopilot-config "region" belongs to release "<release>"`**
: Another release of the region owns the configuration, for example a second workbook against the same region.
  Each configuration has one owner per region: keep its file in one workbook.

**`autopilot options are not supported: ...`**
: `enable_redundancy_zones`, `disable_upgrade_migration` and `enable_custom_upgrades` are not supported by the
  autopilot of Norca: remove them from the file.

**A removed scheduler or autopilot file changed nothing**
: Working as designed: the plan warns `... leaves the release: nothing is written, its values stay as they are`.
  Set the values by hand (`norca operator scheduler set-config`, `norca operator autopilot set-config`) if they
  should change.

### Consul KV

**`kv/: the keys of kv/ need kv/_kv.hcl, which names their key space and prefixes`**
: Add `kv/_kv.hcl` with at least one `prefix` block ([Consul KV](/docs/gitops/platform-workbook#consul-kv)).

**`kv/<key>: the key <key> is under no prefix of kv/_kv.hcl`**
: Every key needs a declared prefix, so a stray file never becomes a key. Add the prefix, or move the file.

**`... backend "nats": auto, bus or variables (only the built-in Consul KV of Norca is managed)`**
: A workbook manages the built-in KV of the servers only, not an external NATS or a real Consul.

**`... the value of <key> has <n> bytes, the variables backend takes at most 65536`**, **`... has flags, which the bus backend does not keep`**
: Shorten the value, or name the other backend when the clients use it. Flags are kept by `variables` only.

**`kv-entry "<path>/<key>" (namespace "<ns>") is kept by the bus backend, the release now writes it to the variables backend: ...`**
: The resolved backend of a key changed since the workbook wrote it (for example `auto` after the servers got or
  lost a system bus, or a changed `backend`). The release never moves a key: take it out of `kv/` and apply with
  `--prune --prune-data` (which deletes it), then add it again; or copy the keys over
  ([`operator consul-kv migrate`](/docs/commands/operator/consul-kv/migrate)) and keep the backend.

**`a key of the Consul KV and its Variable can't both be resources: ...`**
: On `variables` a key is the Variable `<path>/<key>`; the workbook, or another release, also has that Variable
  as a `.var.hcl`. Keep one of them.

**`the Consul KV of the system bus is not available: the servers run no system bus`** (`503`)
: The backend is `bus`, but the servers of the region run no system bus. Use `auto` or `variables`, or enable
  the bus.

**`the key "<key>" (path "<path>", namespace "<ns>") changed since the release read it`**
: An application wrote the key between the plan and the apply. Plan again; for a key the applications own, use a
  `create-only` prefix.

## workbook watch

**`watch: one binding block, not 2: workbook watch runs one workbook (gitops daemon runs several bindings)`**
: A watcher runs one workbook. Use a second watcher, or `gitops daemon --workbook-config` for several bindings.

**A stack is `held: its plan changes the kind acl-policy, which policy.auto_apply does not name`**
: Working as designed: a person applies it with `workbook apply --stack <stack>`. The stacks after it are held with
  `the stack <stack> before it is held`. Widen `auto_apply` if the team decides so.

**A stack is `held: its plan changes the watcher's own job <ns>/<job>, which only a workbook apply changes`**
: The watcher never changes itself. Apply that stack by hand.

**`SIGHUP` changed nothing, and the log has `FAILED` with trigger `reload`**
: The configuration could not be read, or its binding has another name. Fix it and send `SIGHUP` again. A `RELOAD`
  entry lists keys that need a restart (`listen`, `debounce`, `poll_interval`, ...).

## The GitOps operator

Read the status of the object first: `norca-deployer gitops status --object <namespace>/<name>`, or
`norca object get gitops.norca.io/Binding <name> -namespace <namespace>`. `gitops ... --object` connects to the
API directly: run it where the API is reachable; `workbook status --object` goes through the region of the startup
configuration, its bastion included.

**`no token for stack <namespace>/<name>`** (`Degraded`), **`blocked: no token for stack <name>: no scoped token names it and the region <region> has no token`** (`Failed`)
: The Binding names no token for that stack, and the operator's own identity never applies. A stack Binding
  without `tokens.default` is `Degraded` at once; a stack of a workbook Binding that no scoped token names, without
  `tokens.default`, blocks the run, which is `Failed` and not retried. Write the secret with a `token` item and
  name it.

**`the repository is on the operator's host (a file:// URL or a local path): norca-gitops reads such repositories only with -allow-file-urls`** (`Degraded`)
: The repository URL is a `file://` URL or a path on the operator's node. Use the URL of the forge; only a lab
  runs the operator with `-allow-file-urls` (the module's `allow_file_urls`).

**A secret is missing or not allowed, and the Binding is `Failed`**
: The run fails until the secret is there; after `max_failures` failed runs in a row the Binding is `Degraded`.
  Write the secret (or its `allowed_urls`), then `gitops resume --object` if it went `Degraded`.

**`repository.auth_secret <path>: url <...> is not below a prefix of the secret's allowed_urls: its credential is not sent there`**
: None of the prefixes of the secret covers the repository URL. Add the prefix (one per line, the path at a segment
  boundary); the next run reads it.

**`repository.auth_secret <path>: the API of the forge: ...`**
: The repository URL is covered but the API URL of the forge is not, which an HTTP token needs too
  (`https://git.example.com/api/v1/repos/<owner>` for Forgejo and Gitea). Add that prefix to `allowed_urls`.

**`notification ...: the url of the secret <path> (host <host>) is not below a prefix of its allowed_urls: nothing is sent to it`**,
**`... the secret <path> has no allowed_urls item: it is not used`**
: The secret of the notification (or of the repository) has no `allowed_urls` item, or none of its prefixes
  covers the URL. Add the prefix.

**`secret "gitops/other/token": a Binding names secrets below gitops/<name>/ or gitops/shared/ of its namespace`**
: A secret reference is outside the Binding's own prefix. Move the secret below `gitops/<name>/` or
  `gitops/shared/` of the Binding's namespace.

**`workbook bindings only in norca-system`**
: A workbook Binding is only in the workbook namespace (`-workbook-namespace`).

**`not available in the operator; use !enc: or values_secret`**
: A value form `@file` or `!env:` of a workbook. Put the value into `values_secret`, or encrypt it and name the
  key in `key_secret`.

**A push is answered `503 Not the leader`**
: The webhook reached a standby. Route it to the instance that passes `/healthz/leader`; the next poll catches
  the push up in any case.

**A Binding stays `Paused` or stopped by `max_failures`**
: `norca-deployer gitops resume --object <namespace>/<name>`; it ends the pause and clears the failures.

## The API of the daemon and the watcher

**`403 Forbidden: not from the loopback interface: set an API token to use the API so`**, **`Forbidden: a request of a web page: ...`**
: Without an API token only programs on the same machine may use the API. Set `NORCA_GITOPS_API_TOKEN` (or
  `NORCA_WORKBOOK_API_TOKEN`) for the daemon and the client.

**`401 Unauthorized`**
: The client sends no token, or another one: `Authorization: Bearer <token>`, or the same variable for the CLI
  (`--api-token-env`).

**`[...] <n> entries were dropped from the log of the daemon before they were read (log_buffer_size)`** from `gitops logs -f`
: More entries were logged between two reads than the log keeps (`log_buffer_size`, shared by the bindings).
  Raise `log_buffer_size`.

**`[...] the daemon restarted: its log starts again`** from `gitops logs -f`
: The daemon was restarted; its log is new. `-f` goes on with it.

**`the daemon answered HTTP ...`** from `gitops logs` or `gitops sync`
: `--addr` points at another address than the daemon's `--addr` (default `:9095`; `workbook watch` listens on
  `:9096`).
