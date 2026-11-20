# 更新火山云 Cloud Firewall 地址列表

English version: `README.md`

状态：已实现

这个配方在控制节点上更新一个已存在的火山云 Cloud Firewall IP 或 IPv6
地址簿。它不会创建或删除地址簿，也不会修改防火墙规则或策略引用。

## 文件

- `playbook.yml`：可执行的 Ansible playbook
- `update_volcengine_firewall_address_list.py`：本地 Python 工作流辅助脚本

## 必需变量

- `region`：火山云区域 ID
- `resource_id`：已存在地址簿的 `GroupUuid`
- `entries`：IPv4/IPv6 地址或 CIDR 列表
- `update_mode`：`replace`、`append` 或 `remove`

可选变量：

- `target_hosts`：执行主机组，默认为 `localhost`
- `cloud_firewall_id`：账号需要按实例过滤 API 调用时使用的 Cloud Firewall 实例 ID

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

只支持 `AutoUpdateType=Manual` 的地址簿；标签托管地址簿会被拒绝。平台
`Query` 参数搜索名称、描述和地址而不是 UUID，因此辅助脚本会分页查询并在
本地匹配 `GroupUuid`。Cloud Firewall 是全局产品；SDK 固定使用 `cn-beijing`
签名，`region` 仅保留在规范化输出中。

## 前置要求

- 控制节点安装 Ansible
- `ansible-playbook` 使用的 Python 环境安装对应 SDK
- 凭证具有 `Cloud Firewall DescribeAddressBook and ModifyAddressBook` 权限

```bash
python -m pip install volcengine-python-sdk
```

## 认证

运行前导出凭证，或传入等价的 Ansible 变量：

- 环境变量：`VOLCENGINE_ACCESS_KEY`、`VOLCENGINE_SECRET_KEY`、可选 `VOLCENGINE_SESSION_TOKEN`
- Ansible：`volcengine_access_key`、`volcengine_secret_key`、可选 `volcengine_session_token`

不要提交真实凭证或包含真实主机的 inventory 文件。

## 用法

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/volcengine/update-firewall-address-lists/playbook.yml \
  -e '{"region":"cn-beijing","resource_id":"example-group-uuid","entries":["203.0.113.0/24"],"update_mode":"replace"}'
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
