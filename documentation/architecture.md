# Architecture

```mermaid
flowchart LR
  A[AI agent on Linux host] --> S[Sensor<br/>Tetragon eBPF]
  S --> F[Forwarder]
  F -- HTTPS/JSON --> B[Backend ingestion]
  B --> E[(Event store<br/>SQLite)]
  E --> D[Detection engine]
  D -- HEC --> SP[Splunk]
  E -- HEC --> SP
```

| Component | Responsibility |
|---|---|
| Sensor | Captures process, file, and network events from the kernel. auditd is the fallback. |
| Forwarder | Keeps events from the agent's process tree, normalizes them to the event schema, redacts secrets, sends batches. |
| Backend ingestion | Validates events against the schema; rejects malformed events with a reason. |
| Event store | Keeps accepted events across restarts and records which have been exported. See [event store](infrastructure/web-server.md#event-store). |
| Detection engine | Evaluates events against YAML rules; emits detection records referencing their events. |
| Splunk | Stores activity and detections in separate sourcetypes for search and investigation. |

AgentWatch observes and reports only. It never blocks or remediates.

## 001: Store ingested events in SQLite

**Decision:** The backend keeps accepted events in a SQLite file on the web server.
**Why:** Detection and evaluation need to read events back by session and time window after export, and the store must survive restarts. One uvicorn process is the only writer, so a database server adds nothing yet.
**Rejected:** PostgreSQL: an extra service to deploy and pay for with no concurrent writers to justify it; keeping events only in Splunk: detection would depend on Splunk search for every read.
