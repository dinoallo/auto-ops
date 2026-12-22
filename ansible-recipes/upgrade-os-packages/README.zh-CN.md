# 升级 Ubuntu 系统软件包

英文版：`README.md`

这个 recipe 使用 `apt` 升级 Ubuntu 主机上已经安装的操作系统软件包。当前只支持 Ubuntu，默认一次只处理一台主机，以降低软件包变更和可选重启带来的影响范围；可以通过 `upgrade_batch_size` 支持并行分批升级。

## 文件

- `playbook.yml`: recipe 主体
- `poll-upgrade.yml`: 用于跟踪后台 `apt-get` 日志的 task 文件

## 这个 Recipe 会做什么

1. 校验目标主机确实是使用 `apt` 的 Ubuntu 系统。
2. 刷新本地 apt 软件包索引。
3. 检查内核元包（默认 `linux-image-generic`）是否已安装，缺失时自动安装。
4. 显示待升级的软件包计划，包括将要升级的软件包。
5. 默认在后台启动一次常规的 `apt-get` 升级，持续跟踪日志并实时打印新增内容，直到升级结束。
6. 可选执行 `autoremove` 和 `autoclean`。
7. 升级后检查 `/var/run/reboot-required` 是否存在。
8. 当检测到需要重启时，可选自动重启主机。

## 升级输出

playbook 会在升级开始前打印待升级的软件包计划。升级本身以脱离终端的 `apt-get` 后台进程运行，输出写入 `upgrade_work_dir` 下的 `apt-upgrade.log`，因此即使 Ansible 连接中断，升级也会继续。

在 `apt-get` 运行期间，playbook 每隔 `upgrade_poll_interval` 秒轮询一次日志，并打印自上次轮询以来新增的行。这样软件包下载、解包和配置的过程会实时出现在 playbook 输出中，而不是等升级任务结束后才显示。

默认的 `upgrade_mode=yes` 对应后台命令 `apt-get upgrade --with-new-pkgs`；`upgrade_mode=dist` 对应 `apt-get dist-upgrade`。

轮询循环使用递归的 task include，Ansible 对此大约有 250 层的限制。recipe 会校验 `upgrade_poll_timeout / upgrade_poll_interval` 不超过 200 次轮询；如果升级时间更长，请调大 `upgrade_poll_interval`。升级成功后会删除工作目录；升级失败或超时则会保留该目录，并在错误信息中给出完整日志的路径。

在 `--check` 模式下不会执行后台升级，只会显示待升级计划。当 `upgrade_batch_size` 大于 1 时，同一批主机的输出会像 Ansible 通常的行为一样交错显示。

## apt 索引刷新

这个 recipe 直接执行 `apt-get update`，而不是使用 apt 模块的 `update_cache` 选项。apt 模块依赖的 python-apt 会把仓库下载失败视为致命错误，即使 `apt-get update` 只输出警告并以状态码 0 退出也是如此。直接执行 `apt-get update` 与手动操作的行为一致，升级可以使用现有的软件包索引继续进行。刷新过程中出现的 `W:` 或 `Err:` 行会打印出来，方便发现软件源问题。

每次运行都会刷新索引，因此不再使用原来的 `apt_cache_valid_time` 选项。

## 内核升级

Ubuntu 只有在存在内核元包时才会安装新的内核版本。这个 recipe 会检查 `linux-image-generic`（可通过 `upgrade_kernel_metapackage` 配置），缺失时会安装它，因为没有它 `apt-get upgrade` 只会保留当前内核版本。元包安装与升级在同一个后台 `apt-get` 进程中执行，因此进度也会出现在日志输出里。

如果系统使用其他内核分支（例如 `linux-image-virtual`、`linux-image-aws` 或 HWE 元包），请把 `upgrade_kernel_metapackage` 设置为对应的包，或设置 `upgrade_ensure_kernel_metapackage=false`，只报告缺失而不自动安装。

## 前置要求

- 目标主机是 Ubuntu
- Ansible 控制机可以通过 SSH 访问目标主机
- 执行软件包升级和可选重启所需的提权权限
- 目标主机能够访问其配置好的 Ubuntu 软件源

基础执行不需要额外变量。

## 可选变量

- `target_hosts`: 目标主机组，默认 `all`
- `upgrade_mode`: apt 升级模式，只允许 `yes` 和 `dist`，默认 `yes`
- `upgrade_batch_size`: 每批并行升级的主机数量，默认 `1`
- `apt_lock_timeout`: 等待 apt/dpkg 锁的秒数，默认 `300`
- `autoremove_packages`: 是否执行 `apt autoremove`，默认 `false`
- `autoclean_packages`: 是否执行 `apt autoclean`，默认 `false`
- `reboot_if_required`: 当存在 `/var/run/reboot-required` 时是否自动重启，默认 `false`
- `reboot_timeout`: 重启后等待主机恢复连接的秒数，默认 `1800`
- `upgrade_poll_interval`: 升级运行期间轮询日志的间隔秒数，默认 `10`
- `upgrade_poll_timeout`: 等待 `apt-get` 结束的秒数，默认 `1800`
- `upgrade_work_dir`: 存放 apt 日志和状态文件的目录，默认 `/var/tmp/ansible-upgrade-os-packages`
- `upgrade_kernel_metapackage`: 升级前检查的内核元包，默认 `linux-image-generic`
- `upgrade_ensure_kernel_metapackage`: 元包缺失时是否自动安装，默认 `true`

## 用法

```bash
ansible-playbook --syntax-check ansible-recipes/upgrade-os-packages/playbook.yml

ansible-playbook \
  -i inventory.ini \
  ansible-recipes/upgrade-os-packages/playbook.yml \
  -e target_hosts=ubuntu
```

如果要按 `dist-upgrade` 语义升级，并清理不再需要的软件包：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/upgrade-os-packages/playbook.yml \
  -e target_hosts=ubuntu \
  -e upgrade_mode=dist \
  -e autoremove_packages=true
```

如果需要多台主机并行升级：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/upgrade-os-packages/playbook.yml \
  -e target_hosts=ubuntu \
  -e upgrade_batch_size=5
```

如果升级后需要自动重启：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/upgrade-os-packages/playbook.yml \
  -e target_hosts=ubuntu \
  -e reboot_if_required=true
```

如果需要指定 SSH key：

```bash
ansible-playbook \
  -i inventory.ini \
  --private-key ~/.ssh/deploy_key \
  ansible-recipes/upgrade-os-packages/playbook.yml \
  -e target_hosts=ubuntu
```

## 重要提醒

- 当前这个 recipe 只支持 Ubuntu，遇到其他 Linux 发行版会直接失败。
- playbook 默认 `upgrade_batch_size=1`，即按主机逐台升级。调大该值即可并行升级多台主机；某台主机失败只会停止该主机自己的升级。
- `upgrade_mode=dist` 可能会为了满足依赖而安装或移除软件包，使用前应明确接受这个行为。
- 后台执行的 `apt-get` 是非交互式的，并会保留现有配置文件（`--force-confdef --force-confold`）。
- 内核元包检查默认使用 `linux-image-generic`。如果系统使用其他内核分支，请把 `upgrade_kernel_metapackage` 设置为对应的包，或用 `upgrade_ensure_kernel_metapackage=false` 关闭检查。
- 轮询循环最多允许 200 次轮询。请让 `upgrade_poll_timeout / upgrade_poll_interval` 保持在 200 以内；升级时间更长时调大 `upgrade_poll_interval`。
- 默认情况下，即使升级后留下 `/var/run/reboot-required`，recipe 也不会自动重启主机。
