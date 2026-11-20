#!/usr/bin/env python3
"""Update Aliyun/Volcengine prefix lists and Tencent address templates.

The playbook passes structured input through RECIPE_REQUEST_JSON. Credentials
are read from environment variables supplied by Ansible or inherited from the
invoking shell.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import sys
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set

REQUEST_ENV = "RECIPE_REQUEST_JSON"
PROVIDERS = ("aliyun", "volcengine", "tencentcloud")
RESOURCE_KINDS = ("prefix_list", "address_template", "address_template_group")
UPDATE_MODES = ("replace", "append", "remove")
ALIYUN_PREFIX_DESCRIPTION = "Ansible prefix list update"
VOLCENGINE_PAGE_SIZE = 100
TENCENT_TEMPLATE_ID = re.compile(r"^ipm-[A-Za-z0-9]+$")


class RecipeError(RuntimeError):
    """A user-facing request or workflow validation error."""


def main() -> int:
    try:
        request = load_request()
        validate_request(request)
        if request["cloud_provider"] == "aliyun":
            result = run_aliyun(request)
        elif request["cloud_provider"] == "volcengine":
            result = run_volcengine(request)
        else:
            result = run_tencentcloud(request)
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
    for field in ("cloud_provider", "region", "resource_kind", "resource_id", "update_mode"):
        value = request.get(field)
        if not isinstance(value, str) or not value.strip():
            raise RecipeError(f"Set {field} to a non-empty string.")

    request["cloud_provider"] = request["cloud_provider"].strip()
    request["region"] = request["region"].strip()
    request["resource_kind"] = request["resource_kind"].strip()
    request["resource_id"] = request["resource_id"].strip()
    request["update_mode"] = request["update_mode"].strip()

    if request["cloud_provider"] not in PROVIDERS:
        raise RecipeError("cloud_provider must be aliyun, volcengine, or tencentcloud.")
    if request["resource_kind"] not in RESOURCE_KINDS:
        raise RecipeError(
            "resource_kind must be prefix_list, address_template, or address_template_group."
        )
    if request["update_mode"] not in UPDATE_MODES:
        raise RecipeError("update_mode must be replace, append, or remove.")
    if request["resource_kind"] == "prefix_list" and request["cloud_provider"] not in (
        "aliyun",
        "volcengine",
    ):
        raise RecipeError("prefix_list is supported by aliyun and volcengine only.")
    if request["resource_kind"] != "prefix_list" and request["cloud_provider"] != "tencentcloud":
        raise RecipeError("Tencent address template kinds are supported by tencentcloud only.")

    raw_entries = request.get("entries")
    if not isinstance(raw_entries, list):
        raise RecipeError("entries must be a JSON list.")
    if request["update_mode"] in ("append", "remove") and not raw_entries:
        raise RecipeError("entries must not be empty for append or remove mode.")

    normalizer = (
        normalize_template_id_entry
        if request["resource_kind"] == "address_template_group"
        else normalize_cidr_entry
        if request["resource_kind"] == "prefix_list"
        else normalize_address_entry
    )
    normalized: List[str] = []
    seen: Set[str] = set()
    for index, entry in enumerate(raw_entries):
        normalized_entry = normalizer(entry, index=index)
        if normalized_entry in seen:
            raise RecipeError(f"entries contains a duplicate value after normalization: {normalized_entry}.")
        seen.add(normalized_entry)
        normalized.append(normalized_entry)
    request["entries"] = normalized

    if request["resource_kind"] == "prefix_list":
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


def normalize_address_entry(entry: Any, *, index: Optional[int] = None) -> str:
    position = f"entries[{index}]" if index is not None else "an entry"
    if not isinstance(entry, str) or not entry.strip():
        raise RecipeError(f"{position} must be a non-empty IP address or CIDR string.")
    try:
        network = ipaddress.ip_network(entry.strip(), strict=False)
    except ValueError as exc:
        raise RecipeError(f"{position} is not a valid IP address or CIDR: {entry!r}") from exc
    return str(network)


def normalize_template_id_entry(entry: Any, *, index: Optional[int] = None) -> str:
    position = f"entries[{index}]" if index is not None else "an entry"
    if not isinstance(entry, str) or not entry.strip():
        raise RecipeError(f"{position} must be a non-empty Tencent IP address template ID.")
    value = entry.strip()
    if not TENCENT_TEMPLATE_ID.fullmatch(value):
        raise RecipeError(f"{position} must be an IP address template ID such as ipm-xxxxxxxx.")
    return value


def normalize_existing_cidrs(entries: Iterable[Any], *, context: str) -> List[str]:
    return dedupe_existing(
        (normalize_cidr(entry, index=index) for index, entry in enumerate(entries)), context=context
    )


def normalize_existing_addresses(entries: Iterable[Any], *, context: str) -> List[str]:
    return dedupe_existing(
        (normalize_address_entry(entry, index=index) for index, entry in enumerate(entries)),
        context=context,
    )


def normalize_existing_template_ids(entries: Iterable[Any], *, context: str) -> List[str]:
    return dedupe_existing(
        (normalize_template_id_entry(entry, index=index) for index, entry in enumerate(entries)),
        context=context,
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


def tencent_credentials() -> Dict[str, Optional[str]]:
    return {
        "secret_id": required_env("TENCENTCLOUD_SECRET_ID"),
        "secret_key": required_env("TENCENTCLOUD_SECRET_KEY"),
        "token": os.environ.get("TENCENTCLOUD_TOKEN") or None,
    }


def run_tencentcloud(request: Mapping[str, Any]) -> Dict[str, Any]:
    from tencentcloud.common import credential
    from tencentcloud.vpc.v20170312 import models, vpc_client

    credentials = tencent_credentials()
    cred = credential.Credential(
        credentials["secret_id"], credentials["secret_key"], credentials["token"]
    )
    client = vpc_client.VpcClient(cred, request["region"])

    if request["resource_kind"] == "address_template":
        describe = models.DescribeAddressTemplatesRequest()
        describe.Filters = [
            models.Filter(Name="address-template-id", Values=[request["resource_id"]])
        ]
        describe.Limit = "1"
        response = client.DescribeAddressTemplates(describe)
        matches = list(response.AddressTemplateSet or [])
        require_single_resource(matches, request["resource_id"], "Tencent IP address template")
        resource = matches[0]
        raw_addresses = list(resource.AddressSet or [])
        current_entries = normalize_existing_addresses(
            raw_addresses, context="The Tencent IP address template"
        )
        plan = plan_update(
            current_entries=current_entries,
            requested_entries=request["entries"],
            update_mode=request["update_mode"],
        )
        request_id = response.RequestId
        if plan["changed"]:
            mutation_request = models.ModifyAddressTemplateAttributeRequest()
            mutation_request.AddressTemplateId = request["resource_id"]
            mutation_request.Addresses = plan["final_entries"]
            mutation = client.ModifyAddressTemplateAttribute(mutation_request)
            request_id = mutation.RequestId
    else:
        describe = models.DescribeAddressTemplateGroupsRequest()
        describe.Filters = [
            models.Filter(Name="address-template-group-id", Values=[request["resource_id"]])
        ]
        describe.Limit = "1"
        response = client.DescribeAddressTemplateGroups(describe)
        matches = list(response.AddressTemplateGroupSet or [])
        require_single_resource(matches, request["resource_id"], "Tencent IP address template group")
        resource = matches[0]
        current_entries = normalize_existing_template_ids(
            list(resource.AddressTemplateIdSet or []),
            context="The Tencent IP address template group",
        )
        plan = plan_update(
            current_entries=current_entries,
            requested_entries=request["entries"],
            update_mode=request["update_mode"],
        )
        request_id = response.RequestId
        if plan["changed"]:
            mutation_request = models.ModifyAddressTemplateGroupAttributeRequest()
            mutation_request.AddressTemplateGroupId = request["resource_id"]
            mutation_request.AddressTemplateIds = plan["final_entries"]
            mutation = client.ModifyAddressTemplateGroupAttribute(mutation_request)
            request_id = mutation.RequestId

    return normalized_result(request=request, plan=plan, request_id=request_id)


def require_single_resource(matches: Sequence[Any], resource_id: str, label: str) -> None:
    if len(matches) != 1:
        raise RecipeError(f"{label} {resource_id} was not found or was not unique.")


def normalized_result(
    *, request: Mapping[str, Any], plan: Mapping[str, Any], request_id: Optional[str]
) -> Dict[str, Any]:
    return {
        "provider": request["cloud_provider"],
        "resource_type": "vpc",
        "resource_kind": request["resource_kind"],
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
