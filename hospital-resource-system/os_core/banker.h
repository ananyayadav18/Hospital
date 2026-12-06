#pragma once
#include <vector>
#include <string>

// BankerAlgorithm implements Dijkstra's Banker's Algorithm:
//   - Safety Algorithm: is the CURRENT state safe? (Silberschatz 7.6.1)
//   - Resource-Request Algorithm: can a request be granted safely? (7.6.2)
//
// Rows = processes (patients), Columns = resource types
// (doctors, operation rooms, ICU beds, ventilators, nurses...).
class BankerAlgorithm {
public:
    int numProcesses;
    int numResources;
    std::vector<int> available;                  // Available[j]
    std::vector<std::vector<int>> allocation;     // Allocation[i][j]
    std::vector<std::vector<int>> maxClaim;       // Max[i][j]
    std::vector<std::vector<int>> need;           // Need[i][j] = Max - Allocation

    BankerAlgorithm(int procs, int res);

    void recomputeNeed();

    // Returns true if the current state is safe, and fills safeSequence
    // with a safe execution order of process indices if so.
    bool isSafe(std::vector<int>& safeSequence) const;

    // Simulates granting `request` to process `pid`. If granting it keeps
    // the system in a safe state, the grant is committed and true is
    // returned along with the resulting safe sequence. Otherwise the
    // tentative state is rolled back and false is returned.
    bool requestResources(int pid, const std::vector<int>& request,
                           std::vector<int>& safeSequence, std::string& reason);
};
