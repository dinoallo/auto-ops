# Update Cloud Firewall Address Lists on Aliyun and Volcengine

Chinese version: `README.zh-CN.md`

Status: implemented

This control-node recipe updates an existing Cloud Firewall address book through
the provider API. It supports:

- Aliyun Cloud Firewall IP and IPv6 address books
- Volcengine Cloud Firewall IP and IPv6 address books

It does not create or delete address books, and it does not manage firewall
rules or policy references.

## Files

- `playbook.yml`: executable Ansible playbook
- `update_firewall_address_lists.py`: local Python workflow helper

## Required Variables

- `cloud_provider`: `aliyun` or `volcengine`
- `region`: provider region ID
- `resource_id`: existing address book `GroupUuid`
- `entries`: list of IPv4/IPv6 addresses or CIDRs
- `update_mode`: operation used to calculate the final set

Optional variables:

- `target_hosts`: execution host group, defaults to `localhost`
- `cloud_firewall_id`: Volcengine Cloud Firewall instance ID when the account
  requires it for scoped API calls

The `update_mode` semantics are:

- `replace`: make the address book equal to `entries`; an empty list clears it
- `append`: add `entries` to the current set
- `remove`: remove `entries` from the current set; absent values are ignored

Entries are compared by normalized network value, not by cloud list order.
A reorder-only result is unchanged. Existing order is retained where possible,
and new entries are appended in request order. Duplicate requested values are
rejected before any mutation.

## Entry Restrictions

Entries must be individual IPv4 or IPv6 addresses or CIDRs. Examples:

```json
["203.0.113.10", "203.0.113.0/24", "2001:db8::/32"]
```

This recipe intentionally rejects address ranges such as `203.0.113.1-203.0.113.10`
and does not manage port or domain address books. All entries must match the
address family of the selected IP or IPv6 address book.

## Managed Address Book Restrictions

Only manually managed address books can be modified:

- Aliyun address books with `AutoAddTagEcs` enabled are rejected.
- Volcengine address books whose `AutoUpdateType` is not `Manual` are rejected,
  including tag-managed books.

For Volcengine, the helper pages through address books and matches the returned
`GroupUuid` locally. The provider's `Query` field searches names, descriptions,
and address contents; it cannot select a book by UUID.

## Requirements

- Ansible on the control node
- Provider SDKs in the same Python environment used by `ansible-playbook`
- Credentials with permission to describe and modify the address book

Install dependencies as needed:

```bash
python -m pip install \
  alibabacloud-cloudfw20171207 \
  alibabacloud-tea-openapi
python -m pip install volcengine-python-sdk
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
```

Equivalent Ansible variables can also be passed explicitly:

- `aliyun_access_key_id`, `aliyun_access_key_secret`, `aliyun_security_token`
- `volcengine_access_key`, `volcengine_secret_key`, `volcengine_session_token`

Do not commit real credentials or inventory files.

The following provider permissions are required:

- Aliyun: `cloudfw:DescribeAddressBook` and `cloudfw:ModifyAddressBook`
- Volcengine: `DescribeAddressBook` and `ModifyAddressBook` for Cloud Firewall

## Usage

Syntax check:

```bash
ansible-playbook -i localhost, --syntax-check \
  cloud-platform-recipes/update-firewall-address-lists/playbook.yml
```

Replace an Aliyun address book:

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/update-firewall-address-lists/playbook.yml \
  -e '{"cloud_provider":"aliyun","region":"cn-hangzhou","resource_id":"example-group-uuid","entries":["203.0.113.0/24","198.51.100.10"],"update_mode":"replace"}'
```

Append entries to a Volcengine address book:

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/update-firewall-address-lists/playbook.yml \
  -e '{"cloud_provider":"volcengine","region":"cn-beijing","resource_id":"example-group-uuid","entries":["203.0.113.0/24"],"update_mode":"append"}'
```

For a Volcengine instance-scoped address book, add `cloud_firewall_id`.

## Output

The playbook prints a normalized result containing:

- provider, resource kind, region, resource ID, and update mode
- previous and final unique entry counts
- added and removed counts
- `changed`
- provider request ID when available

It deliberately does not print the complete address list.

## Safety and Validation

- The recipe queries current state before submitting a mutation.
- It sends one mutation call only when the resulting set differs.
- `--check` is explicitly rejected because this is a mutating workflow.
- Validate with a non-production Cloud Firewall instance and address book first.
- Check policy references before removing addresses that may still be required.
