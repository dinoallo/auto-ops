# 更新腾讯云地址模板

English version: `README.md`

状态：已实现

这个配方在控制节点上更新一个已存在的腾讯云 VPC IP 地址模板或 IP 地址
模板组。它不会创建或删除模板，也不会管理安全组或策略引用。

## 文件

- `playbook.yml`：可执行的 Ansible playbook
- `update_tencentcloud_address_templates.py`：本地 Python 工作流辅助脚本

## 必需变量

- `region`：腾讯云区域 ID
- `resource_kind`：`address_template` 或 `address_template_group`
- `resource_id`：已存在模板 ID（`ipm-...`）或模板组 ID（`ipmg-...`）
- `entries`：所选类型允许的条目
- `update_mode`：`replace`、`append` 或 `remove`

可选变量：

- `target_hosts`：执行主机组，默认为 `localhost`

有效类型与条目：

| `resource_kind` | 条目类型 |
| --- | --- |
| `address_template` | 单个 IPv4/IPv6 地址或 CIDR |
| `address_template_group` | 腾讯云 IP 地址模板 ID，例如 `ipm-...` |

`update_mode` 语义：

- `replace`：让资源等于 `entries`；空列表会清空列表
- `append`：把 `entries` 加入当前集合
- `remove`：从当前集合删除 `entries`；不存在的值会被忽略

值会先规范化，再按集合比较。仅顺序变化不会触发修改。实现会尽量保留现有
顺序，新值按请求顺序追加。请求中的重复值会在修改前被拒绝。

腾讯云地址模板本身支持地址范围，但本配方有意只接受单个地址或 CIDR。

## 前置要求

- 控制节点安装 Ansible
- `ansible-playbook` 使用的 Python 环境安装腾讯云 SDK
- 凭证具有 VPC `DescribeAddressTemplates`、
  `ModifyAddressTemplateAttribute`、`DescribeAddressTemplateGroups` 和
  `ModifyAddressTemplateGroupAttribute` 权限

```bash
python -m pip install tencentcloud-sdk-python-common tencentcloud-sdk-python-vpc
```

## 认证

运行前导出凭证，或传入等价的 Ansible 变量：

- 环境变量：`TENCENTCLOUD_SECRET_ID`、`TENCENTCLOUD_SECRET_KEY`、可选 `TENCENTCLOUD_TOKEN`
- Ansible：`tencentcloud_secret_id`、`tencentcloud_secret_key`、可选 `tencentcloud_token`

不要提交真实凭证或包含真实主机的 inventory 文件。

## 用法

更新 IP 地址模板：

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/tencentcloud/update-address-templates/playbook.yml \
  -e '{"region":"ap-guangzhou","resource_kind":"address_template","resource_id":"ipm-example","entries":["203.0.113.0/24"],"update_mode":"replace"}'
```

更新 IP 地址模板组：

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/tencentcloud/update-address-templates/playbook.yml \
  -e '{"region":"ap-guangzhou","resource_kind":"address_template_group","resource_id":"ipmg-example","entries":["ipm-one","ipm-two"],"update_mode":"replace"}'
```

## 输出

输出包含云平台、资源类型、区域、资源 ID、更新模式、更新前后与新增删除
数量、`changed`，以及腾讯云 request ID。不会输出完整条目列表。

## 安全与验证

- 修改前会先查询当前状态。
- 仅当结果集合变化时才提交一次修改请求。
- 这是变更流程，显式拒绝 `--check`。
- 删除仍可能被安全组或策略引用的值会影响相关资源。
- 请先在非生产模板上验证。
