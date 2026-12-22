# 应用内核模块热修复

英文版：`README.md`

这个 recipe 会把本地构建好的内核模块热修复安装到命中指定内核版本的机器上，用来替代手工流程：

1. 把模块复制到 `/lib/modules/<内核版本>/updates/<模块名>.ko`。
2. 执行 `depmod -a <内核版本>`。
3. 用 `rmmod` 卸载模块（宽松模式下失败会忽略）。
4. 用 `modprobe` 重新加载模块。
5. 输出 `/sys/module/<模块名>/srcversion`。
6. 校验当前加载的模块是否就是热修复版本。

通过 `kernel_match` 选择要处理的内核：

- `running`（默认）：只看运行中内核（`ansible_kernel`，即 `uname -r`）。
- `installed`：`/lib/modules` 下所有命中指定版本的已安装内核都会被处理，包括当前没在运行的内核。
- `any`：运行中内核 + 所有命中的已安装内核。

没有命中的主机会被跳过。

## 源目录结构

`module_src_dir` 必须指向控制机上的一个本地目录，目录下按 “Ubuntu codename + 内核版本” 分子目录：

```text
/root/cve_2026_145930/out/modules/
├── jammy-5.15.0-217-generic/
│   └── tls.ko
├── noble-6.8.0-163-generic/
│   └── tls.ko
└── ...
```

playbook 按下面的规则为每个内核定位源文件：

```text
{{ module_src_dir }}/{{ ansible_distribution_release }}-{{ __KVER__ }}/{{ module_name }}.ko
```

`__KVER__` 会被替换成目标内核版本。例如，一台运行 `5.15.0-217-generic` 的 jammy 主机会使用 `jammy-5.15.0-217-generic/tls.ko`。如果你的构建产物命名不同，可以覆盖 `module_src_subdir` 或 `module_src_filename`；`module_src_subdir` 里也可以使用 `__KVER__`。

## 默认内核版本

如果不传 `kernel_version` 或 `kernel_versions`，playbook 会默认命中脚本里的这些版本：

- `5.15.0-217-generic`
- `6.8.0-163-generic`
- `6.8.0-1081-gcp`
- `5.15.0-1128-gcp`
- `7.0.0-1022-gcp`

## 文件

- `playbook.yml`: recipe 主体

## 需要传入的变量

- `module_src_dir`: 控制机上的本地根目录（绝对路径），下面存放按内核版本分好的模块目录，例如 `/root/cve_2026_145930/out/modules`。

## 可选变量

- `target_hosts`: 目标主机组，默认 `all`
- `kernel_match`: `running`（默认）、`installed` 或 `any`，含义见上面的选择规则
- `kernel_version`: 要命中的单个内核版本。不传 `kernel_version` 和 `kernel_versions` 时，使用上面的默认版本。
- `kernel_versions`: 要命中的内核版本，可以传列表，也可以传不含空格的逗号分隔字符串。不传 `kernel_version` 和 `kernel_versions` 时，使用上面的默认版本。
- `module_name`: 不带 `.ko` 后缀的模块名，同时用于源文件名、目标文件名、`rmmod` 和 `modprobe`，默认 `tls`
- `module_src_subdir`: 每个内核版本对应的源子目录名，默认 `{{ ansible_distribution_release }}-{{ __KVER__ }}`；`__KVER__` 会被替换成目标内核版本
- `module_src_filename`: 源子目录里的模块文件名，默认 `{{ module_name }}.ko`
- `module_dest`: 目标主机上的安装路径模板，默认 `/lib/modules/__KVER__/updates/{{ module_name }}.ko`；命中多个内核时必须包含 `__KVER__`
- `strict_unload`: `rmmod` 失败时是否让主机失败并中止整个 play，默认 `false`
- `verify_fail_when_inactive`: `verify` 步骤在热修复未生效时是否让主机失败，默认 `false`

## 用法示例

使用脚本默认的内核版本安装热修复：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  -e module_src_dir=/root/cve_2026_145930/out/modules
```

覆盖默认的内核版本：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  -e module_src_dir=/root/cve_2026_145930/out/modules \
  -e '{"kernel_versions":["5.15.0-217-generic","6.8.0-163-generic"]}'
```

