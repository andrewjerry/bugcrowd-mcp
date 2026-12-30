# bugcrowd-mcp

Async FastMCP server for the Bugcrowd REST API with optional read-only guardrail mode.

**Target format:** Python / PyPI & `uvx` MCP server + Dockerfile

## Planned Capabilities

- Typed FastMCP tools wrapping Bugcrowd REST API discovery and submission endpoints
- Optional `--read-only` / `BUGCROWD_READ_ONLY` mode blocking mutating actions
- Async `httpx` client with mock-transport unit tests

## Status

Repository scaffolded. Code extraction, test suites, and initial `v0.1.0` release are in progress.

## License

Licensed under the [Apache License 2.0](LICENSE). Copyright 2026 Andrew Jerry.
