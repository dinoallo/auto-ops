# Update Volcengine Cloud Firewall Address Lists

Chinese version: `README.zh-CN.md`

Status: implemented

This control-node recipe updates one existing Volcengine Cloud Firewall IP
or IPv6 address book. It does not create or delete address books and does not
modify firewall rules or policy references.

## Files

- `playbook.yml`: executable Ansible playbook
- `update_volcengine_firewall_address_list.py`: local Python workflow helper

## Required Variables

- `region`: Volcengine region ID
- `resource_id`: existing address-book `GroupUuid`
- `entries`: list of IPv4/IPv6 addresses or CIDRs
- `update_mode`: `replace`, `append`, or `remove`

Optional variables:

- `target_hosts`: execution host group, defaults to `localhost`
- `cloud_firewall_id`: Cloud Firewall instance ID when the account requires instance filtering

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

Only address books with `AutoUpdateType=Manual` are supported. Tag-managed books
are rejected. The helper pages address books and matches `GroupUuid` locally
because `Query` searches names, descriptions, and addresses rather than UUIDs.
Cloud Firewall is a global product; the SDK is configured to sign with
`cn-beijing` while `region` is retained in normalized output.

## Requirements

- Ansible on the control node
- Provider SDKs in the Python environment used by `ansible-playbook`
- Credentials with `Cloud Firewall DescribeAddressBook and ModifyAddressBook`

```bash
python -m pip install volcengine-python-sdk
```

## Authentication

Export credentials before running the playbook, or pass the equivalent Ansible
variables:

- Environment: `VOLCENGINE_ACCESS_KEY`, `VOLCENGINE_SECRET_KEY`, and optional `VOLCENGINE_SESSION_TOKEN`
- Ansible: `volcengine_access_key`, `volcengine_secret_key`, and optional `volcengine_session_token`

Do not commit real credentials or inventory files.

## Usage

```bash
ansible-playbook \
  -i localhost, \
  cloud-platform-recipes/volcengine/update-firewall-address-lists/playbook.yml \
  -e '{"region":"cn-beijing","resource_id":"example-group-uuid","entries":["203.0.113.0/24"],"update_mode":"replace"}'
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
