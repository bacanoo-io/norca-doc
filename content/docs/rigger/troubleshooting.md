---
title: "Troubleshooting"
linkTitle: "Troubleshooting"
weight: 15
description: "The common errors of Rigger with their messages and what to do: registries not synced, sources the servers don't read, lock files, signatures, versions, ownership, permissions, requirements, values, publishing; how to see more; and using Rigger without a network."
---

**Read the log first.** The commands log to standard error as a tree of operations (what was fetched,
verified, evaluated and applied). `--log-level debug` shows every step; `--log-format json` writes it
for a machine. An apply on the servers keeps its full log with its operation:
`norca rigger operation follow <name>`, or the stack's page in the web UI.

## Registries and sources

**`the registry "global" has not been synced: sync it first (norca rigger registry sync global)`**
: The servers read a registry only as they last synced it, and nothing syncs on its own. Run
  `norca rigger registry sync global` (or the registry named) in the region. The deployer does it with
  `rigger.sync_registries`.

**`<source>: the servers fetch only from registered sources, and <repository> is none: register it (...) and sync it (norca rigger registry sync <name>), or import a bundle of the stack`**
: A stack the servers fetch by name (a published stack, the catalog) names a git repository the cluster
  doesn't know. Register it as a registry of the cluster (an object of `rigger.norca.io/Registry`, type
  `git`) and sync it, import a bundle of the stack, or apply the stack from a directory, which
  `norca rigger` sends with its sources.

**`the servers fetch modules only from the registries of the cluster they have synced (norca rigger registry sync <name>): install a module of a registered repository with --registry <name>, or use the module in a stack, which goes to them with its sources`**
: `norca rigger install <git or oci address>`. Use `--registry <name>` with the name of the module in a
  registered repository, or take the module in a stack.

**`the global registry has no good sync yet; run norca rigger registry sync global`** (503)
: A package uses a module of the global registry, and the servers have no good sync of it to check it
  against. The servers never admit it unchecked, and **a retry does not help**: sync the registry
  `global`.

**`the index of the global registry at its last sync is not on this server, and fetching it failed: ...`** (503)
: A server that did not run the last sync itself, such as a new leader, fetches the index at the commit
  of that sync, with the credentials of the registry. The fetch failed: check that the servers reach
  the registry, then try again.

**`<release>: the files of <source> <version> differ from the registry's copy at <commit>`**
: A package holds a version of a registry of the cluster whose files are not those the servers
  mirrored. The cache of the machine that packed it is stale or was changed: `rigger cache clean`, then
  apply again.

**`the stack is not a package: send it with norca rigger`**
: A request of a stack plan or apply carried files without the manifest of a package. Send the stack
  with `norca rigger`, the deployer or the GitOps operator, which pack it.

**`the package is <n> MiB ..., over the limit of <m> MiB; the largest files: ...`**, **`the package has <n> files, over the limit of 4096; ...`**
: A package is at most 16 MiB compressed, 64 MiB of files and 4096 files; the refusal names the five
  largest files. Leave build output and data out of the stack directory (a name starting with a dot is
  never packed).

**`<command> talks to a cluster; run: norca rigger <command> ...`** (exit code 1)
: The `rigger` program is the authoring tool and changes no cluster. Run the printed `norca rigger`
  command.

**`<source> of the registry "<name>" at its last sync: ... (norca rigger registry sync <name> fetches newer versions)`**
: The version is newer than the last sync of the registry. Sync it.

**`the repository of the registry "<name>" needs read on the Variable "<path>" in the namespace "<ns>"`** (403)
: The registry has an `authSecret`. Everyone who uses it, including through a stack or a bundle, needs
  read on that Variable.

**`... credentials in an address: ... an address is not kept secret, the credentials of its host are given apart (rigger login, the credentials of a registry)`**
: Remove the user and password from the address. Use `rigger login <host>`, `RIGGER_GIT_*` /
  `RIGGER_OCI_*`, or the `authSecret` of the registry.

**`the tree of the commit is past a limit of the fetcher`**
: A commit is larger than the fetch limits (on a server: the [`rigger` block](/docs/configuration/rigger)).
  The error names the limit and the setting that raises it. Raise it on every server and restart them,
  or keep large files out of the repository of modules.

