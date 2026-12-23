// Command line program for the C++ arbitrator: repeats or times decisions from standard input.
//
// Author: Rajib Dash
//
//   arbitrator replay          prints the result of every decision, to compare it with Python
//   arbitrator time [rounds]   measures how long the decisions take
//
// Each input line is one decision with 25 numbers, written by tools/cpp_arbitrator.py. Real
// numbers use hexadecimal form, which keeps every digit.
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string>
#include <vector>

#include "arbitrator.hpp"

namespace {

using Clock = std::chrono::steady_clock;
constexpr double kBudgetNs = 30000;                   // README section 8.5
constexpr std::size_t kFlushBytes = 16 * 1024 * 1024;  // more than the caches of most processors
constexpr std::size_t kColdDecisions = 1000;

// One decision: the arbitrator with its settings and state, and the inputs of the slot.
struct Case {
    mrss::Arbitrator arbitrator;
    mrss::Demand demand;
    mrss::Slot slot;
    int first;
};

// Reads the numbers of one line in order, and remembers whether one was missing.
class Reader {
public:
    explicit Reader(const std::string& line) : at_(line.c_str()) {}
    double real() {
        char* end = nullptr;
        const double value = std::strtod(at_, &end);
        ok_ = ok_ && end != at_;
        at_ = end;
        return value;
    }
    int integer() {
        char* end = nullptr;
        const long value = std::strtol(at_, &end, 10);
        ok_ = ok_ && end != at_ && value >= -2000000000L && value <= 2000000000L;
        at_ = end;
        return static_cast<int>(value);
    }
    // True if every number was there and nothing is left over.
    bool complete() const { return ok_ && at_[std::strspn(at_, " \r")] == '\0'; }

private:
    const char* at_;
    bool ok_ = true;
};

// Reads all decisions before the work starts, so that reading is never part of a measurement.
bool read_cases(std::vector<Case>& cases) {
    std::string line;
    while (std::getline(std::cin, line)) {
        Reader in(line);
        mrss::Config c;
        const int policy = in.integer();
        c.policy = static_cast<mrss::Policy>(policy);
        c.cores = in.integer();
        c.banks = in.integer();
        for (int& x : c.fixed) x = in.integer();
        c.weight6 = in.real();
        for (double& x : c.core_factor) x = in.real();
        for (double& x : c.bank_factor) x = in.real();
        c.headroom = in.real();
        c.switch_us = in.real();
        mrss::Slot s;
        s.carrier = in.integer();
        s.only6 = in.integer();
        for (double* x : {&s.core, &s.bank, &s.shared_core, &s.shared_bank}) *x = in.real();
        mrss::PerRat<int> owned{};
        for (int& x : owned) x = in.integer();
        mrss::Demand d;
        for (int& x : d.need) x = in.integer();
        for (int& x : d.prio) x = in.integer();
        const int first = in.integer();
        if (!in.complete() || policy < 1 || policy > 3) {
            std::fprintf(stderr, "line %zu is not a valid decision\n", cases.size() + 1);
            return false;
        }
        cases.push_back({mrss::Arbitrator(c), d, s, first});
        cases.back().arbitrator.set_owned(owned);
    }
    if (cases.empty()) {
        std::fprintf(stderr, "no decisions on standard input\n");
    }
    return !cases.empty();
}

// Prints one line per decision: status, blocks, cores, banks, capacity, moves, owners, checks.
void replay(std::vector<Case>& cases) {
    for (Case& c : cases) {
        const mrss::Split s = c.arbitrator.split(c.demand, c.slot, c.first);
        if (s.status != mrss::Status::kOk) {
            std::printf("%d\n", static_cast<int>(s.status));
            continue;
        }
        const mrss::Commit m = c.arbitrator.commit(s.rb, c.slot);
        std::printf("0 %d %d %d %d %d %d %a %a %d %d %d %d\n", s.rb[0], s.rb[1], m.cores[0],
                    m.cores[1], m.banks[0], m.banks[1], m.capacity[0], m.capacity[1], m.moved,
                    c.arbitrator.owned()[0], c.arbitrator.owned()[1], s.checks);
    }
}

// Results go here, so that the compiler cannot remove a decision whose result nobody reads.
volatile int sink = 0;

// Time of one complete decision (split and commit) in nanoseconds.
double timed(const Case& c) {
    mrss::Arbitrator arbitrator = c.arbitrator;   // a copy, so each round starts the same way
    const auto start = Clock::now();
    const mrss::Split s = arbitrator.split(c.demand, c.slot, c.first);
    const mrss::Commit m = arbitrator.commit(s.rb, c.slot);
    const auto end = Clock::now();
    sink = sink + s.rb[0] + m.cores[1];
    return std::chrono::duration<double, std::nano>(end - start).count();
}

// Value below which the given part of the sorted times lies.
double quantile(const std::vector<double>& sorted, double part) {
    const auto last = static_cast<double>(sorted.size() - 1);
    return sorted[static_cast<std::size_t>(part * last)];
}

// Measures all decisions and prints "name value" lines. Returns false if one is too slow.
//
// Three questions need three measurements:
// - Which decision is the hardest? Each one is repeated, and its fastest time counts, because
//   an interruption by the operating system can only make it slower.
// - What can happen on this computer? All single times count, with every interruption.
// - What if other work has filled the caches? This is normal at the start of a slot, so the
//   caches are overwritten before each decision.
bool measure(const std::vector<Case>& cases, int rounds) {
    std::vector<double> best(cases.size(), 1e300), all;
    all.reserve(cases.size() * static_cast<std::size_t>(rounds));
    for (int round = 0; round < rounds; ++round) {
        for (std::size_t i = 0; i < cases.size(); ++i) {
            const double ns = timed(cases[i]);
            best[i] = std::min(best[i], ns);
            all.push_back(ns);
        }
    }
    std::vector<double> cold;
    std::vector<unsigned char> junk(kFlushBytes, 1);
    const std::size_t step = std::max<std::size_t>(1, cases.size() / kColdDecisions);
    for (std::size_t i = 0; i < cases.size(); i += step) {
        for (std::size_t k = 0; k < junk.size(); k += 64) {
            junk[k] = static_cast<unsigned char>(junk[k] + 1);
        }
        sink = sink + junk[i % junk.size()];
        cold.push_back(timed(cases[i]));
    }
    std::vector<double> clock;
    for (int i = 0; i < 10000; ++i) {
        const auto start = Clock::now();
        clock.push_back(std::chrono::duration<double, std::nano>(Clock::now() - start).count());
    }
    for (auto* v : {&best, &all, &cold, &clock}) std::sort(v->begin(), v->end());
    const auto late = std::count_if(all.begin(), all.end(), [](double t) { return t > kBudgetNs; });
    std::printf("decisions %zu\nrounds %d\nclock_ns %.0f\n", cases.size(), rounds,
                quantile(clock, 0.5));
    std::printf("median_ns %.0f\nslowest_ns %.0f\n", quantile(best, 0.5), best.back());
    std::printf("all_p9999_ns %.0f\nall_max_ns %.0f\nall_late %lld\n", quantile(all, 0.9999),
                all.back(), static_cast<long long>(late));
    std::printf("cold_median_ns %.0f\ncold_p99_ns %.0f\ncold_max_ns %.0f\n", quantile(cold, 0.5),
                quantile(cold, 0.99), cold.back());
    return best.back() <= kBudgetNs;
}

}  // namespace

int main(int argc, char** argv) {
    const std::string mode = argc > 1 ? argv[1] : "";
    const int rounds = argc > 2 ? std::atoi(argv[2]) : 20;
    if ((mode != "replay" && mode != "time") || rounds < 1 || rounds > 100000) {
        std::fprintf(stderr, "usage: arbitrator replay | time [rounds]   (decisions on stdin)\n");
        return 2;
    }
    std::ios::sync_with_stdio(false);
    std::vector<Case> cases;
    if (!read_cases(cases)) {
        return 2;
    }
    if (mode == "replay") {
        replay(cases);
        return 0;
    }
    return measure(cases, rounds) ? 0 : 1;
}
