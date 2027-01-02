// How loud a sound is at each frequency, as it looks natural to the eye: up at once, down slowly,
// and the highest left standing for a moment.
#pragma once
#include <juce_dsp/juce_dsp.h>
#include <juce_graphics/juce_graphics.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

#include "levels.h"
#include "tape.h"

namespace player {

class Spectrum {
 public:
  static constexpr int kPoints = 560;  // even steps from kLow to kHigh
  static constexpr double kLow = 20, kHigh = 20000;  // hertz
  // dB under full scale: the picture's ends
  static constexpr double kFloor = -95, kTop = -5;
  // dB a second: the curve, and a held peak
  static constexpr double kFalls = 40, kSinks = 20;
  static constexpr double kHolds = 1;  // seconds a peak stands
  using Curve = std::array<float, kPoints>;  // dB

  Spectrum() { clear(); }
  void clear();
  // What's on the tape up to `end`, `passed` seconds after the last time; `full`: its full scale.
  void look(const Tape &tape, std::uint64_t end, double passed, double full);
  void quiet(double passed);  // nothing's heard
  const Curve &now() const { return now_; }
  const Curve &held() const { return held_; }
  // nothing of it would be seen
  bool empty() const {
    return *std::max_element(held_.begin(), held_.end()) < static_cast<float>(kFloor);
  }
  // which point
  static double at(double hertz) {
    return (kPoints - 1) * std::log(hertz / kLow) / std::log(kHigh / kLow);
  }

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

// The hertz across a picture: 50 Hz to 10 kHz, where a guitar is, or `wide`, 20 Hz to 20 kHz.
struct Across {
  bool wide = false;
  double low() const { return wide ? 20 : 50; }
  double high() const { return wide ? 20000 : 10000; }
  // 0 to 1
  float at(double hertz) const {
    return static_cast<float>(std::log(hertz / low()) / std::log(high() / low()));
  }
  double hertz(float share) const {
    return low() * std::pow(high() / low(), static_cast<double>(share));
  }
  // each that's written: how far across, and its word
  template <class Does>
  void marks(Does does) const {
    for (const auto &[hertz, word] : {std::pair{50, "50"},
                                      {100, "100"},
                                      {200, "200"},
                                      {500, "500"},
                                      {1000, "1k"},
                                      {2000, "2k"},
                                      {5000, "5k"},
                                      {10000, "10k"}})
      if (hertz > low() && hertz < high()) does(at(hertz), word);
  }
  // A curve of the spectrum by its height at each step across `area`, for `Theme::trace`.
  std::vector<float> heights(const Spectrum::Curve &of, juce::Rectangle<float> area) const;
};

}  // namespace player
