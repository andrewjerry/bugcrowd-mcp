"""Async Bugcrowd JSON:API client with strict input validation and read-only guardrails."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from typing import Any

import httpx

DEFAULT_API_BASE_URL = "https://api.bugcrowd.com"
DEFAULT_API_VERSION = "2025-04-23"
DEFAULT_TIMEOUT_SECONDS = 30.0

_RESOURCE_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_PARAM_KEY_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
_TRUTHY_VALUES = frozenset({"1", "true", "yes"})
_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class ReadOnlyModeError(PermissionError):
    """Raised when a mutating Bugcrowd API operation is attempted in read-only mode."""


class InvalidResourceIdError(ValueError):
    """Raised when a resource ID fails path-segment validation."""


def parse_read_only_env(value: str | None) -> bool:
    """Parse BUGCROWD_READ_ONLY truthy values (1, true, yes; case-insensitive)."""
    if value is None:
        return False
    return value.strip().lower() in _TRUTHY_VALUES


def validate_resource_id(resource_id: str) -> str:
    """Validate a single Bugcrowd resource ID before interpolating it into a URL path.

    Only ASCII alphanumerics, `.`, `_`, and `-` are permitted, and dot-traversal
    sequences (`..`, or a bare `.`) are rejected.
    """
    if not isinstance(resource_id, str) or not resource_id:
        raise InvalidResourceIdError("Resource ID must be a non-empty string.")
    if resource_id == "." or ".." in resource_id:
        raise InvalidResourceIdError(f"Resource ID contains disallowed traversal: {resource_id!r}")
    if not _RESOURCE_ID_RE.fullmatch(resource_id):
        raise InvalidResourceIdError(f"Resource ID contains disallowed characters: {resource_id!r}")
    return resource_id


def _validate_param_key(key: str, prefix: str) -> str:
    if not key or not _PARAM_KEY_RE.fullmatch(key):
        raise ValueError(f"Invalid {prefix} parameter key: {key!r}")
    return key


def build_query_params(
    *,
    filter_params: Mapping[str, str] | None = None,
    page_limit: int | None = None,
    page_offset: int | None = None,
    include: str | None = None,
    fields: Mapping[str, str] | None = None,
    sort: str | None = None,
) -> dict[str, str]:
    """Serialize typed query arguments into Bugcrowd JSON:API query parameters."""
    params: dict[str, str] = {}

    if filter_params:
        for key, value in filter_params.items():
            safe_key = _validate_param_key(key, "filter")
            params[f"filter[{safe_key}]"] = str(value)

    if page_limit is not None:
        if isinstance(page_limit, bool) or page_limit < 1:
            raise ValueError("page_limit must be a positive integer.")
        params["page[limit]"] = str(page_limit)

    if page_offset is not None:
        if isinstance(page_offset, bool) or page_offset < 0:
            raise ValueError("page_offset must be a non-negative integer.")
        params["page[offset]"] = str(page_offset)

    if include is not None:
        if not include.strip():
            raise ValueError("include must not be blank.")
        params["include"] = include.strip()

    if fields:
        for resource_type, field_list in fields.items():
            safe_type = _validate_param_key(resource_type, "fields")
            params[f"fields[{safe_type}]"] = str(field_list)

    if sort is not None:
        if not sort.strip():
            raise ValueError("sort must not be blank.")
        params["sort"] = sort.strip()

    return params


_DEFAULT_PORTS = {"http": 80, "https": 443}


def _url_origin(url: httpx.URL) -> tuple[str, str, int | None]:
    scheme = url.scheme.lower()
    host = url.host.lower()
    port = url.port if url.port is not None else _DEFAULT_PORTS.get(scheme)
    return (scheme, host, port)


class BugcrowdClient:
    """Async HTTP client for the Bugcrowd REST API (JSON:API v2025-04-23).

    Credentials are read from constructor arguments when supplied, falling back to
    `BUGCROWD_API_USERNAME` and `BUGCROWD_API_PASSWORD` environment variables at
    request time.
    """

    def __init__(
        self,
        *,
        username: str | None = None,
        password: str | None = None,
        base_url: str = DEFAULT_API_BASE_URL,
        api_version: str = DEFAULT_API_VERSION,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        allow_insecure_http: bool = False,
        read_only: bool | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        normalized_base_url = base_url.rstrip("/")
        parsed_base = httpx.URL(normalized_base_url)
        if parsed_base.scheme not in _DEFAULT_PORTS or not parsed_base.host:
            raise ValueError(f"base_url must be an absolute http(s) URL: {base_url!r}")
        if parsed_base.scheme != "https" and not allow_insecure_http:
            raise ValueError(
                f"base_url must use https:// unless allow_insecure_http=True: {base_url!r}"
            )

        self._username = username
        self._password = password
        self.base_url = normalized_base_url
        self._base_origin = _url_origin(parsed_base)
        self.allow_insecure_http = allow_insecure_http
        self.api_version = api_version
        self.timeout = timeout
        self._read_only_override = read_only
        self._transport = transport

    @property
    def read_only(self) -> bool:
        """Whether mutating requests are currently blocked."""
        if self._read_only_override is not None:
            return self._read_only_override
        return parse_read_only_env(os.getenv("BUGCROWD_READ_ONLY"))

    def _resolve_credentials(self) -> tuple[str, str]:
        username = (
            self._username if self._username is not None else os.getenv("BUGCROWD_API_USERNAME")
        )
        password = (
            self._password if self._password is not None else os.getenv("BUGCROWD_API_PASSWORD")
        )
        if not username or not password:
            raise RuntimeError(
                "BUGCROWD_API_USERNAME and BUGCROWD_API_PASSWORD must be set "
                "before calling the API."
            )
        return username, password

    def _item_path(self, collection: str, resource_id: str) -> str:
        safe_id = validate_resource_id(resource_id)
        return f"/{collection}/{safe_id}"

    async def request(
        self,
        method: str,
        endpoint: str,
        *,
        params: Mapping[str, str] | None = None,
        json: Mapping[str, Any] | None = None,
        mutating: bool | None = None,
    ) -> Any:
        """Send an authenticated request to the Bugcrowd REST API."""
        normalized_method = method.upper()
        is_mutating = normalized_method in _MUTATING_METHODS if mutating is None else mutating

        # Enforce read-only guard before credential lookup or network I/O.
        if is_mutating and self.read_only:
            raise ReadOnlyModeError(
                f"Blocked {normalized_method} {endpoint}: server is running in read-only mode."
            )

        username, password = self._resolve_credentials()
        if not endpoint.startswith("/") or endpoint.startswith("//") or "\\" in endpoint:
            raise ValueError(
                f"Endpoint must be a single-slash relative path without backslashes: {endpoint!r}"
            )

        headers = {
            "Accept": "application/vnd.bugcrowd+json",
            "Authorization": f"Token {username}:{password}",
            "Bugcrowd-Version": self.api_version,
        }

        async with httpx.AsyncClient(
            base_url=self.base_url,
            timeout=self.timeout,
            transport=self._transport,
        ) as http:
            req = http.build_request(
                normalized_method,
                endpoint,
                headers=headers,
                params=params or None,
                json=json,
            )
            if _url_origin(req.url) != self._base_origin:
                raise ValueError(f"Resolved URL origin does not match base_url: {str(req.url)!r}")
            response = await http.send(req)
            response.raise_for_status()
            if response.status_code == 204 or not response.content:
                return None
            return response.json()

    async def _list(
        self,
        collection: str,
        *,
        filter_params: Mapping[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        params = build_query_params(
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )
        return await self.request("GET", f"/{collection}", params=params, mutating=False)

    async def _get(
        self,
        collection: str,
        resource_id: str,
        *,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
    ) -> Any:
        path = self._item_path(collection, resource_id)
        params = build_query_params(include=include, fields=fields)
        return await self.request("GET", path, params=params, mutating=False)

    # Programs
    async def list_programs(
        self,
        *,
        filter_params: Mapping[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        return await self._list(
            "programs",
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    async def get_program(
        self,
        resource_id: str,
        *,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
    ) -> Any:
        return await self._get("programs", resource_id, include=include, fields=fields)

    # Submissions
    async def list_submissions(
        self,
        *,
        filter_params: Mapping[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        return await self._list(
            "submissions",
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    async def get_submission(
        self,
        resource_id: str,
        *,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
    ) -> Any:
        return await self._get("submissions", resource_id, include=include, fields=fields)

    async def create_submission(self, data: Mapping[str, Any]) -> Any:
        return await self.request("POST", "/submissions", json=data, mutating=True)

    async def update_submission(self, resource_id: str, data: Mapping[str, Any]) -> Any:
        path = self._item_path("submissions", resource_id)
        return await self.request("PATCH", path, json=data, mutating=True)

    async def delete_submission(self, resource_id: str) -> Any:
        path = self._item_path("submissions", resource_id)
        return await self.request("DELETE", path, mutating=True)

    # Submission activities
    async def list_submission_activities(
        self,
        *,
        filter_params: Mapping[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        return await self._list(
            "submission_activities",
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    async def get_submission_activity(
        self,
        resource_id: str,
        *,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
    ) -> Any:
        return await self._get("submission_activities", resource_id, include=include, fields=fields)

    # Submission comments
    async def list_submission_comments(
        self,
        *,
        filter_params: Mapping[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        return await self._list(
            "submission_comments",
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    async def get_submission_comment(
        self,
        resource_id: str,
        *,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
    ) -> Any:
        return await self._get("submission_comments", resource_id, include=include, fields=fields)

    # Target groups
    async def list_target_groups(
        self,
        *,
        filter_params: Mapping[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        return await self._list(
            "target_groups",
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    async def get_target_group(
        self,
        resource_id: str,
        *,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
    ) -> Any:
        return await self._get("target_groups", resource_id, include=include, fields=fields)

    # Organizations
    async def list_organizations(
        self,
        *,
        filter_params: Mapping[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        return await self._list(
            "organizations",
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    async def get_organization(
        self,
        resource_id: str,
        *,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
    ) -> Any:
        return await self._get("organizations", resource_id, include=include, fields=fields)

    # Users
    async def list_users(
        self,
        *,
        filter_params: Mapping[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        return await self._list(
            "users",
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    async def get_user(
        self,
        resource_id: str,
        *,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
    ) -> Any:
        return await self._get("users", resource_id, include=include, fields=fields)

    # Reports
    async def list_reports(
        self,
        *,
        filter_params: Mapping[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        return await self._list(
            "reports",
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    async def get_report(
        self,
        resource_id: str,
        *,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
    ) -> Any:
        return await self._get("reports", resource_id, include=include, fields=fields)

    # Monetary rewards
    async def list_monetary_rewards(
        self,
        *,
        filter_params: Mapping[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        return await self._list(
            "monetary_rewards",
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    async def get_monetary_reward(
        self,
        resource_id: str,
        *,
        include: str | None = None,
        fields: Mapping[str, str] | None = None,
    ) -> Any:
        return await self._get("monetary_rewards", resource_id, include=include, fields=fields)
