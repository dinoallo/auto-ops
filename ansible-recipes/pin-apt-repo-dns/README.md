# Pin apt Repository DNS

Chinese version: `README.zh-CN.md`

This recipe discovers the apt repository hostnames used by every target host,
resolves them once on the Ansible control node, pins the selected address for
each hostname in `/etc/hosts` on every target, and prints the resulting
`hostname -> IP` mapping.

## Files

- `playbook.yml`: the recipe playbook
- `resolve_hostnames.py`: resolver helper executed on the control node

## What This Recipe Does

1. Reads `/etc/apt/sources.list` and `/etc/apt/sources.list.d/*.{list,sources}`
   on each target and extracts every repository hostname. Both the one-line
   format and the deb822 `.sources` format are supported, including `[options]`
   before the URI, multiple values on one `URIs:` line, and continuation lines.
   IP literals, `localhost`, and non-network URIs such as `file:` and `cdrom:`
   are skipped.
2. Combines and deduplicates the hostnames from all target hosts.
3. Resolves each hostname on the control node with the system resolver. When a
   hostname has several addresses, the first IPv4 address is selected; when a
   hostname has no IPv4 address, the first IPv6 address is used instead.
4. Writes one entry per hostname inside an Ansible-managed block in the hosts
   file on every target. Rewriting the block removes hostnames that are no
   longer used.
5. Fails when a repository hostname already has an unmanaged entry in the hosts
   file, unless `apt_repo_hosts_takeover=true` is set.
6. Verifies that each hostname resolves to the pinned address on the target and
   prints the final `hostname -> IP` mapping.

## Requirements

- apt-based target hosts, such as Debian or Ubuntu
- SSH access to the targets and privilege escalation for editing the hosts file
- The control node must be able to resolve the repository hostnames

## Variables

- `target_hosts`: inventory pattern, defaults to `all`
- `apt_repo_sources_list`: one-line sources file, defaults to
  `/etc/apt/sources.list`
- `apt_repo_sources_dir`: directory with `.list` and `.sources` files, defaults
  to `/etc/apt/sources.list.d`
- `apt_repo_hosts_path`: hosts file to edit, defaults to `/etc/hosts`
- `apt_repo_hosts_marker`: block marker inserted into the hosts file, defaults
  to `# {mark} ANSIBLE MANAGED: apt repo dns`
- `apt_repo_hosts_backup`: back up the hosts file before changes, defaults to
  `true`
- `apt_repo_hosts_takeover`: replace unmanaged entries for the same repository
  hostnames, defaults to `false`
- `apt_repo_hosts_verify`: verify the pinned addresses on the targets, defaults
  to `true`

## Usage

Validate the playbook syntax:

```bash
ansible-playbook --syntax-check ansible-recipes/pin-apt-repo-dns/playbook.yml
```

Pin the repository hostnames on every target:

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/pin-apt-repo-dns/playbook.yml \
  -e target_hosts=ubuntu
```

Preview the hosts-file change without applying it:

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/pin-apt-repo-dns/playbook.yml \
  -e target_hosts=ubuntu \
  --check
```

Replace existing unmanaged entries for the same repository hostnames:

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/pin-apt-repo-dns/playbook.yml \
  -e target_hosts=ubuntu \
  -e apt_repo_hosts_takeover=true
```

## Notes

- Resolution happens on the control node, so the result depends on its resolver
  configuration (`/etc/hosts`, `nsswitch.conf`, and DNS). Run the playbook from
  a control node that resolves the repositories the way the targets should.
- Each hostname is resolved once, so every target receives the same mapping.
- Verification uses `getent ahosts` on the target. If `nsswitch.conf` puts DNS
  before `files`, verification can fail even though the entry is correct; set
  `apt_repo_hosts_verify=false` in that case.
- Hostnames from disabled repositories are collected as well, because the recipe
  does not interpret the `Enabled:` flag of deb822 sources.
- `--check` mode shows the pending hosts-file change but skips the on-target
  verification.
