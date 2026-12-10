"""A scripted stand-in for the Anthropic client, to test the agent loop without an API key.

Each scripted turn is a list of blocks: ("think", text), ("text", text) or
("tool", name, input). A turn that contains a tool block ends with stop_reason tool_use.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any


@dataclass
class FakeMessages:
    script: list[list[tuple[Any, ...]]]
    requests: list[dict[str, Any]] = field(default_factory=list)

    async def create(self, **params: Any) -> SimpleNamespace:
        self.requests.append(params)
        turn = self.script[len(self.requests) - 1]
        content, has_tool = [], False
        for i, b in enumerate(turn):
            if b[0] == "think":
                content.append(SimpleNamespace(type="thinking", thinking=b[1]))
            elif b[0] == "text":
                content.append(SimpleNamespace(type="text", text=b[1]))
            else:
                has_tool = True
                content.append(
                    SimpleNamespace(
                        type="tool_use", id=f"toolu_{len(self.requests)}_{i}", name=b[1], input=b[2]
                    )
                )
        usage = SimpleNamespace(
            input_tokens=100, output_tokens=50, cache_read_input_tokens=2000, cache_creation_input_tokens=0
        )
        return SimpleNamespace(
            content=content,
            stop_reason="tool_use" if has_tool else "end_turn",
            usage=usage,
            model=params["model"],
        )


class FakeClaude:
    def __init__(self, script: list[list[tuple[Any, ...]]]) -> None:
        self.beta = SimpleNamespace(messages=FakeMessages(script))

    @property
    def requests(self) -> list[dict[str, Any]]:
        return self.beta.messages.requests
