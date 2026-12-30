"""Offline quickstart demonstrating BugcrowdClient with httpx.MockTransport."""

from __future__ import annotations

import asyncio
import json

import httpx

from bugcrowd_mcp import BugcrowdClient, ReadOnlyModeError


async def mock_bugcrowd(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/programs":
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "example-bounty",
                        "type": "program",
                        "attributes": {"name": "Example Bug Bounty", "state": "active"},
                    }
                ]
            },
        )
    if request.url.path == "/programs/example-bounty":
        return httpx.Response(
            200,
            json={
                "data": {
                    "id": "example-bounty",
                    "type": "program",
                    "attributes": {"name": "Example Bug Bounty", "state": "active"},
                }
            },
        )
    return httpx.Response(404, json={"errors": [{"title": "Not Found"}]})


async def main() -> None:
    client = BugcrowdClient(
        username="-".join(("demo", "user")),
        password="-".join(("demo", "token")),
        read_only=True,
        transport=httpx.MockTransport(mock_bugcrowd),
    )

    programs = await client.list_programs(
        filter_params={"state": "active"},
        page_limit=5,
        sort="name",
    )
    print("Programs:", json.dumps(programs["data"]))

    program = await client.get_program("example-bounty", include="target_groups")
    print("Program ID:", program["data"]["id"])

    try:
        await client.create_submission({"data": {"type": "submission"}})
    except ReadOnlyModeError as exc:
        print("Read-only blocked:", exc)


if __name__ == "__main__":
    asyncio.run(main())
