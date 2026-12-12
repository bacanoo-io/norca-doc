<!--
SPDX-FileCopyrightText: 2026 Norca contributors
SPDX-License-Identifier: MPL-2.0
-->

# Norca documentation

The documentation website of [Norca](https://github.com/bacanoo-io/norca), an independent, open source
workload scheduler and orchestrator built on the MPL 2.0 source code of HashiCorp Nomad v1.6.5.
Norca is not a product of HashiCorp or IBM and is not affiliated with them.

The site is built with [Hugo](https://gohugo.io) (extended edition, Apache-2.0) and the
[Hextra](https://github.com/imfing/hextra) theme (MIT), pulled in as a Hugo module.

| Tool | Version |
| --- | --- |
| Hugo extended | v0.167.0 (minimum v0.146.0, required by Hextra) |
| Hextra | v0.13.0 (`go.mod`) |
| Go (for Hugo modules) | 1.22 or newer |

## Building

```shell
hugo mod get                 # downloads the Hextra module pinned in go.mod
hugo server                  # local preview on http://localhost:1313/norca-doc/
hugo --minify                # static site in public/
python3 scripts/check-links.py public   # broken internal links and forbidden HashiCorp links
```

The `baseURL` in [`hugo.yaml`](hugo.yaml) (`https://bacanoo-io.github.io/norca-doc/`) is the address of
local builds. The [Build workflow](.github/workflows/build.yml) builds the site and checks the links on
every push and pull request, and on a push to `main` deploys it to GitHub Pages with the address of the
Pages configuration (the repository's Pages source must be set to "GitHub Actions").

## Layout

| Path | Contents |
| --- | --- |
| `content/docs/introduction/` | What Norca is, compatibility, licence and trademarks |
| `content/docs/getting-started/` | Installation, development agent, the deployment examples |
| `content/docs/features/` | One section per Norca feature: what and why, examples, configuration, diagrams |
| `content/docs/concepts/`, `job-specification/`, `configuration/`, `commands/`, `api/`, ... | Reference, adapted from the Nomad v1.6.5 documentation and extended with the Norca additions |
| `content/docs/operations/` | Backups, seal and unseal, upgrades, monitoring |
| `content/docs/design/` | The design documents of the Norca features (moved from the Norca repository's `docs/`) |
| `content/docs/deployer/` | Norca Deployer, generated from the norca-deployer repository (see below) |
| `content/docs/gitops/` | GitOps and the platform workbook of the deployer, written by hand |
| `layouts/` | Small overrides of the theme (attribution footer) |

Diagrams are written in Mermaid (fenced `mermaid` code blocks), which Hextra renders in the browser.

## Deployer documentation

`content/docs/deployer/` is generated from the
[norca-deployer](https://github.com/bacanoo-io/norca-deployer) repository (`README.md`, `doc/*.md`,
`examples/nodes/`) by [`scripts/sync-deployer-docs.py`](scripts/sync-deployer-docs.py). The deployer's
files are the only source: a sync overwrites the directory, so do not edit those pages here; change
the deployer's Markdown and sync again. The GitOps section (`content/docs/gitops/`) is written by hand
from the deployer's `doc/gitops.md` and `doc/workbook*.md` and is not generated.

```shell
python3 scripts/sync-deployer-docs.py ../norca-deployer          # write content/docs/deployer
python3 scripts/sync-deployer-docs.py --check ../norca-deployer  # exit 1 and list the files that differ
```

The sync adds the front matter, moves the H1 into it, rewrites the links to the paths of this site, and
generates the section index (cards) and the example pages (tabs). The deployer's Markdown stays
GitHub-flavoured Markdown; what the site shows differently is written with markers there:

| In the deployer | On this site |
| --- | --- |
| `<!-- description: text -->` right after the H1 | The `description` of the front matter (otherwise the first sentence) |
| `<!-- steps -->` and `<!-- /steps -->` around an ordered list of `1. **Title.** text` items | A `{{% steps %}}` block with a `### Title` per item |
| GitHub alerts (`> [!NOTE]`, `[!TIP]`, `[!IMPORTANT]`, `[!WARNING]`, `[!CAUTION]`) | Unchanged: Hextra renders them as callouts |

The [Deployer docs workflow](.github/workflows/deployer-docs.yml) runs the check every day against the
`main` branch of norca-deployer, on a manual run, and on changes to `content/docs/deployer/` or the
script. A failure means: run the sync and commit the result.

## Licence and attribution

The documentation is licensed under the [Mozilla Public License 2.0](LICENSE). Many reference pages are
adapted from the documentation text of HashiCorp Nomad v1.6.5 (MPL 2.0, Copyright (c) HashiCorp, Inc.).
Each such page names its upstream source file in the `upstream.path` front matter key, and the site shows
the notice at the bottom of the page. See [NOTICE](NOTICE).

Only the MPL 2.0 licensed Nomad v1.6.5 text may be used. Never copy anything from Nomad v1.6.6 or later,
Consul v1.16.5 or later (BSL 1.1), or from the current HashiCorp websites, and do not use HashiCorp logos,
branding or design. Technical names inherited from the Nomad code base (`X-Nomad-Token`,
`provider = "nomad"`) stay as they are.

## Contributing

Every commit needs a DCO sign-off (`git commit -s`). Check the build (`hugo --minify --panicOnWarning`)
and the links (`python3 scripts/check-links.py public`) before sending a change.
