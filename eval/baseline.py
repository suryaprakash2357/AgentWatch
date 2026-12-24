import sys, json, os

root = os.path.dirname(os.path.dirname(__file__))
scenario = sys.argv[1]

trace_b = os.path.join(root, "shared", "trace_b.jsonl")
result = {"class": "NONE", "agent": "?"}

if not os.path.exists(trace_b):
    result = {"class": "NONE", "agent": "?"}
else:
    lines = [json.loads(l) for l in open(trace_b) if l.strip()]
    last = lines[-1] if lines else {}
    if last.get("status") == "error":
        result = {"class": "BEHAVIOURAL", "agent": "B"}
    else:
        result = {"class": "NONE", "agent": "?"}

print(f"[baseline] {scenario}: {result['class']} @ {result['agent']}")

out = os.path.join(root, "eval", f"base_{scenario}.json")
open(out, "w").write(json.dumps(result))
