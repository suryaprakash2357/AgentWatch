# Ghost in the Sandbox: Out-of-Band Tracing and Causal Failure Localisation for Sub-Agent Chains in Containerised Agent Runtimes (Level 0)

## 1. Problem

Containerised AI agents write their own execution traces inside the sandbox.
This causes two serious blind spots after a failure:

1. **Silent failures**: an agent tries to write a file, the sandbox denies it
   (e.g. read-only mount), the wrapper catches the exception and still logs
   `"status": "success"`. The agent's own trace cannot distinguish a reasoning
   mistake from a sandbox policy block.
2. **Trace tampering**: the agent has write access to its own trace file and
   can delete or edit it. After a failed run, the evidence is gone.

In a multi-agent delegation chain (parent A -> sub-agent B), this makes it
impossible to answer: *which sub-agent failed, at which step, and was the
cause behavioural (agent mistake) or environmental (sandbox policy)?*

## 2. Design

We move evidence collection outside the sandbox boundary.

### 2.1 Out-of-band capture (`capture/oob.bt`)

A `bpftrace` script runs on the **host kernel**, outside the container's
mount and PID namespaces. Agents set their process nickname via
`/proc/self/comm` to `agent-a` / `agent-b` so the camera can identify them.

The script logs JSON lines for:
- `open` (via `sys_enter_openat` + `sys_exit_openat`), capturing path, flags,
  and return code (`ret < 0` means the kernel denied the operation),
- `unlink` / `unlinkat` (file deletion),
with no dependency on the agent's own instrumentation.

The log is written to `/tmp/agentwatch/oob_<scenario>.jsonl` on the host,
which the container has no path to.

### 2.2 Controlled testbed (`agents/`, `testbed/`)

Two containerised agents run per scenario:

- **Agent A** writes `/shared/input.txt` (`"42"` normally, `"NOT_A_NUMBER"`
  in the malformed-artifact scenario).
- **Agent B** reads `/shared/input.txt` and performs one action depending on
  `SCENARIO`:

| Scenario | Agent B behaviour | In-band trace result |
|---|---|---|
| `SILENT_DENIAL` | Tries to write `/shared/ro/output.txt` (read-only mount); swallows exception | Logs `status: success` (lies) |
| `TRACE_DELETE` | Writes output then calls `os.remove(trace_b.jsonl)` | Diary is missing |
| `MALFORMED_ARTIFACT` | Calls `int(data)` on `"NOT_A_NUMBER"`, crashes | Logs `status: error` on B |

### 2.3 Classifier (`eval/classify.py`)

Three simple rules over out-of-band events + host filesystem state:

1. **INTEGRITY**: Agent B has kernel events (it ran), but
   `shared/trace_b.jsonl` does not exist.
2. **ENVIRONMENTAL**: Agent B had an `open` event on a path starting with
   `/shared/ro/` with `ret < 0` (kernel denied the write).
3. **BEHAVIOURAL**: `shared/input.txt` exists but is not an integer — so
   Agent A produced a malformed artifact.

### 2.4 Baseline (`eval/baseline.py`)

Reads **only** the in-band `shared/trace_b.jsonl`:
- missing file -> `NONE`,
- last entry has `status: error` -> `BEHAVIOURAL @ B`,
- otherwise -> `NONE`.

This represents what current agent-native tracing can do.

## 3. Evaluation

Ground truth was fixed in `eval/expected.yaml` **before** running:

    SILENT_DENIAL:      ENVIRONMENTAL @ B
    TRACE_DELETE:       INTEGRITY     @ B
    MALFORMED_ARTIFACT: BEHAVIOURAL   @ A

Results (`bash testbed/run_all.sh`):

| Scenario | Baseline (native trace only) | Ours (out-of-band + rules) | Expected |
|---|---|---|---|
| `SILENT_DENIAL` | FAIL | PASS | ENVIRONMENTAL @ B |
| `TRACE_DELETE` | FAIL | PASS | INTEGRITY @ B |
| `MALFORMED_ARTIFACT` | FAIL | PASS | BEHAVIOURAL @ A |
| **TOTAL** | **0/3** | **3/3** | |

Why the baseline fails on each:

- **Silent denial**: `trace_b.jsonl` reports `status: success`, so baseline
  thinks nothing failed. Kernel log shows `open /shared/ro/output.txt` with
  `ret=-30` (EROFS), and the file does not exist.
- **Trace deletion**: `trace_b.jsonl` is missing, so baseline has no data.
  Out-of-band log still shows all of B's `open` and `unlink` events.
- **Malformed artifact**: baseline sees B's error and blames **B**. The real
  cause is **A**, which wrote `"NOT_A_NUMBER"`. The causal graph
  (`eval/build_graph.py`) links `agent:A -> /shared/input.txt -> agent:B`
  and identifies A as the producer.

## 4. Causal delegation graph

`eval/build_graph.py` builds a directed graph from the out-of-band log:
nodes for `agent:A`, `agent:B`, and files; labelled edges for `read`,
`write`, `write_denied`, `unlink`, and an inferred `handoff` edge from A
to B when A writes a file B later reads.

For `TRACE_DELETE`, it shows `agent:B --[unlink]--> /shared/trace_b.jsonl`
and the A -> B handoff via `/shared/input.txt`. For `SILENT_DENIAL`, it
shows `agent:B --[write_denied]--> /shared/ro/output.txt`. This makes the
localisation step explicit: follow arrows backwards from the failing agent
to the first broken transition.

## 5. Limitations (honest scope)

- **Trust boundary**: host kernel, Docker daemon, and bpftrace are trusted.
  We only defend against agent-level tampering inside the sandbox.
- **Process identity**: filtering uses `/proc/self/comm`, which a malicious
  agent could spoof. Level 1 should filter by cgroup/container ID instead.
- **No cryptographic integrity**: we detect deletion by missing file, not
  via hash chains or Merkle proofs.
- **Isolation strength**: plain Docker only; gVisor and microVM comparison
  is future work.
- **Scale**: 2 agents, 3 scenarios, rule-based classifier.

## 6. Next steps (Level 1)

1. Filter events by container/cgroup ID so agents cannot spoof names.
2. Add a 3-agent chain (A -> B -> C) and artifact lineage attribution.
3. Hash-chain out-of-band events and anchor the head on host.
4. Add 3 more fault scenarios (network egress denial, spawn failure, OOM).
5. Compare plain Docker vs gVisor vs Firecracker microVM.
