---
title: "Command: job plan"
linkTitle: "job plan"
description: "The job plan command is used to dry-run a job update to determine its effects."
upstream:
  path: "website/content/docs/commands/job/plan.mdx"
---

**Alias: `norca plan`**

The `job plan` command can be used to invoke the scheduler in a dry-run mode
with new jobs or when updating existing jobs to determine what would happen if
the job is submitted. Job files must conform to the [job specification] format.

## Usage

```plaintext
norca job plan [options] <path>
```

The `job plan` command requires a single argument, specifying the path to a file
containing an HCL [job specification]. This file will be read and the resulting
parsed job will be validated. If the supplied path is `"-"`, the job file is read
from STDIN. Otherwise it is read from the file at the supplied path or
downloaded and read from URL specified. Norca downloads the job file using
[`go-getter`] and supports `go-getter` syntax.

Plan invokes a dry-run of the scheduler to determine the effects of submitting
either a new or updated version of a job. **The plan will not result in any
changes to the cluster** but gives insight into whether the job could be run
successfully and how it would affect existing allocations.

A job modify index is returned with the plan. This value can be used when
submitting the job using [`norca job run -check-index`], which will check that
the job was not modified between the plan and run command before invoking the
scheduler. This ensures the job has not been modified since the plan.

A structured diff between the local and remote job is displayed to
give insight into what the scheduler will attempt to do and why. The numbers
behind a task group say what the evaluation does with its allocations:

- `create`: A new allocation is placed.
- `destroy`: An allocation is stopped, or was lost with its client.
- `migrate`: An allocation moves to another node.
- `canary`: A canary is placed.
- `in-place update`: The allocation gets the new version, and its tasks run on.
- `create/destroy update`: The allocation is replaced by one of the new version.
- `stay done`: The work of the instance is done, and it does not run in this version.
  Only for batch jobs, like the next two.
- `run again`: Work that was started before is done once more. The instance is also counted as
  `create`, `migrate` or `create/destroy update`.
