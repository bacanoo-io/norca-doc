# SPDX-FileCopyrightText: 2026 Norca contributors
# SPDX-License-Identifier: MPL-2.0
"""Embed the norca-deployer documentation into norca-doc (content/docs/deployer).

Usage: python3 scripts/sync-deployer-docs.py [norca-deployer checkout, default ../norca-deployer]

The pages are copied in full (not linked): front matter added, the H1 title
moved into the front matter, links between the deployer pages rewritten to
the norca-doc paths, and the example plans embedded with their content. The
originals stay in the norca-deployer repository; run this again after they
change.

doc/gitops.md and the platform tree pages (doc/tree*.md) are not copied: the
GitOps section (content/docs/gitops) is written by hand from them, and links
to them go to its pages (GITOPS_PAGE_OF). Update that section by hand when
they change.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, '..', 'norca-deployer')
DST = os.path.join(ROOT, 'content', 'docs', 'deployer')
BASE = '/docs/deployer'

# (source file in doc/, target page, weight, linkTitle)
PAGES = [
    ('getting-started.md', 'getting-started', 1, 'Getting started'),
    ('how-apply-works.md', 'how-apply-works', 2, 'How apply works'),
    ('configuration.md', 'configuration', 3, 'Configuration reference'),
    ('security.md', 'security', 4, 'Security'),
    ('host-packages-and-scripts.md', 'host-packages-and-scripts', 5, 'Host packages and scripts'),
    ('networking-and-tuning.md', 'networking-and-tuning', 6, 'Networking and tuning'),
    ('node-labels-and-pools.md', 'node-labels-and-pools', 7, 'Node labels and pools'),
    ('adding-and-removing-nodes.md', 'adding-and-removing-nodes', 8, 'Adding and removing nodes'),
    ('secrets-and-policies.md', 'secrets-and-policies', 9, 'Secrets and ACL policies'),
    ('rigger.md', 'rigger', 10, 'Rigger stacks'),
    # Weight 11 was the GitOps page: GitOps is a section of its own now.
    ('multi-datacenter.md', 'multi-datacenter', 12, 'Several datacenters'),
    ('multi-region.md', 'multi-region', 13, 'Multi-region'),
    ('windows.md', 'windows', 14, 'Windows nodes'),
    ('node-scaling-machines.md', 'node-scaling-machines', 15, 'Scaled machines'),
    ('supported-platforms.md', 'supported-platforms', 16, 'Supported systems'),
]
PAGE_OF = {src: slug for src, slug, _, _ in PAGES}
# The order of the cards on the index: the supported systems come right
# after the security page.
CARD_ORDER = ['getting-started', 'how-apply-works', 'configuration', 'security', 'supported-platforms',
              'host-packages-and-scripts', 'networking-and-tuning', 'node-labels-and-pools',
              'adding-and-removing-nodes', 'secrets-and-policies', 'rigger', 'multi-datacenter',
              'multi-region', 'windows', 'node-scaling-machines']
assert sorted(CARD_ORDER) == sorted(PAGE_OF.values()), 'one card per page'

# GitOps and the platform tree are the GitOps section of norca-doc
# (content/docs/gitops), written by hand there and not copied. Links of the
# deployer pages to them go to the pages of that section; an anchor that is
# not listed goes to the top of the page.
GITOPS_BASE = '/docs/gitops'
GITOPS_PAGE_OF = {
    'gitops.md': 'stack-bindings',
    'tree.md': 'platform-tree',
    'tree-watch.md': 'tree-watch',
    'tree-runbook.md': 'runbook',
}
GITOPS_ANCHORS = {
    ('gitops.md', 'a-published-stack'): 'stack-bindings#a-published-stack',
    ('gitops.md', 'policy'): 'stack-bindings#policy',
    ('gitops.md', 'notifications'): 'daemon#notifications',
    ('gitops.md', 'metrics'): 'daemon#metrics',
    ('gitops.md', 'gitops-daemon'): 'daemon',
    ('gitops.md', 'status-retries-and-pause'): 'status-and-lifecycle',
    ('gitops.md', 'signed-commits-and-tags'): 'security#signed-commits-and-tags',
    ('tree.md', 'a-tree-binding-of-the-gitops-daemon'): 'tree-watch#tree-bindings-of-the-gitops-daemon',
    ('tree.md', 'placement-and-proxies'): 'placement-and-proxies',
}

# Example plans: slug, title, description, files (label, path, language). The
# plans are in examples/nodes/ of the deployer; examples/platform/ describes a
# feature that is not built yet and is not published.
EXAMPLES = [
    ('single-node', 'Single node', 'One machine running the Norca server and client: TLS, gossip encryption, ACLs, host packages, a script.',
     [('YAML', 'examples/nodes/single-node.yaml', 'yaml'), ('HCL', 'examples/nodes/single-node.hcl', 'hcl')]),
    ('cluster', 'Cluster', 'Three servers, Linux clients with Docker, a Windows client; firewall, PKI and SPIFFE, node labels and pools, secrets, NATS for the applications, an ACL policy for event stream readers.',
     [('YAML', 'examples/nodes/cluster.yaml', 'yaml'), ('HCL', 'examples/nodes/cluster.hcl', 'hcl'),
      ('policies/events-reader.hcl', 'examples/nodes/policies/events-reader.hcl', 'hcl'),
      ('scripts/prepare-data-disk.sh', 'examples/nodes/scripts/prepare-data-disk.sh', 'bash')]),
    ('multi-datacenter', 'Several datacenters with NATS', 'One region over three datacenters: a server per datacenter, the event stream on the system bus with 3 replicas, a NATS cluster with one server per datacenter for the applications.',
     [('YAML', 'examples/nodes/multi-datacenter.yaml', 'yaml'), ('policies/events-reader.hcl', 'examples/nodes/policies/events-reader.hcl', 'hcl')]),
    ('local-dev', 'Local development node', 'Norca on the machine the deployer runs on, without SSH, on loopback only.',
     [('YAML', 'examples/nodes/local-dev.yaml', 'yaml')]),
    ('add-node', 'Adding a node', 'A client added to a running cluster: only the new node is installed.',
     [('YAML', 'examples/nodes/add-node.yaml', 'yaml')]),
    ('decommission-node', 'Removing nodes', 'Clients and servers taken out of a running cluster: drain, Raft removal, uninstall.',
     [('YAML', 'examples/nodes/decommission-node.yaml', 'yaml')]),
]
EXAMPLE_FILES = {}
for slug, _, _, files in EXAMPLES:
    for _, path, _ in files:
        EXAMPLE_FILES.setdefault(path.replace('examples/', '', 1), slug)

LINK_RE = re.compile(r'\]\(([^)\s]+)\)')


SITE = 'https://bacanoo-io.github.io/norca-doc/'


def rewrite_link(target):
    if target.startswith(SITE):
        # A page of this site: a link within it.
        return '/' + target[len(SITE):].rstrip('/')
    if re.match(r'^[a-z]+://', target) or target.startswith('#') or target.startswith('/'):
        return target
    path, _, anchor = target.partition('#')
    anchor = '#' + anchor if anchor else ''
    path = re.sub(r'^(\./|\.\./)+', '', path)
    path = re.sub(r'^doc/', '', path)
    if path in ('README.md', ''):
        return BASE + '/' + anchor
    if path in PAGE_OF:
        return BASE + '/' + PAGE_OF[path] + anchor
    if path in GITOPS_PAGE_OF:
        key = (path, anchor.lstrip('#'))
        if key in GITOPS_ANCHORS:
            return GITOPS_BASE + '/' + GITOPS_ANCHORS[key]
        return GITOPS_BASE + '/' + GITOPS_PAGE_OF[path]
    if path == 'examples' or path == 'examples/':
        return BASE + '/examples/' + anchor
    if path.startswith('examples/'):
        rel = path[len('examples/'):]
        if rel in EXAMPLE_FILES:
            return BASE + '/examples/' + EXAMPLE_FILES[rel] + anchor
        return BASE + '/examples/' + anchor
    if not path.endswith('.md'):
        # Source code (a package or a file of the repository): its page on GitHub.
        return 'https://github.com/bacanoo-io/norca-deployer/tree/main/' + path + anchor
    raise SystemExit('unmapped link: ' + target)


def rewrite_links(text):
    return LINK_RE.sub(lambda m: '](' + rewrite_link(m.group(1)) + ')', text)


def split_title(text):
    lines = text.split('\n')
    assert lines[0].startswith('# '), lines[0]
    return lines[0][2:].strip(), '\n'.join(lines[1:]).lstrip('\n')


def first_sentence(body):
    for para in body.split('\n\n'):
        p = para.strip()
        # A paragraph may start with inline code; a code block is skipped.
        if p and not p.startswith(('#', '|', '```', '-', '>', '{{', '!', '1.')):
            s = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', p.replace('\n', ' '))
            s = s.split('. ')[0].rstrip('.') + '.'
            return s.replace('"', "'")
    return ''


def front_matter(title, link_title, weight, origin, description):
    fm = ['---', f'title: "{title}"']
    if link_title and link_title != title:
        fm.append(f'linkTitle: "{link_title}"')
    if description:
        fm.append(f'description: "{description}"')
    fm.append(f'weight: {weight}')
    fm.append(f'origin: "{origin}"')
    fm.append('---')
    return '\n'.join(fm) + '\n\n'


def read(rel):
    with open(os.path.join(SRC, rel), encoding='utf-8') as f:
        return f.read().replace('\r\n', '\n')


def write(rel, text):
    path = os.path.join(DST, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def main():
    # Section index: the deployer README (features, build, commands, state),
    # then the overview of doc/README.md (architecture), then the page cards.
    readme_title, readme = split_title(read('README.md'))
    overview_title, overview = split_title(read('doc/README.md'))

    # From the README: everything up to the Documentation list (the cards
    # replace it). The Examples table is replaced by the examples section.
    readme = readme.split('\n## Documentation\n')[0].rstrip() + '\n'
    readme = re.sub(r'\n## Examples\n.*?(?=\n## )',
                    '\n## Examples\n\nComplete plans with a comment on every setting are in the '
                    '[examples](' + BASE + '/examples/) section, in YAML and HCL.\n',
                    readme, flags=re.S)
    arch = overview.split('\n## Architecture in one picture\n', 1)[1]

    cards = ['{{< cards >}}']
    # The icon of each card, in the order of CARD_ORDER.
    icons = ['play', 'refresh', 'adjustments', 'shield-check', 'server', 'cube', 'globe-alt', 'tag',
             'switch-horizontal', 'key', 'cube', 'server', 'globe', 'desktop-computer', 'cloud-upload']
    assert len(icons) == len(PAGES), 'one icon per page'
    descs = {}
    titles = {}
    for src, slug, weight, link_title in PAGES:
        t, b = split_title(read('doc/' + src))
        descs[slug] = first_sentence(b)
        titles[slug] = link_title
    for slug, icon in zip(CARD_ORDER, icons):
        cards.append(f'  {{{{< card link="{slug}" title="{titles[slug]}" icon="{icon}" >}}}}')
    cards.append('  {{< card link="examples" title="Examples" icon="document-text" >}}')
    # GitOps and the platform tree have a section of their own.
    cards.append('  {{< card link="' + GITOPS_BASE + '" title="GitOps and the platform tree" icon="code" >}}')
    cards.append('{{< /cards >}}')

    index = front_matter('Norca Deployer', 'Deployer', 9, 'norca-deployer/README.md',
                         'Install and maintain Norca clusters from a declarative plan: servers and clients over SSH, '
                         'rolling restarts, TLS and ACLs, packages, Rigger stacks and secrets.')
    index += rewrite_links(readme).rstrip() + '\n\n## Documentation\n\n' + '\n'.join(cards) + '\n\n'
    index += '## Architecture in one picture\n' + rewrite_links(arch)
    write('_index.md', index)

    for src, slug, weight, link_title in PAGES:
        title, body = split_title(read('doc/' + src))
        page = front_matter(title, link_title, weight, 'norca-deployer/doc/' + src, descs[slug])
        page += rewrite_links(body)
        write(slug + '.md', page)

    # Examples section with the full plans.
    rows = ['| Example | Content |', '| --- | --- |']
    for slug, title, desc, _ in EXAMPLES:
        rows.append(f'| [{title}]({BASE}/examples/{slug}) | {desc} |')
    ex_index = front_matter('Deployer examples', 'Examples', len(PAGES) + 1, 'norca-deployer/examples/nodes',
                            'Complete deployment plans with a comment on every setting.')
    ex_index += ('Complete plans with a comment on every setting. YAML and HCL plans use the same keys, and the '
                 'YAML and HCL versions of an example load to the same plan. Paths in a plan (keys, `.deb` files, '
                 'scripts, policies) are relative to the plan file.\n\n' + '\n'.join(rows) + '\n\n'
                 'The cluster example reads the signing key of the Docker APT repository from `keys/docker.asc`; '
                 'download it from <https://download.docker.com/linux/debian/gpg> next to the plan.\n')
    write('examples/_index.md', ex_index)

    for i, (slug, title, desc, files) in enumerate(EXAMPLES, start=1):
        page = front_matter(title, None, i, 'norca-deployer/' + files[0][1], desc.replace('"', "'"))
        page += desc + '\n\n'
        plans = [f for f in files if f[0] in ('YAML', 'HCL')]
        extras = [f for f in files if f[0] not in ('YAML', 'HCL')]
        if len(plans) > 1:
            page += '{{< tabs >}}\n'
            for label, path, lang in plans:
                page += f'{{{{< tab name="{label}" >}}}}\n\n`{os.path.basename(path)}`:\n\n```{lang}\n{read(path).rstrip()}\n```\n\n{{{{< /tab >}}}}\n'
            page += '{{< /tabs >}}\n'
        else:
            label, path, lang = plans[0]
            page += f'`{os.path.basename(path)}`:\n\n```{lang}\n{read(path).rstrip()}\n```\n'
        for label, path, lang in extras:
            page += f'\n## {label}\n\n```{lang}\n{read(path).rstrip()}\n```\n'
        write(f'examples/{slug}.md', page)
    print('written to', DST)


main()
