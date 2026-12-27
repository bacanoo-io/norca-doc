---
title: "Licence and attribution"
weight: 9
status: "Accepted direction"
origin: "norca/docs/licensing.md"
---

**Status:** Accepted direction · 2026-10-24 · Related documents: [development plan](/docs/design/development-plan) and the other design documents

This page records under which license each part of the project falls, where the starting code comes from, which dependencies are allowed, and what must be observed in the public repository, in binary releases and in contributions. It is not legal advice; before the first public release it is worth having it reviewed by a lawyer experienced in open source licenses.

## Principle

**Wherever possible, everything is MPL 2.0.** This applies to the Nomad fork (modified and new files alike), the Nomad Pack fork while it was in the tree, the standalone components (for example the controller SDK in `norca/controller`) and the documentation. The only exceptions are files taken from third parties, unchanged or modified: these keep their original license.

**There is no separate control plane.** Every feature is built into the fork, according to the design documents.

## Starting code

| Component | Version | Commit | License | Note |
| --- | --- | --- | --- | --- |
| HashiCorp Nomad | v1.6.5 (2023-12-13) | `a7cfff372cd52b02232a02bd3ffb5e5d35f88a0f` | MPL 2.0 | The last MPL release; everything from v1.6.6 on is BSL 1.1 |
| HashiCorp Nomad Autoscaler | v0.6.0 (2026-09-28) | `a24707db8f2abd3ee74ce0cb5cc0d2b699d2cace` | MPL 2.0 | There was no license change; its code goes into the `norca/autoscaler` package of the Nomad fork |
| HashiCorp Nomad Pack | v0.4.2 (2026-03-13) | `cd4d2a41c22adba1350b8d5da63252f2dde33262` | MPL 2.0 | Upstream, its test helper (`internal/cli/testhelper`) pulls in the BSL main Nomad module; in the fork it lived in `norca/pack/` inside the Nomad module and used the fork's own packages; it was removed from the tree in November 2026, when Rigger replaced the pack manager, and its history remains in the repository |
| HashiCorp nomad-driver-exec2 | v0.1.1 (2025-10-23) | `806e1aa12b9549addd9babbf17400e953acd3c3e` | MPL 2.0 | The `exec2` task driver in `norca/drivers/exec2/`, built into the agent on Linux. Its files keep their HashiCorp copyright and MPL 2.0 headers; the Norca packages it needs from the post-1.6.5 Nomad API were written for Norca from the requirements of the driver, not taken from any BSL release |
| uBixVault | v1.5.0 (2026-09-30) | `817554750c2ccd2dd9a8ac072615630ade05b025` | BSD-3-Clause | The core of the built-in secret store ([secrets-plan.md](/docs/design/secrets-plan)); copied (in one commit, without its upstream history) into `norca/secretstore/ubix/`, where `norca/tools/ubixsync` removes the parts Norca does not use, rewrites the import paths to the Nomad module and generates the facades of its internal packages. Its files keep the BSD-3-Clause license (`REUSE.toml`, `THIRD_PARTY_NOTICES.md`) |
| tstorage, with parts of go-tsz | tstorage v0.3.6 | tag `v0.3.6` | Apache-2.0 AND BSD-2-Clause | The time-series store of the metrics store, a source copy (without history) in `norca/internal/tstorage/` (Apache 2.0, `LICENSE`, `NOTICE.txt`); its `bstream.go` and `encoding.go` carry a modified part of [go-tsz](https://github.com/dgryski/go-tsz) by Damian Gryski under the BSD-2-Clause license (`LICENSE-go-tsz`) |

**Why v1.6.5 is MPL 2.0.** HashiCorp announced its license change on 2023-08-10, but the release/1.6.x branch stayed under MPL 2.0 until 2024-01-02: the commit that changed its `LICENSE` file was merged after v1.6.5 was tagged. v1.6.5 (2023-12-13) is the last Nomad release tagged with an MPL 2.0 `LICENSE`.

| Fact | Value |
| --- | --- |
| The [v1.6.5](https://github.com/hashicorp/nomad/tree/v1.6.5) tag | `a7cfff372cd52b02232a02bd3ffb5e5d35f88a0f`, 2023-12-13; the root `LICENSE` is MPL 2.0 |
| The commit that changed the license of release/1.6.x | [`7a2f26e2f8af9b6220b716752a8814ca30f01878`](https://github.com/hashicorp/nomad/commit/7a2f26e2f8af9b6220b716752a8814ca30f01878), author date 2023-12-13 |
| The pull request that merged it | [#19287](https://github.com/hashicorp/nomad/pull/19287), "[DO NOT MERGE UNTIL EOY] EOY license fixes 1.6.x", merged 2024-01-02 |
| Its relation to the tag | Not an ancestor of v1.6.5 |
| The first tag released with a BSL `LICENSE` | v1.6.6, 2024-01-15 |
| Files with a `BUSL-1.1` header in the MPL tags | v1.6.2: 3, v1.6.3: 41, v1.6.4 and v1.6.5: 45; no BSL license text or parameters in those trees |
| Header changes from v1.6.5 to v1.6.6 | 1562 files from MPL 2.0 to BUSL-1.1; 1526 of them identical apart from the SPDX line |

The facts of this table are from the git history of [hashicorp/nomad](https://github.com/hashicorp/nomad), as found by the licence review of this project on 2026-11-13. The Norca tooling does not fetch releases after v1.6.5, so it checks only the first rows and that the license commit is not part of the Norca history ([compliance audit](#compliance-audit)). HashiCorp's own account is its [licensing FAQ](https://www.hashicorp.com/license-faq): question 7 lists the final MPL 2.0 release of each product, for Nomad 1.6.5 (as the [Licenseware catalogue](https://wiki.licenseware.io/catalog/rules/hashicorp-final-mpl-2-0-release-per-product/) records the answer: "Terraform 1.5.7, Packer 1.9.5, Vault 1.14.8, Boundary 0.13.1, Consul 1.16.4, Nomad 1.6.5, Waypoint 0.11.4 and Vagrant 2.3.7"; later releases are BSL 1.1), and question 11 is about fixes backported to MPL 2.0 releases.

As an extra precaution Nomad v1.6.5 goes into the repository together with the upstream git history only up to `8495495ba` (2023-08-09), the last release/1.6.x commit before the announcement. The changes of the later 1.6.x commits up to v1.6.5 are part of the import commit, without the 45 BUSL-marked files (see below); no upstream commit dated after the announcement is part of the history, and no commit of the published history contains a BUSL-1.1 file. Nomad Pack likewise, with its history; it was imported into `nomad-pack/` and later moved into `norca/pack/`, where it is part of the Nomad Go module and runs as the `norca pack` subcommand (`git log --follow` keeps the history).

**Consul is not part of the repository.** The Consul-compatible layer implements the documented behavior of Consul's public API and contains no Consul code. The conformance tests use the `github.com/hashicorp/consul/api` client (MPL 2.0).

**Using the official Consul.** If an installation needs a full Consul (for example for a service mesh), the user installs the official HashiCorp release under its own license terms (BSL 1.1). The project does not distribute, include or modify Consul: the fork connects to it only through the MPL-licensed `consul/api` client and the documented HTTP API, and any Consul package of the package manager refers only to the official image or download. The MPL version v1.16.4 of Consul is included only as a reference (for example as a model for the `raft-wal` integration); it is not recommended for a production service mesh because of its unpatched security issues (see [consul-independence-plan.md](/docs/design/consul-independence-plan), phase 6).

## What must not enter the repository

- Code, diffs or code snippets from the versions released by HashiCorp under BSL 1.1: Nomad v1.6.6 and later, Consul v1.16.5 and later (everything from v1.17.0), and the BSL versions of any other HashiCorp product.
- Non-public code or internal documentation of HashiCorp's Enterprise products.
- The upstream `github.com/hashicorp/nomad` module in any version, or an upstream version of `github.com/hashicorp/nomad/api`, in any `go.mod` file, not even as a test dependency. Norca's own modules are `github.com/bacanoo-io/norca/norca[/api|/controller|/tools]`; consul-template, which imports the API module by its upstream path, gets the stand-in `norca/compat/upstreamapi` (aliases of the Norca API types) through a `replace` directive.

**Independent fix from the public issue (BSL fixes):** if a fix already exists in HashiCorp's BSL releases, the analyst hands it over as a description of the problem, based on the public issue and the CHANGELOG; the developer writes their own solution without looking at the BSL diff. The pull request must state which public issue it is based on.

<!-- REUSE-IgnoreStart -->

**BUSL-marked files inside v1.6.5:** 45 files of the Nomad v1.6.5 tag carried an `SPDX-License-Identifier: BUSL-1.1` header. They entered the 1.6.x release branch through backports between 2023-08 and 2023-12 and never existed under MPL 2.0 (the ACL roles/tokens UI, `helper/backoff.go`, two test doubles, a few tests and the rescheduling e2e suite). They were left out of the import (the import commit lists them) and reimplemented independently, from interfaces, on 2026-10-24: the analyst wrote functional specifications from exported signatures, MPL call sites, the public API and public changelog/PR titles only, without reading the files; the developers worked in worktrees without the files and were forbidden to read them or the commits that introduced them. The rescheduling e2e suite was restored from its earlier, MPL-licensed upstream version instead. `reuse lint` must not report `BUSL-1.1` anywhere.

<!-- REUSE-IgnoreEnd -->

**Licenses becoming free:** four years after their release, the BSL versions move to MPL 2.0 (Nomad v1.6.6: 2028-01-15, Nomad v1.6.10: 2028-04-16, Nomad v1.7.0: 2027-12-07, Consul v1.17.0: 2027-11-03). After that, the code of the given version can be freely adopted; until then it cannot.

**Enterprise-only features: multiregion deployments.** Nomad v1.6.5 contains the public side of multiregion jobs: the `multiregion` block of the jobspec, the `Multiregion`, `MultiregionStrategy` and `MultiregionRegion` structures with their plan diff, the HTTP API, the CLI commands and the region forwarding of the RPC layer. The behaviour itself was Enterprise only and was never published. In its place the MPL tree has stubs, built with the `!ent` tag, that do nothing or return an error (`job_endpoint_oss.go`, `structs/structs_oss.go`, `deploymentwatcher/multiregion_oss.go`). Norca replaced these stubs with its own implementation: registration in every region, the rollout across regions with `max_parallel` and `on_failure`, multiregion pack releases and the region timeline of the UI. The files, their headers and what the similarity audit covers are listed in the [Multiregion deployments](https://github.com/bacanoo-io/norca/blob/main/CLEAN_ROOM.md#multiregion-deployments) section of `CLEAN_ROOM.md` in the Norca repository. **Removed on 2026-12-04:** Norca no longer has multi-region jobs: a job runs in one region. These files, their tests, and the multi-region parts of the CLI, the API, Rigger, the autoscaler and the UI were deleted; the section of `CLEAN_ROOM.md` stays as the record of what was written and audited.

**Enterprise-only features: server roles, standby servers and observers.** Nomad v1.6.5 contains only the public side of non-voting servers: the `non_voting_server` agent option, the `nonvoter` Serf tag, the bootstrap that counts voters only, and the `!ent` stubs of `nomad/autopilot_oss.go`, which return autopilot's default promoter. Non-voting servers, redundancy zones and the enterprise autopilot were Enterprise only and were never published. Norca designed server roles (`voter`, `standby`, `observer`), the standby failover of autopilot, backups taken by observers and the job checks on the receiving server from its own requirements, on the MPL code of Raft and `raft-autopilot` (2026-11-11, four phases). The sources, the commits, the files and what the similarity audit covers are on [Independent development under source rules](/docs/clean-room/development) and in the [Server roles and standby servers](https://github.com/bacanoo-io/norca/blob/main/CLEAN_ROOM.md#server-roles-and-standby-servers) section of `CLEAN_ROOM.md`.

## File-level license marking

The repository follows the REUSE specification (reuse.software). The license texts are in the `LICENSES/` directory, every file gets an SPDX header, or `REUSE.toml` describes its license. `reuse lint` runs in CI and fails the build on incorrect marking.

**Headers:**

<!-- REUSE-IgnoreStart -->

| File | Header |
| --- | --- |
| An original HashiCorp file, unmodified | Unchanged (`Copyright (c) HashiCorp, Inc.`, `SPDX-License-Identifier: MPL-2.0`) |
| An original HashiCorp file, modified | The original lines stay; right after the copyright line comes `Modifications Copyright (c) <year> Norca contributors` (files modified earlier may carry `SPDX-FileCopyrightText: <year> Norca contributors` instead) |
| New file | `SPDX-FileCopyrightText: <year> Norca contributors` and `SPDX-License-Identifier: MPL-2.0` |
| File taken from a third party (for example Kubernetes, Apache 2.0) | The original header unchanged; if modified, a prominent comment about the modification (mandatory under section 4.b of Apache 2.0) |
| Documentation (the [norca-doc](https://github.com/bacanoo-io/norca-doc) repository) | MPL 2.0, given in its `REUSE.toml`; pages adapted from the Nomad v1.6.5 documentation keep the HashiCorp copyright notice (see [below](#this-documentation)) |
| UI mockup (`static/design/mockups/` of the documentation repository) | Own part: MPL 2.0; the embedded Tabler CSS and Tabler icons: MIT, marked in the file |

<!-- REUSE-IgnoreEnd -->

We do not mix licenses within one file: code from a third party goes into a separate file, with its own license.

## Dependencies

**Allowed licenses** in the compiled binaries and in the UI bundle: MPL-2.0, Apache-2.0, MIT, BSD-2-Clause, BSD-3-Clause, ISC, and the Go and Go standard library license (BSD-3-Clause). The npm packages of the UI may also be under 0BSD, CC0-1.0 or MIT-0, which ask for no attribution.

**UI exceptions** (decisions of 2026-10-25): the UI may contain `caniuse-lite` (CC-BY-4.0) and `jsonify` (public domain): build-time dependencies of the Ember tooling (Babel/browserslist and json-stable-stringify 1.0) that the Ember addons declare as production dependencies, not part of the UI bundle. Since 2026-12-27 also `glob` 7.2.0: its code is under the ISC license, and the CC-BY-SA-4.0 in its license file covers the logo of the project only, which is not in the package. The exceptions are recorded in `norca/tools/thirdparty/overrides.go` and in the `ui-licenses` CI job.

**Prohibited:**

| License or package | Reason |
| --- | --- |
| BUSL-1.1 (every HashiCorp BSL module) | Not open source, with distribution restrictions |
| SSPL, Elastic License, Commons Clause and similar | Not open source |
| ApexCharts (`apexcharts`) | Dual license: the community license prohibits embedding in a product used by others |
| GPL and AGPL in the compiled binary | It would change the distribution terms of the entire binary |

**Checking:** in CI, `go-licenses` runs on every Go module, and an npm license checker runs for the UI, against the allowed list; the build fails on a prohibited or unknown license. A new dependency can only be added if its license is on the allowed list; an exception requires a decision, with an update of this page.

**NATS:** the license of NATS was disputed in 2025 (a planned switch to BSL); the project stayed in the CNCF under Apache 2.0. Verified on 2026-10-24 for the versions in `nomad/go.mod`: `nats.go` v1.54.0, `nkeys` v0.4.16, `nuid` v1.0.1 and `nats-server/v2` v2.15.0 (embedded in the servers as the system bus, with `jwt/v2` v2.8.2) each ship the unmodified Apache License 2.0 text, their Go files carry Apache 2.0 headers, and none contains a BUSL or other non-open-source marking. A NATS version bump must repeat this check.

**Supply chain:** a new dependency version is only accepted if it was released at least two weeks ago.

## Distribution: source, binaries, container images

- **Source:** the public GitHub repository satisfies the source-access condition of the MPL.
- **Binaries** (MPL 3.2): the description of every release links the exact source tag and states that the code is available under MPL 2.0. The `LICENSE`, the `NOTICE` and `THIRD_PARTY_NOTICES.md` (with the NOTICE contents of the Apache 2.0 licensed dependencies, as required by section 4.d) accompany the binary.
- **Container images:** the same files in the image (for example `/usr/share/doc/norca/`), and the `org.opencontainers.image.source`, `org.opencontainers.image.revision` and `org.opencontainers.image.licenses` labels.
- **SBOM:** a CycloneDX or SPDX format software bill of materials per release, for the binaries and the images.

**Implementation:** `norca/tools/thirdparty` generates `THIRD_PARTY_NOTICES.md` (`make notices` in `nomad/`) from the Go modules linked into `norca` on every release platform and from the production npm dependencies of the UI, and writes a CycloneDX SBOM per binary from its Go build information (`make sbom`). It fails on a license outside the allowed list, and checks every license file of a package, not only the license that the package declares; decisions about individual components (dual licenses, unusual license files) are recorded with their reasons in `norca/tools/thirdparty/overrides.go`, and a decision marked as pending legal review blocks the release. The compliance workflow checks that the committed file is current. `.github/workflows/release.yml` (tag `v*`) builds the archives with `LICENSE`, `NOTICE` and `THIRD_PARTY_NOTICES.md`, the SBOMs and checksums, the container image (files in `/usr/share/doc/norca/`, OCI labels, SBOM and provenance attestations), and a draft release whose notes link the source tag and state the MPL 2.0 terms.

## Trademarks and branding

- The names "Nomad", "Consul", "HashiCorp" and "IBM" and their logos are trademarks of their owners. The name of the project, the name of the binary and the branding do not contain them.
- The README may describe the origin factually: "an independent fork, based on the MPL 2.0 licensed source code of HashiCorp Nomad v1.6.5; not a product of HashiCorp or IBM, and not affiliated with them".
- The HashiCorp logos, the HashiCorp Design System and the HashiCorp icon set are removed from the UI during the Tabler migration.
- We do not use HashiCorp product names (for example "Sentinel", "Enterprise") in feature names, and we do not claim that a feature is "the free version of an Enterprise feature".
- The name of the binary is not `nomad`; at most a compatibility alias remains, which documentedly redirects. The binary is `norca`; a copy or symlink named `nomad` behaves identically (documented in the README), but none is shipped or installed by default.

## Separating plans from implementation

- The design documents are in the [Design](/docs/design) section of this documentation (until 2026-10-27 in the `docs/design/` directory of the Norca repository), each beginning with a status marker: *Plan*, *In progress* or *Implemented*.
- The feature status table of the README marks only features that actually work as available.
- The data in the mockup is fictional, which the mockup itself indicates.
- Only an existing component gets a directory; there are no empty, pre-licensed directories.

## Contributions

- **DCO** (Developer Certificate of Origin): a `Signed-off-by:` line in every commit (`git commit -s`), checked by CI.
- The license of a contribution is the license of the file concerned (MPL 2.0 for a new file).
- The pull request template asks: does it contain code from a third party (if so, from where and under which license), and is it based on a BSL fix (if so, was it written from the public issue, without the BSL code).

## Repository structure

```
norca/
├── LICENSES/                 # MPL-2.0.txt (+ the license texts needed for third-party files, e.g. MIT.txt, BSD-3-Clause.txt)
├── REUSE.toml
├── README.md
├── NOTICE
├── THIRD_PARTY_NOTICES.md    # generated
├── CONTRIBUTING.md
├── norca/                    # Nomad v1.6.5 fork, with history (main Go module)
│   ├── api/                  # API client (separate Go module)
│   ├── controller/           # controller SDK and sample operators (separate Go module, uses only api/)
│   └── secretstore/ubix/     # uBixVault v1.5.0 (BSD-3-Clause), source copy; core of the built-in secret store
└── .github/
    ├── pull_request_template.md
    └── workflows/            # reuse lint, license check, DCO, generated code, tests, release
```

## Pre-publication checklist

Checked on 2026-10-25 (branch `chore/prepublish-audit`); each item notes how it was verified. Paths and modules are named as they were then: `nomad/` was renamed `norca/` on 2026-11-02, and the `natsbridge` module was removed on 2026-10-31.

- [x] `nomad/` imported from the v1.6.5 tag, with history up to the last commit before the license change; its LICENSE file is MPL 2.0 — the upstream commit `8495495b` (2023-08-09) is an ancestor of `main` (`git merge-base --is-ancestor`) and no upstream commit after 2023-08-10 is, the `nomad/` tree of the import merge `4af32f07` equals the tag's tree without the 45 BUSL-marked files, `norca/LICENSE` is byte-identical to the tag's MPL 2.0 LICENSE, and no tracked file carries a `BUSL-1.1` header or Business Source License text (`THIRD_PARTY_NOTICES.md` contains none; the remaining mentions are documentation, the license classifier and the notices of the consul pack about the official Consul, in its test copy `norca/pack/internal/cli/testdata/packs/consul`; the pack itself moved to the [Norca pack registry](https://github.com/bacanoo-io/norca-registry) on 2026-10-26)
- [x] Nomad Pack imported from the v0.4.2 tag (later `norca/pack/`, removed in November 2026); the test helper switched to the fork's build, no BSL module in the `go.mod` files — `cd4d2a41` is an ancestor and the tree of the import merge `68723a71` equals the tag's tree; `internal/cli/testhelper` imports the fork's `command/agent` from the same module; in the nomad, api, controller, natsbridge and tools modules `go list -m all` lists `github.com/hashicorp/nomad[/...]` only as the main module or as a local `replace`, and no `go.sum` has an entry for them
- [x] Binary and CLI named `norca` (CLI text, build outputs, container image, `NORCA_*` CLI environment variables); `nomad` remains only as a documented, not shipped compatibility alias
- [x] Neutral project name; trademark notice in the README and the NOTICE; HashiCorp logos and branding removed outside the UI — name, README and NOTICE notices done; the HashiCorp logos were removed from the OIDC login page, the upstream `nomad/README.md` and the website assets; `norca/website` kept only `content/`, the MPL 2.0 documentation text of v1.6.5, as a reference (removed on 2026-11-27, once every relevant page was in this documentation) (the website scaffolding and its `LICENSE.md`, which called the design proprietary to HashiCorp, were removed; branch `chore/upstream-branding`); the CLI help, log and error texts and the `job init` templates no longer link the Nomad or HashiCorp developer websites, and the HTTP User-Agent is `Norca/<version> (<go version>)`; the inert upstream infrastructure (`nomad/.github`, `CODEOWNERS`, `.release`, `.copywrite.hcl`) was deleted. The UI branding is handled by the UI rebuild (UI phase 4 of [ui-plan.md](/docs/design/ui-plan)); technical names (`NORCA_*` variables, `X-Nomad-Token`, module paths, metric names) stay by design
- [x] The original copyright and SPDX headers are intact; `reuse lint` is clean — reuse 5.0.2: compliant with REUSE 3.3, licenses MIT and MPL-2.0 only; for every file of the two upstream tags still present, the copyright and SPDX lines are unchanged, except the 43 BUSL-1.1 files reimplemented independently at the same paths, which carry Norca headers
- [x] License check in CI: no prohibited license, no ApexCharts — the commands of every job of `.github/workflows/compliance.yml` were replayed locally: `go-licenses` v1.6.0 passes for the nomad, api, controller and tools modules, the UI license checker passes on the production dependencies, `make check-notices` passes, and no lock or package file names `apexcharts`
- [x] THIRD_PARTY_NOTICES generated, and included in the binaries and the container images (release archives and image via `release.yml`; no decision in `norca/tools/thirdparty/overrides.go` is pending: the UI exceptions are recorded as `Exception` overrides, and the `-strict` check of the release passes)
- [x] In the release process: source tag link, MPL notice, OCI labels, SBOM
- [x] CONTRIBUTING.md, pull request template, DCO check — the three agree on sign-off, headers, the BSL rule and the rule of independent fixes, third-party code and dependencies; the `dco` job's command finds no unsigned commit on `main` after the repository skeleton; CONTRIBUTING.md lists the checks CI actually runs, including the test workflow (`.github/workflows/test.yml`)
- [x] The design documents have a status marker, the README has a feature status table — every design document starts with a status line updated on 2026-10-25, and the README table matches the merged branches

## Compliance audit

The licence claims of this page can be checked on any clone of the [Norca repository](https://github.com/bacanoo-io/norca) with one script, without trusting this page:

```shell
git clone https://github.com/bacanoo-io/norca.git
cd norca
norca/scripts/compliance-audit.sh
```

The script needs git, bash and (for the last check) Go. It fetches the upstream Nomad v1.6.5 tag into `refs/audit/nomad-v1.6.5` to compare the import against it; only the release/1.6.x commits after the history boundary are downloaded, because the earlier ones are already in the clone. Those objects include the 45 BUSL-1.1 files of the tag, of which the script reads only the license headers; remove the ref afterwards with `git update-ref -d refs/audit/nomad-v1.6.5`. A ref that already holds the tag can be given as the first argument instead.

<!-- REUSE-IgnoreStart -->

| Check | What it verifies |
| --- | --- |
| History boundary | The `nomad` import commit has the upstream parent `8495495badaa` (release/1.6.x, 2023-08-09); no upstream Nomad commit in the history has an author or commit date of 2023-08-10 or later; the v1.6.5 tag commit is not part of the history, and neither is the commit that changed the license of release/1.6.x (`7a2f26e`) |
| Import tree | The `nomad/` tree of the import commit is the v1.6.5 tree with deletions only, and every deleted file carries `SPDX-License-Identifier: BUSL-1.1` in the tag |
| BUSL-1.1 | No upstream commit in the history (Nomad, Nomad Pack, uBixVault) adds a BUSL-1.1 header, and no file at `HEAD` carries one; Norca's own commits mention BUSL only in documentation, notices and the license tooling |
| Headers | Every file under `norca/` that differs from Nomad v1.6.5 and has a HashiCorp or IBM copyright line also has a Norca copyright line (`Modifications Copyright` or `SPDX-FileCopyrightText`), and no modified file has lost its upstream copyright line |
| Go modules | In the `nomad`, `api`, `controller` and `tools` modules `go list -m all` lists no `github.com/hashicorp/nomad` module; the Norca modules and the upstream API stand-in (`norca/compat/upstreamapi`) are local `replace` directives |

<!-- REUSE-IgnoreEnd -->

Result on 2026-11-11 (`main` at `f194f1920`): every check passes; 45 BUSL-1.1 files left out of the import, 3966 modified upstream files, each with a Norca copyright line.

The other license checks run in CI (`.github/workflows/compliance.yml`) and can be run locally as well: `reuse lint` at the repository root (REUSE marking), `make check-notices` in `norca/` (third-party notices and allowed licenses), and `go-licenses check ./...` in each Go module. The `snippet-scan` job checks the files added or modified by each push and pull request with [SCANOSS](https://www.scanoss.com) against its open source knowledge base (only file fingerprints are sent) and fails on a file or snippet match under a GPL, AGPL, LGPL, SSPL, EUPL, OSL or CC-BY-SA license; locally: `pip install scanoss`, `scanoss-py scan -o results.json <directory>`.

## This documentation

The documentation is published from the separate repository
[bacanoo-io/norca-doc](https://github.com/bacanoo-io/norca-doc), under the MPL 2.0. It moved there from
the `docs/` directory of the Norca repository on 2026-10-27.

Many reference pages (concepts, job specification, agent configuration, commands, HTTP API, runtime,
drivers, networking, integrations, plugins, upgrades, the autoscaler reference) are adapted from the
documentation text of HashiCorp Nomad v1.6.5 (`website/content/` of the v1.6.5 tag, MPL 2.0, Copyright (c)
HashiCorp, Inc.). The Norca repository kept that text as a reference at `norca/website/content/` until
2026-11-27, when it was removed because every relevant page is in this documentation; it remains in the
history of the repository. As MPL 2.0 section 3.1 requires for the source form:

- each adapted page names its upstream file in the `upstream.path` key of its front matter, and the site
  shows the copyright and licence notice at the bottom of the page;
- the `NOTICE` file of the documentation repository lists every adapted page with its upstream file;
- the changes (product names, commands, links, removed Enterprise-only and HashiCorp-specific content,
  redrawn diagrams, Norca additions) can be seen by comparing a page with its upstream file in
  `website/content/` of the v1.6.5 tag (commit `a7cfff372cd52b02232a02bd3ffb5e5d35f88a0f`, the ref the
  [compliance audit](#compliance-audit) fetches).

Nothing in this documentation is taken from Nomad v1.6.6 or later, from Consul v1.16.5 or later, or from
the current HashiCorp websites. The site uses no HashiCorp logos, branding or design: it is built with
Hugo (Apache-2.0) and the Hextra theme (MIT).
