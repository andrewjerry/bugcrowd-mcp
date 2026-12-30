# bugcrowd-mcp

[![CI](https://github.com/andrewjerry/bugcrowd-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/andrewjerry/bugcrowd-mcp/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/andrewjerry/bugcrowd-mcp)](https://github.com/andrewjerry/bugcrowd-mcp/releases)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue.svg)

Async FastMCP server for the Bugcrowd REST API (JSON:API `2025-04-23`) with typed query parameters, strict resource ID validation, and an optional read-only guardrail mode.

## Quickstart

Install or run with `uv`:

```bash
uvx bugcrowd-mcp --read-only
```

Or use `BugcrowdClient` directly with an injected `httpx.MockTransport` for offline testing:

```python
import asyncio
import httpx
from bugcrowd_mcp import BugcrowdClient, ReadOnlyModeError


async def main() -> None:
    client = BugcrowdClient(
        username="demo-user",
        password="demo-token",
        read_only=True,
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"data": [{"id": "example-bounty"}]})
        ),
    )
    print(await client.list_programs(filter_params={"state": "active"}, page_limit=5, sort="name"))
    try:
        await client.create_submission({"data": {"type": "submission"}})
    except ReadOnlyModeError as exc:
        print("Read-only blocked:", exc)


asyncio.run(main())
```

Verified output from `uv run python examples/quickstart.py`:

```text
HTTP Request: GET https://api.bugcrowd.com/programs?filter%5Bstate%5D=active&page%5Blimit%5D=5&sort=name "HTTP/1.1 200 OK"
Programs: [{"id": "example-bounty", "type": "program", "attributes": {"name": "Example Bug Bounty", "state": "active"}}]
HTTP Request: GET https://api.bugcrowd.com/programs/example-bounty?include=target_groups "HTTP/1.1 200 OK"
Program ID: example-bounty
Read-only blocked: Blocked POST /submissions: server is running in read-only mode.
```

Set credentials via `BUGCROWD_API_USERNAME` and `BUGCROWD_API_PASSWORD` (and optionally `BUGCROWD_READ_ONLY=1|true|yes`) when connecting to `https://api.bugcrowd.com`.

## Scope & Non-Goals

**Does**
- Expose typed FastMCP tools for Bugcrowd programs, submissions, activities, comments, target groups, organizations, users, reports, and monetary rewards.
- Enforce optional `--read-only` / `BUGCROWD_READ_ONLY` mode that rejects `create_submission`, `update_submission`, and `delete_submission` with `ReadOnlyModeError` before any HTTP call.
- Validate resource ID path segments (`^[A-Za-z0-9._-]+$`, rejecting `.` and `..`) and serialize JSON:API query parameters explicitly via an injectable `BugcrowdClient`.

**Does not**
- Store, manage, rotate, or load Bugcrowd API tokens from `.env` files automatically.
- Perform automated vulnerability scanning, target reconnaissance, or rate-limit evasion.
- Proxy arbitrary HTTP paths, headers, or unvalidated `**kwargs` query parameters.

## Design Notes

- **Fail-closed guards:** Read-only enforcement runs before credential lookup or network I/O, and missing `BUGCROWD_API_USERNAME` / `BUGCROWD_API_PASSWORD` raises `RuntimeError` with zero outbound requests.
- **Explicit MCP schemas:** Every list tool replaces opaque `**kwargs` with typed optional parameters (`filter_params`, `page_limit`, `page_offset`, `include`, `fields`, `sort`) serialized to JSON:API format (`filter[key]`, `page[limit]`, `page[offset]`, `include`, `fields[type]`, `sort`).
- **Path-segment hardening:** Resource IDs are validated before URL interpolation to block slash, backslash, query, fragment, whitespace, and dot-traversal injection.
- **FastMCP v1 compatibility:** `mcp` is constrained to `>=1.26.0,<2` because `mcp` 2.x moved `FastMCP` to `MCPServer`.

## Status

Active v0.x — APIs may shift before v1.0.

## License

Licensed under the [Apache License 2.0](LICENSE).
