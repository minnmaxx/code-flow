"""Helpers shared by issue_registry tests."""

from __future__ import annotations

import json

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo


def last_user_payload(messages: list[ModelMessage]) -> dict:
    """Parse the JSON payload of the most recent user prompt."""
    for message in reversed(messages):
        if isinstance(message, ModelRequest):
            for part in message.parts:
                if isinstance(part, UserPromptPart) and isinstance(part.content, str):
                    return json.loads(part.content)
    raise AssertionError("no string user prompt found in model request")


def output_response(info: AgentInfo, args: dict) -> ModelResponse:
    """Build a model response that calls the agent's structured output tool."""
    tool = info.output_tools[0]
    return ModelResponse(parts=[ToolCallPart(tool_name=tool.name, args=args)])
