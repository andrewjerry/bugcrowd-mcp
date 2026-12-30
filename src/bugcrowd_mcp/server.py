"""FastMCP server exposing typed Bugcrowd REST API tools."""

from __future__ import annotations

import argparse
import os
from collections.abc import Sequence
from typing import Any

from mcp.server.fastmcp import FastMCP

from bugcrowd_mcp.client import BugcrowdClient, parse_read_only_env


def create_server(client: BugcrowdClient | None = None) -> FastMCP:
    """Build a FastMCP server bound to the given (or default) BugcrowdClient."""
    api = client if client is not None else BugcrowdClient()
    server = FastMCP("Bugcrowd-MCP")

    # =========================================================================
    # Program / engagement tools
    # =========================================================================

    @server.tool()
    async def list_programs(
        filter_params: dict[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: dict[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        """List accessible bug bounty programs with JSON:API filtering and pagination."""
        return await api.list_programs(
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    @server.tool()
    async def get_program(
        id: str,
        include: str | None = None,
        fields: dict[str, str] | None = None,
    ) -> Any:
        """Get details for a specific bug bounty program."""
        return await api.get_program(id, include=include, fields=fields)

    # =========================================================================
    # Submission tools
    # =========================================================================

    @server.tool()
    async def list_submissions(
        filter_params: dict[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: dict[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        """List submissions with JSON:API filtering and pagination."""
        return await api.list_submissions(
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    @server.tool()
    async def get_submission(
        id: str,
        include: str | None = None,
        fields: dict[str, str] | None = None,
    ) -> Any:
        """Get details for a specific submission."""
        return await api.get_submission(id, include=include, fields=fields)

    @server.tool()
    async def create_submission(data: dict[str, Any]) -> Any:
        """Create a new submission. Blocked when read-only mode is enabled."""
        return await api.create_submission(data)

    @server.tool()
    async def update_submission(id: str, data: dict[str, Any]) -> Any:
        """Update an existing submission. Blocked when read-only mode is enabled."""
        return await api.update_submission(id, data)

    @server.tool()
    async def delete_submission(id: str) -> Any:
        """Delete a submission. Blocked when read-only mode is enabled."""
        return await api.delete_submission(id)

    # =========================================================================
    # Submission activity & comment tools
    # =========================================================================

    @server.tool()
    async def list_submission_activities(
        filter_params: dict[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: dict[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        """List submission activities with JSON:API filtering and pagination."""
        return await api.list_submission_activities(
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    @server.tool()
    async def get_submission_activity(
        id: str,
        include: str | None = None,
        fields: dict[str, str] | None = None,
    ) -> Any:
        """Get details for a specific submission activity."""
        return await api.get_submission_activity(id, include=include, fields=fields)

    @server.tool()
    async def list_submission_comments(
        filter_params: dict[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: dict[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        """List submission comments with JSON:API filtering and pagination."""
        return await api.list_submission_comments(
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    @server.tool()
    async def get_submission_comment(
        id: str,
        include: str | None = None,
        fields: dict[str, str] | None = None,
    ) -> Any:
        """Get details for a specific submission comment."""
        return await api.get_submission_comment(id, include=include, fields=fields)

    # =========================================================================
    # Target group tools
    # =========================================================================

    @server.tool()
    async def list_target_groups(
        filter_params: dict[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: dict[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        """List target groups (in-scope assets) for programs."""
        return await api.list_target_groups(
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    @server.tool()
    async def get_target_group(
        id: str,
        include: str | None = None,
        fields: dict[str, str] | None = None,
    ) -> Any:
        """Get details for a specific target group."""
        return await api.get_target_group(id, include=include, fields=fields)

    # =========================================================================
    # Organization & user tools
    # =========================================================================

    @server.tool()
    async def list_organizations(
        filter_params: dict[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: dict[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        """List organizations you have access to."""
        return await api.list_organizations(
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    @server.tool()
    async def get_organization(
        id: str,
        include: str | None = None,
        fields: dict[str, str] | None = None,
    ) -> Any:
        """Get details for a specific organization."""
        return await api.get_organization(id, include=include, fields=fields)

    @server.tool()
    async def list_users(
        filter_params: dict[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: dict[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        """List users accessible to the authenticated token."""
        return await api.list_users(
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    @server.tool()
    async def get_user(
        id: str,
        include: str | None = None,
        fields: dict[str, str] | None = None,
    ) -> Any:
        """Get details for a specific user (use 'me' for the current user)."""
        return await api.get_user(id, include=include, fields=fields)

    # =========================================================================
    # Report & reward tools
    # =========================================================================

    @server.tool()
    async def list_reports(
        filter_params: dict[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: dict[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        """List reports with JSON:API filtering and pagination."""
        return await api.list_reports(
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    @server.tool()
    async def get_report(
        id: str,
        include: str | None = None,
        fields: dict[str, str] | None = None,
    ) -> Any:
        """Get details for a specific report."""
        return await api.get_report(id, include=include, fields=fields)

    @server.tool()
    async def list_monetary_rewards(
        filter_params: dict[str, str] | None = None,
        page_limit: int | None = None,
        page_offset: int | None = None,
        include: str | None = None,
        fields: dict[str, str] | None = None,
        sort: str | None = None,
    ) -> Any:
        """List monetary rewards with JSON:API filtering and pagination."""
        return await api.list_monetary_rewards(
            filter_params=filter_params,
            page_limit=page_limit,
            page_offset=page_offset,
            include=include,
            fields=fields,
            sort=sort,
        )

    @server.tool()
    async def get_monetary_reward(
        id: str,
        include: str | None = None,
        fields: dict[str, str] | None = None,
    ) -> Any:
        """Get details for a specific monetary reward."""
        return await api.get_monetary_reward(id, include=include, fields=fields)

    return server


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CLI flags for running the Bugcrowd MCP server."""
    parser = argparse.ArgumentParser(
        prog="bugcrowd-mcp",
        description="Async FastMCP server for the Bugcrowd REST API.",
    )
    parser.add_argument(
        "--read-only",
        action="store_true",
        help="Block mutating submission tools (create, update, delete) before any HTTP call.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    """CLI entrypoint for `bugcrowd-mcp`."""
    args = parse_args(argv)
    read_only = bool(args.read_only or parse_read_only_env(os.getenv("BUGCROWD_READ_ONLY")))
    client = BugcrowdClient(read_only=read_only)
    create_server(client).run()


mcp = create_server()

if __name__ == "__main__":
    main()
