# Viva Prep

## 3-minute scripted demo

1. Open the dashboard, point at the Overview tab. "Every patient here is
   a process; every resource is a preemptable/non-preemptable resource
   type, exactly like Silberschatz Ch. 7–8."
2. Click **Run Safety Algorithm**. Explain: "This is Dijkstra's Banker's
   Algorithm safety check — it asks whether a sequence exists in which
   every patient could finish if they eventually claimed their declared
   maximum."
3. Go to Requests, file a request, click "run banker's algorithm".
   Explain the three checks the engine does in order: `Request ≤ Need`,
   `Request ≤ Available`, then the safety re-check on the tentative
   state — and that it rolls back automatically if unsafe.
4. Manufacture the deadlock (see README §"Manufacturing a deadlock").
   Click **Detect Deadlock** — the RAG turns red on the two circularly
   waiting patients.
5. Click **Recover** — explain the preemption policy: "cheapest victim
   first, by total units currently held — a common cost-minimization
   heuristic from §8.7.3."
6. Switch to the Concurrency Demo tab, launch two threads against a
   1-unit resource. "This isn't a diagram — these are real
   `std::thread`s blocked on a real `std::condition_variable`."

## Likely questions & answers

**Q: Why C++ for the algorithms instead of doing it in Python/Flask?**
A: The brief specifically asks for OS concepts — real processes,
threads, mutexes. Those are meaningful at the systems level; Python's
GIL makes "real concurrency" a much weaker demonstration. The C++
engine is also independently testable via its CLI (`echo scenario.json
| ./hospital_os_engine safety`), decoupled from the web stack.

**Q: What's the time complexity of the Safety Algorithm?**
A: O(n²·m) — n processes, m resource types; each of the n passes scans
up to n unfinished processes, each check is O(m).

**Q: What's the difference between your `detect` mode and the Banker's
`safety` check?**
A: Safety uses `Max` (a promise) to ask "could this fail in the
future?" Detection uses `Request` (actual outstanding asks) to ask "is
the system deadlocked right now?" No `Max` matrix is needed for
detection — that's precisely what makes it usable at runtime, when you
don't know a process's future maximum claim.

**Q: How do you pick which process to preempt?**
A: Cheapest victim by total currently-held units (`recoverByPreemption`
in `deadlock_detection.cpp`). Real systems also weigh priority, how
long the process has run, and how many times it's already been
preempted (starvation risk) — noted in the code comment but simplified
here for judge-ability. Priority is captured on the patient record and
would be the natural next tie-breaker.

**Q: Where's the Resource-Allocation Graph actually stored?**
A: It isn't — it's derived on every request from `Allocation` and
`Request`/pending-request rows in SQLite (`buildGraphEdges` in
`deadlock_detection.cpp`, called from the `detect` engine mode). The
graph is a *view* of the state, not separate state.

**Q: What happens if the C++ binary isn't built?**
A: `os_bridge.py` raises a clear `EngineError` ("...run `make` inside
os_core/ first") that the Flask route surfaces as a 500 with that
message, rather than silently falling back to a Python
re-implementation — keeping the C++ engine the single source of truth.

**Q: Why SQLite instead of MySQL/Postgres?**
A: Zero setup for a viva demo — the whole DB is one file
(`backend/hospital.db`), recreated by `python database.py`. The schema
(see `docs/architecture.md`) is ordinary relational DDL and would port
to MySQL/Postgres with no logic changes; only `database.py`'s
connection helper would change.

**Q: Which patient details do you store, and how are they validated?**
A: Name, age, sex (Male/Female), weight in kg, a 10-digit mobile number,
address, condition and priority. Validation happens in three layers — HTML form
attributes, `validate_patient()` in the Flask route, and SQLite `CHECK`
constraints — so invalid data is rejected even if one layer is bypassed.

**Q: Why is the mobile number stored as TEXT and not INTEGER?**
A: A phone number is an identifier, not a quantity: we never do
arithmetic on it, and an integer column would drop leading zeros and
overflow on some formats. TEXT plus a `CHECK` for exactly 10 digits is
the correct model.

**Q: Do sex, weight and address affect the OS algorithms?**
A: No. They are part of the patient record (DBMS side). The engine only
uses the Allocation, Max and Request vectors. Clinical priority is the
only patient attribute that could influence victim selection, and
that is noted as a future tie-breaker.