- `interrupted`: The work was interrupted and is not done again
  ([`interrupted = "fail"`](/docs/job-specification/reschedule#work-that-must-not-run-twice)).
- `stay failed`: The work failed, has no attempt left, and is not done again for the same reason.
- `ignore`: Nothing happens to the allocation now. **This includes updates that wait
  for their turn** because of [`max_parallel`](/docs/job-specification/update#max_parallel).

For a `system` job with updates that wait, the dry-run also says when the next ones follow:
`Rolling update, next evaluation will be in 10s`. A service job goes on with its deployment.

**No more updates are named than one step makes, also when no node has room for the new version.**
A `system` job with `max_parallel = 1` on 5 full nodes shows `1 create/destroy update, 4 ignore`.

A changed task is marked with `forces in-place update` or `forces create/destroy
update`. The tasks of a group restart together: when one change needs a new
allocation, all changed tasks of the group have the second mark. See
[changes without a restart](/docs/job-specification/update#changes-without-a-restart).

Lists whose order counts are compared by place: `Args[0]` is the first argument. When the
artifacts of a task have another order, the plan has an `ArtifactOrder` block with their
destinations, and for its templates a `TemplateOrder` block. Mount flags and cipher suites have
no order: writing them in another one is no change.

If the job has specified the region, the `-region` flag and `NORCA_REGION`
environment variable are overridden and the job's region is used. Every region
is its own cluster: a job of another region than that of the agent is refused
(`region <b> is not served here: ...`); plan it through an address of its region.

Plan will return one of the following exit codes:

- `0`: No allocations created or destroyed.
- `1`: Allocations created or destroyed.
- `255`: Error determining plan results.

The plan command will set the `vault_token` of the job based on the following
precedence, going from highest to lowest: the `-vault-token` flag, the
`$VAULT_TOKEN` environment variable and finally the value in the job file.

When ACLs are enabled, this command requires a token with the `submit-job`
capability for the job's namespace.

## General Options

- `-address=<addr>`: The address of the Norca server. Overrides the `NORCA_ADDR`
  environment variable if set. Defaults to `http://127.0.0.1:4646`.

- `-region=<region>`: The region the commands are for. It must be the region of
  the agent at `-address`: every region is its own cluster, and a request for
  another region is refused. Overrides the `NORCA_REGION` environment variable
  if set. Defaults to the Agent's local region.

- `-namespace=<namespace>`: The target namespace for queries and actions bound
  to a namespace. Overrides the `NORCA_NAMESPACE` environment variable if set.
  If set to `'*'`, subcommands which support this functionality query all
  namespaces authorized to user. Defaults to the "default" namespace.

- `-no-color`: Disables colored command output. Alternatively,
  `NORCA_CLI_NO_COLOR` may be set. This option takes precedence over
  `-force-color`.

- `-force-color`: Forces colored command output. This can be used in cases where
  the usual terminal detection fails. Alternatively, `NORCA_CLI_FORCE_COLOR`
  may be set. This option has no effect if `-no-color` is also used.

- `-ca-cert=<path>`: Path to a PEM encoded CA cert file to use to verify the
  Norca server SSL certificate. Overrides the `NORCA_CACERT` environment
  variable if set.

- `-ca-path=<path>`: Path to a directory of PEM encoded CA cert files to verify
  the Norca server SSL certificate. If both `-ca-cert` and `-ca-path` are
  specified, `-ca-cert` is used. Overrides the `NORCA_CAPATH` environment
  variable if set.

- `-client-cert=<path>`: Path to a PEM encoded client certificate for TLS
  authentication to the Norca server. Must also specify `-client-key`. Overrides
  the `NORCA_CLIENT_CERT` environment variable if set.

- `-client-key=<path>`: Path to an unencrypted PEM encoded private key matching
  the client certificate from `-client-cert`. Overrides the `NORCA_CLIENT_KEY`
  environment variable if set.

- `-tls-server-name=<value>`: The server name to use as the SNI host when connecting
  via TLS. Overrides the `NORCA_TLS_SERVER_NAME` environment variable if set.

- `-tls-skip-verify`: Do not verify TLS certificate. This is highly not
  recommended. Verification will also be skipped if `NORCA_SKIP_VERIFY` is set.

- `-token`: The SecretID of an ACL token to use to authenticate API requests with.
  Overrides the `NORCA_TOKEN` environment variable if set.


## Plan Options

- `-diff`: Determines whether the diff between the remote job and planned job is
  shown. Defaults to `true`.

- `-dry-run-capacity`: Run the plan on the server that receives it, on its own
  copy of the state, instead of the leader. The placements may be a little
  behind the leader's state.

- `-policy-override`: Has no effect: overriding admission policies is not
  supported. The flag is still accepted for compatibility and prints a warning.

- `-rerun`: Plan the job as [`job run -rerun`](/docs/commands/job/run) would store it: a new
  version of a batch job that does all of its work again.

- `-preserve-counts`: Plan the job as
  [`job run -preserve-counts`](/docs/commands/job/run) would store it: with the
  counts of the running job. Cannot be used together with `-reset-counts`.

- `-reset-counts`: Plan the job as [`job run -reset-counts`](/docs/commands/job/run)
  would store it. **The plan shows what the registration will do:** the count
  of a task group that an enabled scaling policy scales is kept, so it is not
  a change in the plan; with this flag the count of the job file is planned
  for those groups too.

- `-json`: Parses the job file as JSON. If the outer object has a `Job` field,
  such as from `"norca job inspect"` or `"norca run -output"`, the value of the
  field is used as the job.

- `-hcl1`: If set, HCL1 parser is used for parsing the job spec. Takes
  precedence over `-hcl2-strict`.

- `-hcl2-strict`: Whether an error should be produced from the HCL2 parser where
  a variable has been supplied which is not defined within the root variables.
  Defaults to `true`, but ignored if `-hcl1` is defined.

- `-vault-token`: Used to validate if the user submitting the job has
  permission to run the job according to its Vault policies. A Vault token must
  be supplied if the [`vault` block `allow_unauthenticated`] is disabled in
  the Norca server configuration. If the `-vault-token` flag is set, the passed
  Vault token is added to the jobspec before sending to the Norca servers. This
  allows passing the Vault token without storing it in the job file. This
  overrides the token found in the `$VAULT_TOKEN` environment variable and the
  [`vault_token`] field in the job file. **This token is cleared from the job
  after planning and cannot be used within the job executing environment.** Use
  the `vault` block when templating in a job with a Vault token.

- `-vault-namespace`: If set, the passed Vault namespace is stored in the job
  before sending to the Norca servers.

- `-var=<key=value>`: Variable for template, can be used multiple times.

- `-var-file=<path>`: Path to HCL2 file containing user variables.

- `-verbose`: Increase diff verbosity.

## Examples

Plan an update of a job with an [approval gate](/docs/job-specification/gate)
(Norca): the scheduler dry-run shows what the version will do once it is
approved, and the plan says that its deployment waits for approval first:

```shell
$ norca job plan web.norca.hcl
+/- Job: "web"
+/- Task Group: "web" (1 create/destroy update, 2 ignore)
  +/- Task: "server" (forces create/destroy update)
    +/- Config {
      +/- image: "registry.example/acme/web:1.4.2" => "registry.example/acme/web:1.4.3"
        }

Scheduler dry-run:
- All tasks successfully allocated.
- Approval gate: the deployment of this version waits for approval before anything is placed;
  approve it with "norca deployment run <deployment id>" after "norca job run".

Job Modify Index: 41
To submit the job with version verification run:

norca job run -check-index 41 web.norca.hcl
```

The line appears for every version that would be gated, also for one that
removes the `gate` block from a gated job. A gated version with a task group
without an update strategy is refused, as by `norca job run`.

Plan a new job that has not been previously submitted:

```shell
$ norca job plan example.norca.hcl
+ Job: "example"
+ Task Group: "cache" (1 create)
  + Task: "redis" (forces create)

Scheduler dry-run:
- All tasks successfully allocated.

Job Modify Index: 0
To submit the job with version verification run:

norca job run -check-index 0 example.norca.hcl

When running the job with the check-index flag, the job will only be run if the
job modify index given matches the server-side version. If the index has
changed, another user has modified the job and the plan's results are
potentially invalid.
```

Increase the count of an existing job without sufficient cluster capacity:

```shell
$ norca job plan example.norca.hcl
+/- Job: "example"
+/- Task Group: "cache" (7 create, 1 in-place update)
  +/- Count: "1" => "8" (forces create)
      Task: "redis"

Scheduler dry-run:
- WARNING: Failed to place all allocations.
  Task Group "cache" (failed to place 3 allocations):
    * Resources exhausted on 1 nodes
    * Dimension "cpu" exhausted on 1 nodes

Job Modify Index: 15
To submit the job with version verification run:

norca job run -check-index 15 example.norca.hcl

When running the job with the check-index flag, the job will only be run if the
job modify index given matches the server-side version. If the index has
changed, another user has modified the job and the plan's results are
potentially invalid.
```

Change the image of a service job with three allocations. The first one is replaced, and two wait
for their turn:

```shell
$ norca job plan example.norca.hcl
+/- Job: "example"
+/- Task Group: "cache" (1 create/destroy update, 2 ignore)
  +/- Task: "redis" (forces create/destroy update)
    +/- Config {
      +/- image:           "redis:2.8" => "redis:7"
          port_map[0][db]: "6379"
    }

Scheduler dry-run:
- All tasks successfully allocated.

Job Modify Index: 7
To submit the job with version verification run:

norca job run -check-index 7 example.norca.hcl

When running the job with the check-index flag, the job will only be run if the
job modify index given matches the server-side version. If the index has
changed, another user has modified the job and the plan's results are
potentially invalid.
```

Add a task to the task group using verbose mode:

```shell
$ norca job plan -verbose example.norca.hcl
+/- Job: "example"
+/- Task Group: "cache" (1 create/destroy update, 2 ignore)
  + Task: "my-website" (forces create/destroy update)
    + Driver:      "docker"
    + KillTimeout: "5000000000"
    + Config {
      + image:            "node:6.2"
      + port_map[0][web]: "80"
    }
    + Resources {
      + CPU:      "500"
      + DiskMB:   "300"
      + MemoryMB: "256"
      + Network {
        + MBits: "10"
        + Dynamic Port {
          + Label: "web"
        }
      }
    }
    + LogConfig {
      + MaxFileSizeMB: "10"
      + MaxFiles:      "10"
    }
    + Service {
      + Name:      "website"
      + PortLabel: "web"
      + Check {
          Command:  ""
        + Interval: "10000000000"
        + Name:     "alive"
          Path:     ""
          Protocol: ""
        + Timeout:  "2000000000"
        + Type:     "tcp"
      }
    }
    Task: "redis"

Scheduler dry-run:
- All tasks successfully allocated.

Job Modify Index: 7
To submit the job with version verification run:

norca job run -check-index 7 example.norca.hcl

When running the job with the check-index flag, the job will only be run if the
job modify index given matches the server-side version. If the index has
changed, another user has modified the job and the plan's results are
potentially invalid.
```

When using the `norca job plan` command in automated environments, such as
in CI/CD pipelines, it is useful to output the plan result for manual
validation and also store the check index on disk so it can be used later to
guarantee that a job deployment will match the expected changes described in
the plan result.

This can be done by parsing the command output and redirecting the index to a
file. For example, in Linux environments the [`tee`] command can be used for
this purpose:

```console
$ norca job plan -no-color example.norca.hcl | tee /dev/stderr | grep 'Job Modify Index:' | awk -F': ' '{ print $2 }' > check-index || true
```

The [`-no-color`](#-no-color) flag prevents style characters from impacting
parsing. Colored output may be helpful when analyzing the plan result, so the
[`-force-color`](#-force-color) flag can be used. This will affect how parsing
is done to avoid hidden control characters. Adding `|| true` at the end
prevents undesired failures since `norca job plan` returns a non-zero exit code
if a change is detected.

[job specification]: /docs/job-specification/
[hcl job specification]: /docs/job-specification/
[`go-getter`]: https://github.com/hashicorp/go-getter
[`norca job run -check-index`]: /docs/commands/job/run#check-index
[`tee`]: https://man7.org/linux/man-pages/man1/tee.1.html
[`vault` block `allow_unauthenticated`]: /docs/configuration/vault#allow_unauthenticated
[`vault_token`]: /docs/job-specification/job#vault_token
