// Hospital OS Engine
// -------------------
// A single compiled binary that the Flask backend invokes as a subprocess
// for every simulation the dashboard triggers. This is the layer that
// actually does the Operating Systems work: Banker's Algorithm, the
// multi-instance Deadlock Detection Algorithm, preemption-based recovery,
// and a real multi-threaded contention simulation.
//
// Usage:
//   hospital_os_engine <mode> < scenario.json > result.json
//   mode ∈ { safety, request, detect, recover, simulate }
//
// See ../docs/architecture.md for the exact JSON schema per mode.

#include <iostream>
#include <string>
#include <vector>
#include "json_lite.hpp"
#include "banker.h"
#include "deadlock_detection.h"
#include "resource_manager.h"

using jsonlite::Json;

static std::vector<std::string> readNames(const Json& arr) {
    std::vector<std::string> out;
    for (auto& v : arr.arrVal) out.push_back(v.asString());
    return out;
}
static std::vector<int> readInts(const Json& arr) {
    std::vector<int> out;
    for (auto& v : arr.arrVal) out.push_back(v.asInt());
    return out;
}

static Json seqToNames(const std::vector<int>& seq, const std::vector<std::string>& names) {
    Json arr = Json::makeArray();
    for (int idx : seq) arr.push(Json(names[idx]));
    return arr;
}

int runSafety(const Json& scenario) {
    auto resourceNames = readNames(scenario.at("resources"));
    auto available = readInts(scenario.at("available"));
    const auto& patients = scenario.at("patients").arrVal;

    BankerAlgorithm bank((int)patients.size(), (int)resourceNames.size());
    bank.available = available;
    std::vector<std::string> patientNames;
    for (size_t i = 0; i < patients.size(); i++) {
        patientNames.push_back(patients[i].at("name").asString());
        bank.allocation[i] = readInts(patients[i].at("allocation"));
        bank.maxClaim[i] = readInts(patients[i].at("max"));
    }
    bank.recomputeNeed();

    std::vector<int> safeSeq;
    bool safe = bank.isSafe(safeSeq);

    Json out = Json::makeObject();
    out["safe"] = Json(safe);
    out["safeSequence"] = safe ? seqToNames(safeSeq, patientNames) : Json::makeArray();
    if (!safe) out["message"] = Json("System is in an UNSAFE state — no execution order lets every patient finish.");
    else out["message"] = Json("System is SAFE — a completion order exists that satisfies every patient's max claim.");
    std::cout << out.dump(2) << std::endl;
    return 0;
}

int runRequest(const Json& scenario) {
    auto resourceNames = readNames(scenario.at("resources"));
    auto available = readInts(scenario.at("available"));
    const auto& patients = scenario.at("patients").arrVal;
    int reqIdx = scenario.at("requestPatientIndex").asInt();
    auto request = readInts(scenario.at("request"));

    BankerAlgorithm bank((int)patients.size(), (int)resourceNames.size());
    bank.available = available;
    std::vector<std::string> patientNames;
    for (size_t i = 0; i < patients.size(); i++) {
        patientNames.push_back(patients[i].at("name").asString());
        bank.allocation[i] = readInts(patients[i].at("allocation"));
        bank.maxClaim[i] = readInts(patients[i].at("max"));
    }
    bank.recomputeNeed();

    std::vector<int> safeSeq;
    std::string reason;
    bool granted = bank.requestResources(reqIdx, request, safeSeq, reason);

    Json out = Json::makeObject();
    out["granted"] = Json(granted);
    out["reason"] = Json(reason);
    out["safeSequence"] = granted ? seqToNames(safeSeq, patientNames) : Json::makeArray();
    Json newAvail = Json::makeArray();
    for (int v : bank.available) newAvail.push(Json(v));
    out["availableAfter"] = newAvail;
    std::cout << out.dump(2) << std::endl;
    return 0;
}

