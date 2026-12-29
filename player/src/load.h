#pragma once
#include <algorithm>
#include <atomic>
#include <chrono>

#include "levels.h"

namespace player {

// What the chain costs: the share of the time a buffer lasts that working it out took (1: all of
// it, and the sound breaks up).
class Load {
 public:
  using Clock = std::chrono::steady_clock;

  // For the audio thread: `n` samples were worked out since `started`.
  void add(Clock::time_point started, int n) {
    const std::chrono::duration<double> took = Clock::now() - started;
    const double share = took.count() * kRate / n;
    const bool again = again_.exchange(false);
    const double slow = std::min(1.0, n / (kRate * kSettle));
    now_ = again ? share : now_ + (share - now_) * slow;
    worst_ = again ? share : std::max(worst_.load(), share);
    late_ = (again ? 0 : late_.load()) + (share > 1 ? 1 : 0);
  }
  // any thread
  double now() const { return now_; }
  double worst() const { return worst_; }  // since startAgain
  int late() const { return late_; }        // buffers that took longer than they last, since then
  void startAgain() { again_ = true; }

 private:
  static constexpr double kSettle = 0.3;  // seconds `now` is an average of
  std::atomic<double> now_{0}, worst_{0};
  std::atomic<int> late_{0};
  std::atomic<bool> again_{true};
};

}  // namespace player
