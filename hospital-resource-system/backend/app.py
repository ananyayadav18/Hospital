"""
Flask backend for the Hospital Resource Allocation & Deadlock Prevention
System.

Responsibilities of THIS file: HTTP routing, request validation, and
translating the SQLite state into the JSON scenarios the C++ OS engine
expects (via os_bridge.run_engine). It intentionally contains no OS
algorithms itself — those live in os_core/ and are verifiable/gradeable
independently of the web layer.
"""
import sys
import os

# Flask and its dependencies are bundled in backend/libs, so no `pip install`
# is needed. (Falls back to a normally-installed Flask if libs/ is missing.)
_LIBS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "libs")
if os.path.isdir(_LIBS) and _LIBS not in sys.path:
    sys.path.insert(0, _LIBS)

import json
from flask import Flask, request, jsonify, send_from_directory

from database import get_connection, init_db, DB_PATH, validate_patient
from os_bridge import run_engine, EngineError

FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "..", "frontend")

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path="")


# ---------------------------------------------------------------- helpers
def row_to_dict(row):
    return {k: row[k] for k in row.keys()}


def fetch_resources(conn):
    return [row_to_dict(r) for r in conn.execute("SELECT * FROM resources ORDER BY id")]


def fetch_patients(conn):
    return [row_to_dict(r) for r in conn.execute("SELECT * FROM patients ORDER BY id")]


def fetch_max_claims(conn, patient_id, resource_ids):
    """Returns a dict resource_id -> max_units for one patient, defaulting
    to their current allocation (i.e. no headroom declared) if unset."""
    rows = conn.execute(
        "SELECT resource_id, max_units FROM patient_max_claims WHERE patient_id = ?",
        (patient_id,),
    ).fetchall()
    claims = {r["resource_id"]: r["max_units"] for r in rows}
    return {rid: claims.get(rid, 0) for rid in resource_ids}


def fetch_allocation_matrix(conn, patients, resources):
    """Returns dict patient_id -> {resource_id -> units} for ACTIVE allocations."""
    rows = conn.execute(
        "SELECT patient_id, resource_id, SUM(units) as units FROM allocations "
        "WHERE released_at IS NULL GROUP BY patient_id, resource_id"
    ).fetchall()
    matrix = {p["id"]: {r["id"]: 0 for r in resources} for p in patients}
    for row in rows:
        if row["patient_id"] in matrix:
            matrix[row["patient_id"]][row["resource_id"]] = row["units"]
    return matrix


def fetch_pending_request_matrix(conn, patients, resources):
    rows = conn.execute(
        "SELECT patient_id, resource_id, SUM(units) as units FROM resource_requests "
        "WHERE status = 'pending' GROUP BY patient_id, resource_id"
    ).fetchall()
    matrix = {p["id"]: {r["id"]: 0 for r in resources} for p in patients}
    for row in rows:
        if row["patient_id"] in matrix:
            matrix[row["patient_id"]][row["resource_id"]] = row["units"]
    return matrix


def build_scenario_for_banker(conn):
    resources = fetch_resources(conn)
    patients = fetch_patients(conn)
    resource_ids = [r["id"] for r in resources]
    alloc = fetch_allocation_matrix(conn, patients, resources)

    scenario = {
        "resources": [r["name"] for r in resources],
        "available": [r["available_units"] for r in resources],
        "patients": [],
    }
    for p in patients:
        claims = fetch_max_claims(conn, p["id"], resource_ids)
        scenario["patients"].append({
            "name": p["name"],
            "allocation": [alloc[p["id"]][rid] for rid in resource_ids],
            "max": [claims[rid] for rid in resource_ids],
        })
    return scenario, resources, patients


def build_scenario_for_detection(conn):
    resources = fetch_resources(conn)
    patients = fetch_patients(conn)
    resource_ids = [r["id"] for r in resources]
    alloc = fetch_allocation_matrix(conn, patients, resources)
    pending = fetch_pending_request_matrix(conn, patients, resources)

    scenario = {
        "resources": [r["name"] for r in resources],
        "available": [r["available_units"] for r in resources],
        "patients": [],
    }
    for p in patients:
        scenario["patients"].append({
            "name": p["name"],
            "allocation": [alloc[p["id"]][rid] for rid in resource_ids],
            "request": [pending[p["id"]][rid] for rid in resource_ids],
        })
    return scenario, resources, patients


