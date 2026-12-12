# SPDX-FileCopyrightText: 2026 Norca contributors
# SPDX-License-Identifier: MPL-2.0
"""Embed the norca-deployer documentation into norca-doc (content/docs/deployer).

Usage:
  python3 scripts/sync-deployer-docs.py [norca-deployer checkout]
  python3 scripts/sync-deployer-docs.py --check [norca-deployer checkout]

The checkout defaults to ../norca-deployer. The deployer's README.md, doc/*.md,
examples/nodes/ and examples/federation/ are the only source of
content/docs/deployer: a sync is a
plain overwrite of that directory, so never edit the pages here; change the
deployer's files and sync again. --check builds every page in memory and
exits 1 with the list of the files of content/docs/deployer that differ from
what a sync would write (or that a sync would not write), 0 when all equal;
it writes nothing. The Deployer docs workflow runs it daily against the
deployer's main branch.

What a sync does:
- copies the pages in full (not linked): front matter added (`origin:` names
  the source file), the H1 title moved into the front matter;
- rewrites the links between the deployer pages to the norca-doc paths, links
  to the site (https://bacanoo-io.github.io/norca-doc/...) to paths of the
  site, and links to source files to GitHub;
- generates the section index (_index.md) from README.md, the Architecture
  part of doc/README.md and one card per page;
- generates the example pages from examples/nodes/ (the HCL and YAML plans
  as tabs, HCL first, further files below them) and examples/federation/
  (its README.md first, then the plan of each region as tabs and the files
  of the package below them).

Markers in the deployer's Markdown (GitHub-flavoured Markdown that renders on
GitHub as it is) that a sync translates; nothing inside a fenced code block
is ever transformed:
- `<!-- description: text -->` as the first paragraph after the H1: the
  `description` of the front matter; the comment is removed. Without it the
  description is the first sentence of the page.
- `<!-- steps -->` ... `<!-- /steps -->` around an ordered list whose items
  each start with a bold title (`1. **Write a plan.** text`): a Hextra steps
  block. Each item becomes `### Title` followed by the rest of its first line
  and its other lines, de-indented by the width of the list marker.
- GitHub alerts (`> [!NOTE]`, `[!TIP]`, `[!IMPORTANT]`, `[!WARNING]`,
  `[!CAUTION]`) stay as they are: Hextra renders them as callouts, like on
  the other pages of this site.

doc/gitops.md, doc/gitops-operator.md and the platform workbook pages (doc/workbook*.md) are not copied: the
GitOps section (content/docs/gitops) is written by hand from them, and links
to them go to its pages (GITOPS_PAGE_OF). Update that section by hand when
they change.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DST = os.path.join(ROOT, 'content', 'docs', 'deployer')
BASE = '/docs/deployer'
SRC = None  # set by main()

# (source file in doc/, target page, weight, linkTitle)
PAGES = [
    ('getting-started.md', 'getting-started', 1, 'Getting started'),
    ('how-apply-works.md', 'how-apply-works', 2, 'How apply works'),
    ('configuration.md', 'configuration', 3, 'Configuration reference'),
    ('security.md', 'security', 4, 'Security'),
    ('host-packages-and-scripts.md', 'host-packages-and-scripts', 5, 'Host packages and scripts'),
    ('libvirt.md', 'libvirt', 6, 'libvirt on the hosts'),
    ('networking-and-tuning.md', 'networking-and-tuning', 7, 'Networking and tuning'),
    ('node-labels-and-pools.md', 'node-labels-and-pools', 8, 'Node labels and pools'),
    ('adding-and-removing-nodes.md', 'adding-and-removing-nodes', 9, 'Adding and removing nodes'),
    ('secrets-and-policies.md', 'secrets-and-policies', 10, 'Secrets and ACL policies'),
    ('rigger.md', 'rigger', 11, 'Rigger stacks'),
    ('server-roles.md', 'server-roles', 12, 'Server roles'),
    ('multi-datacenter.md', 'multi-datacenter', 13, 'Several datacenters'),
    ('multi-region.md', 'multi-region', 14, 'Multi-region'),
    ('windows.md', 'windows', 15, 'Windows nodes'),
    ('node-scaling-machines.md', 'node-scaling-machines', 16, 'Scaled machines'),
    ('supported-platforms.md', 'supported-platforms', 17, 'Supported systems'),
]
PAGE_OF = {src: slug for src, slug, _, _ in PAGES}
# The order of the cards on the index: the supported systems come right
# after the security page.
CARD_ORDER = ['getting-started', 'how-apply-works', 'configuration', 'security', 'supported-platforms',
              'host-packages-and-scripts', 'libvirt', 'networking-and-tuning', 'node-labels-and-pools',
              'adding-and-removing-nodes', 'secrets-and-policies', 'rigger', 'server-roles', 'multi-datacenter',
              'multi-region', 'windows', 'node-scaling-machines']
assert sorted(CARD_ORDER) == sorted(PAGE_OF.values()), 'one card per page'

# GitOps and the platform workbook are the GitOps section of norca-doc
# (content/docs/gitops), written by hand there and not copied. Links of the
# deployer pages to them go to the pages of that section; an anchor that is
# not listed goes to the top of the page.
GITOPS_BASE = '/docs/gitops'
GITOPS_PAGE_OF = {
    'gitops.md': 'stack-bindings',
    'gitops-operator.md': 'operator',
    'workbook.md': 'platform-workbook',
    'workbook-watch.md': 'workbook-watch',
    'workbook-runbook.md': 'runbook',
}
GITOPS_ANCHORS = {
    ('gitops.md', 'a-published-stack'): 'stack-bindings#a-published-stack',
    ('gitops.md', 'policy'): 'stack-bindings#policy',
    ('gitops.md', 'notifications'): 'daemon#notifications',
    ('gitops.md', 'metrics'): 'daemon#metrics',
    ('gitops.md', 'gitops-daemon'): 'daemon',
    ('gitops.md', 'status-retries-and-pause'): 'status-and-lifecycle',
    ('gitops.md', 'signed-commits-and-tags'): 'security#signed-commits-and-tags',
    ('gitops.md', 'unsigned-stacks'): 'stack-bindings#unsigned-stacks',
    ('workbook.md', 'a-workbook-binding-of-the-gitops-daemon'): 'workbook-watch#workbook-bindings-of-the-gitops-daemon',
    ('workbook.md', 'placement-and-proxies'): 'placement-and-proxies',
}

# Example plans: slug, title, description, files (label, path, language), and
# optionally a dict of options:
# - 'intro': a Markdown file of the deployer (its H1 dropped, its links
#   rewritten, its steps markers translated) that opens the page in place of
#   the description; the plans follow under "## The plans";
# - 'tabs': the labels of further files shown as plan tabs, beside the ones
#   labelled YAML and HCL.
# The plans are in examples/nodes/ and examples/federation/ of the deployer;
# examples/platform/ describes a feature that is not built yet and is not
# published.
EXAMPLES = [
    ('single-node', 'Single node', 'One machine running the Norca server and client: TLS, gossip encryption, ACLs, host packages, a script.',
     [('YAML', 'examples/nodes/single-node.yaml', 'yaml'), ('HCL', 'examples/nodes/single-node.hcl', 'hcl')]),
    ('cluster', 'Cluster', 'Three servers, Linux clients with Docker, a Windows client; firewall, PKI and SPIFFE, node labels and pools, secrets, NATS for the applications, an ACL policy for event stream readers.',
     [('YAML', 'examples/nodes/cluster.yaml', 'yaml'), ('HCL', 'examples/nodes/cluster.hcl', 'hcl'),
      ('policies/events-reader.hcl', 'examples/nodes/policies/events-reader.hcl', 'hcl'),
      ('scripts/prepare-data-disk.sh', 'examples/nodes/scripts/prepare-data-disk.sh', 'bash'),
      ('scripts/windows-firewall.ps1', 'examples/nodes/scripts/windows-firewall.ps1', 'powershell')]),
    ('multi-datacenter', 'Several datacenters with NATS', 'One region over three datacenters: a server per datacenter, the event stream on the system bus with 3 replicas, a NATS cluster with one server per datacenter for the applications.',
     [('YAML', 'examples/nodes/multi-datacenter.yaml', 'yaml'), ('HCL', 'examples/nodes/multi-datacenter.hcl', 'hcl'),
      ('policies/events-reader.hcl', 'examples/nodes/policies/events-reader.hcl', 'hcl')]),
    ('local-dev', 'Local development node', 'Norca on the machine the deployer runs on, without SSH, on loopback only.',
     [('YAML', 'examples/nodes/local-dev.yaml', 'yaml')]),
    ('add-node', 'Adding a node', 'A client added to a running cluster: only the new node is installed.',
     [('YAML', 'examples/nodes/add-node.yaml', 'yaml')]),
    ('decommission-node', 'Removing nodes', 'Clients and servers taken out of a running cluster: drain, Raft removal, uninstall.',
     [('YAML', 'examples/nodes/decommission-node.yaml', 'yaml')]),
    ('federation', 'Regional federation', 'Three regions in the regional mode, each its own cluster with its own ACLs: eu is the origin that publishes the configuration package, us and ap mirror it. The package is a Rigger stack with a local module that makes a namespace and an ACL policy, and a values file for one region.',
     [('eu (origin)', 'examples/federation/eu.hcl', 'hcl'), ('us', 'examples/federation/us.hcl', 'hcl'),
      ('ap', 'examples/federation/ap.hcl', 'hcl'),
      ('package/stack.hcl', 'examples/federation/package/stack.hcl', 'hcl'),
      ('package/variables.hcl', 'examples/federation/package/variables.hcl', 'hcl'),
      ('package/regions/us.vars.hcl', 'examples/federation/package/regions/us.vars.hcl', 'hcl'),
      ('package/modules/team/metadata.hcl', 'examples/federation/package/modules/team/metadata.hcl', 'hcl'),
      ('package/modules/team/variables.hcl', 'examples/federation/package/modules/team/variables.hcl', 'hcl'),
      ('package/modules/team/team.namespace.hcl', 'examples/federation/package/modules/team/team.namespace.hcl', 'hcl'),
      ('package/modules/team/team.acl.hcl', 'examples/federation/package/modules/team/team.acl.hcl', 'hcl')],
     {'intro': 'examples/federation/README.md', 'tabs': ('eu (origin)', 'us', 'ap')}),
]


def example_parts(entry):
    """slug, title, description, files and options of an EXAMPLES entry."""
    slug, title, desc, files = entry[:4]
    return slug, title, desc, files, (entry[4] if len(entry) > 4 else {})


EXAMPLE_FILES = {}
for _entry in EXAMPLES:
    _slug, _, _, _files, _opts = example_parts(_entry)
    for _, path, _ in _files:
        EXAMPLE_FILES.setdefault(path.replace('examples/', '', 1), _slug)
    if 'intro' in _opts:
        # The intro and its directory (a link to examples/<dir>) lead to the page.
        intro = _opts['intro'].replace('examples/', '', 1)
        EXAMPLE_FILES.setdefault(intro, _slug)
        EXAMPLE_FILES.setdefault(intro.rsplit('/', 1)[0], _slug)
        EXAMPLE_FILES.setdefault(intro.rsplit('/', 1)[0] + '/', _slug)

LINK_RE = re.compile(r'\]\(([^)\s]+)\)')


SITE = 'https://bacanoo-io.github.io/norca-doc/'


def rewrite_link(target):
    if target.startswith(SITE):
        # A page of this site: a link within it (its anchor kept).
        path, _, anchor = target[len(SITE):].partition('#')
        return '/' + path.rstrip('/') + ('#' + anchor if anchor else '')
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


FENCE_RE = re.compile(r'^\s*(```|~~~)')
STEPS_OPEN = '<!-- steps -->'
STEPS_CLOSE = '<!-- /steps -->'
STEP_ITEM_RE = re.compile(r'^(\d+\.\s+)\*\*(.+?)\*\*[ \t]*(.*)$')


def steps_block(lines, where):
    """The lines of an ordered list between the steps markers as a Hextra steps block."""
    items = []  # (title, width of the list marker, body lines)
    fence = False
    for line in lines:
        m = None if fence else STEP_ITEM_RE.match(line)
        if m:
            items.append((m.group(2), len(m.group(1)), [m.group(3)] if m.group(3) else []))
        elif items:
            title, width, body = items[-1]
            if line.strip() and not line.startswith(' ' * width):
                raise SystemExit(f'{where}: a line of the steps item "{title}" is not indented '
                                 f'by {width} spaces: {line!r}')
            body.append(line[width:])
        elif line.strip():
            raise SystemExit(f'{where}: the steps block must start with an item "1. **Title.** ...": {line!r}')
        if FENCE_RE.match(line):
            fence = not fence
    if not items:
        raise SystemExit(f'{where}: an empty steps block')
    out = ['{{% steps %}}', '']
    for title, _, body in items:
        while body and not body[0].strip():
            body.pop(0)
        while body and not body[-1].strip():
            body.pop()
        out += ['### ' + title, ''] + body + ['']
    out.append('{{% /steps %}}')
    return out


def convert_steps(text, where):
    """Translates the steps markers outside of fenced code blocks."""
    lines = text.split('\n')
    out = []
    fence = False
    i = 0
    while i < len(lines):
        line = lines[i]
        if not fence and line.strip() == STEPS_OPEN:
            try:
                j = lines.index(STEPS_CLOSE, i + 1)
            except ValueError:
                raise SystemExit(f'{where}: {STEPS_OPEN} without {STEPS_CLOSE}')
            out += steps_block(lines[i + 1:j], where)
            i = j + 1
            continue
        if not fence and line.strip() == STEPS_CLOSE:
            raise SystemExit(f'{where}: {STEPS_CLOSE} without {STEPS_OPEN}')
        if FENCE_RE.match(line):
            fence = not fence
        out.append(line)
        i += 1
    return '\n'.join(out)


DESCRIPTION_RE = re.compile(r'<!-- description: (.+?) -->\n*', re.S)


def take_description(body):
    """The description marker at the top of a page body, and the body without it."""
    m = DESCRIPTION_RE.match(body)
    if not m:
        return None, body
    return ' '.join(m.group(1).split()).replace('"', "'"), body[m.end():]


def split_title(text):
    lines = text.split('\n')
    assert lines[0].startswith('# '), lines[0]
    return lines[0][2:].strip(), '\n'.join(lines[1:]).lstrip('\n')


def first_sentence(body):
    for para in body.split('\n\n'):
        p = para.strip()
        # A paragraph may start with inline code; a code block is skipped.
        if p and not p.startswith(('#', '|', '```', '-', '>', '{{', '!', '1.', '<!--')):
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


def page_parts(src):
    """Title, description and body (markers translated) of a page of doc/."""
    title, body = split_title(read('doc/' + src))
    desc, body = take_description(body)
    if desc is None:
        desc = first_sentence(body)
    return title, desc, convert_steps(body, 'doc/' + src)


def build():
    """Every file of content/docs/deployer: {path relative to it: text}."""
    out = {}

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
    readme = convert_steps(readme, 'README.md')
    arch = convert_steps(overview.split('\n## Architecture in one picture\n', 1)[1], 'doc/README.md')

    cards = ['{{< cards >}}']
    # The icon of each card, in the order of CARD_ORDER.
    icons = ['play', 'refresh', 'adjustments', 'shield-check', 'server', 'cube', 'chip', 'globe-alt', 'tag',
             'switch-horizontal', 'key', 'cube', 'user-group', 'server', 'globe', 'desktop-computer', 'cloud-upload']
    assert len(icons) == len(PAGES), 'one icon per page'
    parts = {}
    titles = {}
    for src, slug, weight, link_title in PAGES:
        parts[slug] = page_parts(src)
        titles[slug] = link_title
    for slug, icon in zip(CARD_ORDER, icons):
        cards.append(f'  {{{{< card link="{slug}" title="{titles[slug]}" icon="{icon}" >}}}}')
    cards.append('  {{< card link="examples" title="Examples" icon="document-text" >}}')
    # GitOps and the platform workbook have a section of their own.
    cards.append('  {{< card link="' + GITOPS_BASE + '" title="GitOps and the platform workbook" icon="code" >}}')
    cards.append('{{< /cards >}}')

    index = front_matter('Norca Deployer', 'Deployer', 9, 'norca-deployer/README.md',
                         'Install and maintain Norca clusters from a declarative plan: servers and clients over SSH, '
                         'rolling restarts, TLS and ACLs, packages, Rigger stacks and secrets.')
    index += rewrite_links(readme).rstrip() + '\n\n## Documentation\n\n' + '\n'.join(cards) + '\n\n'
    index += '## Architecture in one picture\n' + rewrite_links(arch)
    out['_index.md'] = index

    for src, slug, weight, link_title in PAGES:
        title, desc, body = parts[slug]
        page = front_matter(title, link_title, weight, 'norca-deployer/doc/' + src, desc)
        page += rewrite_links(body)
        out[slug + '.md'] = page

    # Examples section with the full plans.
    rows = ['| Example | Content |', '| --- | --- |']
    for entry in EXAMPLES:
        slug, title, desc, _, _ = example_parts(entry)
        rows.append(f'| [{title}]({BASE}/examples/{slug}) | {desc} |')
    ex_index = front_matter('Deployer examples', 'Examples', len(PAGES) + 1, 'norca-deployer/examples/nodes',
                            'Complete deployment plans with a comment on every setting.')
    ex_index += ('Complete plans with a comment on every setting. YAML and HCL plans use the same keys, and the '
                 'YAML and HCL versions of an example load to the same plan. The HCL tab comes first: in HCL a Rigger '
                 'stack, an ACL policy and the extra settings of an agent are blocks of the plan, in YAML they are '
                 'text. Paths in a plan (keys, `.deb` files, '
                 'scripts, policies) are relative to the plan file.\n\n' + '\n'.join(rows) + '\n\n'
                 'The cluster example reads the signing key of the Docker APT repository from `keys/docker.asc`; '
                 'download it from <https://download.docker.com/linux/debian/gpg> next to the plan.\n')
    out['examples/_index.md'] = ex_index

    for i, entry in enumerate(EXAMPLES, start=1):
        slug, title, desc, files, opts = example_parts(entry)
        tab_labels = ('YAML', 'HCL') + tuple(opts.get('tabs', ()))
        if 'intro' in opts:
            # The prose of the example, then the plans under a heading of
            # their own.
            _, intro = split_title(read(opts['intro']))
            page = front_matter(title, None, i, 'norca-deployer/' + opts['intro'], desc.replace('"', "'"))
            page += rewrite_links(convert_steps(intro, opts['intro'])).rstrip() + '\n\n## The plans\n\n'
        else:
            page = front_matter(title, None, i, 'norca-deployer/' + files[0][1], desc.replace('"', "'"))
            page += desc + '\n\n'
        # HCL first: a stack, a policy and extra settings are blocks there,
        # text in YAML.
        plans = sorted((f for f in files if f[0] in tab_labels), key=lambda f: f[0] != 'HCL')
        extras = [f for f in files if f[0] not in tab_labels]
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
        out[f'examples/{slug}.md'] = page
    return out


def existing():
    """The files now in content/docs/deployer: {path relative to it: text}."""
    found = {}
    for dirpath, _, names in os.walk(DST):
        for name in names:
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, DST).replace(os.sep, '/')
            with open(path, encoding='utf-8') as f:
                found[rel] = f.read().replace('\r\n', '\n')
    return found


def main(argv):
    global SRC
    check = '--check' in argv
    args = [a for a in argv if a != '--check']
    if len(args) > 1 or any(a.startswith('-') for a in args):
        raise SystemExit(__doc__)
    SRC = args[0] if args else os.path.join(ROOT, '..', 'norca-deployer')
    files = build()

    if check:
        have = existing()
        differ = sorted(rel for rel in files if have.get(rel) != files[rel])
        extra = sorted(rel for rel in have if rel not in files)
        if not differ and not extra:
            print('content/docs/deployer is in sync with', SRC)
            return 0
        for rel in differ:
            print(('differs: ' if rel in have else 'missing: ') + 'content/docs/deployer/' + rel)
        for rel in extra:
            print('not from the deployer: content/docs/deployer/' + rel)
        print('content/docs/deployer is not in sync with', SRC,
              '- run: python3 scripts/sync-deployer-docs.py <norca-deployer checkout>')
        return 1

    for rel, text in files.items():
        path = os.path.join(DST, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
    print('written to', DST)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
