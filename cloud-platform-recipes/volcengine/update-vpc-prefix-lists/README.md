# Update Volcengine VPC Prefix Lists

Chinese version: `README.zh-CN.md`

Status: implemented

This control-node recipe updates one existing Volcengine VPC prefix list.
It does not create or delete prefix lists and does not manage resource
references.

## Files

- `playbook.yml`: executable Ansible playbook
- `update_volcengine_prefix_list.py`: local Python workflow helper

## Required Variables

- `region`: Volcengine region ID
- `resource_id`: existing prefix-list ID
- `entries`: IPv4/IPv6 CIDR list with explicit prefix lengths
- `update_mode`: `replace`, `append`, or `remove`

Optional variables:

- `target_hosts`: execution host group, defaults to `localhost`

The `update_mode` semantics are:

- `replace`: make the prefix list equal to `entries`; an empty list clears it
- `append`: add `entries` to the current set
- `remove`: remove `entries` from the current set; absent values are ignored

CIDRs are normalized and compared as a set. Reordering alone does not cause a
mutation. Existing order is retained where possible, new CIDRs are appended in
request order, and duplicate requested CIDRs are rejected before mutation. A
prefix list cannot mix IPv4 and IPv6 entries.

## Requirements

- Ansible on the control node
- Provider SDKs in the Python environment used by `ansible-playbook`
- Credentials with `VPC DescribePrefixListEntries and ModifyPrefixList`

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
  cloud-platform-recipes/volcengine/update-vpc-prefix-lists/playbook.yml \
  -e '{"region":"cn-beijing","resource_id":"pl-example","entries":["192.0.2.0/24"],"update_mode":"append"}'
```

## Output

The playbook prints provider, resource kind, region, resource ID, update mode,
previous/final/added/removed counts, `changed`, and the provider request ID when
available. It does not print the complete prefix list.

## Behavior Notes and Warnings

- Current state is queried before mutation.
- One mutation request is submitted only when the resulting set differs.
- Added entries receive the description `Ansible prefix list update`; existing descriptions are not compared.
- `--check` is intentionally rejected.
- `ModifyPrefixList` is asynchronous. The recipe reports submission and does not wait for completion.
- Removing a prefix can affect resources that reference it. Validate in a non-production account first.
