#pragma once
#include <juce_gui_basics/juce_gui_basics.h>

#include "meters.h"
#include "widgets.h"

namespace player {

// How loud it is going into a block and coming out of it, on its card, to match one with the other:
// two bars, each with a mark at its peaks, and a line at the most to go by (`Rig::most`), amber
// once a peak passes it. No figures: volts say little of a digital block (D-1052).
class InOut : public juce::Component, public juce::SettableTooltipClient {
 public:
  explicit InOut(const juce::String &line);  // what the line is
  // `most`: for what goes in, which is `trim` times what came to the block.
  void show(const Meters::Levels &levels, double most, double trim = 1);
  void resized() override;
  void paint(juce::Graphics &g) override;  // the words: the bars are parts of their own

 private:
  static constexpr double kLeast = .01, kMost = 20;  // volts, at the bars' ends
  static float along(double volts);  // 0 to 1
  bool up() const { return getHeight() > getWidth(); }  // upright, side by side
  struct One {
    float loud = 0, peak = 0, line = 0;
  };
  struct Bar {
    Moving part{[this](juce::Graphics &g, juce::Rectangle<float>) {
      themeOf(part).level(g, area, at.loud, at.peak, at.line);
    }};
    One at;
    juce::Rectangle<float> area;  // its line is a little longer
    void place(juce::Rectangle<float> where);
    void show(One next);  // drawn again only when it can be seen: half a pixel or more
  } in_, after_;
};

}  // namespace player
