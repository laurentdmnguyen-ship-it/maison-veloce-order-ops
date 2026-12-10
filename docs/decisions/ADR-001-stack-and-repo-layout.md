# ADR-001: Stack and repository layout

- Status: accepted
- Date: 2026-12-10

## Context
The project must run locally in one command, be readable in five minutes by an engineer,
and keep a strict separation between the system of record (mock OMS), the tool layer (MCP)
and the agent, so that each can be tested and evaluated on its own.

## Options
1. One Python package with the agent calling OMS functions directly.
2. Three layers: `oms/` (SQLite + business rules), `oms_mcp/` (MCP server exposing tools),
   `agent/` (Claude loop acting only through MCP).
3. A web framework (FastAPI) in front of the OMS, MCP server calling it over HTTP.

## Decision
Option 2. Python 3.12, `uv`, SQLite (standard library), `pydantic` for tool schemas, official
`mcp` SDK, official `anthropic` SDK, `ruff` and `pytest`. No web framework: the OMS is a library,
the MCP server is the only interface the agent sees.

## Consequences
- Guardrails sit in the OMS service, below MCP: they hold even if a prompt or a tool
  description is wrong, and they are unit-tested without any model call.
- The evals can reset the world by copying one SQLite file per trial (fast, deterministic).
- Option 3 would be the production shape (the OMS is a remote system); the MCP layer is the
  seam where a real OMS API would plug in (see `docs/si_handover.md`).