int runDetect(const Json& scenario) {
    auto resourceNames = readNames(scenario.at("resources"));
    auto available = readInts(scenario.at("available"));
    const auto& patients = scenario.at("patients").arrVal;

    DeadlockDetector det((int)patients.size(), (int)resourceNames.size());
    det.available = available;
    std::vector<std::string> patientNames;
    for (size_t i = 0; i < patients.size(); i++) {
        patientNames.push_back(patients[i].at("name").asString());
        det.allocation[i] = readInts(patients[i].at("allocation"));
        det.request[i] = readInts(patients[i].at("request"));
    }

    auto deadlocked = det.detect();
    auto edges = det.buildGraphEdges(patientNames, resourceNames);

    Json out = Json::makeObject();
    out["deadlocked"] = !deadlocked.empty();
    Json names = Json::makeArray();
    for (int idx : deadlocked) names.push(Json(patientNames[idx]));
    out["deadlockedPatients"] = names;

    Json graph = Json::makeArray();
    for (auto& e : edges) {
        Json edge = Json::makeObject();
        edge["from"] = Json(e.from);
        edge["to"] = Json(e.to);
        edge["type"] = Json(e.type);
        graph.push(edge);
    }
    out["graphEdges"] = graph;
    std::cout << out.dump(2) << std::endl;
    return 0;
}

int runRecover(const Json& scenario) {
    auto resourceNames = readNames(scenario.at("resources"));
    auto available = readInts(scenario.at("available"));
    const auto& patients = scenario.at("patients").arrVal;

    DeadlockDetector det((int)patients.size(), (int)resourceNames.size());
    det.available = available;
    std::vector<std::string> patientNames;
    for (size_t i = 0; i < patients.size(); i++) {
        patientNames.push_back(patients[i].at("name").asString());
        det.allocation[i] = readInts(patients[i].at("allocation"));
        det.request[i] = readInts(patients[i].at("request"));
    }

    auto preempted = det.recoverByPreemption();

    Json out = Json::makeObject();
    out["preemptedOrder"] = seqToNames(preempted, patientNames);
    Json avail = Json::makeArray();
    for (int v : det.available) avail.push(Json(v));
    out["availableAfterRecovery"] = avail;
    out["resolved"] = Json(true);
    std::cout << out.dump(2) << std::endl;
    return 0;
}

int runSimulate(const Json& scenario) {
    auto resourceNames = readNames(scenario.at("resources"));
    auto capacity = readInts(scenario.at("capacity"));
    int timeoutMillis = scenario.has("timeoutMillis") ? scenario.at("timeoutMillis").asInt() : 3000;

    ResourceManager rm(resourceNames, capacity);
    std::vector<ResourceManager::PatientRequest> reqs;
    for (auto& p : scenario.at("patients").arrVal) {
        ResourceManager::PatientRequest r;
        r.patientName = p.at("name").asString();
        r.amount = readInts(p.at("amount"));
        r.holdMillis = p.has("holdMillis") ? p.at("holdMillis").asInt() : 500;
        r.priority = p.has("priority") ? p.at("priority").asInt() : 0;
        reqs.push_back(r);
    }

    auto events = rm.runSimulation(reqs, timeoutMillis);

    Json out = Json::makeObject();
    Json log = Json::makeArray();
    for (auto& e : events) {
        Json ev = Json::makeObject();
        ev["t"] = Json((double)e.timestampMs);
        ev["patient"] = Json(e.patientName);
        ev["event"] = Json(e.event);
        ev["detail"] = Json(e.detail);
        log.push(ev);
    }
    out["log"] = log;
    std::cout << out.dump(2) << std::endl;
    return 0;
}

int main(int argc, char** argv) {
    if (argc < 2) {
        std::cerr << "usage: hospital_os_engine <safety|request|detect|recover|simulate> < scenario.json" << std::endl;
        return 1;
    }
    std::string mode = argv[1];
    std::string input = jsonlite::readAll(std::cin);
    Json scenario;
    try {
        scenario = jsonlite::parse(input);
    } catch (const std::exception& e) {
        std::cerr << "invalid JSON input: " << e.what() << std::endl;
        return 1;
    }

    try {
        if (mode == "safety") return runSafety(scenario);
        if (mode == "request") return runRequest(scenario);
        if (mode == "detect") return runDetect(scenario);
        if (mode == "recover") return runRecover(scenario);
        if (mode == "simulate") return runSimulate(scenario);
    } catch (const std::exception& e) {
        std::cerr << "engine error: " << e.what() << std::endl;
        return 1;
    }
    std::cerr << "unknown mode: " << mode << std::endl;
    return 1;
}
