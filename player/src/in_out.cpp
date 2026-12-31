#include "in_out.h"

#include <algorithm>
#include <cmath>

#include "rig.h"
#include "widgets.h"

namespace player {
namespace {
constexpr float kWords = 26;
}

InOut::InOut(const juce::String &line) {
  setTitle("In and out");
  setTooltip("How loud the sound is to the ear, going in and coming out: with both bars as long, it's as loud on as off. "
             "The white marks are its peaks. " + line);
}

float InOut::along(double volts) {
  return static_cast<float>(std::clamp(std::log(std::max(volts, kLeast) / kLeast) / std::log(kMost / kLeast), 0.0, 1.0));
}

void InOut::show(const Meters::Levels &levels, double most) {
  const auto read = [](const Meters::Side &from, double line) { return One{along(from.loud.volts()), along(from.peak.highest()), along(line)}; };
  const One in = read(levels.in, most), after = read(levels.after, Rig::kUsualMost);
  const auto same = [](const One &a, const One &b) {
    return juce::approximatelyEqual(a.loud, b.loud) && juce::approximatelyEqual(a.peak, b.peak) && juce::approximatelyEqual(a.line, b.line);
  };
  if (same(in, in_) && same(after, after_)) return;
  in_ = in;
  after_ = after;
  repaint();
}

void InOut::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  if (getHeight() > getWidth()) {  // upright, side by side
    const float wide = static_cast<float>(getWidth()) / 2, foot = static_cast<float>(getHeight()) - 18;
    const auto column = [&](const char *name, const One &its, float x) {
      theme.level(g, {x - 3, 0, 6, foot}, its.loud, its.peak, its.line);
      theme.centred(g, name, theme.text(11), Theme::kText2, x, foot + 14, wide);
    };
    column("In", in_, wide / 2);
    return column("Out", after_, wide * 1.5f);
  }
  const float bar = static_cast<float>(getWidth()) - kWords, middle = static_cast<float>(getHeight()) / 2, apart = getHeight() > 40 ? 9.0f : 7.5f;
  const auto row = [&](const char *name, const One &its, float y) {
    theme.write(g, name, theme.text(12), Theme::kText2, 0, y + 4, kWords);
    theme.level(g, {kWords, y - 2.5f, bar, 5}, its.loud, its.peak, its.line);
  };
  row("In", in_, middle - apart);
  row("Out", after_, middle + apart);
}

}  // namespace player
