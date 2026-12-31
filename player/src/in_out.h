#pragma once
#include <juce_gui_basics/juce_gui_basics.h>

#include "meters.h"

namespace player {

// How loud it is going into a block and coming out of it, on its card, to match one with the other:
// two bars, each with a mark at its peaks, and a line at the most to go by (`Rig::most`), amber once
// a peak passes it. No figures: volts say little of a digital block (D-1052).
class InOut : public juce::Component, public juce::SettableTooltipClient {
 public:
  explicit InOut(const juce::String &line);  // what the line is
  void show(const Meters::Levels &levels, double most);  // `most`: for what goes in
  void paint(juce::Graphics &g) override;

 private:
  static constexpr double kLeast = .01, kMost = 20;  // volts, at the bars' ends
  static float along(double volts);  // 0 to 1
  struct One {
    float loud = 0, peak = 0, line = 0;
  };
  One in_, after_;
};

}  // namespace player
