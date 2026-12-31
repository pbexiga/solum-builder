#include "out_meter.h"

#include "widgets.h"

namespace player {

OutMeter::OutMeter() {
  setTooltip("What goes to the speakers: its highest, under the most the sound card can take. When it clips, turn Volume down");
}

float OutMeter::along(double level) {
  return static_cast<float>(1 - juce::Decibels::gainToDecibels(std::min(1.0, level), kLeast) / kLeast);
}

void OutMeter::show(const Meter &out, bool muted) {
  const float now = along(out.now()), highest = along(out.highest());
  const juce::String figure = muted ? juce::String("Muted") : out.clips() ? juce::String("Clips")
                              : highest <= 0 ? juce::String("-")
                                             : juce::String(juce::roundToInt(juce::Decibels::gainToDecibels(out.highest(), kLeast))) + " dB";
  if (juce::approximatelyEqual(now, now_) && juce::approximatelyEqual(highest, highest_) && figure == figure_) return;
  now_ = now;
  highest_ = highest;
  clips_ = out.clips();
  muted_ = muted;
  figure_ = figure;
  repaint();
}

void OutMeter::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const auto all = getLocalBounds().toFloat();
  const float foot = all.getHeight() - 20;
  for (const float x : {all.getCentreX() - 9, all.getCentreX() + 2}) {
    const juce::Rectangle<float> bar(x, 0, 7, foot);
    g.setColour(juce::Colour(Theme::kWell));
    g.fillRect(bar);
    g.setColour(juce::Colour(clips_ ? Theme::kError : muted_ ? Theme::kEdge : Theme::kOk));
    g.fillRect(bar.withTrimmedTop(foot * (1 - now_)));
    g.setColour(juce::Colour(Theme::kText));
    if (highest_ > 0) g.fillRect(bar.withHeight(1.5f).translated(0, (foot - 1.5f) * (1 - highest_)));
  }
  theme.centred(g, figure_, clips_ || muted_ ? theme.text(12, true) : theme.figures(12), clips_ || muted_ ? Theme::kError : Theme::kText, all.getCentreX(), foot + 15, all.getWidth());
}

}  // namespace player
