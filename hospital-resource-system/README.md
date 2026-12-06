# Hospital Resource Allocation & Deadlock Prevention System

A 3rd-year B.Tech project that uses a real hospital resource-contention
scenario (doctors, ICU beds, ventilators, operation rooms, nurses) to
demonstrate core **Operating Systems** concepts end-to-end, backed by a
**DBMS**, and wrapped in a **full-stack web dashboard**.

This is deliberately **not** a CRUD hospital management app. The CRUD
screens (patients/resources/requests) exist only to feed real data into
the OS algorithms — the actual project is the algorithms:

| OS Concept | Where it lives | What it does |
|---|---|---|
| Processes & threads | `os_core/resource_manager.*` | Every patient is a real `std::thread`; they contend for a `std::mutex`-guarded resource pool and block on a `std::condition_variable`. |
| Banker's Algorithm — Safety Algorithm | `os_core/banker.cpp` → `isSafe()` | Checks whether the *current* allocation state can let every patient finish. |
| Banker's Algorithm — Resource-Request Algorithm | `os_core/banker.cpp` → `requestResources()` | Simulates granting a request; commits it only if the resulting state is still safe, else rolls back. |
| Resource-Allocation Graph | `os_core/deadlock_detection.cpp` → `buildGraphEdges()` | Builds request/assignment edges from live DB state; drawn on the dashboard as an SVG graph. |
| Deadlock Detection Algorithm (multi-instance) | `os_core/deadlock_detection.cpp` → `detect()` | The general detection algorithm from Silberschatz §8.6.2 — no Max matrix needed, only Allocation + Request + Available. |
| Deadlock Recovery (preemption) | `os_core/deadlock_detection.cpp` → `recoverByPreemption()` | Repeatedly preempts the cheapest deadlocked patient (fewest held units) until the cycle breaks. |

## Architecture

```
Browser (SVG dashboard, vanilla JS)
        │  fetch() — same-origin REST
        ▼
Flask backend (backend/app.py)
        │  builds a JSON "scenario" from SQLite state
        ▼
subprocess call to the compiled C++ engine (os_core/hospital_os_engine)
        │  runs the actual OS algorithm, returns JSON
        ▼
Flask applies the result back to SQLite (grants/denials/preemptions)
        │
        ▼
SQLite (backend/hospital.db) — patients, resources, allocations, requests, logs
```

The web layer never re-implements an OS algorithm in Python or
JavaScript — every safety check, deadlock detection run, and recovery
is executed by the compiled C++ binary, exactly like a real OS kernel
module would be a separate, independently-testable component. See
`docs/architecture.md` for the full request/response schema of each
engine mode, and `os_core/main.cpp` for the CLI.

## Setup

### 1. Build the C++ OS engine

```bash
cd os_core
make
./hospital_os_engine safety < ../docs/sample_scenario.json   # sanity check
```

Requires a C++17 compiler (`g++`) with `-pthread` support. No external
libraries — JSON parsing is a ~250-line self-contained header
(`json_lite.hpp`) so the engine builds anywhere `g++` runs, including a
plain VS Code + MinGW setup on Windows.

### 2. Run the Flask backend

```bash
cd backend
pip install -r requirements.txt
python database.py     # creates & seeds hospital.db
python app.py           # serves the API *and* the frontend on :5000
```

Open **http://127.0.0.1:5000** — the dashboard is served by Flask
directly, so there is no separate frontend build step and no CORS
configuration needed.

## Using the dashboard

1. **Overview & RAG** — the live Resource-Allocation Graph plus buttons
   that call each OS algorithm directly. "Run Safety Algorithm" and
   "Detect Deadlock" are read-only checks; "Recover (Preempt)" actually
   mutates the DB by releasing the cheapest deadlocked patient's holds.
2. **Patients / Resources** — admit patients and add resource types.
   Every patient record stores **name, age, sex (Male/Female), weight (kg),
   10-digit mobile number, address, condition and priority**; all of these are
   validated in the browser, in the Flask route and by SQLite `CHECK`
   constraints. A patient can also declare a max claim per resource
   (the Banker's Algorithm `Max` matrix) through the API.
3. **Requests** — file a resource request for a patient, then click
   "run banker's algorithm" to have the engine decide, live, whether
   granting it keeps the system safe.
4. **Concurrency Demo** — launches two real OS threads that contend for
   one resource, so you can show the mutex/condition_variable
   synchronization working, independent of the persisted hospital
   state.
5. **Engine Log** — every algorithm run this session, for the viva.

## Patient record fields

| Field | Type | Rule |
|---|---|---|
| `name` | text | required |
| `age` | integer | 1 – 129 |
| `sex` | text | `Male` or `Female` |
| `weight_kg` | decimal | greater than 0 and below 500 |
| `mobile` | text | exactly 10 digits (stored as text to keep leading zeros) |
| `address` | text | required, at most 200 characters |
| `condition` | text | optional |
| `priority` | integer | 1 = Critical, 2 = Urgent, 3 = Stable |

Example API call (`POST /api/patients`):

```json
{
  "name": "Meera Joshi", "age": 29, "sex": "Female",
  "weight_kg": 54.5, "mobile": "9876512345",
  "address": "14 Park Road, Dehradun, Uttarakhand",
  "condition": "Fracture", "priority": 2,
  "max_claims": { "Doctors": 1, "Operation_Rooms": 1 }
}
```

Invalid input returns HTTP 400 with a message such as
`Mobile number must be exactly 10 digits.`

**Upgrading an older database:** if you already have a `hospital.db`
created before these fields existed, either delete it and run
`python database.py` again (cleanest), or just start the app —
`init_db()` adds the missing columns automatically (old patients will
show "—" for them).

## Manufacturing a deadlock for the demo

The seed data starts deadlock-free on purpose (so you can show a SAFE
state first). To manufacture a real circular-wait for the demo:

1. Declare max claims for two patients on two *different* scarce
   resources (e.g. Patient A max 1 Ventilator, Patient B max 1
   Operation Room).
2. Grant each patient their own resource via a Request.
3. Manually set both resources' `available_units` to 0 (simulating the
   rest of the hospital using them), then have Patient A request the
   Operation Room and Patient B request the Ventilator.
4. Click **Detect Deadlock** — the graph highlights the cycle in red.
5. Click **Recover** — watch the cheapest patient get preempted and the
   cycle break.

`docs/viva-questions.md` has this scripted as a step-by-step demo with
the exact API calls, plus the questions examiners typically ask about
each algorithm.

## Repository layout

```
os_core/       C++17 OS engine (Banker's, detection, recovery, real threads)
backend/       Flask REST API + SQLite schema + subprocess bridge to os_core
frontend/      Vanilla HTML/CSS/JS dashboard (no build step, no framework)
docs/          Architecture notes, JSON schemas, viva prep
```
