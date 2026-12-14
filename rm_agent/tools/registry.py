"""Tool registry. A tool is a name, a description and fn(ctx, **kwargs).
The descriptions are there so an LLM tool-use loop could replace the planner later."""
from dataclasses import dataclass
from typing import Callable

TOOLS: dict[str, "ToolSpec"] = {}


@dataclass
class ToolSpec:
    name: str
    description: str
    fn: Callable


def tool(name: str, description: str):
    def deco(fn):
        TOOLS[name] = ToolSpec(name, description, fn)
        return fn
    return deco
