#include "out_meter.h"

namespace player {
namespace {
constexpr int kWords = 180, kFigure = 64;  // lying down: its name, and its figure at the other end
}

OutMeter::OutMeter(const juce::String &name, const juce::String &tip) {
  setTitle(name);
  setTooltip(tip);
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
  const auto length = static_cast<float>(std::max(bars_.getWidth(), bars_.getHeight()));
  const auto same = [&](float a, float b) { return juce::roundToInt(2 * a * length) == juce::roundToInt(2 * b * length); };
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

void OutMeter::resized() {
  if (up()) bars_.setBounds(getWidth() / 2 - 9, 0, 18, getHeight() - 20);
  else bars_.setBounds(kWords + 6, getHeight() / 2 - 4, getWidth() - kWords - 6 - kFigure, 8);
}

void OutMeter::drawBars(juce::Graphics &g, juce::Rectangle<float> area) const {
  const juce::uint32 colour = clips_ ? Theme::kError : muted_ ? Theme::kEdge : Theme::kOk;
  if (!up()) {
    g.setColour(juce::Colour(Theme::kWell));
    g.fillRect(area);
    g.setColour(juce::Colour(colour));
    g.fillRect(area.withWidth(area.getWidth() * now_));
    g.setColour(juce::Colour(Theme::kText));
    if (highest_ > 0) g.fillRect(area.withWidth(1.5f).translated((area.getWidth() - 1.5f) * highest_, 0));
    return;
  }
  const float high = area.getHeight();
  for (const float x : {0, 11}) {
    const juce::Rectangle<float> bar(area.getX() + x, area.getY(), 7, high);
    g.setColour(juce::Colour(Theme::kWell));
    g.fillRect(bar);
    g.setColour(juce::Colour(colour));
    g.fillRect(bar.withTrimmedTop(high * (1 - now_)));
    g.setColour(juce::Colour(Theme::kText));
    if (highest_ > 0) g.fillRect(bar.withHeight(1.5f).translated(0, (high - 1.5f) * (1 - highest_)));
  }
}

void OutMeter::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const bool red = clips_ || muted_;
  const juce::Font font = red ? theme.text(12, true) : theme.figures(12);
  const juce::uint32 colour = red ? Theme::kError : Theme::kText;
  if (!up()) {
    const float y = static_cast<float>(getHeight()) / 2 + 5;
    theme.write(g, getTitle() + ":", theme.text(13), Theme::kText, 0, y, kWords, juce::Justification::right);
    return theme.write(g, figure_, font, colour, static_cast<float>(getWidth() - kFigure), y, kFigure, juce::Justification::right);
  }
  theme.centred(g, figure_, font, colour, static_cast<float>(getWidth()) / 2, static_cast<float>(bars_.getBottom()) + 15, static_cast<float>(getWidth()));
}

}  // namespace player
