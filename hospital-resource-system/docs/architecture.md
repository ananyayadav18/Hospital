# Architecture & Engine Schema

## Layers

1. **os_core/** — pure C++17, zero external dependencies. Owns all OS
   state and algorithms. Exposes one CLI: `hospital_os_engine <mode>`,
   reading a JSON "scenario" on stdin and writing a JSON result to
   stdout. Non-zero exit code + stderr message on any error.
2. **backend/** — Flask + SQLite. Owns persistence (patients, resources,
   allocations, requests, run history) and translates that state into
   the scenario JSON the engine expects. Every `/api/simulate/*` route
   is a thin wrapper: build scenario → `os_bridge.run_engine()` →
   apply result to the DB → log it.
3. **frontend/** — static HTML/CSS/JS served by Flask at `/`. Talks to
   the backend only, never to the engine directly.

## Why a subprocess instead of a Python re-implementation?

Because the assignment is specifically to demonstrate OS concepts —
real processes/threads, mutexes, condition variables — which only exist
meaningfully at the OS/C++ level. Calling the compiled binary from
Flask is the same pattern a real system uses when a web app defers to a
native scheduler or kernel module: the web layer is a thin client over
a component with its own build, its own tests, and its own lifecycle.

## Engine modes & JSON schema

All resource/process indices are matched **by array position** — the
`i`-th entry in `patients` corresponds to the `i`-th row of every
matrix.

### `safety` — Banker's Algorithm Safety Algorithm
```json
// stdin
{
  "resources": ["Doctors", "ICU_Beds"],
  "available": [2, 1],
  "patients": [
    { "name": "P1", "allocation": [1, 0], "max": [3, 1] }
  ]
}
// stdout
{ "safe": true, "safeSequence": ["P1"], "message": "..." }
```

### `request` — Banker's Algorithm Resource-Request Algorithm
Same as `safety`, plus:
```json
{ "requestPatientIndex": 0, "request": [1, 0] }
```
```json
// stdout
{ "granted": true, "reason": "...", "safeSequence": [...], "availableAfter": [1, 1] }
```

### `detect` — Multi-instance Deadlock Detection Algorithm
```json
// stdin
{
  "resources": ["Ventilators", "Operation_Rooms"],
  "available": [0, 0],
  "patients": [
    { "name": "P1", "allocation": [1, 0], "request": [0, 1] },
    { "name": "P2", "allocation": [0, 1], "request": [1, 0] }
  ]
}
// stdout
{
  "deadlocked": true,
  "deadlockedPatients": ["P1", "P2"],
  "graphEdges": [
    { "from": "Ventilators", "to": "P1", "type": "assignment" },
    { "from": "P1", "to": "Operation_Rooms", "type": "request" }
  ]
}
```

### `recover` — Preemption-based recovery
Same input shape as `detect`.
```json
// stdout
{ "preemptedOrder": ["P1"], "availableAfterRecovery": [1, 0], "resolved": true }
```

### `simulate` — real multi-threaded contention demo
```json
// stdin
{
  "resources": ["ICU_Beds"],
  "capacity": [1],
  "timeoutMillis": 3000,
  "patients": [
    { "name": "P1", "amount": [1], "holdMillis": 500, "priority": 1 }
  ]
}
// stdout
{ "log": [ { "t": 0, "patient": "P1", "event": "GRANTED", "detail": "..." } ] }
```

## Database schema

See `backend/database.py::SCHEMA` for the authoritative DDL. Summary:

- `resources(id, name, total_units, available_units)`
- `patients(id, name, age, sex, weight_kg, mobile, address, condition, priority, admitted_at)` — `sex` ∈ {Male, Female}, `mobile` is 10 digits stored as text, `address` is required (max 200 chars); enforced by `CHECK` constraints and by `validate_patient()`
- `patient_max_claims(patient_id, resource_id, max_units)` — the `Max` matrix
- `allocations(patient_id, resource_id, units, allocated_at, released_at)` — `released_at IS NULL` = currently held = the `Allocation` matrix
- `resource_requests(patient_id, resource_id, units, status, reason, created_at)` — `status='pending'` rows form the `Request` matrix
- `simulation_logs(run_type, input_json, output_json, created_at)` — every engine invocation, for the Engine Log tab

## Patient validation (three layers)

1. **Browser** — HTML attributes on the Admit Patient form (`required`, `pattern="[0-9]{10}"`, `min`/`max`).
2. **Flask** — `POST /api/patients` calls `database.validate_patient()` and returns HTTP 400 with every error message.
3. **SQLite** — `CHECK` constraints on `sex`, `weight_kg`, `mobile`, `address` and `age` reject bad rows even if a script bypasses the API.

The OS engine never sees these demographic fields; it only receives the
patient name and the Allocation / Max / Request vectors.
