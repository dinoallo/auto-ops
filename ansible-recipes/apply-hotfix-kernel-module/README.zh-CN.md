# 应用内核模块热修复

英文版：`README.md`

这个 recipe 会把本地构建好的内核模块热修复安装到运行指定内核版本的机器上，用来替代手工流程：

1. 把模块复制到 `/lib/modules/<运行中内核>/updates/<模块名>.ko`。
2. 执行 `depmod -a <运行中内核>`。
3. 用 `rmmod` 卸载模块（宽松模式下失败会忽略）。
4. 用 `modprobe` 重新加载模块。
5. 输出 `/sys/module/<模块名>/srcversion`。

只有运行中内核（`ansible_kernel`，即 `uname -r`）与所选内核版本完全一致的主机才会被修改；运行其他内核的主机会被跳过。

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

playbook 按下面的规则定位每台主机的源文件：

```text
{{ module_src_dir }}/{{ ansible_distribution_release }}-{{ ansible_kernel }}/{{ module_name }}.ko
```

例如，一台运行 `5.15.0-217-generic` 的 jammy 主机会使用 `jammy-5.15.0-217-generic/tls.ko`。如果你的构建产物命名不同，可以覆盖 `module_src_subdir` 或 `module_src_filename`。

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
- `kernel_version`: 要命中的单个运行中内核版本。不传 `kernel_version` 和 `kernel_versions` 时，使用上面的默认版本。
- `kernel_versions`: 要命中的运行中内核版本，可以传列表，也可以传不含空格的逗号分隔字符串。不传 `kernel_version` 和 `kernel_versions` 时，使用上面的默认版本。
- `module_name`: 不带 `.ko` 后缀的模块名，同时用于源文件名、目标文件名、`rmmod` 和 `modprobe`，默认 `tls`
- `module_src_subdir`: 每个内核版本对应的源子目录名，默认 `{{ ansible_distribution_release }}-{{ ansible_kernel }}`
- `module_src_filename`: 源子目录里的模块文件名，默认 `{{ module_name }}.ko`
- `module_dest`: 目标主机上的安装路径，默认 `/lib/modules/{{ ansible_kernel }}/updates/{{ module_name }}.ko`
- `strict_unload`: `rmmod` 失败时是否让主机失败并中止整个 play，默认 `false`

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

卸载失败时直接失败并中止，而不是忽略：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/apply-hotfix-kernel-module/playbook.yml \
  -e module_src_dir=/root/cve_2026_145930/out/modules \
  -e kernel_version=5.15.0-217-generic \
  -e strict_unload=true
```

## 行为说明

- 不传 `kernel_version` 或 `kernel_versions` 时，使用上面列出的默认版本。
- 只看运行中内核；已安装但当前未运行的内核不会被修改。
- 模块未加载时会跳过 `rmmod`。严格模式只会在“模块已加载但无法卸载”（例如被占用）时失败。
- 宽松模式下 `rmmod` 失败只会打印提示并继续。旧模块仍然保持加载，`modprobe` 对已加载的模块不会重新加载，需要重启才能真正启用热修复。最后输出的 `srcversion` 是当前实际加载的版本。
- `--check` 只校验本地源文件并展示将要发生的文件变更，不会执行 `depmod`、`rmmod` 或 `modprobe`。
- playbook 使用 `become: true`。控制机用户需要能读取 `module_src_dir`，目标主机用户需要能以 root 写入 `/lib/modules` 并执行 `depmod`、`rmmod`、`modprobe`。

## 注意事项

- 在运行中的主机上替换内核模块属于侵入性操作，请先在非生产主机上验证。
- 如果模块被占用，宽松模式会继续执行，但旧模块仍在加载中。请安排重启以启用热修复。
- 建议把最后输出的 `srcversion` 和构建产物里的 `BUILD-INFO.txt` 或 `SHA256SUMS` 对一下。
