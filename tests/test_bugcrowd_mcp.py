"""Unit and regression tests for bugcrowd-mcp using httpx.MockTransport."""

from __future__ import annotations

import inspect
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from bugcrowd_mcp import (
    DEFAULT_API_VERSION,
    BugcrowdClient,
    InvalidResourceIdError,
    ReadOnlyModeError,
    build_query_params,
    create_server,
    parse_args,
    parse_read_only_env,
    validate_resource_id,
)
from bugcrowd_mcp import server as server_mod


def _fake_cred(label: str) -> str:
    """Build synthetic test credentials dynamically to avoid static secret signatures."""
    return "-".join(("demo", label, "0001"))


class RecordingTransport(httpx.AsyncBaseTransport):
    """Captures outgoing requests and serves configurable synthetic responses."""

    def __init__(
        self,
        *,
        status_code: int = 200,
        json_body: Any = None,
        empty_body: bool = False,
    ) -> None:
        self.requests: list[httpx.Request] = []
        self.status_code = status_code
        self.json_body = (
            json_body if json_body is not None else {"data": [], "meta": {"total_hits": 0}}
        )
        self.empty_body = empty_body

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.empty_body or self.status_code == 204:
            return httpx.Response(self.status_code, request=request)
        return httpx.Response(self.status_code, json=self.json_body, request=request)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[None] | None:
    monkeypatch.delenv("BUGCROWD_API_USERNAME", raising=False)
    monkeypatch.delenv("BUGCROWD_API_PASSWORD", raising=False)
    monkeypatch.delenv("BUGCROWD_READ_ONLY", raising=False)
    return None


@pytest.mark.anyio
async def test_auth_and_version_headers() -> None:
    user = _fake_cred("user")
    passwd = _fake_cred("pass")
    transport = RecordingTransport(json_body={"data": [{"id": "prog-1", "type": "program"}]})
    client = BugcrowdClient(username=user, password=passwd, transport=transport)

    result = await client.list_programs()

    assert result == {"data": [{"id": "prog-1", "type": "program"}]}
    assert len(transport.requests) == 1
    req = transport.requests[0]
    assert req.method == "GET"
    assert str(req.url) == "https://api.bugcrowd.com/programs"
    assert req.headers["authorization"] == f"Token {user}:{passwd}"
    assert req.headers["accept"] == "application/vnd.bugcrowd+json"
    assert req.headers["bugcrowd-version"] == DEFAULT_API_VERSION


@pytest.mark.anyio
async def test_custom_base_url_and_api_version() -> None:
    transport = RecordingTransport()
    client = BugcrowdClient(
        username=_fake_cred("user"),
        password=_fake_cred("pass"),
        base_url="https://api.example.com/",
        api_version="2026-01-01",
        transport=transport,
    )

    await client.list_organizations()

    req = transport.requests[0]
    assert str(req.url) == "https://api.example.com/organizations"
    assert req.headers["bugcrowd-version"] == "2026-01-01"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("username", "password"),
    [
        (None, None),
        ("only-user", None),
        (None, "only-pass"),
        ("", "pass"),
        ("user", ""),
    ],
)
async def test_missing_credentials_fail_closed(
    username: str | None,
    password: str | None,
) -> None:
    transport = RecordingTransport()
    client = BugcrowdClient(username=username, password=password, transport=transport)

    with pytest.raises(RuntimeError, match="BUGCROWD_API_USERNAME"):
        await client.list_programs()

    assert transport.requests == []


@pytest.mark.anyio
async def test_typed_query_param_serialization() -> None:
    transport = RecordingTransport()
    client = BugcrowdClient(
        username=_fake_cred("user"),
        password=_fake_cred("pass"),
        transport=transport,
    )

    await client.list_submissions(
        filter_params={"state": "new", "program_id": "prog-42"},
        page_limit=25,
        page_offset=50,
        include="program,claim_ticket",
        fields={"submission": "title,severity", "program": "name"},
        sort="-submitted_at",
    )

    req = transport.requests[0]
    params = dict(req.url.params)
    assert params == {
        "filter[state]": "new",
        "filter[program_id]": "prog-42",
        "page[limit]": "25",
        "page[offset]": "50",
        "include": "program,claim_ticket",
        "fields[submission]": "title,severity",
        "fields[program]": "name",
        "sort": "-submitted_at",
    }


