import sys, json, os
import networkx as nx

root = os.path.dirname(os.path.dirname(__file__))
scenario = sys.argv[1]
oob_path = f"/tmp/agentwatch/oob_{scenario}.jsonl"

G = nx.DiGraph()
G.add_node("agent:A")
G.add_node("agent:B")

for line in open(oob_path):
    if not line.startswith("{"):
        continue
    e = json.loads(line)
    who = "A" if e.get("comm") == "agent-a" else "B"
    path = e.get("path", "")

    if not path.startswith("/shared/"):
        continue

    if e.get("op") == "open":
        is_write = (e.get("flags", 0) & 3) != 0
        if is_write and e.get("ret", 0) < 0:
            label = "write_denied"
        elif is_write:
            label = "write"
        else:
            label = "read"
        G.add_edge(f"agent:{who}", path, label=label)

    elif e.get("op") == "unlink":
        G.add_edge(f"agent:{who}", path, label="unlink")

# Add A -> B handoff if A wrote a file that B read
a_wrote = [v for u, v, d in G.edges(data=True) if u == "agent:A" and d["label"] == "write"]
b_read = [v for u, v, d in G.edges(data=True) if u == "agent:B" and d["label"] == "read"]
for f in a_wrote:
    if f in b_read:
        G.add_edge("agent:A", "agent:B", label=f"handoff via {f}")

print(f"Graph for {scenario}:")
for u, v, d in G.edges(data=True):
    print(f"  {u} --[{d['label']}]--> {v}")
