#!/usr/bin/env python3
"""Update Aliyun or Volcengine Cloud Firewall address books.

The playbook passes structured input through RECIPE_REQUEST_JSON so values do
not appear in a process command line. Credentials are read from environment
variables supplied by Ansible or inherited from the invoking shell.
"""

from __future__ import annotations

import ipaddress
import json
import os
import sys
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set

REQUEST_ENV = "RECIPE_REQUEST_JSON"
ALIYUN_PROVIDER = "aliyun"
VOLCENGINE_PROVIDER = "volcengine"
UPDATE_MODES = ("replace", "append", "remove")
ALIYUN_PAGE_SIZE = 50
VOLCENGINE_PAGE_SIZE = 1000


class RecipeError(RuntimeError):
    """A user-facing request or workflow validation error."""


def main() -> int:
    try:
        request = load_request()
        validate_request(request)
        if request["cloud_provider"] == ALIYUN_PROVIDER:
            result = run_aliyun(request)
        else:
            result = run_volcengine(request)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except RecipeError as exc:
        print(f"recipe error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # SDK failures and provider API failures.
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
    for field in ("cloud_provider", "region", "resource_id", "update_mode"):
        value = request.get(field)
        if not isinstance(value, str) or not value.strip():
            raise RecipeError(f"Set {field} to a non-empty string.")

    request["cloud_provider"] = request["cloud_provider"].strip()
    request["region"] = request["region"].strip()
    request["resource_id"] = request["resource_id"].strip()
    request["update_mode"] = request["update_mode"].strip()

    if request["cloud_provider"] not in (ALIYUN_PROVIDER, VOLCENGINE_PROVIDER):
        raise RecipeError("cloud_provider must be aliyun or volcengine.")
    if request["update_mode"] not in UPDATE_MODES:
        raise RecipeError("update_mode must be replace, append, or remove.")
    if request["cloud_provider"] == VOLCENGINE_PROVIDER:
        cloud_firewall_id = request.get("cloud_firewall_id")
        if cloud_firewall_id is not None and (
            not isinstance(cloud_firewall_id, str) or not cloud_firewall_id.strip()
        ):
            raise RecipeError("Set cloud_firewall_id to a non-empty string or omit it.")
        request["cloud_firewall_id"] = (
            cloud_firewall_id.strip() if isinstance(cloud_firewall_id, str) else None
        )

    raw_entries = request.get("entries")
    if not isinstance(raw_entries, list):
        raise RecipeError("entries must be a JSON list.")
    if request["update_mode"] in ("append", "remove") and not raw_entries:
        raise RecipeError("entries must not be empty for append or remove mode.")

    normalized: List[str] = []
    seen: Set[str] = set()
    for index, entry in enumerate(raw_entries):
        normalized_entry = normalize_address_entry(entry, index=index)
        if normalized_entry in seen:
            raise RecipeError(
                f"entries contains duplicate address or CIDR {normalized_entry} after normalization."
            )
        seen.add(normalized_entry)
        normalized.append(normalized_entry)
    request["entries"] = normalized


def normalize_address_entry(entry: Any, *, index: Optional[int] = None) -> str:
    position = f"entries[{index}]" if index is not None else "an entry"
    if not isinstance(entry, str) or not entry.strip():
        raise RecipeError(f"{position} must be a non-empty IP address or CIDR string.")
    try:
        network = ipaddress.ip_network(entry.strip(), strict=False)
    except ValueError as exc:
        raise RecipeError(
            f"{position} is not a valid IPv4/IPv6 address or CIDR: {entry!r}"
        ) from exc
    return str(network)


def normalize_existing_entries(
    entries: Iterable[Any], *, provider: str, group_type: Optional[str] = None
) -> List[str]:
    normalized: List[str] = []
    seen: Set[str] = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, str) or not entry.strip():
            raise RecipeError(
                f"The {provider} address book contains an empty existing entry at index {index}."
            )
        value = normalize_address_entry(entry, index=index)
        family_name = "ipv6" if ipaddress.ip_network(value).version == 6 else "ip"
        if group_type in ("ip", "ipv6") and family_name != group_type:
            raise RecipeError(
                f"The {provider} address book entry {value} does not match GroupType={group_type}."
            )
        if value not in seen:
            seen.add(value)
            normalized.append(value)
    return normalized


