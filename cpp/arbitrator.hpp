// MRSS arbitrator: splits one slot between 5G and 6G.
//
// Author: Rajib Dash
//
// Why: the decision has a budget of 30 us in every slot (README section 8.5). Python is good for
// studying the rule, but its running time says nothing about a real baseband. This version can
// be timed.
// How: it follows sim/mrss_sim.py step by step and must return exactly the same splits, which
// tests/test_cpp_arbitrator.py checks. A decision uses no heap memory, no locks, no exceptions
// and no input or output, because any of these could take an unpredictable time.
#pragma once

#include <array>

namespace mrss {

// Carrier and hardware model. The values are the same as in sim/mrss_sim.py.
constexpr double kCoresPerRb = 9.5 / 273;    // DSP cores per resource block at cost 1.0
constexpr double kBanksPerRb = 9.26 / 273;   // CM banks per buffer half at cost 1.0
constexpr double kWindowUs = 0.5 * 1000 * 32 / 125;  // time of the DSP stage in each slot
constexpr int kMaxDemand = 1000000000;       // larger demands are rejected as faulty
constexpr int kMaxSize = 100000;             // same for carrier width, cores and banks

// One value per RAT: index 0 is 5G, index 1 is 6G.
template <typename T>
using PerRat = std::array<T, 2>;

// How the hardware is divided. P1: one shared pool, P2: one pool cut in two, P3: two pools.
enum class Policy { kShared = 1, kStatic = 2, kSeparate = 3 };

enum class Status {
    kOk = 0,
    kFixedSignalsDoNotFit = 1,  // the hardware cannot even carry the fixed signals
    kBadInput = 2               // a value is negative, too large or not a number
};

// Settings from slow control. They change on reconfiguration, not in every slot.
struct Config {
    Policy policy = Policy::kShared;
    int cores = 11;                     // DSP pool (P3: size of each pool)
    int banks = 11;                     // CM banks per buffer half (P3: for each RAT)
    PerRat<int> fixed{8, 4};            // blocks always reserved for fixed signals
    double weight6 = 0.5;               // guaranteed 6G share of the shared blocks
    PerRat<double> core_factor{1, 1};   // DSP cost per block, relative to the README model
    PerRat<double> bank_factor{1, 1};   // CM cost per block, relative to the README model
    double headroom = 0;                // extra DSP load to plan for
    double switch_us = 0;               // time a core loses when it moves to the other RAT
};

// Size and cost of one slot. With TDD, slots differ from each other.
struct Slot {
    int carrier = 273;        // width in full-slot blocks
    int only6 = 0;            // part of it that 5G cannot use, because the 6G carrier is wider
    double core = 1;          // cost factors of the direction, for DSP cores and CM banks
    double bank = 1;
    double shared_core = 1;   // cost of a data block that several devices share with beams,
    double shared_bank = 1;   // relative to a block with one device
};

// Demand reports of both schedulers, in resource blocks.
struct Demand {
    PerRat<int> need{0, 0};
    PerRat<int> prio{0, 0};   // part of need that is urgent, such as retransmissions
};

// Result of split().
struct Split {
    Status status = Status::kOk;
    PerRat<int> rb{0, 0};     // blocks per RAT, including the fixed blocks
    int checks = 0;           // how often fit() was called. Does not depend on the computer
};

// Result of commit().
struct Commit {
    PerRat<int> cores{0, 0};
    PerRat<int> banks{0, 0};          // per buffer half
    PerRat<double> capacity{0, 0};    // cores, minus the time lost by moving
    int moved = 0;                    // cores that change their RAT
};

// The arbitrator for one shared carrier.
//
// split() and commit() are separate because uplink is decided earlier than downlink: splits are
// decided in one order, but cores change owners in the order of the slots.
class Arbitrator {
public:
    // Prepares the cost per block once, so that a decision does not repeat this work.
    explicit Arbitrator(const Config& config) noexcept;

    // kBadInput if a setting makes no sense. split() then refuses to decide.
    Status status() const noexcept { return status_; }

    // Splits one slot, as in README section 8.6. first (0 or 1) is the RAT that may use the
    // last gap in the hardware. The caller alternates it, so that neither RAT is favored.
    Split split(const Demand& demand, const Slot& slot, int first) const noexcept;

    // Assigns cores and banks for a split and remembers the new owners of the cores.
    // Call it in the order of the slots, and only with a split that has the status kOk.
    Commit commit(const PerRat<int>& rb, const Slot& slot) noexcept;

    // Cores that hold the program of each RAT.
    const PerRat<int>& owned() const noexcept { return owned_; }
    void set_owned(const PerRat<int>& owned) noexcept { owned_ = owned; }

private:
    int cores(int rat, int rb, const Slot& slot) const noexcept;
    int banks(int rat, int rb, const Slot& slot) const noexcept;
    bool fit(const PerRat<int>& rb, const Slot& slot, int& checks) const noexcept;
    PerRat<int> raise_to(PerRat<int> rb, const PerRat<int>& target, const Slot& slot, int first,
                         int& checks) const noexcept;

    Config config_;
    Status status_;
    PerRat<double> core_cost_;   // DSP cores per block
    PerRat<double> bank_cost_;   // CM banks per block
    double loss_;                // share of its window that a moved core loses
    PerRat<int> owned_;
};

}  // namespace mrss
