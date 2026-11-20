# 更新 VPC 前缀列表与腾讯云地址模板

English version: `README.md`

状态：已实现

这个配方在控制节点上通过云平台 API 更新显式指定的网络地址集合，支持：

- 阿里云 VPC 前缀列表
- 火山云 VPC 前缀列表
- 腾讯云 IP 地址模板
- 腾讯云 IP 地址模板组

腾讯云没有提供与阿里云、火山云相同的 VPC prefix list 原语。因此本配方使用
IP 地址模板表示地址或 CIDR 集合，使用 IP 地址模板组表示 IP 地址模板 ID 的
集合。

## 文件

- `playbook.yml`：可执行的 Ansible playbook
- `update_vpc_prefix_lists.py`：本地 Python 工作流辅助脚本

## 必需变量

- `cloud_provider`：`aliyun`、`volcengine` 或 `tencentcloud`
- `region`：云平台区域 ID
- `resource_kind`：`prefix_list`、`address_template` 或 `address_template_group`
- `resource_id`：已存在的云平台资源 ID
- `entries`：由 `resource_kind` 决定类型的值列表
- `update_mode`：用于计算最终集合的操作

可选变量：

- `target_hosts`：执行主机组，默认 `localhost`

有效的平台与资源类型组合：

| 云平台 | 资源类型 | 条目类型 |
| --- | --- | --- |
| `aliyun` | `prefix_list` | IPv4 或 IPv6 CIDR |
| `volcengine` | `prefix_list` | IPv4 或 IPv6 CIDR |
| `tencentcloud` | `address_template` | IP 地址或 CIDR |
| `tencentcloud` | `address_template_group` | IP 地址模板 ID，例如 `ipm-...` |

`update_mode` 语义：

- `replace`：让资源等于 `entries`；空列表会清空资源
- `append`：把 `entries` 加入当前集合
- `remove`：从当前集合删除 `entries`；不存在的值会被忽略

条目按规范化后的值比较，而不是按云平台列表顺序比较。仅顺序变化不会触发
修改。实现会尽量保留现有顺序，新条目按请求顺序追加。请求中的重复值会在
修改前被拒绝。

## 前置要求

- 控制节点安装 Ansible
- `ansible-playbook` 所用的 Python 环境中安装对应云平台 SDK
- 凭证具有查询和修改所选资源的权限

按需安装依赖：

```bash
# Aliyun
python -m pip install alibabacloud-ecs20140526 alibabacloud-tea-openapi

# Volcengine
python -m pip install volcengine-python-sdk

# Tencent Cloud
python -m pip install tencentcloud-sdk-python-common tencentcloud-sdk-python-vpc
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

# Tencent Cloud
export TENCENTCLOUD_SECRET_ID=AKIDEXAMPLE
export TENCENTCLOUD_SECRET_KEY=SECRETEXAMPLE
export TENCENTCLOUD_TOKEN=TOKENEXAMPLE          # 仅临时凭证需要
```

也可以显式传入等价的 Ansible 变量：

- `aliyun_access_key_id`、`aliyun_access_key_secret`、`aliyun_security_token`
- `volcengine_access_key`、`volcengine_secret_key`、`volcengine_session_token`
- `tencentcloud_secret_id`、`tencentcloud_secret_key`、`tencentcloud_token`

不要提交真实凭证或包含真实主机的 inventory 文件。

需要的平台 API 包括：

- 阿里云：`DescribePrefixListAttributes` 和 `ModifyPrefixList`
- 火山云：`DescribePrefixListEntries` 和 `ModifyPrefixList`
- 腾讯云：`DescribeAddressTemplates` 或 `DescribeAddressTemplateGroups`，
  以及对应的 `Modify...Attribute` API

## 用法

语法检查：

```bash
ansible-playbook -i localhost, --syntax-check \
  cloud-platform-recipes/update-vpc-prefix-lists/playbook.yml
```

替换阿里云前缀列表：

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/update-vpc-prefix-lists/playbook.yml \
  -e '{"cloud_provider":"aliyun","region":"cn-hangzhou","resource_kind":"prefix_list","resource_id":"pl-example","entries":["10.0.0.0/8","192.0.2.0/24"],"update_mode":"replace"}'
```

向火山云前缀列表追加条目：

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/update-vpc-prefix-lists/playbook.yml \
  -e '{"cloud_provider":"volcengine","region":"cn-beijing","resource_kind":"prefix_list","resource_id":"pl-example","entries":["198.51.100.0/24"],"update_mode":"append"}'
```

替换腾讯云 IP 地址模板：

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/update-vpc-prefix-lists/playbook.yml \
  -e '{"cloud_provider":"tencentcloud","region":"ap-guangzhou","resource_kind":"address_template","resource_id":"ipm-example","entries":["203.0.113.10","203.0.113.0/24"],"update_mode":"replace"}'
```

替换腾讯云 IP 地址模板组：

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/update-vpc-prefix-lists/playbook.yml \
  -e '{"cloud_provider":"tencentcloud","region":"ap-guangzhou","resource_kind":"address_template_group","resource_id":"ipmg-example","entries":["ipm-one","ipm-two"],"update_mode":"replace"}'
```

## 输出

playbook 输出统一结果，包含：

- 云平台、资源类型、资源 kind、区域、资源 ID 和更新模式
- 更新前后去重后的条目数量
- 新增和删除数量
- `changed`
- 平台可用时返回的 request ID

输出刻意不打印完整条目列表。

## 行为说明与警告

- 修改前会查询当前状态。
- 最终集合在本地计算。
- 仅当结果集合变化时才提交一次修改请求。
- 这是变更流程，显式拒绝 `--check`。
- 阿里云新增的前缀条目会使用描述 `Ansible prefix list update`；不会比较
  已存在条目的描述。
- 火山云 `ModifyPrefixList` 是异步操作。本配方只提交请求并报告提交结果，
  不等待完成。
- 腾讯云地址模板本身支持范围，但本配方有意只接受单个 IP 地址或 CIDR。
- 删除仍可能被引用的前缀或模板值会影响相关资源。请先在非生产账号验证。
