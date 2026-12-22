# Upgrading Ubuntu Packages

Chinese version: `README.zh-CN.md`

This recipe upgrades installed operating system packages on Ubuntu hosts with `apt`. It currently supports Ubuntu only and defaults to one host at a time to reduce the blast radius of package changes and optional reboots, and supports parallel batches through `upgrade_batch_size`.

## Files

- `playbook.yml`: the recipe playbook
- `poll-upgrade.yml`: task file used to follow the background `apt-get` log

## What This Recipe Does

1. Validates that the target hosts are Ubuntu systems that use `apt`.
2. Refreshes the local apt package index.
3. Checks whether the kernel metapackage (`linux-image-generic` by default) is installed and installs it when missing.
4. Shows the pending upgrade plan, including the packages that will be upgraded.
5. Starts `apt-get` in the background with a regular upgrade by default, then follows its log and prints new lines until the upgrade finishes.
6. Optionally runs `autoremove` and `autoclean`.
7. Checks whether `/var/run/reboot-required` exists after the upgrade.
8. Optionally reboots the host when a reboot is required.

## Upgrade Output

The playbook prints the pending upgrade plan before the upgrade starts. The upgrade itself runs as a detached `apt-get` process that writes its output to `apt-upgrade.log` inside `upgrade_work_dir`, so it keeps running even if the Ansible connection drops.

While `apt-get` runs, the playbook polls that log every `upgrade_poll_interval` seconds and prints the lines that were added since the previous poll. Package downloads, unpacking, and configuration therefore appear in the playbook output as they happen instead of only after the upgrade task finishes.

With the default `upgrade_mode=yes` the background command is `apt-get upgrade --with-new-pkgs`; `upgrade_mode=dist` uses `apt-get dist-upgrade`.

The poll loop uses recursive task includes, which Ansible limits to roughly 250 levels. The recipe validates that `upgrade_poll_timeout / upgrade_poll_interval` stays at or below 200 polls; increase `upgrade_poll_interval` to follow longer upgrades. On success the work directory is removed. When the upgrade fails or times out, the directory is kept and the error message points to the full log.

In `--check` mode the background upgrade is skipped and only the pending plan is shown. When `upgrade_batch_size` is greater than 1, output from the hosts in the batch is interleaved as usual for Ansible.

## Apt Index Refresh

The recipe runs `apt-get update` directly instead of the `apt` module's `update_cache` option. python-apt, which the module uses, treats a failed repository download as fatal even when `apt-get update` reports it only as a warning and exits 0. Running `apt-get update` directly matches manual behavior and lets the upgrade continue with the available package indexes. Any `W:` or `Err:` lines from the refresh are printed so repository problems remain visible.

The index is refreshed on every run, so the former `apt_cache_valid_time` option is no longer used.

## Kernel Upgrades

Ubuntu only installs new kernel versions when a kernel metapackage is present. This recipe checks for `linux-image-generic` (configurable with `upgrade_kernel_metapackage`) and installs it when missing, because without it `apt-get upgrade` keeps the existing kernel version. The metapackage install runs in the same background `apt-get` process, so its progress appears in the log output as well.

Systems that use a different kernel flavor, such as `linux-image-virtual`, `linux-image-aws`, or an HWE metapackage, should set `upgrade_kernel_metapackage` to the matching package, or set `upgrade_ensure_kernel_metapackage=false` to only report the missing metapackage.

## Requirements

- Ubuntu target hosts
- SSH access to the target hosts
- Privilege escalation rights for package operations and optional reboot
- Working access from the target hosts to their configured Ubuntu package repositories

No additional variables are required for a basic run.

## Optional Variables

- `target_hosts`: target host group, defaults to `all`
- `upgrade_mode`: apt upgrade mode, allowed values are `yes` and `dist`, defaults to `yes`
- `upgrade_batch_size`: number of hosts upgraded in parallel per batch, defaults to `1`
- `apt_lock_timeout`: seconds to wait for the apt/dpkg lock, defaults to `300`
- `autoremove_packages`: whether to run `apt autoremove`, defaults to `false`
- `autoclean_packages`: whether to run `apt autoclean`, defaults to `false`
- `reboot_if_required`: whether to reboot when `/var/run/reboot-required` exists, defaults to `false`
- `reboot_timeout`: seconds to wait for the host to come back after a reboot, defaults to `1800`
- `upgrade_poll_interval`: seconds between log polls while the upgrade runs, defaults to `10`
- `upgrade_poll_timeout`: seconds to wait for `apt-get` to finish, defaults to `1800`
- `upgrade_work_dir`: directory for the apt log and state files, defaults to `/var/tmp/ansible-upgrade-os-packages`
- `upgrade_kernel_metapackage`: kernel metapackage to check before upgrading, defaults to `linux-image-generic`
- `upgrade_ensure_kernel_metapackage`: whether to install the kernel metapackage when missing, defaults to `true`

## Usage

```bash
ansible-playbook --syntax-check ansible-recipes/upgrade-os-packages/playbook.yml

ansible-playbook \
  -i inventory.ini \
  ansible-recipes/upgrade-os-packages/playbook.yml \
  -e target_hosts=ubuntu
```

To use `dist-upgrade` semantics and remove packages that are no longer required:

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/upgrade-os-packages/playbook.yml \
  -e target_hosts=ubuntu \
  -e upgrade_mode=dist \
  -e autoremove_packages=true
```

To upgrade several hosts in parallel:

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/upgrade-os-packages/playbook.yml \
  -e target_hosts=ubuntu \
  -e upgrade_batch_size=5
```

To reboot hosts automatically when the upgrade requires it:

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/upgrade-os-packages/playbook.yml \
  -e target_hosts=ubuntu \
  -e reboot_if_required=true
```

To run with a specific SSH key:

```bash
ansible-playbook \
  -i inventory.ini \
  --private-key ~/.ssh/deploy_key \
  ansible-recipes/upgrade-os-packages/playbook.yml \
  -e target_hosts=ubuntu
```

## Important Warnings

- This recipe currently supports Ubuntu hosts only. It fails fast on other Linux distributions.
- The playbook defaults to `upgrade_batch_size=1`, so hosts are upgraded one at a time by design. Increase it to upgrade several hosts in parallel; a failed host only stops its own upgrade.
- `upgrade_mode=dist` can install or remove packages to satisfy dependencies. Use it intentionally.
- The background `apt-get` run is non-interactive and keeps existing configuration files (`--force-confdef --force-confold`).
- The kernel metapackage check uses `linux-image-generic` by default. On systems with another kernel flavor, set `upgrade_kernel_metapackage` accordingly or disable the check with `upgrade_ensure_kernel_metapackage=false`.
- The poll loop allows at most 200 polls. Keep `upgrade_poll_timeout / upgrade_poll_interval` at or below 200, and raise `upgrade_poll_interval` for upgrades that take longer.
- By default the recipe does not reboot the host even when the upgrade leaves `/var/run/reboot-required` behind.
