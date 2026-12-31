#include "out_meter.h"

namespace player {

OutMeter::OutMeter() {
  setTooltip("What goes to the speakers: its highest, under the most the sound card can take. When it clips, turn Volume down");
  addAndMakeVisible(bars_);
}

float OutMeter::along(double level) {
  return static_cast<float>(1 - juce::Decibels::gainToDecibels(std::min(1.0, level), kLeast) / kLeast);
}

void OutMeter::show(const Meter &out, bool muted) {
  const float now = along(out.now()), highest = along(out.highest());
  const juce::String figure = muted ? juce::String("Muted") : out.clips() ? juce::String("Clips")
                              : highest <= 0 ? juce::String("-")
                                             : juce::String(juce::roundToInt(juce::Decibels::gainToDecibels(out.highest(), kLeast))) + " dB";
  const auto same = [&](float a, float b) { return juce::roundToInt(2 * a * static_cast<float>(bars_.getHeight())) == juce::roundToInt(2 * b * static_cast<float>(bars_.getHeight())); };
  const bool other = clips_ != out.clips() || muted_ != muted;
  if (other || figure != figure_) repaint();
  else if (same(now, now_) && same(highest, highest_)) return;
  else bars_.repaint();
  now_ = now;
  highest_ = highest;
  clips_ = out.clips();
  muted_ = muted;
  figure_ = figure;
}

void OutMeter::resized() { bars_.setBounds(getWidth() / 2 - 9, 0, 18, getHeight() - 20); }

void OutMeter::drawBars(juce::Graphics &g, juce::Rectangle<float> area) const {
  const float high = area.getHeight();
  for (const float x : {0, 11}) {
    const juce::Rectangle<float> bar(area.getX() + x, area.getY(), 7, high);
    g.setColour(juce::Colour(Theme::kWell));
    g.fillRect(bar);
    g.setColour(juce::Colour(clips_ ? Theme::kError : muted_ ? Theme::kEdge : Theme::kOk));
    g.fillRect(bar.withTrimmedTop(high * (1 - now_)));
    g.setColour(juce::Colour(Theme::kText));
    if (highest_ > 0) g.fillRect(bar.withHeight(1.5f).translated(0, (high - 1.5f) * (1 - highest_)));
  }
}

void OutMeter::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const bool red = clips_ || muted_;
  theme.centred(g, figure_, red ? theme.text(12, true) : theme.figures(12), red ? Theme::kError : Theme::kText, static_cast<float>(getWidth()) / 2, static_cast<float>(bars_.getBottom()) + 15, static_cast<float>(getWidth()));
}

}  // namespace player
