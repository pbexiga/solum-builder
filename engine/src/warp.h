// The trapezoidal rule squeezes the treble: a low-pass set for 15 kHz lands lower. The warp
// filter is a short minimum-phase filter that puts it back, designed from the circuit's own small
// signal at 16 times the rate over that at the engine's.
#pragma once
#include <memory>
#include <vector>

#include "core.h"

namespace solum {

constexpr int kWarpTaps = SOLUM_ENGINE_WARP_TAPS;

class WarpDesigner {
 public:
  WarpDesigner(const Circuit &circuit, double rate);
  // `taps`: probes x kWarpTaps. False when the ohms aren't usable.
  bool design(const double *ohms, double *taps);

 private:
  double rate_;
  Core coarse_, fine_;
};

// One probe's filter, fading to a new one over a block.
class WarpFilter {
 public:
  WarpFilter();
  void set(const double *taps);
  void fill(double value);
  double rest_gain() const;  // for a voltage that doesn't move
  void process(double *volts, int n, int stride);
  std::complex<double> transfer(double hertz, double rate) const;

 private:
  std::vector<double> now_, next_, past_;
  bool changed_ = false;
  int at_ = 0;
};

}  // namespace solum
