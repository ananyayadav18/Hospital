#include "banker.h"

BankerAlgorithm::BankerAlgorithm(int procs, int res)
    : numProcesses(procs), numResources(res),
      available(res, 0),
      allocation(procs, std::vector<int>(res, 0)),
      maxClaim(procs, std::vector<int>(res, 0)),
      need(procs, std::vector<int>(res, 0)) {}

void BankerAlgorithm::recomputeNeed() {
    for (int i = 0; i < numProcesses; i++)
        for (int j = 0; j < numResources; j++)
            need[i][j] = maxClaim[i][j] - allocation[i][j];
}

bool BankerAlgorithm::isSafe(std::vector<int>& safeSequence) const {
    std::vector<int> work = available;
    std::vector<bool> finish(numProcesses, false);
    safeSequence.clear();

    size_t completed = 0;
    while (completed < (size_t)numProcesses) {
        bool foundOne = false;
        for (int i = 0; i < numProcesses; i++) {
            if (finish[i]) continue;
            bool canProceed = true;
            for (int j = 0; j < numResources; j++) {
                if (need[i][j] > work[j]) { canProceed = false; break; }
            }
            if (canProceed) {
                for (int j = 0; j < numResources; j++) work[j] += allocation[i][j];
                finish[i] = true;
                safeSequence.push_back(i);
                completed++;
                foundOne = true;
            }
        }
        if (!foundOne) break; // no process could proceed -> unsafe
    }
    return completed == (size_t)numProcesses;
}

bool BankerAlgorithm::requestResources(int pid, const std::vector<int>& request,
                                        std::vector<int>& safeSequence, std::string& reason) {
    // Step 1: Request <= Need
    for (int j = 0; j < numResources; j++) {
        if (request[j] > need[pid][j]) {
            reason = "Request exceeds declared maximum claim for this patient";
            return false;
        }
    }
    // Step 2: Request <= Available
    for (int j = 0; j < numResources; j++) {
        if (request[j] > available[j]) {
            reason = "Not enough available units right now — patient must wait";
            return false;
        }
    }
    // Step 3: tentatively allocate
    for (int j = 0; j < numResources; j++) {
        available[j] -= request[j];
        allocation[pid][j] += request[j];
        need[pid][j] -= request[j];
    }
    // Step 4: check safety
    if (isSafe(safeSequence)) {
        reason = "Granted — resulting state is safe";
        return true;
    }
    // rollback
    for (int j = 0; j < numResources; j++) {
        available[j] += request[j];
        allocation[pid][j] -= request[j];
        need[pid][j] += request[j];
    }
    reason = "Denied — granting this would leave the system in an unsafe state";
    return false;
}
