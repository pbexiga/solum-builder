// Levels between the parts of the chain, as the builder's renders have them
// (solum/audio/render.py).
#pragma once
#include <algorithm>
#include <atomic>
#include <cmath>

namespace player {

inline constexpr double kRate = 48000;  // the one rate the player runs at
inline constexpr int kBlock = 64;  // samples the chain takes at a time, at most
inline constexpr double kDefaultDbu = 12;  // a capture that doesn't give its input level
// a sound card's instrument input, until the person says (D-1057)
inline constexpr double kInterfaceDbu = 12.5;

inline double fromDb(double db) { return std::pow(10.0, db / 20); }

// Peak volts of a full-scale sine whose level is `dbu`.
inline double fullScaleVolts(double dbu) { return 0.7746 * fromDb(dbu) * std::sqrt(2.0); }

inline constexpr double kFade = 0.01;  // seconds one thing takes to give way to another
inline constexpr int kFadeSamples = static_cast<int>(kRate * kFade);

// A gain any thread may change: it moves to its new value in kFade, and starts at the last one set
// before the first block.
class Gain {
 public:
  explicit Gain(double gain = 1) : wanted_(gain) {}
  void set(double gain) { wanted_ = gain; }
  template <class Sample>
  void process(Sample *x, int n) {
    const double to = wanted_;
    if (!started_) now_ = to_ = to;
    started_ = true;
    if (to < to_ || to > to_) {
      to_ = to;
      left_ = kFadeSamples;
      step_ = (to - now_) / kFadeSamples;
    }
    for (int j = 0; j < n; j++) {
      if (left_ > 0) now_ = --left_ > 0 ? now_ + step_ : to_;
      x[j] = static_cast<Sample>(x[j] * now_);
    }
  }
  bool silent() const { return started_ && left_ == 0 && now_ <= 0; }  // the audio thread's too

 private:
  std::atomic<double> wanted_;
  // the audio thread's
  double now_ = 0, to_ = 0, step_ = 0;
  int left_ = 0;  // samples until it's there
  bool started_ = false;
};

// The highest a sound has been since somebody last looked. One thread sees, another takes.
class Peak {
 public:
  template <class Sample>
  void see(const Sample *x, int n) {
    double highest = 0;
    for (int j = 0; j < n; j++) highest = std::max(highest, std::abs(static_cast<double>(x[j])));
    double was = highest_.load(std::memory_order_relaxed);
    while (highest > was &&
           !highest_.compare_exchange_weak(was, highest, std::memory_order_relaxed)) {
    }
  }
  double take() { return highest_.exchange(0, std::memory_order_relaxed); }

 private:
  std::atomic<double> highest_{0};
};

}  // namespace player
