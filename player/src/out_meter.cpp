#include "out_meter.h"

namespace player {
namespace {
constexpr int kFigure = 64;  // lying down, at its end
}

OutMeter::OutMeter(const juce::String &name, const juce::String &tip) {
  setTitle(name);
  setTooltip(tip);
  addAndMakeVisible(bars_);
}

float OutMeter::along(double level) {
  return static_cast<float>(1 -
                            juce::Decibels::gainToDecibels(std::min(1.0, level), kLeast) / kLeast);
}

void OutMeter::show(const Meter &out, bool muted) {
  const float now = along(out.now()), highest = along(out.highest());
  const juce::String figure =
      muted         ? juce::String("Muted")
      : out.clips() ? juce::String("Clips")
      : highest <= 0
          ? juce::String("-")
          : juce::String(juce::roundToInt(juce::Decibels::gainToDecibels(out.highest(), kLeast))) +
                " dB";
  const auto length = static_cast<float>(std::max(bars_.getWidth(), bars_.getHeight()));
  const auto same = [&](float a, float b) {
    return juce::roundToInt(2 * a * length) == juce::roundToInt(2 * b * length);
  };
  const bool other = clips_ != out.clips() || muted_ != muted;
  if (other || figure != figure_)
    repaint();
  else if (same(now, now_) && same(highest, highest_))
    return;
  else
    bars_.repaint();
  now_ = now;
  highest_ = highest;
  clips_ = out.clips();
  muted_ = muted;
  figure_ = figure;
}

void OutMeter::resized() {
  if (up())
    bars_.setBounds(getWidth() / 2 - 9, 0, 18, getHeight() - 20);
  else
    bars_.setBounds(0, getHeight() / 2 - 4, getWidth() - kFigure, 8);
}

void OutMeter::drawBars(juce::Graphics &g, juce::Rectangle<float> area) const {
  const Theme &theme = themeOf(*this);
  const Theme::Tone colour = clips_ ? Theme::kError : muted_ ? Theme::kEdge : Theme::kOk;
  constexpr float kNoLine = 2;
  if (!up()) return theme.level(g, area, now_, highest_, kNoLine, colour);
  for (const float x : {0, 11})
    theme.level(g, {area.getX() + x, area.getY(), 7, area.getHeight()}, now_, highest_, kNoLine,
                colour);
}

void OutMeter::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const bool red = clips_ || muted_;
  const juce::Font font = red ? theme.text(12, true) : theme.figures(12);
  const Theme::Tone colour = red ? Theme::kError : Theme::kText;
  if (!up()) {
    const float y = static_cast<float>(getHeight()) / 2 + 5;
    return theme.write(g, figure_, font, colour, static_cast<float>(getWidth() - kFigure), y,
                       kFigure, juce::Justification::right);
  }
  theme.centred(g, figure_, font, colour, static_cast<float>(getWidth()) / 2,
                static_cast<float>(bars_.getBottom()) + 15, static_cast<float>(getWidth()));
}

}  // namespace player
