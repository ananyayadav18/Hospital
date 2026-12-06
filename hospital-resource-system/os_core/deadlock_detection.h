#pragma once
#include <vector>
#include <string>

// DeadlockDetector implements the Detection Algorithm for multiple
// instances per resource type (Silberschatz 7.6.2 / 8.6.2), operating on
// Allocation + Request + Available, with NO Max matrix required — this is
// what a real system runs periodically to check "are we deadlocked right now".
class DeadlockDetector {
public:
    int numProcesses;
    int numResources;
    std::vector<int> available;
    std::vector<std::vector<int>> allocation;
    std::vector<std::vector<int>> request; // outstanding request per process

    DeadlockDetector(int procs, int res);

    // Returns the set of process indices that are deadlocked (cannot ever
    // finish given current allocation/requests), empty if none.
    std::vector<int> detect() const;

    // Resource-Allocation-Graph edge list, built from the same data, for
    // the frontend to draw. request-edge: process -> resource,
    // assignment-edge: resource -> process.
    struct Edge { std::string from; std::string to; std::string type; };
    std::vector<Edge> buildGraphEdges(const std::vector<std::string>& processNames,
                                       const std::vector<std::string>& resourceNames) const;

    // Preemption-based recovery: repeatedly picks the deadlocked process
    // holding the fewest resources (cheapest to roll back) and preempts
    // (releases) all of its allocations until no process in the deadlocked
    // set is deadlocked anymore. Returns the ordered list of preempted
    // process indices.
    std::vector<int> recoverByPreemption();
};
