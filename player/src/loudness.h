// How loud a sound is to the ear, to match one block with another: its power with the bass turned
// down and the treble up a little, as ITU-R BS.1770 has it (what LUFS are counted from).
#pragma once
#include <algorithm>
#include <atomic>
#include <cmath>

#include "levels.h"

namespace player {

// One thread hears, another takes.
class Loudness {
 public:
  // `times`: samples for each one at the player's rate
  void hear(const double *x, int n, int times) {
    if (times != times_) design(times);
    double sum = 0;
    for (int j = 0; j < n * times; j++) {
      const double y = low_.next(high_.next(x[j]));
      sum += y * y;
    }
    // a bad number would stay in the filters for ever
    if (!std::isfinite(sum)) return design(times);
    sum /= times * kRate;
    double was = energy_.load(std::memory_order_relaxed);
    while (!energy_.compare_exchange_weak(was, was + sum, std::memory_order_relaxed)) {
    }
  }
  // since the last time: volts squared, times seconds
  double take() { return energy_.exchange(0, std::memory_order_relaxed); }

 private:
  struct Stage {
    double b0 = 0, b1 = 0, b2 = 0, a1 = 0, a2 = 0, s1 = 0, s2 = 0;
    double next(double x) {
      const double y = b0 * x + s1;
      s1 = b1 * x - a1 * y + s2;
      s2 = b2 * x - a2 * y;
      return y;
    }
  };
  // The standard gives them at 48 kHz only: these are the analogue filters behind its figures.
  void design(int times) {
    times_ = times;
    const double pi = 3.14159265358979323846, rate = times * kRate;
    {
      const double k = std::tan(pi * 1681.974450955533 / rate), q = .7071752369554196;
      const double high = std::pow(10, 3.999843853973347 / 20),
                   mid = std::pow(high, .4996667741545416), a0 = 1 + k / q + k * k;
      high_ = {(high + mid * k / q + k * k) / a0, 2 * (k * k - high) / a0,
               (high - mid * k / q + k * k) / a0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0};
    }
    const double k = std::tan(pi * 38.13547087602444 / rate), q = .5003270373238773,
                 a0 = 1 + k / q + k * k;
    low_ = {1, -2, 1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0};
  }
  int times_ = 0;
  Stage high_, low_;
  std::atomic<double> energy_{0};
};

}  // namespace player
