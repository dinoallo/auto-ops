# Cloud Platform Recipes

Chinese version: `README.zh-CN.md`

This directory contains cloud-platform-focused recipes for operations that run against provider APIs instead of logging into guest operating systems over SSH.

Current scope:

- create disk snapshots for explicit VM instance targets
- resize multiple explicitly identified Tencent Cloud CBS disks
- keep provider-specific recipes grouped under each cloud platform
- update Cloud Firewall address books and VPC network-address sets by provider
- support provider-native consistency group snapshots when the platform supports them and the recipe implements that path

Current status:

- `aliyun/create-vm-disk-snapshots` is implemented
- `gcp/create-vm-disk-snapshots` is implemented
- `aliyun/update-firewall-address-lists` is implemented
- `aliyun/update-vpc-prefix-lists` is implemented
- `tencentcloud/create-vm-disk-snapshots` is implemented
- `tencentcloud/update-address-templates` is implemented
- `tencentcloud/resize-cloud-disks` is implemented
- `volcengine/update-firewall-address-lists` is implemented
- `volcengine/update-vpc-prefix-lists` is implemented
- `volcengine/create-vm-disk-snapshots` is implemented

## Layout

- `IMPLEMENTATION-PLAN.md`: working implementation notes for the recipe family
- `aliyun/create-vm-disk-snapshots/`: Aliyun ECS snapshot recipe
- `aliyun/update-firewall-address-lists/`: Aliyun Cloud Firewall address-book recipe
- `aliyun/update-vpc-prefix-lists/`: Aliyun VPC prefix-list recipe
- `gcp/create-vm-disk-snapshots/`: GCP Compute Engine snapshot recipe
- `tencentcloud/create-vm-disk-snapshots/`: Tencent Cloud CVM/CBS snapshot recipe
- `tencentcloud/update-address-templates/`: Tencent Cloud address-template recipe
- `tencentcloud/resize-cloud-disks/`: Tencent Cloud CBS disk expansion recipe
- `volcengine/update-firewall-address-lists/`: Volcengine Cloud Firewall address-book recipe
- `volcengine/update-vpc-prefix-lists/`: Volcengine VPC prefix-list recipe
- `volcengine/create-vm-disk-snapshots/`: Volcengine ECS/EBS snapshot recipe

## Common Execution Model

These recipes are expected to:

1. run on the control node, usually with `localhost`
2. authenticate to the cloud provider using a supported local credential source
3. resolve explicit target VM instances
4. discover attached disks
5. create per-disk snapshots, or a provider-native consistency group snapshot when requested and supported
6. return normalized snapshot results

## Shared Variables

The provider implementations are aligned around this common contract:

- `target_instances`: non-empty list of target instance identifiers or references
- `snapshot_name_prefix`: non-empty prefix used to build snapshot names
- `include_boot_disk`: optional, defaults to `true`
- `data_disk_ids`: optional list to limit the snapshot scope
- `use_consistency_group_snapshot`: optional, defaults to `false`
- `wait_for_snapshot_ready`: optional, defaults to `true`
- `snapshot_description`: optional free-form description
- `snapshot_tags`: optional provider-specific labels or tags

Each provider recipe also requires provider-specific context such as region, project, or account scope.

## Address and Prefix List Updates

The provider-local address-set recipes update Aliyun and Volcengine Cloud
Firewall IP/IPv6 address books, Aliyun and Volcengine VPC prefix lists, and
Tencent Cloud IP address templates and template groups. They use `replace`,
`append`, and `remove` modes, compare sets rather than provider ordering, and
skip mutation when converged.

## Tencent Cloud Disk Expansion

The `tencentcloud/resize-cloud-disks` recipe uses an explicit list of CBS disk
IDs and target sizes. It checks current capacity before calling `ResizeDisk`,
skips disks already at the requested size, and never attempts to reduce capacity.

## Consistency Group Support

Verified against official provider documentation on 2026-04-28:

- `aliyun`: supported for eligible same-instance cloud disks
- `gcp`: not supported for standard disk snapshots
- `tencentcloud`: supported through snapshot groups for disks attached to the same CVM instance
- `volcengine`: supported through snapshot consistency groups

For `gcp`, this snapshot recipe rejects `use_consistency_group_snapshot=true`. If multi-disk crash-consistent backup support is needed on GCP, that likely belongs in a separate machine-image recipe instead of a disk-snapshot recipe.

## Validation

Every provider recipe should support at least:

```bash
ansible-playbook -i localhost, --syntax-check cloud-platform-recipes/<provider>/create-vm-disk-snapshots/playbook.yml
```

Use non-production cloud accounts or projects for functional validation.

## Notes

- Provider-native consistency group snapshots are distinct from guest-side application-consistent backups.
- Snapshot retention and cleanup are out of scope for this recipe family.
- GCP target instance references can be plain names, `zone/name`, or full self-links.
