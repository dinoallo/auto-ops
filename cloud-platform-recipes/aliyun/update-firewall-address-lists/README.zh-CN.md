# 更新阿里云 Cloud Firewall 地址列表

English version: `README.md`

状态：已实现

这个配方在控制节点上更新一个已存在的阿里云 Cloud Firewall IP 或 IPv6
地址簿。它不会创建或删除地址簿，也不会修改防火墙规则或策略引用。

## 文件

- `playbook.yml`：可执行的 Ansible playbook
- `update_aliyun_firewall_address_list.py`：本地 Python 工作流辅助脚本

## 必需变量

- `region`：阿里云区域 ID
- `resource_id`：已存在地址簿的 `GroupUuid`
- `entries`：IPv4/IPv6 地址或 CIDR 列表
- `update_mode`：`replace`、`append` 或 `remove`

可选变量：

- `target_hosts`：执行主机组，默认为 `localhost`

`update_mode` 语义：

- `replace`：让地址簿等于 `entries`；空列表会清空地址簿
- `append`：把 `entries` 加入当前集合
- `remove`：从当前集合删除 `entries`；不存在的值会被忽略

值会先规范化，再按集合比较。仅顺序变化不会触发修改。实现会尽量保留现有
顺序，新值按请求顺序追加。请求中的重复值会在修改前被拒绝。

## 条目限制

条目必须是单个 IPv4/IPv6 地址或 CIDR：

```json
["203.0.113.10", "203.0.113.0/24", "2001:db8::/32"]
```

不支持地址范围、端口地址簿或域名地址簿。条目必须匹配所选地址簿的地址族。

## 托管地址簿限制

只支持手动管理的地址簿。阿里云地址簿如果启用了 `AutoAddTagEcs`，会被拒绝。

## 前置要求

- 控制节点安装 Ansible
- `ansible-playbook` 使用的 Python 环境安装对应 SDK
- 凭证具有 `cloudfw:DescribeAddressBook and cloudfw:ModifyAddressBook` 权限

```bash
python -m pip install alibabacloud-cloudfw20171207 alibabacloud-tea-openapi
```

## 认证

运行前导出凭证，或传入等价的 Ansible 变量：

- 环境变量：`ALIBABA_CLOUD_ACCESS_KEY_ID`、`ALIBABA_CLOUD_ACCESS_KEY_SECRET`、可选 `ALIBABA_CLOUD_SECURITY_TOKEN`
- Ansible：`aliyun_access_key_id`、`aliyun_access_key_secret`、可选 `aliyun_security_token`

不要提交真实凭证或包含真实主机的 inventory 文件。

## 用法

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/aliyun/update-firewall-address-lists/playbook.yml \
  -e '{"region":"cn-hangzhou","resource_id":"example-group-uuid","entries":["203.0.113.0/24"],"update_mode":"replace"}'
```

## 输出

输出包含云平台、资源类型、区域、资源 ID、更新模式、更新前后与新增删除
数量、`changed`，以及平台可用时返回的 request ID。不会输出完整地址列表。

## 安全与验证

- 修改前会先查询当前状态。
- 仅当结果集合变化时才提交一次修改请求。
- 这是变更流程，显式拒绝 `--check`。
- 请先在非生产 Cloud Firewall 实例和地址簿上验证。
- 删除仍可能被策略引用的地址前，请先检查引用关系。
