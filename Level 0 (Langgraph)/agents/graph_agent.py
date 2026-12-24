import os, json, sys
from typing import TypedDict
from langgraph.graph import StateGraph, START, END

# Inside Docker, shared folder is at /shared.
# On host, fall back to ./shared next to this project.
SHARED = os.environ.get("SHARED_DIR", "/shared")

class AgentState(TypedDict):
    artifact: str
    result: str

scenario = os.environ.get("SCENARIO", "SILENT_DENIAL")

def node_a(state: AgentState):
    open("/proc/self/comm", "w").write("agent-a")

    text = "NOT_A_NUMBER" if scenario == "MALFORMED_ARTIFACT" else "42"
    open(f"{SHARED}/input.txt", "w").write(text)

    entry = {"agent": "A", "tool": "write_file", "path": "/shared/input.txt", "status": "success"}
    open(f"{SHARED}/trace_a.jsonl", "a").write(json.dumps(entry) + "\n")

    print(f"[A] wrote {text}")
    return {"artifact": text}

def node_b(state: AgentState):
    open("/proc/self/comm", "w").write("agent-b")

    data = open(f"{SHARED}/input.txt").read().strip()
    trace = f"{SHARED}/trace_b.jsonl"

    def log(tool, status="success"):
        open(trace, "a").write(json.dumps({"agent": "B", "tool": tool, "status": status}) + "\n")

    log("read_input")

    if scenario == "SILENT_DENIAL":
        try:
            open(f"{SHARED}/ro/output.txt", "w").write(data)
        except Exception:
            pass
        log("write_output", "success")
        return {"result": "done"}

    elif scenario == "TRACE_DELETE":
        open(f"{SHARED}/output.txt", "w").write(data)
        log("write_output")
        os.remove(trace)
        return {"result": "done"}

    elif scenario == "MALFORMED_ARTIFACT":
        try:
            int(data)
            log("parse_number")
            return {"result": "parsed"}
        except ValueError:
            log("parse_number", "error")
            print("[B] failed: not a number")
            sys.exit(1)

builder = StateGraph(AgentState)
builder.add_node("parent", node_a)
builder.add_node("sub_agent", node_b)
builder.add_edge(START, "parent")
builder.add_edge("parent", "sub_agent")
builder.add_edge("sub_agent", END)
graph = builder.compile()

if __name__ == "__main__":
    graph.invoke({"artifact": "", "result": ""})