def plan_update(
    *, current_entries: Sequence[str], requested_entries: Sequence[str], update_mode: str
) -> Dict[str, Any]:
    current = normalize_existing_entries(current_entries, provider="current")
    requested = normalize_existing_entries(requested_entries, provider="requested")
    current_set = set(current)
    requested_set = set(requested)

    if update_mode == "replace":
        target_set = requested_set
    elif update_mode == "append":
        target_set = current_set | requested_set
    else:
        target_set = current_set - requested_set

    additions = target_set - current_set
    removals = current_set - target_set
    # Keep the provider's current ordering for retained entries, then append new
    # entries in the user's requested order. Set equality controls changed state.
    retained = [entry for entry in current if entry in target_set]
    existing_added = [entry for entry in requested if entry in current_set]
    final = retained + [entry for entry in requested if entry not in existing_added]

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


def aliyun_credentials() -> Dict[str, Optional[str]]:
    access_key_id = required_env("ALIBABA_CLOUD_ACCESS_KEY_ID")
    access_key_secret = required_env("ALIBABA_CLOUD_ACCESS_KEY_SECRET")
    return {
        "access_key_id": access_key_id,
        "access_key_secret": access_key_secret,
        "security_token": os.environ.get("ALIBABA_CLOUD_SECURITY_TOKEN") or None,
    }


