// Where a pedal's knobs and switches stand in its panel, for any number of them. No drawing.
#pragma once
#include <juce_graphics/juce_graphics.h>

#include <vector>

#include "control.h"

namespace player {

inline constexpr float kPanelWide = 708, kPanelHigh = 360;
inline constexpr float kTitleHigh = 92, kFootHigh = 54;  // the panel's title bar and bottom row
inline constexpr float kFootX = kPanelWide - 54;         // the footswitch, from the panel's left
inline constexpr size_t kPage = 10;                      // the most controls at a time

struct Page {
  struct Dial {
    size_t control;
    juce::Point<float> centre;
    float width;  // for its name
    float radius = 0;  // its own, with larger words; 0: the page's
  };
  struct Toggle {
    size_t control;
    juce::Rectangle<float> area;
    bool beside;  // every position's name beside it, or only the one it's in, under it
  };
  float radius = 40;  // the knobs'
  bool two = false;   // rows
  std::vector<Dial> dials;
  std::vector<Toggle> toggles;
  struct Foot {
    size_t control;
    float x, width;  // its middle, and for its name
  };
  std::vector<Foot> feet;  // on every page: the drawn footswitches that aren't the bypass
};

// `bypass`: the control that is the circuit's own, or -1. At least one page.
std::vector<Page> pages(const std::vector<Control> &controls, int bypass);
// The EQ's: its bands' knobs in two rows, and at `kLevelAt` a line before its level, the last of `count`.
Page eqPage(size_t count);
inline constexpr float kLevelAt = 472;

}  // namespace player
