// MRSS arbitrator: implementation. See arbitrator.hpp for the interface.
//
// Author: Rajib Dash
//
// The order of the calculations is the same as in sim/mrss_sim.py. Floating-point results depend
// on that order, and a difference in the last digit could add a whole core. For the same reason
// tools/cpp_arbitrator.py switches off combined multiply-add instructions.
#include "arbitrator.hpp"

#include <algorithm>
#include <cmath>
#include <cstdint>

namespace mrss {
namespace {

// True if low <= value <= high. False for NaN, because every comparison with NaN is false.
bool within(double value, double low, double high) noexcept {
    return value >= low && value <= high;
}

// Checks the settings once, so that a decision does not have to.
Status check(const Config& c) noexcept {
    bool ok = within(c.cores, 0, kMaxSize) && within(c.banks, 0, kMaxSize) &&
              within(c.weight6, 0, 1) && within(c.headroom, 0, 100) &&
              c.switch_us >= 0 && c.switch_us < kWindowUs;
    for (int r = 0; r < 2; ++r) {
        ok = ok && within(c.fixed[r], 0, kMaxSize) && within(c.core_factor[r], 0, 100) &&
             within(c.bank_factor[r], 0, 100);
    }
    return ok ? Status::kOk : Status::kBadInput;
}

// Checks what arrives in every slot.
bool valid(const Demand& d, const Slot& s, int first) noexcept {
    bool ok = (first == 0 || first == 1) && within(s.carrier, 0, kMaxSize) &&
              within(s.only6, 0, s.carrier) &&
              within(s.core, 0, 100) && within(s.bank, 0, 100) &&
              within(s.shared_core, 0, 100) && within(s.shared_bank, 0, 100);
    for (int r = 0; r < 2; ++r) {
        ok = ok && within(d.need[r], 0, kMaxDemand) && within(d.prio[r], 0, kMaxDemand);
    }
    return ok;
}

// Rounds up to whole cores or banks. 1e-9 keeps rounding errors from adding a whole one.
// The upper limit is far above any pool. It only keeps extreme settings inside the int range.
int whole(double amount) noexcept {
    return static_cast<int>(std::min(std::ceil(amount - 1e-9), 1e9));
}

// Largest n in 0..high for which ok(n) is true.
//
// Binary search, so the number of steps is small and known in advance: at most
// log2(high) + 1. It works because more blocks never need less hardware.
template <typename Test>
int largest(int high, Test ok) noexcept {
    int low = 0;
    while (low < high) {
        const int mid = low + (high - low + 1) / 2;
        if (ok(mid)) {
            low = mid;
        } else {
            high = mid - 1;
        }
    }
    return low;
}

}  // namespace

Arbitrator::Arbitrator(const Config& config) noexcept
    : config_(config), status_(check(config)), core_cost_{}, bank_cost_{}, loss_(0), owned_{} {
    if (status_ != Status::kOk) {
        return;
    }
    const double plan = 1 + config.headroom;
    for (int r = 0; r < 2; ++r) {
        core_cost_[r] = kCoresPerRb * config.core_factor[r] * plan;
        bank_cost_[r] = kBanksPerRb * config.bank_factor[r];
    }
    if (config.policy == Policy::kShared) {   // only a shared pool moves cores
        loss_ = config.switch_us / kWindowUs;
    }
    owned_ = {config.cores - config.cores / 2, config.cores / 2};
}

// Whole DSP cores that one RAT needs.
//
// A core from the other RAT first loads a new program and loses part of its time. With
// w = work, o = owned cores and l = lost share, c cores deliver o + (c - o) * (1 - l).
// Solving this for c gives the formula below.
int Arbitrator::cores(int rat, int rb, const Slot& slot) const noexcept {
    const int fixed = config_.fixed[rat];
    const double blocks = fixed + (rb - fixed) * slot.shared_core;
    const double owned = owned_[rat];
    double work = blocks * core_cost_[rat] * slot.core;
    if (loss_ > 0 && work > owned) {
        work = (work - owned * loss_) / (1 - loss_);
    }
    return whole(work);
}

// Whole CM banks that one RAT needs in one buffer half. A bank never belongs to both RATs.
int Arbitrator::banks(int rat, int rb, const Slot& slot) const noexcept {
    const int fixed = config_.fixed[rat];
    const double blocks = fixed + (rb - fixed) * slot.shared_bank;
    return whole(blocks * bank_cost_[rat] * slot.bank);
}

// True if a split fits the carrier, the cores and the banks. Only here do the policies differ.
bool Arbitrator::fit(const PerRat<int>& rb, const Slot& slot, int& checks) const noexcept {
    ++checks;
    // 64 bits, because two large demands together do not fit into 32 bits
    if (static_cast<std::int64_t>(rb[0]) + rb[1] > slot.carrier ||
        rb[0] > slot.carrier - slot.only6) {
        return false;
    }
    const auto allowed = [this](int a, int b, int size) noexcept {
        switch (config_.policy) {
            case Policy::kShared:   return a + b <= size;
            case Policy::kStatic:   return a <= size - size / 2 && b <= size / 2;
            case Policy::kSeparate: return a <= size && b <= size;
        }
        return false;
    };
    return allowed(cores(0, rb[0], slot), cores(1, rb[1], slot), config_.cores) &&
           allowed(banks(0, rb[0], slot), banks(1, rb[1], slot), config_.banks);
}

// Raises a split toward target as far as the hardware allows.
//
// If not everything fits, both RATs grow together in 256 steps, so both are cut back in the
// same proportion. Then each may use what is left, because whole cores and banks leave gaps.
PerRat<int> Arbitrator::raise_to(PerRat<int> rb, const PerRat<int>& target, const Slot& slot,
                                 int first, int& checks) const noexcept {
    if (fit(target, slot, checks)) {
        return target;
    }
    const PerRat<int> start = rb;
    const auto mix = [&](int n) noexcept {
        PerRat<int> out{};
        for (int r = 0; r < 2; ++r) {
            const std::int64_t way = static_cast<std::int64_t>(target[r]) - start[r];
            out[r] = static_cast<int>(start[r] + way * n / 256);
        }
        return out;
    };
    rb = mix(largest(256, [&](int n) noexcept { return fit(mix(n), slot, checks); }));
    for (const int r : {first, 1 - first}) {
        const auto with_extra = [&](int n) noexcept {
            PerRat<int> out = rb;
            out[r] += n;
            return out;
        };
        rb = with_extra(largest(target[r] - rb[r], [&](int n) noexcept {
            return fit(with_extra(n), slot, checks);
        }));
    }
    return rb;
}

Split Arbitrator::split(const Demand& demand, const Slot& slot, int first) const noexcept {
    Split out;
    if (status_ != Status::kOk || !valid(demand, slot, first)) {
        out.status = Status::kBadInput;
        return out;
    }
    const PerRat<int>& fixed = config_.fixed;
    if (!fit(fixed, slot, out.checks)) {
        out.status = Status::kFixedSignalsDoNotFit;
        return out;
    }
    PerRat<int> urgent{}, share{}, full{};
    for (int r = 0; r < 2; ++r) {
        urgent[r] = fixed[r] + std::min(demand.prio[r], demand.need[r]);
        full[r] = fixed[r] + demand.need[r];
    }
    // 1. Urgent traffic
    PerRat<int> rb = raise_to(fixed, urgent, slot, first, out.checks);
    // 2. The guaranteed share of the rest, but never more than a RAT needs
    const int own = std::max(0, slot.only6 - rb[1]);   // free blocks that only 6G can use
    const int left = slot.carrier - rb[0] - rb[1] - own;
    const int share6 = static_cast<int>(left * config_.weight6);
    share = {std::min(full[0], rb[0] + left - share6), std::min(full[1], rb[1] + share6)};
    const int most6 = std::min(full[1], rb[1] + share6 + own);
    rb = raise_to(rb, share, slot, first, out.checks);
    // A wider 6G carrier: its own blocks come after the guaranteed share of 5G
    if (slot.only6 > 0) {
        rb = raise_to(rb, {rb[0], most6}, slot, first, out.checks);
    }
    // 3. Lend what one RAT does not need to the other
    out.rb = raise_to(rb, full, slot, first, out.checks);
    return out;
}

Commit Arbitrator::commit(const PerRat<int>& rb, const Slot& slot) noexcept {
    Commit out;
    PerRat<int> moved{};
    for (int r = 0; r < 2; ++r) {
        out.cores[r] = cores(r, rb[r], slot);
        out.banks[r] = banks(r, rb[r], slot);
        // Fixed pools never move cores. A shared pool moves only what is missing.
        moved[r] = config_.policy == Policy::kShared ? std::max(0, out.cores[r] - owned_[r]) : 0;
        out.capacity[r] = out.cores[r] - moved[r] * loss_;
    }
    for (int r = 0; r < 2; ++r) {
        owned_[r] += moved[r] - moved[1 - r];
    }
    out.moved = moved[0] + moved[1];
    return out;
}

}  // namespace mrss
