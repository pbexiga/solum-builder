// The way up to the engine's own rate and back: a filter 80 dB down where it must be, flat to
// 20 kHz. Two with the same loudness curve: one that keeps every frequency in step, and one that
// lets each through as soon as it can.
#pragma once
#include <vector>

namespace solum {

constexpr double kTopOfHearing = 20000;

class HalfBand {
 public:
  // `rate`: the lower one. `prompt`: minimum phase, for the least delay.
  HalfBand(double rate, bool prompt);
  // Up and back down again, in samples at the lower rate: a low note's, to the nearest one.
  int latency() const { return latency_; }
  // Its even taps and its odd ones; each add up to a half, or nearly so when it's prompt. With
  // every frequency in step the odd ones are all zero but the middle one: then `odd` is empty,
  // and each direction does a quarter of the work.
  const std::vector<double> &even() const { return even_; }
  const std::vector<double> &odd() const { return odd_; }

 private:
  int latency_;
  std::vector<double> even_, odd_;
};

class Upsampler {
 public:
  explicit Upsampler(const HalfBand &filter);
  void fill(double value);  // as if it had been playing `value` all along
  void process(const double *in, double *out, int n);  // n in, 2 n out

 private:
  std::vector<double> even_taps_, odd_taps_, past_;
  int at_ = 0;
};

class Downsampler {
 public:
  explicit Downsampler(const HalfBand &filter);
  void fill(double value);
  void process(const double *in, double *out, int n, int stride);  // 2 n in, n out, spaced out

 private:
  std::vector<double> even_taps_, odd_taps_, even_, odd_;
  int at_ = 0;
};

}  // namespace solum