**`the tree has a file of a name the file system of this machine can't hold (Windows: ...)`**
: On Windows, a file of the repository is named `aux` or `con.txt`, holds `:`, `?`, `*`, `<`, `>`,
  `|`, `"` or `\`, or ends with a dot or a space. Only the module that has the file fails, and the
  error names it; the other modules of the repository load. Rename the file in the repository, or run
  Rigger on Linux or macOS.

**`a registry leads to an address nearer to this machine than its own`**, **`a redirect leads from https to http`**
: An OCI registry on the internet sent the program (its token service, a redirect or an upload) to a
  private, link-local or loopback address, or from https to http. The program refuses it, so that a
  registry can't reach the services of your network or a metadata service. A registry that is itself on
  a private address may send you to the private network.

**`no ssh credentials: the host gives a key or the ssh agent for it`**
: An ssh repository read without credentials. On the servers, give the registry an `authSecret` with
  `ssh_private_key` and `known_hosts`; the servers use no ssh agent and no `~/.ssh/config`.

**`left out of the search, this rigger can't read it: ...`** (a warning of `rigger search`)
: An entry of the global registry is of a newer format, or in the wrong place. The other entries are
  searched. Update Rigger to read the newer format.

**`invalid source "my_ns/web": a namespace and a name of the global registry are lower case letters, digits and dashes`**
: Names of the global registry have no `_` or capitals. The `source` of a `registry` block of a stack
  is a repository, never an address with `//<dir>`.

## Lock files and verification

**`<source> has no entry in rigger.lock.hcl; run rigger stack sync.`**
: A module was added to the stack after its last sync. Run `rigger stack sync` and commit the lock file.

**Lock file out of date: `the locked version 1.0.0 does not meet "~> 2.0"; run rigger stack sync.`**
: The constraint changed. `rigger stack sync` takes a version that meets it.

**`the tag points to another commit than the lock file records`**, **`the content of <source> <version> is not what the lock file records (...)`**
: The tag was moved, or the content changed, since the lock was written. **Rigger refuses it on
  purpose.** Find out why the publisher moved the tag; only if the new content is to be trusted, run
  `rigger stack sync` again and review the change of the lock file.

**`<source> <version>: not signed by a key the stack trusts`**
: The `trust` of the stack requires a signature by its `public_keys`, and none verifies. Check the key
  with `rigger key verify <module dir> --key <key.pub>` on a checkout of the tag, or
  `rigger show <source>`, which lists the key IDs that signed it.

**`... the lock file records a signature of <key ID>, which no longer verifies; run rigger stack sync`**
: The trusted keys of the stack changed (a key was rotated or removed). Sync again.

**`... is not signed: only its commit and tree digest are checked`** (a warning)
: A version of a registry repository without signatures. Add `trustedKeys` to the registry of the
  cluster, or a `trust` block with `require_signature = true` to the stack, to refuse it instead.

## Versions

**`no version meets the constraint "~> 3.0"`**
: `rigger show <source>` lists the versions there are. On the servers, sync the registry first.

**`blocked by the global registry`** (with the reason)
: The version was taken out of the global registry (malicious code, exposed secrets, a compromised key,
  a legal requirement). Change the constraint to a version that is not blocked and sync.

**`invalid source "builtin/redis": rigger has no built-in modules: a module comes from a registry (redis is norca/redis of the global registry), git, OCI, a bundle or a directory`**
: Rigger has no built-in modules. Write `norca/redis` (or the module of another source) in the stack,
  run `rigger stack sync`, and apply.

## Releases and stacks

**`release apps/web belongs to the stack apps/other: it is taken over only when asked to (adopt; the flag --adopt)`**
: A release has one owner. Add `--adopt` if the release should move to this stack (or to no stack, for
  `install`); otherwise choose another release name.

**`the stack <stack> has a running operation, <name>: cancel it or wait for its end`** (409)
: One apply or destroy of a stack at a time. `norca rigger operation follow <name>` or
  `operation cancel <name>`.

