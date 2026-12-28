// Levels between the parts of the chain, as the builder's renders have them (solum/audio/render.py).
#pragma once
#include <atomic>
#include <cmath>

namespace player {

inline constexpr double kRate = 48000;     // the one rate the player runs at
inline constexpr int kBlock = 64;          // samples the chain takes at a time, at most
inline constexpr double kDefaultDbu = 12;  // a capture that doesn't give its input level

inline double fromDb(double db) { return std::pow(10.0, db / 20); }

// Peak volts of a full-scale sine whose level is `dbu`.
inline double fullScaleVolts(double dbu) { return 0.7746 * fromDb(dbu) * std::sqrt(2.0); }

// A gain any thread may change: it moves to its new value over the next block, and starts at
// the last one set before the first block.
class Gain {
 public:
  explicit Gain(double gain = 1) : wanted_(gain) {}
  void set(double gain) { wanted_ = gain; }
  void process(double *x, int n) {
    const double to = wanted_;
    if (!started_) now_ = to;
    started_ = true;
    const double step = (to - now_) / n;
    for (int j = 0; j < n; j++) x[j] *= now_ + step * (j + 1);
    now_ = to;
  }

 private:
  std::atomic<double> wanted_;
  double now_ = 0;  // the audio thread's, and the next
  bool started_ = false;
};

}  // namespace player