def log_run(conn, run_type, scenario, result):
    conn.execute(
        "INSERT INTO simulation_logs (run_type, input_json, output_json) VALUES (?,?,?)",
        (run_type, json.dumps(scenario), json.dumps(result)),
    )
    conn.commit()


# ------------------------------------------------------------------ CRUD
@app.get("/api/resources")
def list_resources():
    conn = get_connection()
    data = fetch_resources(conn)
    conn.close()
    return jsonify(data)


@app.post("/api/resources")
def create_resource():
    body = request.get_json(force=True)
    conn = get_connection()
    conn.execute(
        "INSERT INTO resources (name, total_units, available_units) VALUES (?,?,?)",
        (body["name"], body["total_units"], body["total_units"]),
    )
    conn.commit()
    data = fetch_resources(conn)
    conn.close()
    return jsonify(data), 201


@app.get("/api/patients")
def list_patients():
    conn = get_connection()
    resources = fetch_resources(conn)
    patients = fetch_patients(conn)
    resource_ids = [r["id"] for r in resources]
    alloc = fetch_allocation_matrix(conn, patients, resources)
    out = []
    for p in patients:
        d = row_to_dict(p)
        d["allocation"] = {r["name"]: alloc[p["id"]][r["id"]] for r in resources}
        d["max_claims"] = {
            r["name"]: v for r, v in zip(resources, fetch_max_claims(conn, p["id"], resource_ids).values())
        }
        out.append(d)
    conn.close()
    return jsonify(out)


@app.post("/api/patients")
def create_patient():
    body = request.get_json(force=True)

    # Validate the fields the instructor required: sex, weight, mobile, address
    errors = validate_patient(
        body.get("name"), body.get("age"), body.get("sex"),
        body.get("weight_kg"), body.get("mobile"), body.get("address"),
        body.get("priority", 3),
    )
    if errors:
        return jsonify({"error": "; ".join(errors)}), 400

    conn = get_connection()
    # Max claims must be whole numbers between 0 and the resource's total units
    for res_name, max_units in (body.get("max_claims") or {}).items():
        res = conn.execute("SELECT total_units FROM resources WHERE name = ?", (res_name,)).fetchone()
        if res and (not isinstance(max_units, int) or max_units < 0 or max_units > res["total_units"]):
            conn.close()
            return jsonify({"error": f"Max claim for {res_name} must be a whole number from 0 to {res['total_units']}."}), 400
    cur = conn.execute(
        "INSERT INTO patients (name, age, sex, weight_kg, mobile, address, condition, priority) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (body["name"].strip(), int(body["age"]), body["sex"], float(body["weight_kg"]),
         str(body["mobile"]), body["address"].strip(), body.get("condition"),
         int(body.get("priority", 3))),
    )
    patient_id = cur.lastrowid
    for res_name, max_units in (body.get("max_claims") or {}).items():
        res = conn.execute("SELECT id FROM resources WHERE name = ?", (res_name,)).fetchone()
        if res:
            conn.execute(
                "INSERT INTO patient_max_claims (patient_id, resource_id, max_units) VALUES (?,?,?)",
                (patient_id, res["id"], max_units),
            )
    conn.commit()
    conn.close()
    return jsonify({"id": patient_id}), 201


# -------------------------------------------------------------- requests
@app.get("/api/requests")
def list_requests():
    conn = get_connection()
    rows = conn.execute(
        "SELECT rr.*, p.name as patient_name, res.name as resource_name "
        "FROM resource_requests rr "
        "JOIN patients p ON p.id = rr.patient_id "
        "JOIN resources res ON res.id = rr.resource_id "
        "ORDER BY rr.id DESC"
    ).fetchall()
    conn.close()
    return jsonify([row_to_dict(r) for r in rows])


@app.post("/api/requests")
def create_request():
    body = request.get_json(force=True)
    conn = get_connection()
    res = conn.execute("SELECT id FROM resources WHERE name = ?", (body["resource"],)).fetchone()
    if not res:
        conn.close()
        return jsonify({"error": f"unknown resource {body['resource']}"}), 400
    cur = conn.execute(
        "INSERT INTO resource_requests (patient_id, resource_id, units, status) VALUES (?,?,?, 'pending')",
        (body["patient_id"], res["id"], body["units"]),
    )
    conn.commit()
    req_id = cur.lastrowid
    conn.close()
    return jsonify({"id": req_id, "status": "pending"}), 201


