# 更新火山云 VPC 前缀列表

English version: `README.md`

状态：已实现

这个配方在控制节点上更新一个已存在的火山云 VPC 前缀列表。它不会
创建或删除前缀列表，也不会管理资源引用。

## 文件

- `playbook.yml`：可执行的 Ansible playbook
- `update_volcengine_prefix_list.py`：本地 Python 工作流辅助脚本

## 必需变量

- `region`：火山云区域 ID
- `resource_id`：已存在的前缀列表 ID
- `entries`：带显式前缀长度的 IPv4/IPv6 CIDR 列表
- `update_mode`：`replace`、`append` 或 `remove`

可选变量：

- `target_hosts`：执行主机组，默认为 `localhost`

`update_mode` 语义：

- `replace`：让前缀列表等于 `entries`；空列表会清空列表
- `append`：把 `entries` 加入当前集合
- `remove`：从当前集合删除 `entries`；不存在的值会被忽略

CIDR 会先规范化，再按集合比较。仅顺序变化不会触发修改。实现会尽量保留
现有顺序，新 CIDR 按请求顺序追加。请求中的重复 CIDR 会在修改前被拒绝。
前缀列表不能混用 IPv4 和 IPv6。

## 前置要求

- 控制节点安装 Ansible
- `ansible-playbook` 使用的 Python 环境安装对应 SDK
- 凭证具有 `VPC DescribePrefixListEntries and ModifyPrefixList` 权限

```bash
python -m pip install volcengine-python-sdk
```

## 认证

运行前导出凭证，或传入等价的 Ansible 变量：

- Environment: `VOLCENGINE_ACCESS_KEY`, `VOLCENGINE_SECRET_KEY`, and optional `VOLCENGINE_SESSION_TOKEN`
- Ansible: `volcengine_access_key`, `volcengine_secret_key`, and optional `volcengine_session_token`

不要提交真实凭证或包含真实主机的 inventory 文件。

## 用法

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/volcengine/update-vpc-prefix-lists/playbook.yml \
  -e '{"region":"cn-beijing","resource_id":"pl-example","entries":["192.0.2.0/24"],"update_mode":"append"}'
```

## 输出

输出包含云平台、资源类型、区域、资源 ID、更新模式、更新前后与新增删除
数量、`changed`，以及平台可用时返回的 request ID。不会输出完整前缀列表。

## 行为说明与警告

- 修改前会先查询当前状态。
- 仅当结果集合变化时才提交一次修改请求。
- 新增条目使用描述 `Ansible prefix list update`；不会比较已存在条目的描述。
- 这是变更流程，显式拒绝 `--check`。
- 火山云 `ModifyPrefixList` 是异步操作。本配方只报告提交结果，不等待完成。
- 删除仍可能被引用的前缀会影响相关资源。请先在非生产账号验证。
