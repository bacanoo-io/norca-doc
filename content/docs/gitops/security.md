---
title: "Security of GitOps"
linkTitle: "Security"
weight: 11
description: "What protects a cluster that is changed from Git: signed commits and tags, least-privilege tokens and scoped tokens per stack, the credentials of the sources of a stack, webhook secrets, the API token of the daemon, secrets in the configuration and the workbook, and what never appears in a log or a plan."
---

A GitOps controller turns **a push into a change of the cluster**. The question is therefore who can push,
who can reach the controller, and what its tokens may do. Norca's answers, from the outside in:

| Who | What stops them |
| --- | --- |
| Someone who can push to the repository but holds no signing key | A binding with a `verify` block runs only signed commits and tags; one without it applies, or plans what a push brings, only on servers that evaluate stacks in a process of their own |
| Someone who can reach the daemon's webhook URL | The HMAC of each binding's `secret_key`; at worst a run of the head, which is what a poll does anyway (a replayed old push runs the head too) |
| Someone who can reach the daemon's API | The API token; without one, only programs on the same machine |
| A commit that tries to widen what the controller may do | What it may do (tokens, limits, value settings) is outside the repository |
| A token of the controller | It holds only the rights of its bindings; per stack with scoped tokens |

## Signed commits and tags

A `verify` block runs a stack only from a commit or tag **signed with one of its keys**:

```hcl
binding "platform" {
  # ...
  verify {
    public_keys = ["!file:keys/release.asc", "!file:keys/ci.asc"]
    # enabled = false turns the check off and keeps the keys.
  }
}
```

- `public_keys` are **armored PGP public keys**, inline or with `!file:`. PGP signatures only: commits
  signed with SSH keys or X.509 certificates are refused.
- **A branch or commit** needs a signed commit. **A tag** needs a signed annotated tag that points at its
  commit, or a signed commit.
- Only the fetched commit is checked, not its history: an unsigned ancestor is accepted.
- An archive has no signatures, so a verified binding always clones, which takes longer and more memory.
- A failure stops the run, on `apply`, `gitops run` and in the daemon, where it shows in the logs and the
  status; a success is the `VERIFY` phase of the logs, naming who signed.
- **The check runs in the deployer.** The servers record who signed as the deployer says and verify nothing
  of it: a token with the right to write releases can send them any stack. The token is the boundary; the
  signature protects the path from the repository to that token.

```mermaid
flowchart LR
    Dev["Developer<br/>git commit -S"] --> Repo["Repository"]
    Repo --> Fetch["Deployer: fetch<br/>(clone, not an archive)"]
    Fetch --> Check{"Signed by a key<br/>of verify.public_keys?"}
    Check -- "no" --> Stop["FAILED: not retried<br/>until a new commit"]
    Check -- "yes" --> Plan["Plan and apply<br/>with the binding's token"]
    Plan --> Record["Operation records<br/>repository, ref, commit, signer"]
```

