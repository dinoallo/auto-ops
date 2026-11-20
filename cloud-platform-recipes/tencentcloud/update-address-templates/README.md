# Update Tencent Cloud Address Templates

Chinese version: `README.zh-CN.md`

Status: implemented

This control-node recipe updates an existing Tencent Cloud VPC IP address
template or IP address template group. It does not create or delete templates
and does not manage security-group or policy references.

## Files

- `playbook.yml`: executable Ansible playbook
- `update_tencentcloud_address_templates.py`: local Python workflow helper

## Required Variables

- `region`: Tencent Cloud region ID
- `resource_kind`: `address_template` or `address_template_group`
- `resource_id`: existing template ID (`ipm-...`) or template-group ID (`ipmg-...`)
- `entries`: allowed values for the selected kind
- `update_mode`: `replace`, `append`, or `remove`

Optional variables:

- `target_hosts`: execution host group, defaults to `localhost`

Valid kinds and entry types:

| `resource_kind` | Entry type |
| --- | --- |
| `address_template` | individual IPv4/IPv6 address or CIDR |
| `address_template_group` | Tencent IP address-template IDs, such as `ipm-...` |

The `update_mode` semantics are:

- `replace`: make the resource equal to `entries`; an empty list clears it
- `append`: add `entries` to the current set
- `remove`: remove `entries` from the current set; absent values are ignored

Values are normalized and compared as a set. Reordering alone does not cause a
mutation. Existing order is retained where possible, new values are appended in
request order, and duplicate requested values are rejected before mutation.

Tencent address templates can contain provider address ranges, but this recipe
intentionally accepts only individual addresses or CIDRs.

## Requirements

- Ansible on the control node
- Tencent Cloud SDKs in the Python environment used by `ansible-playbook`
- Credentials with VPC `DescribeAddressTemplates`,
  `ModifyAddressTemplateAttribute`, `DescribeAddressTemplateGroups`, and
  `ModifyAddressTemplateGroupAttribute` permissions

```bash
python -m pip install tencentcloud-sdk-python-common tencentcloud-sdk-python-vpc
```

## Authentication

Export credentials before running the playbook, or pass the equivalent Ansible
variables:

- Environment: `TENCENTCLOUD_SECRET_ID`, `TENCENTCLOUD_SECRET_KEY`, and optional `TENCENTCLOUD_TOKEN`
- Ansible: `tencentcloud_secret_id`, `tencentcloud_secret_key`, and optional `tencentcloud_token`

Do not commit real credentials or inventory files.

## Usage

Update an IP address template:

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/tencentcloud/update-address-templates/playbook.yml \
  -e '{"region":"ap-guangzhou","resource_kind":"address_template","resource_id":"ipm-example","entries":["203.0.113.0/24"],"update_mode":"replace"}'
```

Update an IP address-template group:

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/tencentcloud/update-address-templates/playbook.yml \
  -e '{"region":"ap-guangzhou","resource_kind":"address_template_group","resource_id":"ipmg-example","entries":["ipm-one","ipm-two"],"update_mode":"replace"}'
```

## Output

The playbook prints provider, resource kind, region, resource ID, update mode,
previous/final/added/removed counts, `changed`, and the Tencent request ID. It
does not print the complete entry list.

## Safety and Validation

- Current state is queried before mutation.
- One mutation request is submitted only when the resulting set differs.
- `--check` is intentionally rejected.
- Removing a value can affect security groups or policies that reference it.
- Validate with non-production templates first.
