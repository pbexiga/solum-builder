// The way up to the engine's own rate and back: a half-band filter, 80 dB down where it must be,
// flat to 20 kHz. Half its taps are zero, so each direction does a quarter of the work.
#pragma once
#include <vector>

namespace solum {

constexpr double kTopOfHearing = 20000;

class HalfBand {
 public:
  explicit HalfBand(double rate);  // the lower one
  // Up and back down again, in samples at the lower rate.
  int latency() const { return latency_; }
  // The taps that aren't zero or the middle one's half; they add up to a half.
  const std::vector<double> &taps() const { return taps_; }

 private:
  int latency_;
  std::vector<double> taps_;
};

class Upsampler {
 public:
  explicit Upsampler(const HalfBand &filter);
  void fill(double value);  // as if it had been playing `value` all along
  void process(const double *in, double *out, int n);  // n in, 2 n out

 private:
  std::vector<double> taps_, past_;
  int at_ = 0;
};

class Downsampler {
 public:
  explicit Downsampler(const HalfBand &filter);
  void fill(double value);
  void process(const double *in, double *out, int n, int stride);  // 2 n in, n out, spaced out

 private:
  std::vector<double> taps_, even_, odd_;
  int at_ = 0;
};

}  // namespace solum
