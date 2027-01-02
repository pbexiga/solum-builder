#include "in_out.h"

#include <algorithm>
#include <cmath>

#include "rig.h"

namespace player {
namespace {
constexpr float kWords = 26, kFoot = 18;
}

InOut::InOut(const juce::String &line) {
  setTitle("In and out");
  setTooltip(
      "How loud the sound is to the ear, going in and coming out: with both bars as long, it's as "
      "loud on as off. "
      "The white marks are its peaks. " +
      line);
  addAndMakeVisible(in_.part);
  addAndMakeVisible(after_.part);
}

float InOut::along(double volts) {
  return static_cast<float>(
      std::clamp(std::log(std::max(volts, kLeast) / kLeast) / std::log(kMost / kLeast), 0.0, 1.0));
}

void InOut::Bar::place(juce::Rectangle<float> where) {
  area = where;
  const bool up = where.getHeight() > where.getWidth();
  part.setBounds(where.expanded(up ? 3 : 0, up ? 0 : 3).getSmallestIntegerContainer());
}

void InOut::Bar::show(One next) {
  const float steps = 2 * std::max(area.getWidth(), area.getHeight());
  const auto same = [&](float a, float b) {
    return juce::roundToInt(steps * a) == juce::roundToInt(steps * b);
  };
  if (same(at.loud, next.loud) && same(at.peak, next.peak) && same(at.line, next.line) &&
      (at.peak > at.line) == (next.peak > next.line))
    return;
  at = next;
  part.repaint();
}

void InOut::show(const Meters::Levels &levels, double most, double trim) {
  const auto read = [](const Meters::Side &from, double line, double gain) {
    return One{along(gain * from.loud.volts()), along(gain * from.peak.highest()), along(line)};
  };
  in_.show(read(levels.in, most, trim));
  after_.show(read(levels.after, Rig::kUsualMost, 1));
}

void InOut::resized() {
  const auto wide = static_cast<float>(getWidth()), high = static_cast<float>(getHeight());
  if (up()) {
    in_.place({wide / 4 - 3, 0, 6, high - kFoot});
    return after_.place({wide * .75f - 3, 0, 6, high - kFoot});
  }
  const float apart = high > 40 ? 9.0f : 7.5f;
  in_.place({kWords, high / 2 - apart - 2.5f, wide - kWords, 5});
  after_.place({kWords, high / 2 + apart - 2.5f, wide - kWords, 5});
}

void InOut::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  for (const auto &[name, its] : {std::pair{"In", &in_}, {"Out", &after_}}) {
    const juce::Rectangle<float> bar = its->area;
    if (up())
      theme.centred(g, name, theme.text(11), Theme::kText2, bar.getCentreX(), bar.getBottom() + 14,
                    static_cast<float>(getWidth()) / 2);
    else
      theme.write(g, name, theme.text(12), Theme::kText2, 0, bar.getCentreY() + 4, kWords);
  }
}

}  // namespace player
