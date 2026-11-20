# Update VPC Prefix Lists and Tencent Address Templates

Chinese version: `README.zh-CN.md`

Status: implemented

This control-node recipe updates explicit network-address sets through provider
APIs. It supports:

- Aliyun VPC prefix lists
- Volcengine VPC prefix lists
- Tencent Cloud IP address templates
- Tencent Cloud IP address template groups

Tencent Cloud does not provide the same VPC prefix-list primitive as Aliyun and
Volcengine in this workflow. An IP address template is used for an address or
CIDR set; an address template group is used for a set of IP address template IDs.

## Files

- `playbook.yml`: executable Ansible playbook
- `update_vpc_prefix_lists.py`: local Python workflow helper

## Required Variables

- `cloud_provider`: `aliyun`, `volcengine`, or `tencentcloud`
- `region`: provider region ID
- `resource_kind`: `prefix_list`, `address_template`, or `address_template_group`
- `resource_id`: existing provider resource ID
- `entries`: list of values allowed by `resource_kind`
- `update_mode`: operation used to calculate the final set

Optional variables:

- `target_hosts`: execution host group, defaults to `localhost`

Valid provider and kind combinations:

| Provider | Resource kind | Entry type |
| --- | --- | --- |
| `aliyun` | `prefix_list` | IPv4 or IPv6 CIDR |
| `volcengine` | `prefix_list` | IPv4 or IPv6 CIDR |
| `tencentcloud` | `address_template` | IP address or CIDR |
| `tencentcloud` | `address_template_group` | IP address template ID, such as `ipm-...` |

The `update_mode` semantics are:

- `replace`: make the resource equal to `entries`; an empty list clears it
- `append`: add `entries` to the current set
- `remove`: remove `entries` from the current set; absent values are ignored

Entries are compared by normalized value, not cloud list order. A reorder-only
result is unchanged. Existing order is retained where possible and new entries
are appended in request order. Duplicate requested values are rejected before
mutation.

## Requirements

- Ansible on the control node
- Provider SDKs in the same Python environment used by `ansible-playbook`
- Credentials with permission to describe and modify the selected resource

Install dependencies as needed:

```bash
# Aliyun
python -m pip install alibabacloud-ecs20140526 alibabacloud-tea-openapi

# Volcengine
python -m pip install volcengine-python-sdk

# Tencent Cloud
python -m pip install tencentcloud-sdk-python-common tencentcloud-sdk-python-vpc
```

## Authentication

Export credentials before running the playbook:

```bash
# Aliyun
export ALIBABA_CLOUD_ACCESS_KEY_ID=AKEXAMPLE
export ALIBABA_CLOUD_ACCESS_KEY_SECRET=SECRETEXAMPLE
export ALIBABA_CLOUD_SECURITY_TOKEN=TOKENEXAMPLE  # temporary credentials only

# Volcengine
export VOLCENGINE_ACCESS_KEY=AKEXAMPLE
export VOLCENGINE_SECRET_KEY=SECRETEXAMPLE
export VOLCENGINE_SESSION_TOKEN=TOKENEXAMPLE     # temporary credentials only

# Tencent Cloud
export TENCENTCLOUD_SECRET_ID=AKIDEXAMPLE
export TENCENTCLOUD_SECRET_KEY=SECRETEXAMPLE
export TENCENTCLOUD_TOKEN=TOKENEXAMPLE          # temporary credentials only
```

Equivalent Ansible variables can also be passed explicitly:

- `aliyun_access_key_id`, `aliyun_access_key_secret`, `aliyun_security_token`
- `volcengine_access_key`, `volcengine_secret_key`, `volcengine_session_token`
- `tencentcloud_secret_id`, `tencentcloud_secret_key`, `tencentcloud_token`

Do not commit real credentials or inventory files.

Required provider APIs include:

- Aliyun: `DescribePrefixListAttributes` and `ModifyPrefixList`
- Volcengine: `DescribePrefixListEntries` and `ModifyPrefixList`
- Tencent Cloud: `DescribeAddressTemplates` or
  `DescribeAddressTemplateGroups`, plus the matching `Modify...Attribute` API

## Usage

Syntax check:

```bash
ansible-playbook -i localhost, --syntax-check \
  cloud-platform-recipes/update-vpc-prefix-lists/playbook.yml
```

Replace an Aliyun prefix list:

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/update-vpc-prefix-lists/playbook.yml \
  -e '{"cloud_provider":"aliyun","region":"cn-hangzhou","resource_kind":"prefix_list","resource_id":"pl-example","entries":["10.0.0.0/8","192.0.2.0/24"],"update_mode":"replace"}'
```

Append to a Volcengine prefix list:

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/update-vpc-prefix-lists/playbook.yml \
  -e '{"cloud_provider":"volcengine","region":"cn-beijing","resource_kind":"prefix_list","resource_id":"pl-example","entries":["198.51.100.0/24"],"update_mode":"append"}'
```

Replace a Tencent Cloud IP address template:

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/update-vpc-prefix-lists/playbook.yml \
  -e '{"cloud_provider":"tencentcloud","region":"ap-guangzhou","resource_kind":"address_template","resource_id":"ipm-example","entries":["203.0.113.10","203.0.113.0/24"],"update_mode":"replace"}'
```

Replace a Tencent Cloud IP address template group:

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/update-vpc-prefix-lists/playbook.yml \
  -e '{"cloud_provider":"tencentcloud","region":"ap-guangzhou","resource_kind":"address_template_group","resource_id":"ipmg-example","entries":["ipm-one","ipm-two"],"update_mode":"replace"}'
```

## Output

The playbook prints a normalized result containing:

- provider, resource type, resource kind, region, resource ID, and update mode
- previous and final unique entry counts
- added and removed counts
- `changed`
- provider request ID when available

It deliberately does not print the complete entry list.

## Behavior Notes and Warnings

- Current state is queried before mutation.
- The final set is calculated locally.
- One mutation request is submitted only when the resulting set differs.
- `--check` is explicitly rejected because this is a mutating workflow.
- Aliyun prefix-list additions receive the description
  `Ansible prefix list update`; existing entry descriptions are not compared.
- Volcengine `ModifyPrefixList` is asynchronous. This recipe submits the
  request and reports submission; it does not wait for completion.
- Tencent address-template entries support provider ranges, but this recipe
  intentionally accepts only individual IP addresses or CIDRs.
- Removing a prefix or template value can affect resources that reference it.
  Validate in a non-production account first.
