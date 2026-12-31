// How loud a sound is at each frequency, as it looks natural to the eye: up at once, down slowly,
// and the highest left standing for a moment.
#pragma once
#include <juce_dsp/juce_dsp.h>

#include <array>
#include <vector>

#include "levels.h"
#include "tape.h"

namespace player {

class Spectrum {
 public:
  static constexpr int kPoints = 560;                      // even steps from kLow to kHigh
  static constexpr double kLow = 20, kHigh = 20000;        // hertz
  static constexpr double kFloor = -95, kTop = -5;         // dB under full scale: the picture's ends
  static constexpr double kFalls = 40, kSinks = 20;        // dB a second: the curve, and a held peak
  static constexpr double kHolds = 1;                      // seconds a peak stands
  using Curve = std::array<float, kPoints>;                // dB

  Spectrum() { clear(); }
  void clear();
  // What's on the tape up to `end`, `passed` seconds after the last time; `full`: its full scale.
  void look(const Tape &tape, std::uint64_t end, double passed, double full);
  void quiet(double passed);  // nothing's heard
  const Curve &now() const { return now_; }
  const Curve &held() const { return held_; }
  static double at(double hertz) { return (kPoints - 1) * std::log(hertz / kLow) / std::log(kHigh / kLow); }  // which point

 private:
  static constexpr int kOrder = 13;  // 8192 samples, at the player's rate
  struct Size {  // for each rate: as long in time
    explicit Size(int times);
    juce::dsp::FFT fft;
    std::vector<float> window, x;
    std::array<int, kPoints> from, to;  // the bins of each point, a twelfth of an octave
    std::array<float, kPoints> middle;  // of it, in bins
  };
  void fall(const Curve &fresh, double passed);

  std::array<std::unique_ptr<Size>, 2> sizes_;  // made when they're needed
  Curve now_, held_, stood_;
};

}  // namespace player
