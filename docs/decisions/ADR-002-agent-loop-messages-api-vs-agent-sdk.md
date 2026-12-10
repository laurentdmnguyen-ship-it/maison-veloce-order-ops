# ADR-002: Agent loop on the Messages API (manual loop) vs Claude Agent SDK vs Managed Agents

- Status: accepted (to be revisited after the J5 eval iterations)
- Date: 2026-12-10

## Context
The agent must: act only through the OMS MCP server; emit an event for every step (live
Agent Theater, evals); snapshot the OMS before and after each write; account tokens, cache
hits, latency and cost per model call; keep the history append-only (prompt caching and
preserved thinking); run 50+ scenarios x models x prompt versions x trials cheaply.

## Options
1. **Messages API, manual loop** (`anthropic` SDK) + MCP client (`mcp` SDK).
2. **Messages API, SDK tool runner** (`client.beta.messages.tool_runner` + MCP helpers).
3. **Claude Agent SDK**: the Claude Code harness as a library, with built-in file/bash tools,
   hooks, subagents and MCP support.
4. **Managed Agents**: Anthropic hosts the loop and a sandbox per session.

## Decision
Option 1. About 200 lines (`agent/loop.py`) give full control of what is sent, a natural
place for events and before/after snapshots, and no beta dependency in the loop itself.

Why not the others, today:
- Tool runner: convenient, but per-step instrumentation and approval gates would live
  inside each tool wrapper; the manual loop is what the docs recommend for custom logging
  and human-in-the-loop.
- Agent SDK: its value is the built-in coding/filesystem tools, permissions and subagents.
  This agent must have *no* filesystem or shell access, only 14 business tools: we would
  spend effort disabling features. Worth revisiting if the agent grows subagents
  (e.g. a separate "care" and "ops" agent with handoff).
- Managed Agents: the right production default when you do not want to host the loop.
  Here the OMS is a local SQLite mock and evals reset it per trial; a hosted sandbox would
  need the OMS exposed remotely. For a real deployment against a remote OMS API, Managed
  Agents with the MCP server behind a vault-held credential is the first option to assess
  (see `docs/si_handover.md`).

## Consequences
- We own ~200 lines of loop code (turn cap, refusal and pause handling, error paths) and
  test them with a scripted fake client (`tests/fake_claude.py`), no API key needed.
- Prompt caching: one explicit breakpoint on the system block (caches tools + system,
  identical for every session of a channel and prompt version) plus the automatic
  breakpoint that moves with the conversation.
- Model settings: adaptive thinking with summarised display (shown in the Theater),
  `effort` configurable (default `medium`), no forced `tool_choice` (a 400 on current
  models; tools are `strict: true` instead), server-side refusal fallback on Sonnet/Opus.
