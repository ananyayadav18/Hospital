#include "resource_manager.h"
#include <chrono>
#include <algorithm>
#include <sstream>

using Clock = std::chrono::steady_clock;
static Clock::time_point kStart = Clock::now();

static long long nowMs() {
    return std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - kStart).count();
}

ResourceManager::ResourceManager(std::vector<std::string> resourceNames, std::vector<int> capacity)
    : resourceNames_(std::move(resourceNames)), available_(std::move(capacity)) {}

void ResourceManager::log(const std::string& patient, const std::string& event, const std::string& detail) {
    std::lock_guard<std::mutex> lk(logMtx_);
    log_.push_back({nowMs(), patient, event, detail});
}

void ResourceManager::patientWorker(const PatientRequest& req, int timeoutMillis) {
    log(req.patientName, "REQUESTED",
        "priority=" + std::to_string(req.priority));

    std::unique_lock<std::mutex> lk(mtx_);
    bool canProceed = true;
    for (size_t j = 0; j < req.amount.size(); j++)
        if (req.amount[j] > available_[j]) { canProceed = false; break; }
    if (!canProceed) log(req.patientName, "WAITING", "insufficient units available, blocked on condition_variable");

    bool acquired = cv_.wait_for(lk, std::chrono::milliseconds(timeoutMillis), [&] {
        for (size_t j = 0; j < req.amount.size(); j++)
            if (req.amount[j] > available_[j]) return false;
        return true;
    });

    if (!acquired) {
        log(req.patientName, "TIMEOUT", "gave up waiting after " + std::to_string(timeoutMillis) + "ms");
        return;
    }

    for (size_t j = 0; j < req.amount.size(); j++) available_[j] -= req.amount[j];
    log(req.patientName, "GRANTED", "resources locked");
    lk.unlock();

    std::this_thread::sleep_for(std::chrono::milliseconds(req.holdMillis));

    lk.lock();
    for (size_t j = 0; j < req.amount.size(); j++) available_[j] += req.amount[j];
    log(req.patientName, "RELEASED", "resources returned to pool");
    lk.unlock();
    cv_.notify_all();
}

std::vector<ResourceManager::LogEvent> ResourceManager::runSimulation(
    const std::vector<PatientRequest>& requests, int timeoutMillis) {
    std::vector<std::thread> threads;
    threads.reserve(requests.size());
    for (const auto& req : requests)
        threads.emplace_back(&ResourceManager::patientWorker, this, req, timeoutMillis);
    for (auto& t : threads) t.join();

    std::sort(log_.begin(), log_.end(), [](const LogEvent& a, const LogEvent& b) {
        return a.timestampMs < b.timestampMs;
    });
    return log_;
}
