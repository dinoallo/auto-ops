# 更新阿里云与火山云 Cloud Firewall 地址列表

English version: `README.md`

状态：已实现

这个配方在控制节点上通过云平台 API 更新已存在的 Cloud Firewall 地址簿，
支持：

- 阿里云 Cloud Firewall IP 地址簿与 IPv6 地址簿
- 火山云 Cloud Firewall IP 地址簿与 IPv6 地址簿

它不会创建或删除地址簿，也不会修改防火墙规则或策略引用。

## 文件

- `playbook.yml`：可执行的 Ansible playbook
- `update_firewall_address_lists.py`：本地 Python 工作流辅助脚本

## 必需变量

- `cloud_provider`：`aliyun` 或 `volcengine`
- `region`：云平台区域 ID
- `resource_id`：已存在地址簿的 `GroupUuid`
- `entries`：IPv4/IPv6 地址或 CIDR 列表
- `update_mode`：用于计算最终集合的操作

可选变量：

- `target_hosts`：执行主机组，默认 `localhost`
- `cloud_firewall_id`：火山云账号需要按实例过滤 API 调用时使用的
  Cloud Firewall 实例 ID

`update_mode` 语义：

- `replace`：让地址簿等于 `entries`；空列表会清空地址簿
- `append`：把 `entries` 加入当前集合
- `remove`：从当前集合删除 `entries`；不存在的值会被忽略

条目按规范化后的网络值比较，而不是按云平台列表顺序比较。仅顺序变化不会
触发修改。实现会尽量保留现有顺序，新条目按请求顺序追加。请求中的重复值
会在任何修改前被拒绝。

## 条目限制

条目必须是单个 IPv4/IPv6 地址或 CIDR，例如：

```json
["203.0.113.10", "203.0.113.0/24", "2001:db8::/32"]
```

本配方有意拒绝 `203.0.113.1-203.0.113.10` 这类地址范围，也不管理端口或
域名地址簿。所有条目必须匹配所选 IP 或 IPv6 地址簿的地址族。

## 托管地址簿限制

只有手动管理的地址簿可以被修改：

- 阿里云地址簿如果启用了 `AutoAddTagEcs`，会被拒绝。
- 火山云地址簿的 `AutoUpdateType` 不是 `Manual` 时会被拒绝，包括标签
  托管的地址簿。

火山云查询会分页读取地址簿并在本地匹配返回的 `GroupUuid`。平台
`Query` 参数搜索的是名称、描述和地址内容，不能按 UUID 精确选择地址簿。

## 前置要求

- 控制节点安装 Ansible
- `ansible-playbook` 所用的 Python 环境中安装对应云平台 SDK
- 凭证具有查询和修改地址簿的权限

按需安装依赖：

```bash
python -m pip install \
  alibabacloud-cloudfw20171207 \
  alibabacloud-tea-openapi
python -m pip install volcengine-python-sdk
```

## 认证

运行前导出凭证：

```bash
# Aliyun
export ALIBABA_CLOUD_ACCESS_KEY_ID=AKEXAMPLE
export ALIBABA_CLOUD_ACCESS_KEY_SECRET=SECRETEXAMPLE
export ALIBABA_CLOUD_SECURITY_TOKEN=TOKENEXAMPLE  # 仅临时凭证需要

# Volcengine
export VOLCENGINE_ACCESS_KEY=AKEXAMPLE
export VOLCENGINE_SECRET_KEY=SECRETEXAMPLE
export VOLCENGINE_SESSION_TOKEN=TOKENEXAMPLE     # 仅临时凭证需要
```

也可以显式传入等价的 Ansible 变量：

- `aliyun_access_key_id`、`aliyun_access_key_secret`、`aliyun_security_token`
- `volcengine_access_key`、`volcengine_secret_key`、`volcengine_session_token`

不要提交真实凭证或包含真实主机的 inventory 文件。

需要的平台权限：

- 阿里云：`cloudfw:DescribeAddressBook` 和 `cloudfw:ModifyAddressBook`
- 火山云：Cloud Firewall 的 `DescribeAddressBook` 和 `ModifyAddressBook`

## 用法

语法检查：

```bash
ansible-playbook -i localhost, --syntax-check \
  cloud-platform-recipes/update-firewall-address-lists/playbook.yml
```

替换阿里云地址簿：

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/update-firewall-address-lists/playbook.yml \
  -e '{"cloud_provider":"aliyun","region":"cn-hangzhou","resource_id":"example-group-uuid","entries":["203.0.113.0/24","198.51.100.10"],"update_mode":"replace"}'
```

向火山云地址簿追加条目：

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/update-firewall-address-lists/playbook.yml \
  -e '{"cloud_provider":"volcengine","region":"cn-beijing","resource_id":"example-group-uuid","entries":["203.0.113.0/24"],"update_mode":"append"}'
```

火山云按实例过滤地址簿时，请额外传入 `cloud_firewall_id`。

## 输出

playbook 输出统一结果，包含：

- 云平台、资源类型、区域、资源 ID 和更新模式
- 更新前后去重后的条目数量
- 新增和删除数量
- `changed`
- 平台可用时返回的 request ID

输出刻意不打印完整地址列表。

## 安全与验证

- 修改前会先查询当前状态。
- 仅当结果集合变化时才提交一次修改调用。
- 这是变更流程，显式拒绝 `--check`。
- 请先在非生产 Cloud Firewall 实例和地址簿上验证。
- 删除仍可能被策略引用的地址前，请先检查引用关系。
