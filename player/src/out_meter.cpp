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
  theme.panel(g, all, muted_ || clips_ ? Theme::kError : Theme::kLine);
  if (muted_) return theme.centred(g, figure_, theme.text(13, true), Theme::kError, all.getCentreX(), 22, all.getWidth() - 8);
  theme.write(g, "Out", theme.text(12), Theme::kText2, 13, 22, 26);
  for (const float y : {9.0f, 19.0f}) {
    const juce::Rectangle<float> bar(44, y, 94, 6);
    g.setColour(juce::Colour(Theme::kWell));
    g.fillRect(bar);
    g.setColour(juce::Colour(clips_ ? Theme::kError : Theme::kOk));
    g.fillRect(bar.withWidth(bar.getWidth() * now_));
    g.setColour(juce::Colour(Theme::kText));
    if (highest_ > 0) g.fillRect(bar.withWidth(1.5f).translated((bar.getWidth() - 1.5f) * highest_, 0));
  }
  theme.write(g, figure_, theme.figures(12), clips_ ? Theme::kError : Theme::kText, 142, 22, all.getWidth() - 150, juce::Justification::right);
}

}  // namespace player
