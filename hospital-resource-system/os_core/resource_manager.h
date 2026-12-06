#pragma once
#include <vector>
#include <string>
#include <mutex>
#include <condition_variable>
#include <thread>

// ResourceManager runs an actual multi-threaded simulation: every patient
// is a real std::thread ("process") that competes for shared hospital
// resources guarded by a std::mutex + std::condition_variable — this is
// genuine OS-level concurrency and synchronization, not a paper exercise.
class ResourceManager {
public:
    struct PatientRequest {
        std::string patientName;
        std::vector<int> amount;     // units requested per resource type
        int holdMillis;              // how long the patient occupies the resource
        int priority;                // lower = more urgent (used for logging only)
    };

    struct LogEvent {
        long long timestampMs;
        std::string patientName;
        std::string event;   // "REQUESTED", "WAITING", "GRANTED", "RELEASED"
        std::string detail;
    };

    ResourceManager(std::vector<std::string> resourceNames, std::vector<int> capacity);

    // Spawns one real thread per request, runs them concurrently, and
    // returns a chronologically sorted event log once all threads finish.
    std::vector<LogEvent> runSimulation(const std::vector<PatientRequest>& requests, int timeoutMillis);

private:
    std::vector<std::string> resourceNames_;
    std::vector<int> available_;
    std::mutex mtx_;
    std::condition_variable cv_;
    std::vector<LogEvent> log_;
    std::mutex logMtx_;

    void log(const std::string& patient, const std::string& event, const std::string& detail);
    void patientWorker(const PatientRequest& req, int timeoutMillis);
};
