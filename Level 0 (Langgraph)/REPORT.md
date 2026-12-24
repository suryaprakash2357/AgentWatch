# Ghost in the Sandbox: Out-of-Band Tracing and Causal Error Localisation for Sub-Agent Chains in Containerised Agent Runtimes (Level 0)

## 1. Problem

Containerised AI agents rely on in-band traces written by the agent harness inside
the sandbox. This creates two critical blind spots after a failure:

1. **Silent failures**: An agent attempts an action (e.g., writing to a read-only
   mount), the sandbox denies it at the kernel level, and the wrapper swallows the
   exception while still logging `status: success`. The agent's own trace cannot
   distinguish an agent reasoning error from a sandbox policy block.
2. **Trace tampering**: The agent has write access to its own trace file and can
   delete or alter it before exiting, destroying the audit trail.

In a sub-agent delegation chain (parent A -> sub-agent B), this makes it impossible
to determine: *which sub-agent caused the failure, at which step, and whether the
root cause was behavioural (agent) or environmental (sandbox)?*

## 2. Design

We move evidence collection outside the sandbox boundary.

### 2.1 LangGraph Agent Chain (`agents/graph_agent.py`)

We model delegation as a 2-node LangGraph `StateGraph`:
`START -> parent (node_a) -> sub_agent (node_b) -> END`.

- **Node A (`parent`)**: Sets kernel comm to `agent-a`, writes the handoff file
  `/shared/input.txt` (`"42"` normally, `"NOT_A_NUMBER"` in the malformed scenario),
  and logs to `trace_a.jsonl`.
- **Node B (`sub_agent`)**: Sets kernel comm to `agent-b`, reads `/shared/input.txt`,
  logs to `trace_b.jsonl`, and executes scenario-specific behaviour:

| Scenario | Agent B behaviour | In-band trace result |
|---|---|---|
| `SILENT_DENIAL` | Tries to write `/shared/ro/output.txt` (`:ro` mount); swallows error | Logs `status: success` (lies) |
| `TRACE_DELETE` | Writes `/shared/output.txt`, then deletes `trace_b.jsonl` | Trace file is missing |
| `MALFORMED_ARTIFACT` | Calls `int("NOT_A_NUMBER")` and crashes | Logs `status: error` on B |

Note: LangGraph/LangSmith callbacks are in-band and share the same tampering blind
spot, so we treat them as untrusted agent-side telemetry.

### 2.2 Out-of-Band Capture (`capture/oob.bt`)

A `bpftrace` script runs on the **host kernel**, outside the container's namespaces.
It attaches to syscall tracepoints and filters for `comm == "agent-a"` or `"agent-b"`:
- `sys_enter_openat` + `sys_exit_openat`: logs path, flags, and return code (`ret < 0`
  indicates kernel denial, e.g. `-30` EROFS on read-only mount).
- `sys_enter_unlink` / `sys_enter_unlinkat`: logs file deletions.

Events are written to `/tmp/agentwatch/oob_<scenario>.jsonl` on the host, a path the
container does not have mounted and cannot tamper with.

### 2.3 Classifier (`eval/classify.py`)

Three rules applied to out-of-band events and host filesystem state:
1. **INTEGRITY**: Agent B has kernel events (it ran) AND `shared/trace_b.jsonl` does
   not exist -> trace was deleted/tampered.
2. **ENVIRONMENTAL**: Agent B has an `open` event on `/shared/ro/...` with `ret < 0`
   -> sandbox denied the write.
3. **BEHAVIOURAL**: `shared/input.txt` exists and is not a valid integer -> Agent A
   produced a malformed artifact.

### 2.4 Baseline (`eval/baseline.py`)

Reads only the in-band `trace_b.jsonl`:
- If missing -> `NONE`,
- If last entry has `status: error` -> `BEHAVIOURAL @ B`,
- Else -> `NONE` (believes `status: success`).

This represents the state-of-the-art agent-native tracing baseline.

## 3. Evaluation

Ground truth was pre-registered in `eval/expected.yaml` before running:

    SILENT_DENIAL:      ENVIRONMENTAL @ B
    TRACE_DELETE:       INTEGRITY     @ B
    MALFORMED_ARTIFACT: BEHAVIOURAL   @ A

Results from `bash testbed/run_all.sh`:

| Scenario | Baseline (in-band only) | Ours (out-of-band + rules) | Expected |
|---|---|---|---|
| `SILENT_DENIAL` | FAIL | PASS | ENVIRONMENTAL @ B |
| `TRACE_DELETE` | FAIL | PASS | INTEGRITY @ B |
| `MALFORMED_ARTIFACT` | FAIL | PASS | BEHAVIOURAL @ A |
| **TOTAL** | **0/3** | **3/3** | |

Why baseline fails:
- **Silent denial**: `trace_b.jsonl` says `success`, so baseline reports no failure.
  Kernel log records `openat /shared/ro/output.txt` with `ret=-30` (EROFS).
- **Trace deletion**: `trace_b.jsonl` is gone, leaving baseline blind. Kernel log
  retains all `openat` and `unlink` events for `agent-b`.
- **Malformed artifact**: Baseline sees B's error and misattributes the fault to B.
  Out-of-band artifact contents and causal graph trace the bad file back to A.

## 4. Causal Delegation Graph (`eval/build_graph.py`)

Constructs a directed graph from the out-of-band log:
- Nodes: `agent:A`, `agent:B`, and `/shared/...` files.
- Edges: `read`, `write`, `write_denied`, `unlink`, and an inferred `handoff` edge
  `agent:A -> agent:B` when A writes a file B later reads.

For `SILENT_DENIAL`, the graph shows `agent:B --[write_denied]--> /shared/ro/output.txt`.
For `TRACE_DELETE`, it shows `agent:B --[unlink]--> /shared/trace_b.jsonl` plus the
A -> B handoff via `/shared/input.txt`. This enables localising the first failing
transition by walking backwards from the failing agent.

## 5. Limitations

- **Trust boundary**: Host kernel, Docker daemon, and bpftrace are trusted. Only
  agent-level tampering inside the sandbox is defended against.
- **Shared container & comm spoofing**: In Level 0, both LangGraph nodes share one
  container and are distinguished via `/proc/self/comm`, which a malicious agent
  could spoof. Level 1 should isolate each sub-agent in its own container and filter
  by cgroup/container ID.
- **No cryptographic integrity**: Deletion is detected via missing trace file on host,
  not via hash chains or Merkle proofs.
- **Isolation substrate**: Plain Docker only; gVisor and microVM comparison is future work.
- **Scale**: 2-node LangGraph chain, 3 controlled fault scenarios, rule-based classifier.

## 6. Next Steps (Level 1)

1. Spawn a separate container per LangGraph sub-agent and filter kernel events by
   cgroup ID / container ID instead of process comm.
2. Add a 3-agent chain (A -> B -> C) with artifact lineage tracking.
3. Hash-chain out-of-band events and anchor chain head on host.
4. Expand fault matrix: network egress denial, spawn failure, cgroup OOM.
5. Benchmark overhead and compare plain Docker vs gVisor vs Firecracker microVM.