# ---------------------------------------------------------------- deletes
def _remove_patient(conn, patient_id):
    """Give back any resources the patient still holds, then delete them."""
    for a in conn.execute(
        "SELECT resource_id, SUM(units) AS u FROM allocations "
        "WHERE patient_id = ? AND released_at IS NULL GROUP BY resource_id", (patient_id,)
    ).fetchall():
        conn.execute(
            "UPDATE resources SET available_units = available_units + ? WHERE id = ?",
            (a["u"], a["resource_id"]),
        )
    conn.execute("DELETE FROM patients WHERE id = ?", (patient_id,))


@app.delete("/api/patients/<int:patient_id>")
def delete_patient(patient_id):
    conn = get_connection()
    if not conn.execute("SELECT id FROM patients WHERE id = ?", (patient_id,)).fetchone():
        conn.close()
        return jsonify({"error": "patient not found"}), 404
    _remove_patient(conn, patient_id)
    conn.commit()
    conn.close()
    return jsonify({"deleted": True})


@app.delete("/api/resources/<int:resource_id>")
def delete_resource(resource_id):
    conn = get_connection()
    if not conn.execute("SELECT id FROM resources WHERE id = ?", (resource_id,)).fetchone():
        conn.close()
        return jsonify({"error": "resource not found"}), 404
    held = conn.execute(
        "SELECT COUNT(*) AS c FROM allocations WHERE resource_id = ? AND released_at IS NULL",
        (resource_id,),
    ).fetchone()["c"]
    if held:
        conn.close()
        return jsonify({"error": "Resource is currently allocated to a patient. Delete or release those first."}), 400
    conn.execute("DELETE FROM resources WHERE id = ?", (resource_id,))
    conn.commit()
    conn.close()
    return jsonify({"deleted": True})


@app.delete("/api/requests/<int:request_id>")
def delete_request(request_id):
    conn = get_connection()
    cur = conn.execute("DELETE FROM resource_requests WHERE id = ?", (request_id,))
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        return jsonify({"error": "request not found"}), 404
    return jsonify({"deleted": True})



@app.post("/api/patients/<int:patient_id>/max_claims")
def set_max_claim(patient_id):
    """Create or change one Max-claim entry (the Banker's Algorithm Max matrix)."""
    body = request.get_json(force=True)
    conn = get_connection()
    if not conn.execute("SELECT id FROM patients WHERE id = ?", (patient_id,)).fetchone():
        conn.close()
        return jsonify({"error": "patient not found"}), 404
    res = conn.execute("SELECT id, total_units FROM resources WHERE name = ?", (body.get("resource"),)).fetchone()
    if not res:
        conn.close()
        return jsonify({"error": "unknown resource"}), 400
    units = body.get("max_units")
    if not isinstance(units, int) or units < 0 or units > res["total_units"]:
        conn.close()
        return jsonify({"error": f"Max claim must be a whole number from 0 to {res['total_units']}."}), 400
    held = conn.execute(
        "SELECT COALESCE(SUM(units),0) AS u FROM allocations "
        "WHERE patient_id = ? AND resource_id = ? AND released_at IS NULL", (patient_id, res["id"])
    ).fetchone()["u"]
    if units < held:
        conn.close()
        return jsonify({"error": f"Patient already holds {held} unit(s); max claim cannot be lower."}), 400
    conn.execute(
        "INSERT OR REPLACE INTO patient_max_claims (patient_id, resource_id, max_units) VALUES (?,?,?)",
        (patient_id, res["id"], units),
    )
    conn.commit()
    conn.close()
    return jsonify({"saved": True})


# ------------------------------------------------------------ deadlock demo
DEMO_PATIENTS = ("Demo_Patient_A", "Demo_Patient_B")
DEMO_RESOURCES = ("Demo_Resource_X", "Demo_Resource_Y")


def _clear_demo(conn):
    for name in DEMO_PATIENTS:
        row = conn.execute("SELECT id FROM patients WHERE name = ?", (name,)).fetchone()
        if row:
            _remove_patient(conn, row["id"])
    for name in DEMO_RESOURCES:
        conn.execute("DELETE FROM resources WHERE name = ?", (name,))


