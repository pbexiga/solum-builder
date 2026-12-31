#pragma once
#include <juce_gui_basics/juce_gui_basics.h>

#include "meters.h"
#include "widgets.h"

namespace player {

// What goes to the speakers, by Volume: left and right, which are the same, upright, its highest
// under them, or that it clips or is muted.
class OutMeter : public juce::Component, public juce::SettableTooltipClient {
 public:
  OutMeter();
  void show(const Meter &out, bool muted);
  const juce::String &figure() const { return figure_; }
  void resized() override;
  void paint(juce::Graphics &g) override;  // the figure: the bars are a part of their own

 private:
  static constexpr double kLeast = -60;  // dB, at the bars' foot
  static float along(double level);      // 0 to 1
  void drawBars(juce::Graphics &g, juce::Rectangle<float> area) const;
  float now_ = 0, highest_ = 0;
  bool clips_ = false, muted_ = false;
  Moving bars_{[this](juce::Graphics &g, juce::Rectangle<float> area) { drawBars(g, area); }};
  juce::String figure_{"-"};
};

}  // namespace player