**`resources of the release are being written by other operations: namespace "shared" is being written by release "apps/web"`** (409)
: Two releases touch the same resource at the same moment. Run the operation again when the other one
  is over.

**`this server is not the leader, and release operations run on the leader; retry the operation`** (503)
: A leader change. Retry.

**`release "web": the operation was interrupted by a leader change; the new leader marks the release failed`** (503), an operation `Interrupted`
: What was applied so far stays. Apply the stack again (releases already done come back unchanged), or
  upgrade or roll back the release.

**`Permission denied: the token may not write job "web" (namespace "apps"), so it can't be a resource of the release`** (403)
: The token must be allowed to write every resource of the release; nothing was applied. See
  [permissions](/docs/rigger/permissions).

**`the module requires Norca >= 0.3.0, the servers run 0.2.4`**, **`the module requires the feature "object-limits", which the servers don't provide`**
: The `requires` block of the module. Upgrade the cluster, or install an older version of the module.

**Required module missing: `The module postgres-demo requires the module example/rustfs >= 0.2.0: the stack has none that fits, and none is deployed in the namespace data. Add or install it.`**
: Add the module to the stack, install it in the namespace first, or turn off the setting its `when`
  names.

**`Unexpected response code: 400 (region <b> is not served here: every region is its own cluster; send the request to an address of region <b>)`**
: The region of the stack (the `region` of its `rigger` block, or `--region`) is not the region of the
  cluster the command talks to. Every region is its own cluster and serves no other: point the command
  at an address of region `<b>`, or leave the region out so that the stack is of the region the command
  talks to.

**`the generated values of the stack were written by another run since the plan; plan again`**
: Two applies of the same stack ran at once. Run the apply again.

**`release apps/app takes over job web of release apps/old: it is taken over only when asked to (adopt; the flag --adopt)`**
: A resource of the release belongs to another release, mostly a release renamed in the stack whose
  job keeps its ID. The plan marks it `taken over from release apps/old, with --adopt`. Apply with
  `--adopt`, or give the job another ID. Nothing was applied.

**`the servers would refuse a change of the plan (the lines refused: above)`** (exit code 1)
: A change of the plan carries a `refused:` line: a job with policies the token does not hold, a
  resource the servers reject. `stack apply` applies nothing of such a plan: the servers answer
  `the servers would refuse a change of the plan: ...` (409) and start no operation. Fix the resource or
  the token and plan again. A `not checked:` line is no refusal.

**Secret of another stack: `The secret data/admin is of the stack default/site: a stack does not write or keep the secret of another, ...`**
: Two stacks (or the parts of two stacks) use one secret path in one namespace, or the stack was renamed.
  Rename the secret, run the stack or its part in another namespace, or hand the secret over by setting
  its label: `norca secret put ... -label rigger.stack=<namespace>/<stack>`.

**"Generated value used twice"**
: The stack generates a value of the name `<part>-<name>` that a part generates too (or two parts make
  one name). Rename the generated value of the stack, or the part.

**"Duplicate job ID": `The jobs web[0] and web[1] of the release have the ID "web" ...`**
: Copies of a job made by `count` or `for_each`, or two files, give one job ID; the second would replace
  the first. Give each copy its own `id` (`id = "web-${count.index}"`).

**`lost the operation <name>: ...`**
: The log of an operation of the servers could not be read for 2 minutes, or was refused. The operation
  runs on: follow it again with the command printed under the error
  (`norca rigger operation follow <name> --namespace <ns>`).

**An operation ends `Interrupted`**
: The leader changed while it ran. Nothing was rolled back, and nothing is lost: apply the stack again;
  the releases already done come back unchanged. The deployer and GitOps retry on their own.

