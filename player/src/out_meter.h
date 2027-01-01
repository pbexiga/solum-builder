#pragma once
#include <juce_gui_basics/juce_gui_basics.h>

#include "meters.h"
#include "widgets.h"

namespace player {

// The sound card's own levels: how high, its highest in figures, or that it clips or is muted. By
// Volume it stands, left and right, which are the same; in *Sound card* it lies, its name over it.
class OutMeter : public juce::Component, public juce::SettableTooltipClient {
 public:
  explicit OutMeter(const juce::String &name, const juce::String &tip);
  void show(const Meter &out, bool muted);
  const juce::String &figure() const { return figure_; }
  void resized() override;
  void paint(juce::Graphics &g) override;  // the figure: the bars are a part of their own

 private:
  static constexpr double kLeast = -60;  // dB, at the bars' foot
  static float along(double level);      // 0 to 1
  bool up() const { return getHeight() > getWidth(); }
  void drawBars(juce::Graphics &g, juce::Rectangle<float> area) const;
  float now_ = 0, highest_ = 0;
  bool clips_ = false, muted_ = false;
  Moving bars_{[this](juce::Graphics &g, juce::Rectangle<float> area) { drawBars(g, area); }};
  juce::String figure_{"-"};
};

}  // namespace player
