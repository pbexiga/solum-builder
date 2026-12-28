// The trapezoidal rule squeezes the treble: a low-pass set for 15 kHz lands lower. The warp
// filter is a short minimum-phase filter that puts it back, designed from the circuit's own small
// signal at 16 times the rate over that at the engine's. It is right for a small signal only: a
// circuit that clips doesn't lose that treble, so the filter lets go as the circuit strains.
#pragma once
#include <memory>
#include <vector>

#include "core.h"

namespace solum {

constexpr int kWarpTaps = SOLUM_ENGINE_WARP_TAPS;

class WarpDesigner {
 public:
  WarpDesigner(const Circuit &circuit, double rate, const Care &care = {});
  // False when an ohms isn't above 0: nothing changes.
  bool set_knobs(const double *ohms);
  // One of the circuit's probes' filter, kWarpTaps of `taps`; for a circuit without an operating
  // point, one that does nothing. False when there is no such probe.
  bool design(int probe, double *taps);

 private:
  void rest();

  double rate_, treble_;
  int probes_;
  Core coarse_, fine_;
  bool rested_ = false, found_ = false;  // gone to rest since the knobs moved; both found it
};

// One probe's filter, fading to a new one over a block.
class WarpFilter {
 public:
  explicit WarpFilter(double rate);
  void set(const double *taps);
  void fill(double value);
  double rest_gain() const;  // for a voltage that doesn't move
  // `strain`: each sample's, see Strain.
  void process(double *volts, const double *strain, int n, int stride);
  std::complex<double> transfer(double hertz, double rate) const;

 private:
  std::vector<double> now_, next_, past_;
  bool changed_ = false;
  double held_ = 0, release_;  // the most strain lately, and what it loses a sample
  int at_ = 0;
};

}  // namespace solum
