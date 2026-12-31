#pragma once
#include <juce_gui_basics/juce_gui_basics.h>

#include "meters.h"

namespace player {

// What goes to the speakers, by Volume: left and right, which are the same, upright, its highest
// under them, or that it clips or is muted.
class OutMeter : public juce::Component, public juce::SettableTooltipClient {
 public:
  OutMeter();
  void show(const Meter &out, bool muted);
  const juce::String &figure() const { return figure_; }
  void paint(juce::Graphics &g) override;

 private:
  static constexpr double kLeast = -60;  // dB, at the bars' foot
  static float along(double level);      // 0 to 1
  float now_ = 0, highest_ = 0;
  bool clips_ = false, muted_ = false;
  juce::String figure_{"-"};
};

}  // namespace player
