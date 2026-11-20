# Update Aliyun Cloud Firewall Address Lists

Chinese version: `README.zh-CN.md`

Status: implemented

This control-node recipe updates one existing Aliyun Cloud Firewall IP
or IPv6 address book. It does not create or delete address books and does not
modify firewall rules or policy references.

## Files

- `playbook.yml`: executable Ansible playbook
- `update_aliyun_firewall_address_list.py`: local Python workflow helper

## Required Variables

- `region`: Aliyun region ID
- `resource_id`: existing address-book `GroupUuid`
- `entries`: list of IPv4/IPv6 addresses or CIDRs
- `update_mode`: `replace`, `append`, or `remove`

Optional variables:

- `target_hosts`: execution host group, defaults to `localhost`

The `update_mode` semantics are:

- `replace`: make the address book equal to `entries`; an empty list clears it
- `append`: add `entries` to the current set
- `remove`: remove `entries` from the current set; absent values are ignored

Values are normalized and compared as a set. Reordering alone does not cause a
mutation. Existing order is retained where possible, and new values are appended
in request order. Duplicate requested values are rejected before mutation.

## Entry Restrictions

Entries must be individual IPv4/IPv6 addresses or CIDRs:

```json
["203.0.113.10", "203.0.113.0/24", "2001:db8::/32"]
```

Address ranges, port books, and domain books are not supported. Entries must
match the address family of the selected address book.

## Managed Address Book Restriction

Only manually managed address books are supported. An Aliyun address book with
`AutoAddTagEcs` enabled is rejected.

## Requirements

- Ansible on the control node
- Provider SDKs in the Python environment used by `ansible-playbook`
- Credentials with `cloudfw:DescribeAddressBook` and `cloudfw:ModifyAddressBook`

```bash
python -m pip install alibabacloud-cloudfw20171207 alibabacloud-tea-openapi
```

## Authentication

Export credentials before running the playbook, or pass the equivalent Ansible
variables:

- Environment: `ALIBABA_CLOUD_ACCESS_KEY_ID`, `ALIBABA_CLOUD_ACCESS_KEY_SECRET`, and optional `ALIBABA_CLOUD_SECURITY_TOKEN`
- Ansible: `aliyun_access_key_id`, `aliyun_access_key_secret`, and optional `aliyun_security_token`

Do not commit real credentials or inventory files.

## Usage

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/aliyun/update-firewall-address-lists/playbook.yml \
  -e '{"region":"cn-hangzhou","resource_id":"example-group-uuid","entries":["203.0.113.0/24"],"update_mode":"replace"}'
```

## Output

The playbook prints provider, resource kind, region, resource ID, update mode,
previous/final/added/removed counts, `changed`, and the provider request ID when
available. It does not print the complete address list.

## Safety and Validation

- Current state is queried before mutation.
- One mutation request is submitted only when the resulting set differs.
- `--check` is intentionally rejected.
- Validate with a non-production Cloud Firewall instance and address book.
- Check policy references before removing an address that may still be required.