@app.post("/api/demo/deadlock")
def create_deadlock_demo():
    """Builds a guaranteed circular wait in the real database:
    A holds X and waits for Y, B holds Y and waits for X, both have 0 free."""
    conn = get_connection()
    _clear_demo(conn)
    x = conn.execute("INSERT INTO resources (name, total_units, available_units) VALUES (?,1,0)", (DEMO_RESOURCES[0],)).lastrowid
    y = conn.execute("INSERT INTO resources (name, total_units, available_units) VALUES (?,1,0)", (DEMO_RESOURCES[1],)).lastrowid
    ids = []
    for name, sex, mobile in ((DEMO_PATIENTS[0], "Male", "9000000001"), (DEMO_PATIENTS[1], "Female", "9000000002")):
        ids.append(conn.execute(
            "INSERT INTO patients (name, age, sex, weight_kg, mobile, address, condition, priority) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (name, 40, sex, 70.0, mobile, "Deadlock demo patient", "Deadlock demo", 1),
        ).lastrowid)
    a, b = ids
    for pid in ids:
        for rid in (x, y):
            conn.execute("INSERT INTO patient_max_claims (patient_id, resource_id, max_units) VALUES (?,?,1)", (pid, rid))
    conn.execute("INSERT INTO allocations (patient_id, resource_id, units) VALUES (?,?,1)", (a, x))
    conn.execute("INSERT INTO allocations (patient_id, resource_id, units) VALUES (?,?,1)", (b, y))
    conn.execute("INSERT INTO resource_requests (patient_id, resource_id, units, status) VALUES (?,?,1,'pending')", (a, y))
    conn.execute("INSERT INTO resource_requests (patient_id, resource_id, units, status) VALUES (?,?,1,'pending')", (b, x))
    conn.commit()
    conn.close()
    return jsonify({"created": True})


@app.delete("/api/demo/deadlock")
def clear_deadlock_demo():
    conn = get_connection()
    _clear_demo(conn)
    conn.commit()
    conn.close()
    return jsonify({"cleared": True})


@app.post("/api/allocations/<int:allocation_id>/release")
def release_allocation(allocation_id):
    conn = get_connection()
    row = conn.execute("SELECT * FROM allocations WHERE id = ? AND released_at IS NULL", (allocation_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "allocation not found or already released"}), 404
    conn.execute("UPDATE allocations SET released_at = CURRENT_TIMESTAMP WHERE id = ?", (allocation_id,))
    conn.execute(
        "UPDATE resources SET available_units = available_units + ? WHERE id = ?",
        (row["units"], row["resource_id"]),
    )
    conn.commit()
    conn.close()
    return jsonify({"released": True})


# ------------------------------------------------------------- OS engine
@app.get("/api/state")
def get_state():
    """Full snapshot the dashboard renders: resources, patients, active
    allocations, pending requests — everything needed to draw the RAG."""
    conn = get_connection()
    resources = fetch_resources(conn)
    patients = list_patients().json  # reuse the enriched patient list
    pending = conn.execute(
        "SELECT rr.*, p.name as patient_name, res.name as resource_name "
        "FROM resource_requests rr JOIN patients p ON p.id = rr.patient_id "
        "JOIN resources res ON res.id = rr.resource_id WHERE rr.status = 'pending'"
    ).fetchall()
    conn.close()
    return jsonify({
        "resources": resources,
        "patients": patients,
        "pendingRequests": [row_to_dict(r) for r in pending],
    })


@app.post("/api/simulate/safety")
def simulate_safety():
    conn = get_connection()
    scenario, _, _ = build_scenario_for_banker(conn)
    try:
        result = run_engine("safety", scenario)
    except EngineError as e:
        conn.close()
        return jsonify({"error": str(e)}), 500
    log_run(conn, "safety", scenario, result)
    conn.close()
    return jsonify(result)


