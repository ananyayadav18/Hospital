"""
os_bridge.py

This is the seam between the web layer and the Operating Systems layer.
Every safety check, deadlock detection, recovery and concurrency demo the
dashboard triggers is executed by the compiled C++ binary in ../os_core —
Python never re-implements Banker's Algorithm; it only builds the JSON
scenario and hands it to the real OS engine as a subprocess, exactly like
a shell would.
"""
import json
import os
import subprocess

_here = os.path.dirname(os.path.abspath(__file__))
ENGINE_PATH = os.path.join(_here, "..", "os_core", "hospital_os_engine")
if os.name == "nt":
    ENGINE_PATH += ".exe"


class EngineError(RuntimeError):
    pass


def run_engine(mode: str, scenario: dict, timeout=10) -> dict:
    """Run `hospital_os_engine <mode>` with `scenario` piped in as JSON on
    stdin, and return the parsed JSON result from stdout."""
    if not os.path.exists(ENGINE_PATH):
        raise EngineError(
            "hospital_os_engine is not built yet. Run `make` inside os_core/ first."
        )
    try:
        proc = subprocess.run(
            [ENGINE_PATH, mode],
            input=json.dumps(scenario),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise EngineError(f"OS engine timed out in mode '{mode}'")

    if proc.returncode != 0:
        raise EngineError(f"OS engine failed in mode '{mode}': {proc.stderr.strip()}")

    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise EngineError(f"OS engine produced invalid JSON: {proc.stdout[:500]}")
