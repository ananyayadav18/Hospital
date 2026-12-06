const API = {
  async _req(method, path, body) {
    const opts = { method, headers: {} };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(path, opts);
    let data = null;
    try { data = await res.json(); } catch (e) { /* no body */ }
    if (!res.ok) {
      const msg = (data && data.error) ? data.error : `Request to ${path} failed (${res.status})`;
      throw new Error(msg);
    }
    return data;
  },
  getResources: () => API._req("GET", "/api/resources"),
  addResource: (body) => API._req("POST", "/api/resources", body),
  getPatients: () => API._req("GET", "/api/patients"),
  addPatient: (body) => API._req("POST", "/api/patients", body),
  getState: () => API._req("GET", "/api/state"),
  getRequests: () => API._req("GET", "/api/requests"),
  createRequest: (body) => API._req("POST", "/api/requests", body),
  fulfillRequest: (id) => API._req("POST", `/api/simulate/request/${id}`),
  releaseAllocation: (id) => API._req("POST", `/api/allocations/${id}/release`),
  runSafety: () => API._req("POST", "/api/simulate/safety"),
  runDetect: () => API._req("POST", "/api/simulate/detect"),
  runRecover: () => API._req("POST", "/api/simulate/recover"),
  runConcurrency: (body) => API._req("POST", "/api/simulate/concurrency", body),
  deletePatient: (id) => API._req("DELETE", `/api/patients/${id}`),
  deleteResource: (id) => API._req("DELETE", `/api/resources/${id}`),
  deleteRequest: (id) => API._req("DELETE", `/api/requests/${id}`),
  setMaxClaim: (id, body) => API._req("POST", `/api/patients/${id}/max_claims`, body),
  createDeadlockDemo: () => API._req("POST", "/api/demo/deadlock"),
  clearDeadlockDemo: () => API._req("DELETE", "/api/demo/deadlock"),
  getLogs: () => API._req("GET", "/api/logs"),
};