def required_env(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise RecipeError(f"Set {name} in the environment or through the matching Ansible variable.")
    return value


def run_aliyun(request: Mapping[str, Any]) -> Dict[str, Any]:
    from alibabacloud_cloudfw20171207 import models as cloudfw_models
    from alibabacloud_cloudfw20171207.client import Client
    from alibabacloud_tea_openapi import models as open_api_models

    credentials = aliyun_credentials()
    config = open_api_models.Config(
        access_key_id=credentials["access_key_id"],
        access_key_secret=credentials["access_key_secret"],
        security_token=credentials["security_token"],
        region_id=request["region"],
        endpoint=f"cloudfw.{request['region']}.aliyuncs.com",
    )
    client = Client(config)

    address_book: Optional[Any] = None
    request_id: Optional[str] = None
    page = 1
    while True:
        response = client.describe_address_book(
            cloudfw_models.DescribeAddressBookRequest(
                group_uuid=request["resource_id"],
                current_page=str(page),
                page_size=str(ALIYUN_PAGE_SIZE),
            )
        )
        body = response.body
        request_id = getattr(body, "request_id", request_id)
        books = list(getattr(body, "acls", None) or [])
        matches = [book for book in books if getattr(book, "group_uuid", None) == request["resource_id"]]
        if len(matches) > 1:
            raise RecipeError("Aliyun returned more than one address book for the requested GroupUuid.")
        if matches:
            address_book = matches[0]
            break
        try:
            total_count = int(getattr(body, "total_count", "0") or 0)
        except (TypeError, ValueError) as exc:
            raise RecipeError("Aliyun returned an invalid TotalCount while describing address books.") from exc
        if page * ALIYUN_PAGE_SIZE >= total_count or not books:
            break
        page += 1

    if address_book is None:
        raise RecipeError(f"Aliyun Cloud Firewall address book {request['resource_id']} was not found.")

    group_type = getattr(address_book, "group_type", None)
    if group_type not in ("ip", "ipv6"):
        raise RecipeError(
            f"Only IP or IPv6 address books are supported; GroupType={group_type!r} was returned."
        )
    if int(getattr(address_book, "auto_add_tag_ecs", 0) or 0):
        raise RecipeError("Only manually managed Aliyun address books are supported.")
    raw_entries = getattr(address_book, "address_list", None) or []
    if isinstance(raw_entries, str):
        raw_entries = [item for item in raw_entries.split(",") if item]
    current_entries = normalize_existing_entries(
        raw_entries, provider="Aliyun", group_type=group_type
    )
    requested_entries = filter_entries_by_family(request["entries"], expected_group_type=group_type)
    plan = plan_update(
        current_entries=current_entries,
        requested_entries=requested_entries,
        update_mode=request["update_mode"],
    )

    if plan["changed"]:
        response = client.modify_address_book(
            cloudfw_models.ModifyAddressBookRequest(
                group_uuid=request["resource_id"],
                group_name=getattr(address_book, "group_name", None),
                description=getattr(address_book, "description", None) or "",
                address_list=",".join(plan["final_entries"]),
                modify_mode="Cover",
            )
        )
        request_id = getattr(getattr(response, "body", None), "request_id", request_id)

    return normalized_result(
        request=request,
        plan=plan,
        request_id=request_id,
    )


def filter_entries_by_family(entries: Sequence[str], *, expected_group_type: str) -> List[str]:
    expected_version = 6 if expected_group_type == "ipv6" else 4
    invalid = [
        entry
        for entry in entries
        if ipaddress.ip_network(entry).version != expected_version
    ]
    if invalid:
        raise RecipeError(
            f"entries contains an address family not allowed by GroupType={expected_group_type}: "
            + ", ".join(invalid)
        )
    return list(entries)


def volcengine_credentials() -> Dict[str, Optional[str]]:
    return {
        "access_key": required_env("VOLCENGINE_ACCESS_KEY"),
        "secret_key": required_env("VOLCENGINE_SECRET_KEY"),
        "session_token": os.environ.get("VOLCENGINE_SESSION_TOKEN") or None,
    }


def run_volcengine(request: Mapping[str, Any]) -> Dict[str, Any]:
    from volcenginesdkcore.api_client import ApiClient
    from volcenginesdkcore.configuration import Configuration
    from volcenginesdkfwcenter.api.fwcenter_api import FWCENTERApi
    from volcenginesdkfwcenter.models.describe_address_book_request import DescribeAddressBookRequest
    from volcenginesdkfwcenter.models.modify_address_book_request import ModifyAddressBookRequest

    credentials = volcengine_credentials()
    configuration = Configuration()
    configuration.ak = credentials["access_key"]
    configuration.sk = credentials["secret_key"]
    configuration.session_token = credentials["session_token"]
    # Cloud Firewall is a global Volcengine product and signs with cn-beijing.
    configuration.region = "cn-beijing"
    client = FWCENTERApi(ApiClient(configuration))

    address_book: Optional[Any] = None
    page_number = 1
    while True:
        response = client.describe_address_book(
            DescribeAddressBookRequest(
                page_number=page_number,
                page_size=VOLCENGINE_PAGE_SIZE,
                cloud_firewall_id=request.get("cloud_firewall_id"),
            )
        )
        books = list(getattr(response, "data", None) or [])
        matches = [book for book in books if getattr(book, "group_uuid", None) == request["resource_id"]]
        if len(matches) > 1:
            raise RecipeError("Volcengine returned more than one address book for the requested GroupUuid.")
        if matches:
            address_book = matches[0]
            break
        try:
            total_count = int(getattr(response, "total_count", 0) or 0)
        except (TypeError, ValueError) as exc:
            raise RecipeError("Volcengine returned an invalid TotalCount while describing address books.") from exc
        if page_number * VOLCENGINE_PAGE_SIZE >= total_count or not books:
            break
        page_number += 1

    if address_book is None:
        raise RecipeError(f"Volcengine Cloud Firewall address book {request['resource_id']} was not found.")

    group_type = getattr(address_book, "group_type", None)
    if group_type not in ("ip", "ipv6"):
        raise RecipeError(
            f"Only IP or IPv6 address books are supported; GroupType={group_type!r} was returned."
        )
    if getattr(address_book, "auto_update_type", "Manual") != "Manual":
        raise RecipeError("Only manually managed Volcengine address books are supported.")
    raw_entries = getattr(address_book, "address_list", None) or []
    current_entries = normalize_existing_entries(
        raw_entries, provider="Volcengine", group_type=group_type
    )
    requested_entries = filter_entries_by_family(request["entries"], expected_group_type=group_type)
    plan = plan_update(
        current_entries=current_entries,
        requested_entries=requested_entries,
        update_mode=request["update_mode"],
    )

    request_id: Optional[str] = None
    if plan["changed"]:
        client.modify_address_book(
            ModifyAddressBookRequest(
                group_uuid=request["resource_id"],
                group_name=getattr(address_book, "group_name", None),
                description=getattr(address_book, "description", None) or "",
                address_list=plan["final_entries"],
                cloud_firewall_id=request.get("cloud_firewall_id"),
            )
        )

    return normalized_result(
        request=request,
        plan=plan,
        request_id=request_id,
    )


def normalized_result(
    *, request: Mapping[str, Any], plan: Mapping[str, Any], request_id: Optional[str]
) -> Dict[str, Any]:
    return {
        "provider": request["cloud_provider"],
        "resource_type": "cloud_firewall",
        "resource_kind": "address_book",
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