@pytest.mark.parametrize(
    "kwargs",
    [
        {"page_limit": 0},
        {"page_limit": -5},
        {"page_limit": True},
        {"page_offset": -1},
        {"page_offset": False},
        {"include": "   "},
        {"sort": ""},
        {"filter_params": {"bad[key]": "1"}},
        {"fields": {"bad/type": "id"}},
    ],
)
def test_build_query_params_rejects_invalid_values(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        build_query_params(**kwargs)


@pytest.mark.anyio
@pytest.mark.parametrize("raw_value", ["1", "true", "TRUE", "yes", " Yes "])
async def test_read_only_env_blocks_mutations_before_http(
    monkeypatch: pytest.MonkeyPatch,
    raw_value: str,
) -> None:
    monkeypatch.setenv("BUGCROWD_READ_ONLY", raw_value)
    transport = RecordingTransport()
    client = BugcrowdClient(transport=transport)

    assert client.read_only is True

    payload = {"data": {"type": "submission", "attributes": {"title": "Test finding"}}}
    with pytest.raises(ReadOnlyModeError) as exc_create:
        await client.create_submission(payload)
    assert isinstance(exc_create.value, PermissionError)

    with pytest.raises(ReadOnlyModeError):
        await client.update_submission("sub-123", payload)

    with pytest.raises(ReadOnlyModeError):
        await client.delete_submission("sub-123")

    # No HTTP requests made and no credential error masked read-only denial.
    assert transport.requests == []


@pytest.mark.anyio
@pytest.mark.parametrize("raw_value", [None, "", "0", "false", "no", "maybe"])
async def test_read_only_env_falsey_allows_mutation(
    monkeypatch: pytest.MonkeyPatch,
    raw_value: str | None,
) -> None:
    if raw_value is not None:
        monkeypatch.setenv("BUGCROWD_READ_ONLY", raw_value)
    assert parse_read_only_env(raw_value) is False

    transport = RecordingTransport(status_code=204, empty_body=True)
    client = BugcrowdClient(
        username=_fake_cred("user"),
        password=_fake_cred("pass"),
        transport=transport,
    )

    result = await client.delete_submission("sub-123")

    assert result is None
    assert len(transport.requests) == 1
    assert transport.requests[0].method == "DELETE"
    assert str(transport.requests[0].url) == "https://api.bugcrowd.com/submissions/sub-123"


@pytest.mark.anyio
async def test_read_only_flag_blocks_mutations_even_when_env_false(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BUGCROWD_READ_ONLY", "false")
    transport = RecordingTransport()
    client = BugcrowdClient(
        username=_fake_cred("user"),
        password=_fake_cred("pass"),
        read_only=True,
        transport=transport,
    )

    with pytest.raises(ReadOnlyModeError):
        await client.create_submission({"data": {"type": "submission"}})

    assert transport.requests == []


@pytest.mark.parametrize(
    "bad_id",
    [
        "",
        ".",
        "..",
        "foo..bar",
        "../organizations",
        "abc/def",
        "abc\\def",
        "abc?filter[state]=all",
        "abc#fragment",
        "abc def",
        "abc\ndef",
        "abc%2fdef",
    ],
)
def test_validate_resource_id_rejects_traversal_and_injection(bad_id: str) -> None:
    with pytest.raises(InvalidResourceIdError):
        validate_resource_id(bad_id)


@pytest.mark.parametrize(
    "good_id", ["me", "prog-123", "00000000-0000-4000-8000-000000000001", "v1.2_alpha"]
)
def test_validate_resource_id_accepts_safe_ids(good_id: str) -> None:
    assert validate_resource_id(good_id) == good_id


@pytest.mark.anyio
async def test_path_injection_blocked_before_http() -> None:
    transport = RecordingTransport()
    client = BugcrowdClient(
        username=_fake_cred("user"),
        password=_fake_cred("pass"),
        transport=transport,
    )

    with pytest.raises(InvalidResourceIdError):
        await client.get_program("../users/me")
    with pytest.raises(InvalidResourceIdError):
        await client.update_submission("id?x=1", {"data": {}})
    with pytest.raises(InvalidResourceIdError):
        await client.delete_submission("id/extra")

    assert transport.requests == []


@pytest.mark.anyio
@pytest.mark.parametrize("status_code", [401, 404, 429, 500])
async def test_http_error_propagation(status_code: int) -> None:
    transport = RecordingTransport(
        status_code=status_code,
        json_body={"errors": [{"title": "Request failed"}]},
    )
    client = BugcrowdClient(
        username=_fake_cred("user"),
        password=_fake_cred("pass"),
        transport=transport,
    )

    with pytest.raises(httpx.HTTPStatusError) as exc_info:
        await client.get_program("prog-1")

    assert exc_info.value.response.status_code == status_code


@pytest.mark.anyio
async def test_create_and_update_submission_send_json_body() -> None:
    transport = RecordingTransport(json_body={"data": {"id": "sub-9", "type": "submission"}})
    client = BugcrowdClient(
        username=_fake_cred("user"),
        password=_fake_cred("pass"),
        transport=transport,
    )
    body = {"data": {"type": "submission", "attributes": {"title": "Reflected XSS"}}}

    await client.create_submission(body)
    await client.update_submission("sub-9", {"data": {"attributes": {"severity": "P3"}}})

    assert transport.requests[0].method == "POST"
    assert json.loads(transport.requests[0].content) == body
    assert transport.requests[1].method == "PATCH"
    assert str(transport.requests[1].url) == "https://api.bugcrowd.com/submissions/sub-9"


@pytest.mark.anyio
async def test_fastmcp_tools_have_no_var_keyword_and_dispatch_correctly() -> None:
    transport = RecordingTransport(json_body={"data": [{"id": "prog-1", "type": "program"}]})
    client = BugcrowdClient(
        username=_fake_cred("user"),
        password=_fake_cred("pass"),
        read_only=True,
        transport=transport,
    )
    mcp = create_server(client)

    tools = await mcp.list_tools()
    tool_names = {tool.name for tool in tools}
    expected_tools = {
        "list_programs",
        "get_program",
        "list_submissions",
        "get_submission",
        "create_submission",
        "update_submission",
        "delete_submission",
        "list_submission_activities",
        "get_submission_activity",
        "list_submission_comments",
        "get_submission_comment",
        "list_target_groups",
        "get_target_group",
        "list_organizations",
        "get_organization",
        "list_users",
        "get_user",
        "list_reports",
        "get_report",
        "list_monetary_rewards",
        "get_monetary_reward",
    }
    assert tool_names == expected_tools

    # Confirm no registered tool accepts **kwargs.
    for tool in tools:
        sig = inspect.signature(mcp._tool_manager.get_tool(tool.name).fn)  # type: ignore[union-attr]
        for param in sig.parameters.values():
            assert param.kind is not inspect.Parameter.VAR_KEYWORD, (
                f"Tool {tool.name} must not accept **kwargs"
            )
        if tool.name.startswith("list_"):
            assert set(sig.parameters) == {
                "filter_params",
                "page_limit",
                "page_offset",
                "include",
                "fields",
                "sort",
            }

    # Verify tool execution routes typed params through client.
    await mcp.call_tool("list_programs", {"filter_params": {"state": "active"}, "page_limit": 5})
    assert dict(transport.requests[0].url.params) == {
        "filter[state]": "active",
        "page[limit]": "5",
    }

    # Verify read-only guard rejects mutating MCP tool call without sending HTTP.
    with pytest.raises(Exception, match="read-only"):
        await mcp.call_tool("create_submission", {"data": {"type": "submission"}})
    assert len(transport.requests) == 1


def test_parse_args_read_only() -> None:
    assert parse_args([]).read_only is False
    assert parse_args(["--read-only"]).read_only is True


def test_main_wires_read_only_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    class FakeServer:
        def run(self) -> None:
            captured["ran"] = True

    def fake_create_server(client: BugcrowdClient) -> FakeServer:
        captured["read_only"] = client.read_only
        return FakeServer()

    monkeypatch.setattr(server_mod, "create_server", fake_create_server)
    server_mod.main(["--read-only"])

    assert captured == {"read_only": True, "ran": True}


def test_main_wires_read_only_env(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    class FakeServer:
        def run(self) -> None:
            captured["ran"] = True

    def fake_create_server(client: BugcrowdClient) -> FakeServer:
        captured["read_only"] = client.read_only
        return FakeServer()

    monkeypatch.setenv("BUGCROWD_READ_ONLY", "yes")
    monkeypatch.setattr(server_mod, "create_server", fake_create_server)
    server_mod.main([])

    assert captured == {"read_only": True, "ran": True}


def test_base_url_requires_https_by_default() -> None:
    with pytest.raises(ValueError, match="https://"):
        BugcrowdClient(base_url="http://api.example.com")

    with pytest.raises(ValueError, match="absolute http"):
        BugcrowdClient(base_url="ftp://api.example.com")

    with pytest.raises(ValueError, match="absolute http"):
        BugcrowdClient(base_url="/relative")


@pytest.mark.anyio
async def test_base_url_allows_http_with_explicit_override() -> None:
    transport = RecordingTransport()
    client = BugcrowdClient(
        username=_fake_cred("user"),
        password=_fake_cred("pass"),
        base_url="http://127.0.0.1:8080",
        allow_insecure_http=True,
        transport=transport,
    )

    await client.list_programs()

    assert len(transport.requests) == 1
    assert str(transport.requests[0].url) == "http://127.0.0.1:8080/programs"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "bad_endpoint",
    [
        "programs",
        "//evil.example/programs",
        "///evil.example/programs",
        "\\\\evil.example\\programs",
        "/programs\\..\\other",
        "https://evil.example/programs",
    ],
)
async def test_request_rejects_protocol_relative_and_backslash_endpoints(
    bad_endpoint: str,
) -> None:
    transport = RecordingTransport()
    client = BugcrowdClient(
        username=_fake_cred("user"),
        password=_fake_cred("pass"),
        transport=transport,
    )

    with pytest.raises(ValueError):
        await client.request("GET", bad_endpoint, mutating=False)

    assert transport.requests == []


@pytest.mark.anyio
async def test_request_rejects_origin_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = RecordingTransport()
    client = BugcrowdClient(
        username=_fake_cred("user"),
        password=_fake_cred("pass"),
        transport=transport,
    )

    orig_build_request = httpx.AsyncClient.build_request

    def spoofed_build_request(self: httpx.AsyncClient, *args: Any, **kwargs: Any) -> httpx.Request:
        req = orig_build_request(self, *args, **kwargs)
        req.url = httpx.URL("https://evil.example/programs")
        return req

    monkeypatch.setattr(httpx.AsyncClient, "build_request", spoofed_build_request)

    with pytest.raises(ValueError, match="origin"):
        await client.request("GET", "/programs", mutating=False)

    assert transport.requests == []
