# Applying a Hotfix Kernel Module

Chinese version: `README.zh-CN.md`

This recipe installs a locally built kernel module hotfix on hosts with a selected kernel release. It replaces the manual workflow:

1. Copy the module into `/lib/modules/<kernel>/updates/<module>.ko`.
2. Run `depmod -a <kernel>`.
3. Unload the module with `rmmod` (failure is ignored in loose mode).
4. Load it again with `modprobe`.
5. Print `/sys/module/<module>/srcversion`.
6. Verify whether the loaded module is actually the hotfix version.

Hosts are selected with `kernel_match`:

- `running` (default): only the running kernel (`ansible_kernel`, i.e. `uname -r`) is considered.
- `installed`: every installed kernel under `/lib/modules` that matches a requested release is prepared, including kernels that are not running yet.
- `any`: the running kernel plus every matching installed kernel.

Hosts without a match are skipped.

## Expected Source Directory Layout

`module_src_dir` must point to a local directory on the control node that contains one directory per Ubuntu codename and kernel release:

```text
/root/cve_2026_145930/out/modules/
├── jammy-5.15.0-217-generic/
│   └── tls.ko
├── noble-6.8.0-163-generic/
│   └── tls.ko
└── ...
```

The playbook resolves the source file for each kernel as:

```text
{{ module_src_dir }}/{{ ansible_distribution_release }}-{{ __KVER__ }}/{{ module_name }}.ko
```

`__KVER__` is replaced with the target kernel release. For example, a jammy host running `5.15.0-217-generic` uses `jammy-5.15.0-217-generic/tls.ko`. Override `module_src_subdir` or `module_src_filename` if your build output uses a different naming scheme; `module_src_subdir` also accepts `__KVER__`.

## Default Kernel Versions

When neither `kernel_version` nor `kernel_versions` is set, the playbook targets the releases from the original script:

- `5.15.0-217-generic`
- `6.8.0-163-generic`
- `6.8.0-1081-gcp`
- `5.15.0-1128-gcp`
- `7.0.0-1022-gcp`

## Files

- `playbook.yml`: the recipe playbook

## Required Variables

- `module_src_dir`: absolute path on the control node to the directory containing the per-kernel module directories, for example `/root/cve_2026_145930/out/modules`.

## Optional Variables

- `target_hosts`: target host group, defaults to `all`
- `kernel_match`: `running` (default), `installed`, or `any`; see the selection rules above
- `kernel_version`: one kernel release to target. When neither `kernel_version` nor `kernel_versions` is set, the default releases above are used.
- `kernel_versions`: kernel release(s) to target, as a list or a comma-separated string without spaces. When neither `kernel_version` nor `kernel_versions` is set, the default releases above are used.
- `module_name`: module name without the `.ko` suffix, used for the source file name, destination file name, `rmmod`, and `modprobe`, defaults to `tls`
- `module_src_subdir`: per-kernel source subdirectory name, defaults to `{{ ansible_distribution_release }}-{{ __KVER__ }}`; `__KVER__` is replaced with the target kernel release
- `module_src_filename`: module file name inside the per-kernel source directory, defaults to `{{ module_name }}.ko`
- `module_dest`: destination path template on the target host, defaults to `/lib/modules/__KVER__/updates/{{ module_name }}.ko`; it must contain `__KVER__` when more than one kernel matches
- `strict_unload`: whether a failed `rmmod` fails the host and aborts the play, defaults to `false`
- `verify_fail_when_inactive`: whether the `verify` step fails the host when the hotfix is installed but not active, defaults to `false`

## Usage

Install the hotfix using the default kernel releases:

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  -e module_src_dir=/root/cve_2026_145930/out/modules
```

Override the default kernel releases:

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  -e module_src_dir=/root/cve_2026_145930/out/modules \
  -e '{"kernel_versions":["5.15.0-217-generic","6.8.0-163-generic"]}'
```

Use a custom module name:

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  -e module_src_dir=/root/cve_2026_145930/out/modules \
  -e kernel_version=6.8.0-163-generic \
  -e module_name=my_module
```

Prepare the hotfix for every installed kernel, including ones that are not running yet:

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  -e module_src_dir=/root/cve_2026_145930/out/modules \
  -e kernel_match=installed \
  -e kernel_versions=6.8.0-1081-gcp,7.0.0-1022-gcp
```

Fail and abort instead of ignoring an unload failure:

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  -e module_src_dir=/root/cve_2026_145930/out/modules \
  -e kernel_version=5.15.0-217-generic \
  -e strict_unload=true
```

## Verification

The playbook has a separate `verify` step that checks every selected kernel:

1. The installed hotfix file exists and its SHA256 matches the source file on the control node.
2. For the running kernel: the module is currently loaded.
3. For the running kernel: the loaded module's `srcversion` matches the `srcversion` of the installed hotfix file.

The step reports one status per kernel:

- `ACTIVE`: the loaded module matches the installed hotfix file (running kernel only).
- `STAGED for the next boot`: the hotfix file is installed for an installed-but-not-running kernel.
- `INSTALLED but the module is not loaded`: run `modprobe` or reboot.
- `INSTALLED but NOT ACTIVE`: the hotfix file is installed, but the loaded module still has a different `srcversion`; a reboot is required to activate the hotfix.
- `NOT INSTALLED`: the hotfix file is missing or does not match the source file.

By default the verification only reports. Set `verify_fail_when_inactive=true` to fail the host when the hotfix is not active.

### Running the verification separately

Run only the verification, for example after rebooting a machine that needed it:

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  --tags verify \
  -e module_src_dir=/root/cve_2026_145930/out/modules
```

Run only the installation and skip verification:

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  --tags install \
  -e module_src_dir=/root/cve_2026_145930/out/modules
```

Fail instead of only reporting when the hotfix is not active:

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  --tags verify \
  -e module_src_dir=/root/cve_2026_145930/out/modules \
  -e verify_fail_when_inactive=true
```

## Behavior Notes

- When neither `kernel_version` nor `kernel_versions` is set, the default releases listed above are used.
- `kernel_match` decides which kernels are changed: `running` only touches the running kernel, `installed` prepares every matching installed kernel (including ones that need a reboot to become running), and `any` does both. Unloading and reloading still only happen for the running kernel.
- `module_dest` must contain `__KVER__` when more than one kernel matches, so each kernel gets its own destination path.
- `rmmod` is skipped when the module is not loaded. Strict mode fails only when a loaded module cannot be unloaded, for example because it is in use.
- In loose mode, a failed `rmmod` is reported and the playbook continues. The old module stays loaded, `modprobe` is a no-op for the already-loaded module, and a reboot is required to activate the hotfix. The final `srcversion` report shows the version that is actually loaded.
- `--check` validates the local source file and reports pending file changes, but does not run `depmod`, `rmmod`, or `modprobe`. The read-only verification commands (`cat`, `modinfo`) do run in check mode, so `--tags verify --check` can report the current status without changing the host.
- The playbook uses `become: true`. The control-node user must be able to read `module_src_dir`, and the target user must be able to write `/lib/modules` and run `depmod`, `rmmod`, and `modprobe` as root.

## Warnings

- Replacing a kernel module on a running host is invasive. Test it on a non-production host first.
- If the module is in use, loose mode continues with the old module loaded. Plan a reboot to activate the hotfix.
- Verify the reported `srcversion` against `BUILD-INFO.txt` or `SHA256SUMS` from the build output.