**A binding with `mode = "apply"`, and a `plan-only` binding that a webhook or the poll runs, need a `verify`
block unless the servers evaluate stacks in a process of their own.** Servers that evaluate the code of a stack
in their own process, to plan it as to apply it, end when a stack exhausts their memory or overflows its call
stack, and running every push would put that within reach of everyone who can push: they are sent only what a
signed commit or tag vouches for. Norca servers that evaluate stacks in
[a process of their own](/docs/rigger/architecture#the-process-of-the-evaluations), bounded in memory and time,
lose only that process when a stack goes past a limit; the operation fails, the leader goes on.

- **The run asks the servers**, not `validate`: before it sends an unsigned stack it reads
  [`GET /v1/rigger/info`](/docs/api/rigger-info) of the region, and sends the stack only when the mode is
  `process`. Older servers (404), another mode or a failed question refuse the run, and nothing is sent. See
  [unsigned stacks](/docs/gitops/stack-bindings#unsigned-stacks).
- A `plan-only` binding that runs only by hand (no webhook, `poll_interval = "off"`) asks nothing.
- A [published stack](/docs/gitops/stack-bindings#a-published-stack) needs no `verify` block either: the
  servers check its signatures against the trusted keys of its registry.
- **A signature is still the way to say who may change the cluster.** Without a `verify` block, everyone who
  can push to the branch can apply through the binding's token; the process of the evaluations only keeps a
  stack from ending the servers. Keep the `verify` block where that matters.

`gitops run` takes `--verify-key-file` (repeatable), and `--no-verify` to skip the check of a binding once: the
run then applies only on servers that evaluate stacks in a process of their own, and `--mode plan-only` plans on
any.

### Signing with Git

```shell
gpg --quick-generate-key "Platform Ops <ops@example.com>" ed25519 sign 2y
gpg --armor --export ops@example.com > keys/ops.asc            # the public key for verify.public_keys

git config user.signingkey ops@example.com
git config commit.gpgsign true                                 # sign every commit
git commit -S -m "platform: raise the replicas of web"
git tag -s v1.4.0 -m "release 1.4.0"                           # a signed annotated tag
git verify-commit HEAD                                         # check before pushing
```

Merges made by the Git host's web interface are signed with the host's key, if at all: add that key to
`public_keys`, or merge locally and sign. A CI job that commits (an image updater) signs with a key of its own,
listed separately so that it can be removed on its own.

## Tokens

Give every binding the **least token that does its work**, and keep the management token for the stacks
that need it.

| Use | Rights |
| --- | --- |
| A stack binding that applies | object `write` on `rigger.norca.io/Release` and `read` on `rigger.norca.io/Operation` in its namespace, plus the rights of the resources its releases hold |
| A binding that only plans, a pull request plan | object `read` on `rigger.norca.io/Release`, and read on what the plan compares (`read-job`, Variables `read`, `read-secret`) |
| The daemon's status | `read` and `write` on the Variables `gitops/*` of the bindings' namespaces (`default` for workbook bindings) |
| `workbook-cluster` | a management token: it writes namespaces and ACL policies |
| The version preflight of a workbook | `agent:read`, `node:read` |
| Modules of a registry | object `read` on `rigger.norca.io/Registry`; to sync, the right to sync it |

**Two rights are easy to miss.** Every plan and apply of a workbook reads the generated values of its stack, a
secret of the stack's namespace, so even the read token needs `read-secret`; and the `policy` of a namespace rule gives no right
on Variables, which need a `variables` block of their own. The [runbook](/docs/gitops/runbook#1-tokens) has the
policies of a team's token and of the read token. A plan compares only what its token may read: a change it
could not compare is shown with `not checked: the token may not read <kind>`, which says nothing about the object.

**Scoped tokens per stack.** In the [startup configuration](/docs/gitops/platform-workbook#the-startup-configuration)
of a workbook, a `scoped_token` block names the stacks it is used for, and one with `for = ["plan"]` is used for
the plans and statuses. A team's namespace is then applied with a token that can write only there, and only
`workbook-cluster` needs the management token:

```hcl
region "global" {
  address   = "https://10.0.0.11:4646"
  token_env = "NORCA_TOKEN"            # the management token, for workbook-cluster

  scoped_token "apps" {
    token_env = "NORCA_TOKEN_APPS"     # release write in the namespace apps
    stacks    = ["workbook-ns-apps"]
  }

  scoped_token "read" {
    token_env = "NORCA_TOKEN_READ"     # read only: the plans
    for       = ["plan"]
  }
}
```

- The most specific scoped token that names a stack wins (a name over a pattern).
- **A token that is named and gives nothing** (an empty variable, a file that can't be read) **blocks the
  stack**: a stack is never applied with another token.
- A heal uses the daemon's token, not the scoped tokens.
- **Once `workbook-cluster` owns the token policies** (after an import), change them in the workbook: the next
  apply writes a policy back to its file, a change made by hand included.
- A watcher that runs as a Norca job uses its **workload identity**: the ACL policy is bound to the job with
  `job_acl`, and no long-lived token exists. See the [example policy](/docs/gitops/examples#the-watcher-as-a-norca-job).

See [Permissions of Rigger](/docs/rigger/permissions) for the rights of each resource.

## Credentials of the sources

The deployer packs every stack with the sources it uses: modules and parts of registries, Git and OCI
repositories. **Who fetches decides which credentials a source gets:**

- **The credentials of a binding go to its own origin only.** Its token or password, `ca_cert_pem` and
  `insecure_skip_verify` are used for the sources with the scheme, host and port of the binding's repository:
  over https, and over http only when the binding's repository is http. Its SSH key goes to the ssh sources on
  the same host and port; its passphrase only opens the key. Any other source is read anonymously, and
  verified against the CAs of the system.
- **A run by hand** (`gitops run`, the workbook commands, the node plan's `rigger` stack) also takes the
  credentials of the person who runs it, for a source the binding gives none for: `RIGGER_GIT_*` and
  `RIGGER_OCI_*` first, then those of `rigger login`, and the ssh agent.
- **The daemon and `workbook watch` run unattended** and take only `RIGGER_GIT_*` and `RIGGER_OCI_*`.
  `--use-login-credentials` adds those of `rigger login` and the ssh agent: a run a webhook starts may then
  read every repository the person who runs the daemon may read.
- **A source on the daemon's machine** (a `file://` URL, a local path, `dir://`) is refused by the daemon and
  the watcher; `--allow-local-sources` takes them, and everyone who can push to a binding may then read the
  repositories and directories of that machine.
- **The operator in the cluster** takes none of them, and reads a source on its node only with
  `-allow-file-urls` ([operator](/docs/gitops/operator#secrets-and-tokens)).

> [!IMPORTANT]
> The cache of the sources in the cache directory of the user is shared by the daemon and `gitops run`, but
> only the fetches of one process wait for each other: don't run `gitops run` as the same user while the
> daemon fetches.

## Webhook secrets

- Each binding has its own `webhook.secret_key`. Forgejo, Gitea and GitHub sign the body with HMAC-SHA256;
  GitLab sends the secret token, compared in constant time.
- The kind of the signature must fit the provider of the binding: a GitHub signature does not run a GitLab
  binding. Forgejo and Gitea signatures fit a binding of either.
- A secret never leaves the memory of the daemon. Give it as `!enc:` or `!file:`, never in plain text in a
  committed plan; a generated form (`!generate:`, `!nkey-*`) is refused there. A `!file:` secret ends without the
  line break of its file.
- `?binding=<name>` with a name that is not a binding answers `401`, as a wrong signature does: the names of the
  bindings can't be probed without a secret. Refused requests are logged at most once a minute, so that they
  can't push the runs out of the log; the metrics count each.
- A verified webhook only **schedules** a run of the binding; the run fetches the repository itself, takes the
  head the branch or tag has at that moment (never the commit of the payload), and checks the signature of what
  it fetched. A forged or replayed event can at most cause a run of the head.

## The daemon's API

- `/v1/gitops/*`, `/v1/workbook/*` (but the webhooks) and `/metrics` need `Authorization: Bearer <token>`, the
  token of `NORCA_GITOPS_API_TOKEN` or `NORCA_WORKBOOK_API_TOKEN`.
- Without a token they answer only a program on the same machine: a request from the loopback interface,
  addressed to a loopback name, and not sent by a web page (requests with `Origin` or a cross-site
  `Sec-Fetch-Site` are refused, against cross-site requests and DNS rebinding).
- Behind a reverse proxy on the same host, set a token: every client of the proxy looks local.
- Serve the API with TLS (`--tls-cert`, `--tls-key`; `watch.tls_cert`, `watch.tls_key`) when it is reached
  over a network.

## The operator's secrets

[The GitOps operator](/docs/gitops/operator) holds no credential in a file: a `Binding` names **secrets of its own
namespace**, below `gitops/<name>/` or `gitops/shared/`, and reads them at every run.

- **Writing a `Binding` in a namespace is using that namespace's GitOps secrets**, each only towards its
  `allowed_urls`: the URL prefixes in the secret's item of that name. A secret without them is not used, and a URL
  outside them gets nothing.
- **The operator's own identity never applies.** It writes only the status, the events and the finalizers of the
  Binding objects; every plan, apply and heal goes with the token of the Binding. A stack Binding without one is
  `Degraded`, a workbook stack without one blocks the run; neither is applied with the operator's identity.
- **A repository on the operator's node** (a `file://` URL or a local path) is refused unless the operator runs
  with `-allow-file-urls`: with it, every author of a Binding may read the Git repositories of the node.
- **Workbook Bindings are only in the workbook namespace** (`norca-system` by default).
- `@file` and `!env:` values are refused; use `!enc:` with `key_secret`, or `values_secret`.

## Secrets in the configuration

- **The plan's secrets** (`auth_secret`, `ssh_private_key`, `secret_key`, a notification `url`) are `!enc:`
  values decrypted with the master key of the plan, or `!file:` files relative to the plan. A value that can't
  be decrypted is an error, and a master key that is named but can't be used stops the command. Generated forms
  are refused in them: `apply` makes generated values for the `values` of a binding only
  ([generated values](/docs/gitops/stack-bindings#generated-values)).
- **The startup configuration of a workbook** lives **outside the workbook**, so that a commit can never widen what the
  program may do: its tokens, its limits, which environment variables and files the value forms may read.
  `workbook init` writes it with mode `0600`; a configuration inside the workbook, or one that others may read, is
  warned about.
- **The workbook's own key** (`values.key_file`) encrypts the `!enc:` values of the workbook. It is never the master key
  of the node plan: a value encrypted for the plan does not decrypt in the workbook. `workbook rekey` rotates it.
- **Value forms reach only what the operator allowed**: `@path` only below `values.dir`, `!env:` only names
  `values.env` allows, and never the program's own credentials (`NORCA_TOKEN`, `NORCA_WORKBOOK_API_TOKEN`,
  `NORCA_GITOPS_API_TOKEN`, `NORCA_DEPLOYER_SECRET_KEY`, `CONSUL_HTTP_TOKEN`, `VAULT_TOKEN`).
- `workbook import --kind variable` writes Variables in plain text: move the secret ones into `secrets/` before the
  workbook goes into Git.

## What never appears in a log

- **Resolved secret values** of a workbook travel only in the values of the request, as sensitive variables. They
  are never written to the files of a stack, and they are removed from the plans, the outputs and the errors the
  servers answer (`<redacted>`). A saved plan holds no secret value.
- **The log, the status and the notifications of the daemon** replace secrets whole: the value after a word
  such as `token`, `password`, `secret` or `key` and `:` or `=` (quoted values to their quote), `bearer <value>`,
  the value of a JSON key such as `"token":"..."` (the JSON stays JSON), the secret headers of the providers
  (`X-Gitlab-Token`, `PRIVATE-TOKEN`, `X-Hub-Signature-256`, `X-Gitea-Signature`, `X-Forgejo-Signature`), the
  value of an `Authorization` header of the Basic, Bearer or token scheme (the scheme stays), and the user part
  of URLs (`https://[REDACTED]@host`). Ordinary messages such as `ACL token not found` stay as they are.
- **The repository URL** is recorded in the operation without credentials, and `gitops status` shows it
  sanitized.
- **The URL of a notification** is never logged: a delivery that failed is logged with the name of the
  notification.
- **Sensitive outputs** of a stack are left out of the log and the binding status.

## A checklist

- [ ] Every binding that applies, or that a webhook or the poll runs, has a `verify` block, and the keys are of
      people or jobs that may change the cluster; a binding without one runs only on servers that evaluate
      stacks in a process of their own, and lets everyone who can push apply.
- [ ] The first daemon or watcher runs `plan-only` with a read token.
- [ ] Each binding has its own token; workbook namespaces have scoped tokens; the management token is only for
      `workbook-cluster`.
- [ ] Webhook secrets, Git tokens and notification URLs are `!enc:` or `!file:`.
- [ ] The API has a token, and TLS when reached over a network.
- [ ] The startup configuration is outside the workbook, mode `0600`, and `values.env` names only what the workbook needs.
- [ ] `limits` cap what a run may do: `kinds`, `prune = false` until the plans are trusted, `max_changes`.
- [ ] A watcher outside the cluster exists as the break-glass path.
