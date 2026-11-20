#!/usr/bin/env python3
"""Update an Aliyun VPC prefix list."""

from __future__ import annotations

import ipaddress
import json
import os
import sys
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set

REQUEST_ENV = "RECIPE_REQUEST_JSON"
UPDATE_MODES = ("replace", "append", "remove")
ALIYUN_PREFIX_DESCRIPTION = "Ansible prefix list update"


class RecipeError(RuntimeError):
    """A user-facing request or workflow validation error."""


def main() -> int:
    try:
        request = load_request()
        validate_request(request)
        result = run_aliyun(request)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except RecipeError as exc:
        print(f"recipe error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # SDK/API failures.
        print(f"cloud SDK/API error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 3


def load_request() -> Dict[str, Any]:
    raw = os.environ.get(REQUEST_ENV)
    if not raw:
        raise RecipeError(f"Set {REQUEST_ENV} to a JSON request object.")
    try:
        request = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RecipeError(f"{REQUEST_ENV} is not valid JSON: {exc}") from exc
    if not isinstance(request, dict):
        raise RecipeError(f"{REQUEST_ENV} must contain a JSON object.")
    return request


def validate_request(request: Mapping[str, Any]) -> None:
    for field in ("region", "resource_id", "update_mode"):
        value = request.get(field)
        if not isinstance(value, str) or not value.strip():
            raise RecipeError(f"Set {field} to a non-empty string.")

    request["region"] = request["region"].strip()
    request["resource_id"] = request["resource_id"].strip()
    request["update_mode"] = request["update_mode"].strip()

    if request["update_mode"] not in UPDATE_MODES:
        raise RecipeError("update_mode must be replace, append, or remove.")

    raw_entries = request.get("entries")
    if not isinstance(raw_entries, list):
        raise RecipeError("entries must be a JSON list.")
    if request["update_mode"] in ("append", "remove") and not raw_entries:
        raise RecipeError("entries must not be empty for append or remove mode.")

    normalized: List[str] = []
    seen: Set[str] = set()
    for index, entry in enumerate(raw_entries):
        normalized_entry = normalize_cidr_entry(entry, index=index)
        if normalized_entry in seen:
            raise RecipeError(f"entries contains a duplicate CIDR after normalization: {normalized_entry}.")
        seen.add(normalized_entry)
        normalized.append(normalized_entry)
    request["entries"] = normalized

    versions = {ipaddress.ip_network(entry).version for entry in normalized}
    if len(versions) > 1:
        raise RecipeError("A prefix list cannot mix IPv4 and IPv6 CIDRs.")


def normalize_cidr_entry(entry: Any, *, index: Optional[int] = None) -> str:
    position = f"entries[{index}]" if index is not None else "an entry"
    if not isinstance(entry, str) or not entry.strip():
        raise RecipeError(f"{position} must be a non-empty CIDR string.")
    if "/" not in entry:
        raise RecipeError(f"{position} must include an explicit prefix length, for example 192.0.2.0/24.")
    try:
        network = ipaddress.ip_network(entry.strip(), strict=False)
    except ValueError as exc:
        raise RecipeError(f"{position} is not a valid CIDR: {entry!r}") from exc
    return str(network)


def normalize_existing_cidrs(entries: Iterable[Any], *, context: str) -> List[str]:
    return dedupe_existing(
        (normalize_cidr(entry, index=index) for index, entry in enumerate(entries)), context=context
    )


def dedupe_existing(entries: Iterable[str], *, context: str) -> List[str]:
    result: List[str] = []
    seen: Set[str] = set()
    for index, entry in enumerate(entries):
        if not entry:
            raise RecipeError(f"{context} contains an empty existing entry at index {index}.")
        if entry not in seen:
            seen.add(entry)
            result.append(entry)
    return result


def plan_update(
    *, current_entries: Sequence[str], requested_entries: Sequence[str], update_mode: str
) -> Dict[str, Any]:
    current_set = set(current_entries)
    requested_set = set(requested_entries)

    if update_mode == "replace":
        target_set = requested_set
    elif update_mode == "append":
        target_set = current_set | requested_set
    else:
        target_set = current_set - requested_set

    additions = target_set - current_set
    removals = current_set - target_set
    retained = [entry for entry in current_entries if entry in target_set]
    already_present = [entry for entry in requested_entries if entry in current_set]
    final = retained + [entry for entry in requested_entries if entry not in already_present]

    return {
        "previous_count": len(current_set),
        "final_count": len(target_set),
        "added_count": len(additions),
        "removed_count": len(removals),
        "changed": bool(additions or removals),
        "final_entries": final,
        "additions": sorted(additions),
        "removals": sorted(removals),
    }


def required_env(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise RecipeError(f"Set {name} in the environment or through the matching Ansible variable.")
    return value


def aliyun_credentials() -> Dict[str, Optional[str]]:
    return {
        "access_key_id": required_env("ALIBABA_CLOUD_ACCESS_KEY_ID"),
        "access_key_secret": required_env("ALIBABA_CLOUD_ACCESS_KEY_SECRET"),
        "security_token": os.environ.get("ALIBABA_CLOUD_SECURITY_TOKEN") or None,
    }


def run_aliyun(request: Mapping[str, Any]) -> Dict[str, Any]:
    from alibabacloud_ecs20140526 import models as ecs_models
    from alibabacloud_ecs20140526.client import Client as EcsClient
    from alibabacloud_tea_openapi import models as open_api_models

    credentials = aliyun_credentials()
    config = open_api_models.Config(
        access_key_id=credentials["access_key_id"],
        access_key_secret=credentials["access_key_secret"],
        security_token=credentials["security_token"],
        region_id=request["region"],
        endpoint=f"ecs.{request['region']}.aliyuncs.com",
    )
    client = EcsClient(config)
    response = client.describe_prefix_list_attributes(
        ecs_models.DescribePrefixListAttributesRequest(
            region_id=request["region"],
            prefix_list_id=request["resource_id"],
        )
    )
    body = response.body
    request_id = getattr(body, "request_id", None)
    address_family = getattr(body, "address_family", None)
    if address_family not in ("IPv4", "IPv6"):
        raise RecipeError(f"Aliyun returned an unsupported prefix list AddressFamily={address_family!r}.")
    expected_version = 6 if address_family == "IPv6" else 4

    entries_wrapper = getattr(body, "entries", None)
    raw_entries = list(getattr(entries_wrapper, "entry", None) or [])
    current_entries = normalize_existing_cidrs(
        (getattr(entry, "cidr", "") for entry in raw_entries), context="The Aliyun prefix list"
    )
    ensure_one_family(
        current_entries + request["entries"],
        expected_version=expected_version,
        context=f"Aliyun prefix list AddressFamily={address_family}",
    )
    plan = plan_update(
        current_entries=current_entries,
        requested_entries=request["entries"],
        update_mode=request["update_mode"],
    )

    if plan["changed"]:
        mutation = client.modify_prefix_list(
            ecs_models.ModifyPrefixListRequest(
                region_id=request["region"],
                prefix_list_id=request["resource_id"],
                add_entry=[
                    ecs_models.ModifyPrefixListRequestAddEntry(
                        cidr=entry,
                        description=ALIYUN_PREFIX_DESCRIPTION,
                    )
                    for entry in plan["additions"]
                ],
                remove_entry=[
                    ecs_models.ModifyPrefixListRequestRemoveEntry(cidr=entry)
                    for entry in plan["removals"]
                ],
            )
        )
        request_id = getattr(getattr(mutation, "body", None), "request_id", request_id)

    return normalized_result(request=request, plan=plan, request_id=request_id)


def ensure_one_family(entries: Sequence[str], *, expected_version: int, context: str) -> None:
    invalid = [entry for entry in entries if ipaddress.ip_network(entry).version != expected_version]
    if invalid:
        raise RecipeError(f"{context} cannot contain: " + ", ".join(invalid))


def normalized_result(
    *, request: Mapping[str, Any], plan: Mapping[str, Any], request_id: Optional[str]
) -> Dict[str, Any]:
    return {
        "provider": "aliyun",
        "resource_type": "vpc",
        "resource_kind": "prefix_list",
        "resource_id": request["resource_id"],
        "region": request["region"],
        "update_mode": request["update_mode"],
        "previous_count": plan["previous_count"],
        "final_count": plan["final_count"],
        "added_count": plan["added_count"],
        "removed_count": plan["removed_count"],
        "changed": plan["changed"],
        "request_id": request_id,
    }


if __name__ == "__main__":
    sys.exit(main())
