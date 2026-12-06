#include "deadlock_detection.h"
#include <algorithm>
#include <numeric>

DeadlockDetector::DeadlockDetector(int procs, int res)
    : numProcesses(procs), numResources(res),
      available(res, 0),
      allocation(procs, std::vector<int>(res, 0)),
      request(procs, std::vector<int>(res, 0)) {}

std::vector<int> DeadlockDetector::detect() const {
    std::vector<int> work = available;
    std::vector<bool> finish(numProcesses, false);

    // A process with zero current allocation trivially can't be blocked.
    for (int i = 0; i < numProcesses; i++) {
        bool hasAlloc = false;
        for (int j = 0; j < numResources; j++) if (allocation[i][j] > 0) hasAlloc = true;
        if (!hasAlloc) finish[i] = true;
    }

    bool progress = true;
    while (progress) {
        progress = false;
        for (int i = 0; i < numProcesses; i++) {
            if (finish[i]) continue;
            bool canFinish = true;
            for (int j = 0; j < numResources; j++) {
                if (request[i][j] > work[j]) { canFinish = false; break; }
            }
            if (canFinish) {
                for (int j = 0; j < numResources; j++) work[j] += allocation[i][j];
                finish[i] = true;
                progress = true;
            }
        }
    }

    std::vector<int> deadlocked;
    for (int i = 0; i < numProcesses; i++)
        if (!finish[i]) deadlocked.push_back(i);
    return deadlocked;
}

std::vector<DeadlockDetector::Edge> DeadlockDetector::buildGraphEdges(
    const std::vector<std::string>& processNames,
    const std::vector<std::string>& resourceNames) const {
    std::vector<Edge> edges;
    for (int i = 0; i < numProcesses; i++) {
        for (int j = 0; j < numResources; j++) {
            if (allocation[i][j] > 0)
                edges.push_back({resourceNames[j], processNames[i], "assignment"});
            if (request[i][j] > 0)
                edges.push_back({processNames[i], resourceNames[j], "request"});
        }
    }
    return edges;
}

std::vector<int> DeadlockDetector::recoverByPreemption() {
    std::vector<int> preempted;
    std::vector<int> deadlocked = detect();

    while (!deadlocked.empty()) {
        // pick the deadlocked process holding the FEWEST total allocated
        // units — cheapest victim, a common priority-based heuristic
        // (Silberschatz 8.7.3: "which process to preempt / cost minimization").
        int victim = deadlocked[0];
        int victimTotal = std::accumulate(allocation[victim].begin(), allocation[victim].end(), 0);
        for (int pid : deadlocked) {
            int total = std::accumulate(allocation[pid].begin(), allocation[pid].end(), 0);
            if (total < victimTotal) { victim = pid; victimTotal = total; }
        }

        // preempt: release everything the victim holds back to Available,
        // clear its outstanding request (it is rolled back / rescheduled).
        for (int j = 0; j < numResources; j++) {
            available[j] += allocation[victim][j];
            allocation[victim][j] = 0;
            request[victim][j] = 0;
        }
        preempted.push_back(victim);
        deadlocked = detect();
    }
    return preempted;
}
