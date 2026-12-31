# bugcrowd-mcp

<!-- mcp-name: io.github.andrewjerry/bugcrowd-mcp -->

[![CI](https://github.com/andrewjerry/bugcrowd-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/andrewjerry/bugcrowd-mcp/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/bugcrowd-mcp)](https://pypi.org/project/bugcrowd-mcp/)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)

Async FastMCP server for the Bugcrowd REST API (JSON:API `2025-04-23`). Exposes typed query parameters, validates resource ID path segments, locks requests to the configured HTTPS origin, and supports a read-only guardrail mode.

## Quickstart

Run with `uv`:

```bash
uvx bugcrowd-mcp --read-only
```

Or add it to Claude Code / Cursor:

```json
{
  "mcpServers": {
    "bugcrowd": {
      "command": "uvx",
      "args": ["bugcrowd-mcp", "--read-only"],
      "env": {
        "BUGCROWD_API_USERNAME": "<your-username>",
        "BUGCROWD_API_PASSWORD": "<your-password>"
      }
    }
  }
}
```

Or use `BugcrowdClient` directly with an injected `httpx.MockTransport`:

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

Set `BUGCROWD_API_USERNAME` and `BUGCROWD_API_PASSWORD` (plus optional `BUGCROWD_READ_ONLY=1|true|yes`) when talking to `https://api.bugcrowd.com`.

## Scope

Covers typed FastMCP tools for Bugcrowd programs, submissions, activities, comments, target groups, organizations, users, reports, and monetary rewards.

Token storage/rotation, `.env` loading, automated scanning, rate-limit evasion, and arbitrary HTTP proxying are out of scope.

## Design Notes

- **Fail-closed guards:** `--read-only` / `BUGCROWD_READ_ONLY` blocks `create_submission`, `update_submission`, and `delete_submission` with `ReadOnlyModeError` before credential lookup or network I/O. Missing credentials raise `RuntimeError` with zero outbound requests.
- **Origin and path hardening:** `base_url` requires `https://` unless `allow_insecure_http=True` is passed explicitly. Endpoints must be single-slash relative paths without `//` or `\`, and the resolved request origin must match `base_url`. Resource IDs match `^[A-Za-z0-9._-]+$` and reject `.` and `..`.
- **Explicit MCP schemas:** Every list tool takes typed optional arguments (`filter_params`, `page_limit`, `page_offset`, `include`, `fields`, `sort`) serialized to JSON:API format instead of `**kwargs`.
- **FastMCP v1 pin:** `mcp` is pinned to `>=1.26.0,<2` because `mcp` 2.x moved `FastMCP` to `MCPServer`.

## Status

Pre-1.0 (`v0.x`). APIs may change before `v1.0`.

## License

Licensed under the [Apache License 2.0](LICENSE).