@app.post("/api/simulate/request/<int:request_id>")
def simulate_request(request_id):
    """Runs the Banker's Algorithm Resource-Request Algorithm for one
    pending request. If it is safe to grant, commits an allocation row and
    decrements the resource pool; otherwise marks the request denied."""
    conn = get_connection()
    req = conn.execute("SELECT * FROM resource_requests WHERE id = ?", (request_id,)).fetchone()
    if not req or req["status"] != "pending":
        conn.close()
        return jsonify({"error": "no such pending request"}), 404

    scenario, resources, patients = build_scenario_for_banker(conn)
    resource_ids = [r["id"] for r in resources]
    patient_ids = [p["id"] for p in patients]
    scenario["requestPatientIndex"] = patient_ids.index(req["patient_id"])
    scenario["request"] = [
        req["units"] if rid == req["resource_id"] else 0 for rid in resource_ids
    ]

    try:
        result = run_engine("request", scenario)
    except EngineError as e:
        conn.close()
        return jsonify({"error": str(e)}), 500

    if result.get("granted"):
        conn.execute(
            "INSERT INTO allocations (patient_id, resource_id, units) VALUES (?,?,?)",
            (req["patient_id"], req["resource_id"], req["units"]),
        )
        conn.execute(
            "UPDATE resources SET available_units = available_units - ? WHERE id = ?",
            (req["units"], req["resource_id"]),
        )
        conn.execute("UPDATE resource_requests SET status='granted', reason=? WHERE id=?",
                     (result.get("reason"), request_id))
    else:
        conn.execute("UPDATE resource_requests SET status='denied', reason=? WHERE id=?",
                     (result.get("reason"), request_id))
    log_run(conn, "request", scenario, result)
    conn.commit()
    conn.close()
    return jsonify(result)


@app.post("/api/simulate/detect")
def simulate_detect():
    conn = get_connection()
    scenario, _, _ = build_scenario_for_detection(conn)
    try:
        result = run_engine("detect", scenario)
    except EngineError as e:
        conn.close()
        return jsonify({"error": str(e)}), 500
    log_run(conn, "detect", scenario, result)
    conn.close()
    return jsonify(result)


@app.post("/api/simulate/recover")
def simulate_recover():
    """Runs preemption-based recovery on the CURRENT state, then actually
    applies it: preempted patients' active allocations are released and
    their pending requests cancelled, mirroring what the engine decided."""
    conn = get_connection()
    scenario, resources, patients = build_scenario_for_detection(conn)
    try:
        result = run_engine("recover", scenario)
    except EngineError as e:
        conn.close()
        return jsonify({"error": str(e)}), 500

    name_to_id = {p["name"]: p["id"] for p in patients}
    for name in result.get("preemptedOrder", []):
        pid = name_to_id.get(name)
        if pid is None:
            continue
        conn.execute(
            "UPDATE allocations SET released_at = CURRENT_TIMESTAMP "
            "WHERE patient_id = ? AND released_at IS NULL",
            (pid,),
        )
        conn.execute(
            "UPDATE resource_requests SET status='cancelled', reason='preempted during deadlock recovery' "
            "WHERE patient_id = ? AND status='pending'",
            (pid,),
        )
    # resync available_units from the engine's final numbers
    for res, avail in zip(resources, result.get("availableAfterRecovery", [])):
        conn.execute("UPDATE resources SET available_units = ? WHERE id = ?", (avail, res["id"]))

    log_run(conn, "recover", scenario, result)
    conn.commit()
    conn.close()
    return jsonify(result)


@app.post("/api/simulate/concurrency")
def simulate_concurrency():
    """Standalone real-thread contention demo (does not mutate persisted
    state) — shows genuine OS synchronization: std::thread patients
    competing for a std::mutex-guarded resource pool."""
    body = request.get_json(force=True)
    scenario = {
        "resources": body["resources"],
        "capacity": body["capacity"],
        "timeoutMillis": body.get("timeoutMillis", 3000),
        "patients": body["patients"],
    }
    conn = get_connection()
    try:
        result = run_engine("simulate", scenario, timeout=15)
    except EngineError as e:
        conn.close()
        return jsonify({"error": str(e)}), 500
    log_run(conn, "simulate", scenario, result)
    conn.close()
    return jsonify(result)


@app.get("/api/logs")
def list_logs():
    conn = get_connection()
    rows = conn.execute("SELECT * FROM simulation_logs ORDER BY id DESC LIMIT 50").fetchall()
    conn.close()
    out = []
    for r in rows:
        d = row_to_dict(r)
        d["input_json"] = json.loads(d["input_json"]) if d["input_json"] else None
        d["output_json"] = json.loads(d["output_json"]) if d["output_json"] else None
        out.append(d)
    return jsonify(out)


# --------------------------------------------------------------- static
@app.get("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")


if __name__ == "__main__":
    init_db()
    print(f"Database ready at {DB_PATH}")
    app.run(debug=True, port=5000)
