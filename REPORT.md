# Ghost in the Sandbox: Out-of-Band Tracing and Failure Localisation for Containerised Agents (Level 0)

## 1. Problem
Containerised AI agent runtimes rely on in-band traces written by the agent harness inside the sandbox.
This creates two blind spots:
1. **Tampering / omission**: the agent process can delete or modify its own trace files.
2. **Silent failures**: sandbox policy denials (e.g., read-only filesystem write denial) can be swallowed by the wrapper and reported as `"status": "success"`, making agent-behavioural failures indistinguishable from sandbox-environmental failures.

## 2. Design
We build a host-side out-of-band layer that captures boundary activity without trusting the sandbox:
- **Capture (`capture/oob.bt`)**: bpftrace hooks on `openat`, `connect`, `execve`, `unlink`, `unlinkat` for processes with kernel `comm` `agent-a` / `agent-b`, writing JSONL to `/tmp/agentwatch/`.
- **Two-agent testbed (`agents/`, `testbed/`)**: Parent agent A produces `/shared/input.txt`; sub-agent B consumes it and attempts output/action. Three fault scenarios are injected in isolated containers.
- **Causal graph (`eval/build_graph.py`)**: Builds a directed graph of agents, filesystem artifacts, read/write/denied/unlink edges, and inferred handoff edges (`A -> B`).
- **Classifier (`eval/classify.py`)**: Three rules over out-of-band evidence:
  - `INTEGRITY`: B had kernel activity/output but `trace_b.jsonl` is missing.
  - `ENVIRONMENTAL`: B attempted an openat on `/shared/ro/` with negative return code (EACCES/EROFS).
  - `BEHAVIOURAL`: A wrote a malformed integer artifact (`NOT_A_NUMBER`).

## 3. Evaluation
Ground truth was pre-registered in `eval/expected.yaml` before running.

| Scenario | Baseline (in-band trace only) | Ours (out-of-band + rules) | Ground Truth |
|---|---|---|---|
| `SILENT_DENIAL` | FAIL | PASS | ENVIRONMENTAL @ B |
| `TRACE_DELETE` | FAIL | PASS | INTEGRITY @ B |
| `MALFORMED_ARTIFACT` | FAIL | PASS | BEHAVIOURAL @ A |
| **TOTAL** | **0/3** | **3/3** | |

Key observed evidence:
- In `SILENT_DENIAL`, `trace_b.jsonl` reports `status="success"` for `write_file /shared/ro/output.txt`, while bpftrace records `openat` with `ret=-30` (EROFS) and the file does not exist on host.
- In `TRACE_DELETE`, `trace_b.jsonl` is absent, but out-of-band log records B's activity and `unlink` of `/shared/trace_b.jsonl`.
- In `MALFORMED_ARTIFACT`, kernel log and filesystem show A wrote `NOT_A_NUMBER`; B fails parsing; graph identifies A as producer.

## 4. Limitations
- Trust boundary: host kernel, bpftrace, and container runtime are assumed trusted.
- Plain Docker only; gVisor/microVM comparison is future work.
- 2-agent chain (A -> B), 3 injected scenarios; no active adversary modifying the out-of-band sink.
- Rule-based classifier is tailored to the testbed scenarios; generalisation and LLM-based reasoning attribution are Level 1+ work.
