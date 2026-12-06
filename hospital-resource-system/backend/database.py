"""
SQLite persistence layer.

Tables
------
resources           : hospital resource types (Doctors, ICU_Beds, ...)
patients            : admitted patients (OS "processes"), with demographics
                      (age, sex, weight_kg, mobile, address) as required by the course
                      instructor
patient_max_claims  : each patient's declared maximum claim per resource
                      (the Max matrix Banker's Algorithm needs)
allocations         : currently-held resource units per patient
                      (the Allocation matrix). released_at IS NULL = active.
resource_requests   : outstanding / historical requests
                      (the Request matrix used by deadlock detection)
simulation_logs     : every OS-engine run, input + output, for the
                      dashboard's activity feed and for the viva.
"""
import sqlite3
import os
import re

DB_PATH = os.path.join(os.path.dirname(__file__), "hospital.db")

VALID_SEX = ("Male", "Female")

SCHEMA = """
CREATE TABLE IF NOT EXISTS resources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    total_units INTEGER NOT NULL,
    available_units INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    age INTEGER CHECK (age > 0 AND age < 130),
    sex TEXT NOT NULL CHECK (sex IN ('Male', 'Female')),
    weight_kg REAL NOT NULL CHECK (weight_kg > 0 AND weight_kg < 500),
    mobile TEXT NOT NULL CHECK (length(mobile) = 10 AND mobile NOT GLOB '*[^0-9]*'),
    address TEXT NOT NULL CHECK (length(trim(address)) > 0 AND length(address) <= 200),
    condition TEXT,
    priority INTEGER DEFAULT 3,
    admitted_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS patient_max_claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    resource_id INTEGER NOT NULL REFERENCES resources(id) ON DELETE CASCADE,
    max_units INTEGER NOT NULL,
    UNIQUE(patient_id, resource_id)
);

CREATE TABLE IF NOT EXISTS allocations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    resource_id INTEGER NOT NULL REFERENCES resources(id) ON DELETE CASCADE,
    units INTEGER NOT NULL,
    allocated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    released_at TEXT
);

CREATE TABLE IF NOT EXISTS resource_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    resource_id INTEGER NOT NULL REFERENCES resources(id) ON DELETE CASCADE,
    units INTEGER NOT NULL,
    status TEXT DEFAULT 'pending',
    reason TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS simulation_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_type TEXT NOT NULL,
    input_json TEXT,
    output_json TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
"""

SEED = {
    "resources": [
        ("Doctors", 5),
        ("ICU_Beds", 4),
        ("Ventilators", 3),
        ("Operation_Rooms", 2),
        ("Nurses", 8),
    ],
    # (name, age, sex, weight_kg, mobile, address, condition, priority)
    "patients": [
        ("Ramesh Sharma", 62, "Male",   74.0, "9876543210", "12 Rajpur Road, Dehradun, Uttarakhand", "Post-op cardiac", 1),
        ("Ayesha Khan",   34, "Female", 58.5, "9876501234", "45 Civil Lines, Haridwar, Uttarakhand", "Severe pneumonia", 1),
        ("Vikram Verma",  45, "Male",   82.0, "9812345678", "7 Gandhi Nagar, Rishikesh, Uttarakhand", "Trauma, RTA", 2),
        ("Sunita Nair",   71, "Female", 61.0, "9898989898", "221 Model Colony, Pune, Maharashtra", "Renal failure", 2),
        ("Farhan Iyer",   28, "Male",   69.5, "9123456780", "88 Sector 15, Noida, Uttar Pradesh", "Observation", 3),
    ],
}


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# --------------------------------------------------------------------------
# Validation (used by add_patient and by your API routes)
# --------------------------------------------------------------------------
def validate_patient(name, age, sex, weight_kg, mobile, address, priority=3):
    """Return a list of error strings. Empty list = valid."""
    errors = []
    if not name or not str(name).strip():
        errors.append("Name is required.")
    try:
        if not (0 < int(age) < 130):
            errors.append("Age must be between 1 and 129.")
    except (TypeError, ValueError):
        errors.append("Age must be a number.")
    if sex not in VALID_SEX:
        errors.append("Sex must be Male or Female.")
    try:
        if not (0 < float(weight_kg) < 500):
            errors.append("Weight must be between 0 and 500 kg.")
    except (TypeError, ValueError):
        errors.append("Weight must be a number.")
    if not re.fullmatch(r"\d{10}", str(mobile or "")):
        errors.append("Mobile number must be exactly 10 digits.")
    if not address or not str(address).strip():
        errors.append("Address is required.")
    elif len(str(address).strip()) > 200:
        errors.append("Address must be at most 200 characters.")
    try:
        if int(priority) not in (1, 2, 3):
            errors.append("Priority must be 1, 2 or 3.")
    except (TypeError, ValueError):
        errors.append("Priority must be 1, 2 or 3.")
    return errors


def add_patient(name, age, sex, weight_kg, mobile, address, condition="", priority=3):
    """Validate and insert a patient. Returns the new patient id.
    Raises ValueError with all validation messages if input is bad."""
    errors = validate_patient(name, age, sex, weight_kg, mobile, address, priority)
    if errors:
        raise ValueError("; ".join(errors))
    conn = get_connection()
    try:
        cur = conn.execute(
            "INSERT INTO patients (name, age, sex, weight_kg, mobile, address, condition, priority) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (name.strip(), int(age), sex, float(weight_kg), str(mobile),
             str(address).strip(), condition, int(priority)),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


# --------------------------------------------------------------------------
# Migration for an OLD hospital.db created before sex/weight/mobile existed
# (SQLite cannot add CHECK constraints via ALTER, so these are plain columns.
#  Simplest alternative: delete hospital.db and re-run this file.)
# --------------------------------------------------------------------------
def migrate_patients(conn):
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(patients)")}
    for col, ddl in [("sex", "TEXT"), ("weight_kg", "REAL"), ("mobile", "TEXT"), ("address", "TEXT")]:
        if col not in existing:
            conn.execute(f"ALTER TABLE patients ADD COLUMN {col} {ddl}")
    conn.commit()


def init_db(seed_if_empty=True):
    conn = get_connection()
    conn.executescript(SCHEMA)
    conn.commit()
    migrate_patients(conn)  # no-op on a fresh DB

    if seed_if_empty:
        count = conn.execute("SELECT COUNT(*) FROM resources").fetchone()[0]
        if count == 0:
            for name, total in SEED["resources"]:
                conn.execute(
                    "INSERT INTO resources (name, total_units, available_units) VALUES (?,?,?)",
                    (name, total, total),
                )
            for name, age, sex, weight, mobile, address, condition, priority in SEED["patients"]:
                conn.execute(
                    "INSERT INTO patients "
                    "(name, age, sex, weight_kg, mobile, address, condition, priority) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (name, age, sex, weight, mobile, address, condition, priority),
                )
            conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print(f"Initialized database at {DB_PATH}")
