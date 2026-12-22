# 固定 apt 软件源的 DNS 解析

英文版：`README.md`

这个 recipe 会读取每台目标主机实际使用的 apt 软件源域名，在 Ansible 控制节点上统一解析，把每个域名选定的 IP 写入各目标主机的 `/etc/hosts`，并把最终的 `域名 -> IP` 映射输出给用户。

## 文件

- `playbook.yml`: recipe 的 playbook
- `resolve_hostnames.py`: 在控制节点上执行的解析脚本

## 这个 Recipe 做了什么

1. 读取每台目标主机上的 `/etc/apt/sources.list` 和
   `/etc/apt/sources.list.d/*.{list,sources}`，提取所有软件源域名。同时支持单行格式和
   deb822 的 `.sources` 格式，包括 URI 前的 `[options]`、同一 `URIs:` 行中的多个值，以及续行。
   IP 字面量、`localhost` 以及 `file:`、`cdrom:` 这类非网络 URI 会被跳过。
2. 合并所有目标主机收集到的域名并去重。
3. 使用控制节点的系统解析器解析每个域名。如果一个域名对应多个地址，取第一个 IPv4 地址；
   如果没有 IPv4 地址，则取第一个 IPv6 地址。
4. 在每台目标主机的 hosts 文件中，用一个 Ansible 管理区块写入每个域名对应的条目。
   区块重写时会自动删除已经不再使用的域名。
5. 如果某个软件源域名在管理区块之外已经存在条目，默认直接失败；设置
   `apt_repo_hosts_takeover=true` 后才会替换这些条目。
6. 在目标主机上验证每个域名解析到的是选定的地址，并输出最终的 `域名 -> IP` 映射。

## 前置条件

- 使用 apt 的目标主机，例如 Debian 或 Ubuntu
- 可以通过 SSH 连接目标主机，并有修改 hosts 文件所需的提权权限
- 控制节点必须能够解析这些软件源域名

## 变量

- `target_hosts`: inventory 匹配模式，默认为 `all`
- `apt_repo_sources_list`: 单行格式的 sources 文件，默认为 `/etc/apt/sources.list`
- `apt_repo_sources_dir`: 存放 `.list` 和 `.sources` 文件的目录，默认为
  `/etc/apt/sources.list.d`
- `apt_repo_hosts_path`: 要修改的 hosts 文件，默认为 `/etc/hosts`
- `apt_repo_hosts_marker`: 写入 hosts 文件的区块标记，默认为
  `# {mark} ANSIBLE MANAGED: apt repo dns`
- `apt_repo_hosts_backup`: 修改前备份 hosts 文件，默认为 `true`
- `apt_repo_hosts_takeover`: 是否替换同一软件源域名的非托管条目，默认为 `false`
- `apt_repo_hosts_verify`: 是否在目标主机上验证固定后的地址，默认为 `true`

## 用法

先做语法检查：

```bash
ansible-playbook --syntax-check ansible-recipes/pin-apt-repo-dns/playbook.yml
```

在所有目标主机上固定软件源域名：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/pin-apt-repo-dns/playbook.yml \
  -e target_hosts=ubuntu
```

只预览 hosts 文件变更、不实际修改：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/pin-apt-repo-dns/playbook.yml \
  -e target_hosts=ubuntu \
  --check
```

替换同一软件源域名已有的非托管条目：

```bash
ansible-playbook \
  -i inventory.ini \
  ansible-recipes/pin-apt-repo-dns/playbook.yml \
  -e target_hosts=ubuntu \
  -e apt_repo_hosts_takeover=true
```

## 说明

- 解析发生在控制节点上，因此结果取决于控制节点的解析配置（`/etc/hosts`、`nsswitch.conf` 和 DNS）。
  请在能按照目标主机期望方式解析软件源的控制节点上运行。
- 每个域名只解析一次，所以所有目标主机拿到的是同一份映射。
- 验证使用目标主机上的 `getent ahosts`。如果 `nsswitch.conf` 中 DNS 排在 `files` 之前，
  即使条目正确，验证也可能失败；这种情况下可以设置 `apt_repo_hosts_verify=false`。
- 已停用软件源的域名也会被收集，因为 recipe 不会解析 deb822 源中的 `Enabled:` 标记。
- `--check` 模式会显示将要写入 hosts 文件的变更，但会跳过目标主机上的验证。