使用自定义模块名：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  -e module_src_dir=/root/cve_2026_145930/out/modules \
  -e kernel_version=6.8.0-163-generic \
  -e module_name=my_module
```

为所有已安装的内核预置热修复，包括当前没在运行的内核：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  -e module_src_dir=/root/cve_2026_145930/out/modules \
  -e kernel_match=installed \
  -e kernel_versions=6.8.0-1081-gcp,7.0.0-1022-gcp
```

卸载失败时直接失败并中止，而不是忽略：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  -e module_src_dir=/root/cve_2026_145930/out/modules \
  -e kernel_version=5.15.0-217-generic \
  -e strict_unload=true
```

## 校验

playbook 提供独立的 `verify` 步骤，逐个检查命中的内核：

1. 已安装的热修复文件存在，并且 SHA256 与控制机上的源文件一致。
2. 对运行中内核：模块当前已加载。
3. 对运行中内核：已加载模块的 `srcversion` 与已安装热修复文件的 `srcversion` 一致。

每个内核会输出一个状态：

- `ACTIVE`：已加载模块与已安装的热修复文件一致（仅运行中内核）。
- `STAGED for the next boot`：热修复已安装到某个已安装但未运行的内核，下次启动生效。
- `INSTALLED but the module is not loaded`：热修复已安装但模块未加载，执行 `modprobe` 或重启。
- `INSTALLED but NOT ACTIVE`：热修复文件已安装，但当前加载的模块 `srcversion` 不同；需要重启才能启用热修复。
- `NOT INSTALLED`：热修复文件不存在，或与源文件不一致。

默认只报告，不让主机失败。需要在校验不通过时让主机失败，可以设置 `verify_fail_when_inactive=true`。

### 单独运行校验

只跑校验（例如机器重启后确认热修复已生效）：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  --tags verify \
  -e module_src_dir=/root/cve_2026_145930/out/modules
```

只安装、跳过校验：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  --tags install \
  -e module_src_dir=/root/cve_2026_145930/out/modules
```

校验不通过时让主机失败：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  --tags verify \
  -e module_src_dir=/root/cve_2026_145930/out/modules \
  -e verify_fail_when_inactive=true
```

## 行为说明

- 不传 `kernel_version` 或 `kernel_versions` 时，使用上面列出的默认版本。
- `kernel_match` 决定处理哪些内核：`running` 只动运行中内核，`installed` 会为所有命中的已安装内核预置（包括需要重启才会变成运行中的内核），`any` 两者都做。卸载和重新加载仍然只针对运行中内核。
- 命中多个内核时 `module_dest` 必须包含 `__KVER__`，让每个内核有自己的目标路径。
- 模块未加载时会跳过 `rmmod`。严格模式只会在“模块已加载但无法卸载”（例如被占用）时失败。
- 宽松模式下 `rmmod` 失败只会打印提示并继续。旧模块仍然保持加载，`modprobe` 对已加载的模块不会重新加载，需要重启才能真正启用热修复。最后输出的 `srcversion` 是当前实际加载的版本。
- `--check` 只校验本地源文件并展示将要发生的文件变更，不会执行 `depmod`、`rmmod` 或 `modprobe`。只读的校验命令（`cat`、`modinfo`）在 check mode 下会执行，因此 `--tags verify --check` 可以在不修改主机的情况下报告当前状态。
- playbook 使用 `become: true`。控制机用户需要能读取 `module_src_dir`，目标主机用户需要能以 root 写入 `/lib/modules` 并执行 `depmod`、`rmmod`、`modprobe`。

## 注意事项

- 在运行中的主机上替换内核模块属于侵入性操作，请先在非生产主机上验证。
- 如果模块被占用，宽松模式会继续执行，但旧模块仍在加载中。请安排重启以启用热修复。
- 建议把最后输出的 `srcversion` 和构建产物里的 `BUILD-INFO.txt` 或 `SHA256SUMS` 对一下。