**`release apps/app takes over acl-policy reader, which exists and no release owns: it is taken over only when asked to (adopt; the flag --adopt)`**, **`acl policy reader exists and no release owns it; give --adopt to take it over`**
: The object was made outside Rigger: by hand, by a CLI apply command, by the deployer's node plan.
  The first form is the refusal of a stack's apply and of an install, the second that of a direct
  write of the [release API](/docs/api/releases). Check that the stack declares it as you want it, and
  apply once with `--adopt` ([taking over](/docs/rigger/lifecycle#taking-over-adopt)). The deployer's
  commands add a line that names their own flag (`take it over with norca-deployer workbook apply
  --adopt, for this run only`).

**`<kind> <name> belongs to object <owner kind>/<owner name>; a release cannot take it over`**
: A controller owns the object; `--adopt` does not change that. Remove it from the stack, or give it
  another name.

**A release shows `Drifted`**
: Something changed or deleted one of its resources outside the release. `norca rigger release status
  <name>` lists them. `norca rigger stack plan` shows the release as `upgrade (drifted)` and
  `norca rigger stack apply` writes it again; or roll it back. Drift is never corrected on its own.

**`norca rigger stack plan` exits with 2**
: There are changes: an install, an upgrade (a drifted release among them), or a removal with
  `--prune`. 0 is no change, 1 a plan the servers would refuse or an error. A CI job that checks for drift
  tests for 2.

## Modules and values

**No value for a variable: `The variable "node" has no default; give it a value.`**
: Give it in a values file (`-f`), with `--var`, or with `RIGGER_VAR_node`.

**`var.count must be a number: ...`**, a failed `validation` or `rule`
: The value does not fit the variable; the message names it. `rigger module render -f <values>` checks
  values without a cluster.

**`The module "web" has no variable "replicas".`**
: A value for a variable the module does not have, usually a misspelling; the error suggests the closest
  name.

**`A sensitive value can't be used in ...`**
: A sensitive variable (or a generated value) is used outside an item of a Variable resource. Put it into
  a Variable and let the job read it at run time.

**`...: can be used only in the data of a task template`**
: `secret_ref`, `variable_ref`, `service_address` or `service_addresses` outside a template. Move it into
  the `data` of a `template` block.

**`...: can be used only in a task's env, args and config, or a task template`**
: `service_address()` or `service_addresses()` outside the places a lookup can be read: for example in a
  `meta` or in a service. Move it into the `env`, `args` or `config` of a task, or into a template.

**`in a job attribute the addresses are one string; join them first, e.g. join(",", service_addresses(...))`**
: `service_addresses()` is an item of a list in a task attribute, where the client gives the addresses as
  one string. Join them: `join(",", service_addresses(x))`.

**`wait = false is for a task template; a job attribute always waits`**, **`wait = false leaves the wait out; min and timeout are for the wait`**
: `wait = false` was given in a task's `env`, `args` or `config`, where the task always waits; or in one
  call together with `min` or `timeout`. Drop one of them. In a task template `wait = false` leaves the
  gate out (see [In a Rigger module](/docs/features/service-discovery/lookups#in-a-rigger-module)).

**`service "..." is registered by group "..." (in a task or in a group service with checks), so the task cannot wait for it before it starts; give wait = false to read it without waiting`**
: A `service_address()` or `service_addresses()` call in a task template would add a gate (a
  `service_ref`, or a service name with `wait = true`, a `min` or a `timeout`) on a service that the
  same group registers. The service registers only once the task runs, so the gate could never be met.
  Give the call
  `wait = false`: the template then reads the service without waiting. The call can wait when the group
  service has no checks, or when another group of the job registers the service without a wait for it.

**`service_lookup "svc-..." of task "..." waits for service "...", which group "..." registers in a task or in a group service with checks, so it can never be met`**
: Norca refused the job. A label `svc-` and six hex characters is one Rigger generated: in a Rigger
  module it comes from the gate of a task template (or from a lookup in a job attribute). For a template,
  give the call `wait = false`; a job attribute always waits, so read the service from a template
  instead.

**`No such service`**, **`Service name taken`** (errors), **`Datacenters apart`** (warning)
: The plan's [checks of service references](/docs/rigger/expressions-and-functions#plan-checks-of-service-references).
  The first: a `service_ref()` in an output names a service that no job of the module registers in the
  namespace the error names, the namespace of the reference. The second: another release registers the same name; give each installation its own name, or mark the
  reference `shared = true` if it is meant. The third: the job that looks up the service runs in no
  datacenter of the service.

**`the service_ref is of region "...", the job runs in "..."; a lookup reads only its own region`**
: A `service_ref` of another region was used in a job attribute or in a task template.

**`runtime_env("X") is known only when the task runs, so == can't read it at install time; ...`**
: The module compares a runtime value, or gives it to a function that reads its text. It can only go
  as it is into a string, a list, a map or an encoder. See
  [runtime values are not read](/docs/rigger/expressions-and-functions#runtime-values-are-not-read).

**`... it holds U+E000 or U+E001, characters Rigger keeps for the references of run time`**
: A value given from outside (a value file, `--var`, a file read with `file()`, `jsondecode()`) holds
  one of the two characters Rigger marks runtime values with. Remove them.

**"Resource not taken by the host"**
: A resource that the release API would refuse (an unknown attribute, a copy without a name of its
  own). `module validate`, `render` and `test` find it, before any plan.

**`it took more than 1000000 steps, the limit of the engine`**
: An evaluation counts its steps (calls of functions, items of `for` expressions and splats). A real
  module stays far below; look for a `for` expression over a very large collection. On the servers the
  bound is `rigger.evaluation_max_steps`.

**"Not a constant"**
: A `for` expression where a constant is read: the default of a variable, a file of values,
  `metadata.hcl` or a `show_if`. Write the value out, or compute it in `locals.hcl`.

**`... the number has more than 1000 digits, the limit of the engine`**
: A number of more than 1000 digits was written or computed (`"1e3000000"`).

**`... not a regular file or directory: a symbolic link is not read, it may lead outside`**
: A module or stack on disk holds a symbolic link. Copy the file in instead.

**`The files of the modules together have more than N tokens to parse, the limit of the engine.`**, **"Load stopped"**
: The modules of one load are bounded in tokens (one per 16 bytes of the module bound), and a load
  stops when its time ends or it is cancelled. Split a very large module.

**"Invalid requirement"**
: `requires { module "<name>" { version, when } }` of `metadata.hcl` has a `version` that is no
  constraint, or a `when` that names no variable of the module.

**"Duplicate output", "Duplicate check"**, two entries of one source in `rigger.lock.hcl`
: A name is declared twice; remove one. Write a lock file again with `rigger stack sync`.

**"Unknown file", "Unknown directory", "One resource per file", "Label and file name differ"**
: The files of a module are named after what they hold; see the
  [module language](/docs/rigger/module-language). Plain files go under `files/`.

**"Version of a local source"**
: A `./` module of a stack, or a child module, has no `version`; remove it.

**"Source outside the root"**
: A `../` source leaves the files the stack is loaded from: the Git checkout it is in, else the stack
  directory. Keep the module inside the repository of the stack.

**`In the part "fleet": acme/api has no entry in ../../fleet/rigger.lock.hcl, the lock file of the part; run rigger stack sync in the part's directory (../../fleet), or copy a local module into its modules/.`**
: A local part (`./parts/x`, `../../fleet`) names a module of a registry or a repository, and its own
  lock file does not pin it. **A local part locks its own modules**: run `rigger stack sync` in the
  part's directory and commit its `rigger.lock.hcl`; a sync of the including stack does not write them.
  "Lock file out of date" and "Module not loaded" of a part's module name the part the same way.

**"Part of a part"**
: A part has a `part` block of its own. Parts are one level deep: take that part in the stack itself.

**"One object per file", "Label and file name differ"** of a plain file
: A [plain file](/docs/rigger/stack-language#plain-files) of a stack holds one object, labelled with
  the name of the file. Split the file, or rename it after the object.

## The process of the evaluations

The servers evaluate the modules and stacks of an operation (a plan, apply, destroy or status of a stack,
an install) in [a process of their own](/docs/rigger/architecture#the-process-of-the-evaluations). When
that process ends before it answers, the operation fails with `the evaluation process ended:` and the
cause; the server goes on, and the next operation starts a new process. The limits are in the
[`rigger` block](/docs/configuration/rigger#the-process-of-the-evaluations) of the servers, and
[`GET /v1/rigger/info`](/docs/api/rigger-info) shows those in force.

**`the evaluation process ended: it was killed after the time limit of 1m0s (rigger.evaluation_max_time of the server configuration)`**
: One evaluation took longer than `rigger.evaluation_max_time`. The engine stops an evaluation after 30
  seconds by itself, so this is work it could not stop: usually a function over a very large value inside
  one step. Make the module smaller or simpler; raising the setting gives such work more time.

**`the evaluation process ended: out of memory: the evaluation needed more than 1.0 GiB (rigger.evaluation_max_memory of the server configuration)`**
: The evaluation allocated more than `rigger.evaluation_max_memory` (Linux). Look for strings or
  collections that grow in each of many locals, such as a string doubled again and again. Raise the setting
  only for a module that really needs it. Another `out of memory: ...` names what the runtime reported, on
  a system where the setting is not enforced, for example.

**`the evaluation process ended: a stack overflow: the evaluation went deeper than a stack of 128 MiB`**
: The evaluation recursed deeper than the stack of the process: an eighth of
  `rigger.evaluation_max_memory`, at least 8 MiB and at most 256 MiB. The language bounds the nesting of a
  text and of child modules, so a real module does not get here.

**`the evaluation process ended: it ended with exit status 2: ...`**, **`the evaluation process ended: it ended without an answer`**
: The process ended for another reason, named after the exit status (the first line it wrote, such as a
  `fatal error`), or it ended cleanly before it answered. `it ended with signal: killed` is a process that
  something outside the server killed, such as the out-of-memory killer of the host. Retry the operation;
  if it repeats, look at the server's log and report it.

**`starting the evaluation process: ...`**
: The server could not start the `norca` binary again for the evaluation (for example `finding the norca
  binary: ...` after the binary was replaced or removed under a running server). Nothing was evaluated; the
  server never evaluates in its own process instead. Restart the server with its binary in place.

## Publishing

| Message | What to do |
| --- | --- |
| `the module has changes that are not committed` | Commit first: the commit of `HEAD` is what is signed and tagged. |
| `the version is tagged already; a tag is never moved, publish a new version` | Raise the version in `metadata.hcl`. |
| `module publish without --to tags the module in its git repository; it is in none` | `git init` the registry, or publish `--to oci://...`. |
| `module publish and stack publish without --to run the git program, which is not on the PATH` | Install git, or publish `--to oci://...`. |
| `--key signs a version that is tagged in git; a publish to OCI (--to) signs nothing: ...` | Sign the module with `rigger key sign`, commit the signature, and publish `--to` without `--key`. |
| `... it holds <name> <version> with the digest ...: the version is tagged already; a tag is never moved, publish a new version` | The OCI repository holds the version with other content. Raise the version. |
| `RIGGER_KEY_PASSWORD holds the password of the private key; set it (an empty value is a key without a password)` | Set `RIGGER_KEY_PASSWORD`. |
| `a module is published with the version of its metadata; it has none` | Add `version` to the `module` block. |

## Offline use

A network that can't reach GitHub or the git hosts of the modules:

1. **On a machine with access**, sync the stack and make a bundle:

   ```shell
   rigger stack sync ./platform
   rigger bundle create ./platform -o platform.riggerbundle
   ```

2. **Carry the bundle and the stack directory** (with its `rigger.lock.hcl`) into the closed network.
3. **Import the bundle** into the cache of the machine that applies:

   ```shell
   rigger cache import platform.riggerbundle
   ```

4. **Apply** as usual: `norca rigger stack apply ./platform`. It packs the modules from the cache, so the
   servers need nothing from outside. The bundle serves exactly what the lock file pins; nothing else.

To let the servers install the modules of the bundle by name (the catalog, the install API), import it
into the cluster too: `norca rigger bundle import platform.riggerbundle` (object write on
`rigger.norca.io/Registry`). A stack with modules of the global registry needs the index of the global
registry synced on the servers, or the stack vendored (`rigger stack vendor`), whose modules are local.

Other ways:

- **A mirror of the global registry**: point the `source` of the cluster's registry `global` at it, and
  `RIGGER_GLOBAL_REGISTRY` of the program. Mirror the repositories of the modules too, and register them.
- **A checkout of a registry**: `norca rigger install ./norca-registry/modules/rustfs --name rustfs`
  installs a module by its path, without any registry. Such a module is a local source and never
  signed for the servers.
