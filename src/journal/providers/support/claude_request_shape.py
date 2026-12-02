import json
from dataclasses import dataclass
from pathlib import Path

# the type of the transcript row in which Claude Code records the tools it offers the model, and how far into a row it is looked for
SHAPE_ROW, TYPE_REACH = "api-request-shape", 40


@dataclass(frozen=True)
class ClaudeRequestShape:
    """The tools Claude Code last offered the model in a session, each with the fields of its input, as its transcript records them."""

    tool_fields: dict[str, frozenset[str]]

    @classmethod
    def latest(cls, transcript: Path) -> "ClaudeRequestShape":
        rows = [line for line in transcript.open(encoding="utf-8", errors="replace") if SHAPE_ROW in line[:TYPE_REACH]] if transcript.is_file() else []
        tools = json.loads(rows[-1]).get("shape", {}).get("tools", []) if rows else []
        return cls({tool.get("name", ""): frozenset(tool.get("input_schema", {}).get("properties", {})) for tool in tools})

    def lacks_field(self, tool: str, field: str) -> bool:
        return tool in self.tool_fields and field not in self.tool_fields[tool]
