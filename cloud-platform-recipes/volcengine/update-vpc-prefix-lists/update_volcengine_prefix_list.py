#!/usr/bin/env python3
"""Update a Volcengine VPC prefix list."""

from __future__ import annotations

import ipaddress
import json
import os
import sys
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set

REQUEST_ENV = "RECIPE_REQUEST_JSON"
UPDATE_MODES = ("replace", "append", "remove")
VOLCENGINE_PAGE_SIZE = 100


class RecipeError(RuntimeError):
    """A user-facing request or workflow validation error."""


def main() -> int:
    try:
        request = load_request()
        validate_request(request)
        result = run_volcengine(request)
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


def volcengine_credentials() -> Dict[str, Optional[str]]:
    return {
        "access_key": required_env("VOLCENGINE_ACCESS_KEY"),
        "secret_key": required_env("VOLCENGINE_SECRET_KEY"),
        "session_token": os.environ.get("VOLCENGINE_SESSION_TOKEN") or None,
    }


def run_volcengine(request: Mapping[str, Any]) -> Dict[str, Any]:
    from volcenginesdkcore.api_client import ApiClient
    from volcenginesdkcore.configuration import Configuration
    from volcenginesdkvpc.api.vpc_api import VPCApi
    from volcenginesdkvpc.models.add_prefix_list_entry_for_modify_prefix_list_input import (
        AddPrefixListEntryForModifyPrefixListInput,
    )
    from volcenginesdkvpc.models.describe_prefix_list_entries_request import (
        DescribePrefixListEntriesRequest,
    )
    from volcenginesdkvpc.models.modify_prefix_list_request import ModifyPrefixListRequest
    from volcenginesdkvpc.models.remove_prefix_list_entry_for_modify_prefix_list_input import (
        RemovePrefixListEntryForModifyPrefixListInput,
    )

    credentials = volcengine_credentials()
    configuration = Configuration()
    configuration.ak = credentials["access_key"]
    configuration.sk = credentials["secret_key"]
    configuration.session_token = credentials["session_token"]
    configuration.region = request["region"]
    client = VPCApi(ApiClient(configuration))

    raw_entries: List[Any] = []
    next_token: Optional[str] = None
    seen_tokens: Set[str] = set()
    request_id: Optional[str] = None
    while True:
        response = client.describe_prefix_list_entries(
            DescribePrefixListEntriesRequest(
                prefix_list_id=request["resource_id"],
                max_results=VOLCENGINE_PAGE_SIZE,
                next_token=next_token,
            )
        )
        request_id = getattr(response, "request_id", request_id)
        raw_entries.extend(list(getattr(response, "prefix_list_entries", None) or []))
        next_token = getattr(response, "next_token", None) or None
        if not next_token or next_token in seen_tokens:
            break
        seen_tokens.add(next_token)

    current_entries = normalize_existing_cidrs(
        (getattr(entry, "cidr", "") for entry in raw_entries), context="The Volcengine prefix list"
    )
    versions = {ipaddress.ip_network(entry).version for entry in current_entries + request["entries"]}
    if len(versions) > 1:
        raise RecipeError("A Volcengine prefix list cannot mix IPv4 and IPv6 CIDRs.")
    plan = plan_update(
        current_entries=current_entries,
        requested_entries=request["entries"],
        update_mode=request["update_mode"],
    )

    if plan["changed"]:
        mutation = client.modify_prefix_list(
            ModifyPrefixListRequest(
                prefix_list_id=request["resource_id"],
                add_prefix_list_entries=[
                    AddPrefixListEntryForModifyPrefixListInput(
                        cidr=entry,
                        description="Ansible prefix list update",
                    )
                    for entry in plan["additions"]
                ],
                remove_prefix_list_entries=[
                    RemovePrefixListEntryForModifyPrefixListInput(cidr=entry)
                    for entry in plan["removals"]
                ],
            )
        )
        request_id = getattr(mutation, "request_id", request_id)

    return normalized_result(request=request, plan=plan, request_id=request_id)


def normalized_result(
    *, request: Mapping[str, Any], plan: Mapping[str, Any], request_id: Optional[str]
) -> Dict[str, Any]:
    return {
        "provider": "volcengine",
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
