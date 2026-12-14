"""Runs the plan step by step. Resolves args from state, retries once, records a trace."""
import time
from dataclasses import dataclass

from . import config, planner
from .llm import LLM
from .model import ConversionModel
from .state import AgentState
from .tools import data_tools, message_tools, product_tools, scoring_tools  # noqa: F401
from .tools.registry import TOOLS


@dataclass
class ToolContext:
    conn: object
    llm: LLM
    model: ConversionModel


def _resolve(val, data):
    """"$key" or "$key.sub" is looked up in state.data, anything else is used as is."""
    if isinstance(val, str) and val.startswith("$"):
        cur = data
        for part in val[1:].split("."):
            cur = cur[part]
        return cur
    return val


def _summ(x):
    if isinstance(x, dict): return f"dict[{len(x)}]"
    if isinstance(x, list): return f"list[{len(x)}]"
    return str(x)[:40]


class Agent:
    def __init__(self, conn):
        self.conn = conn
        self.llm = LLM()
        self.ctx = ToolContext(conn, self.llm, ConversionModel(conn))

    def run(self, request: str) -> AgentState:
        st = AgentState(request=request)
        cities = [r[0] for r in self.conn.execute("SELECT DISTINCT city FROM customers")]
        st.intent = planner.parse_intent(request, cities, self.llm)
        st.plan = planner.build_plan(st.intent)
        for step in st.plan:
            t0, spec = time.time(), TOOLS[step.tool]
            for attempt in (1, 2):  # one retry
                try:
                    args = {k: _resolve(v, st.data) for k, v in step.inputs.items()}
                    st.data[step.output_key] = spec.fn(self.ctx, **args)
                    st.trace.append({"step": step.name, "tool": step.tool, "why": step.why, "attempt": attempt,
                                     "ms": round((time.time() - t0) * 1000), "output": _summ(st.data[step.output_key])})
                    break
                except Exception as e:  # noqa: BLE001
                    if attempt == 2:
                        st.errors.append(f"{step.name}: {e!r}")
                        st.trace.append({"step": step.name, "tool": step.tool, "error": repr(e)})
            if step.output_key not in st.data and step.critical:
                break  # critical step failed, return what we have
        return st
