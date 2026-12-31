#include "layout.h"

#include <algorithm>
#include <cmath>

namespace player {
namespace {

using Area = juce::Rectangle<float>;
constexpr float kBottom = kPanelHigh - kFootHigh;
constexpr float kBypassApart = 24;  // more room by the bypass than between the other footswitches
constexpr float kNarrow = 52;  // the least a switch with its name under it needs

Page page(const std::vector<Control> &controls, const std::vector<size_t> &knobs,
          const std::vector<size_t> &switches, const std::vector<size_t> &feet) {
  Page out;
  // The drawn footswitches stand apart from the bypass, and closer together from three.
  const bool tight = feet.size() > 2;
  const float apart = tight ? 72.0f : 84.0f;
  const float feetFrom = kFootX - (feet.empty() ? 0.0f : kBypassApart + apart * static_cast<float>(feet.size()));
  for (size_t k = 0; k < feet.size(); k++) out.feet.push_back({feet[k], feetFrom + apart * static_cast<float>(k), apart});
  const size_t count = knobs.size();
  // From six, two rows; four or five too, when they'd leave no room for the switches or the feet.
  out.two = count > 5 ||
            (count > 3 && (switches.size() > 2 || feet.size() > 1 || (!switches.empty() && !feet.empty())));
  const size_t row = std::max<size_t>(out.two ? (count + 1) / 2 : count, 1);
  // Up to three stand where they are; four and five close up in the same width. The footswitch
  // keeps about 45 free at its left, but for what has no room to give.
  // three leave little: closer to the edge, and more for a switch's names
  const float first = tight ? 72.0f : row <= 3 ? 102.0f : row == 4 ? 90.0f : 82.0f;
  out.radius = out.two ? 27.0f : row <= 3 ? 40.0f : row == 4 ? 37.0f : 33.0f;
  const auto fits = [&](size_t k) { return controls[k].positions.size() <= 3 && controls[k].kind != "dip"; };
  const bool beside = switches.size() <= 2 && std::all_of(switches.begin(), switches.end(), fits);
  const float right = feetFrom - (tight ? 42.0f : out.two || row > 3 ? 52.0f : 70.0f);
  // closer still when the drawn footswitches need the room
  const float kept = switches.empty() ? 0 : beside ? (tight ? 108 : 92) : kNarrow * static_cast<float>((switches.size() + 1) / 2) + 10;
  const float most = (right - kept - out.radius - 5 - first) / static_cast<float>(std::max<size_t>(row - 1, 1));
  const float step = std::min(row <= 3 ? 130.0f : row == 4 ? 118.0f : 101.0f, most);
  out.radius = std::min(out.radius, step / 2 - 8);  // its ring in its own width
  for (size_t k = 0; k < count; k++)
    out.dials.push_back({knobs[k],
                         {first + step * static_cast<float>(k % row),
                          out.two ? 134 + 103 * static_cast<float>(k / row) : 182},
                         step - 6});

  if (switches.empty()) return out;
  const float left = count == 0 ? 40 : first + step * static_cast<float>(row - 1) + out.radius + 10;
  const float room = right - left, top = kTitleHigh + 6, high = kBottom - kTitleHigh - 12;
  if (beside && room >= 80) {
    const float each = high / static_cast<float>(switches.size());
    for (size_t k = 0; k < switches.size(); k++)
      out.toggles.push_back({switches[k], {left + 12, top + each * static_cast<float>(k), room - 12, each}, true});
    return out;
  }
  // of two, one that can have its names beside it has them, the other a column of its own
  const float own = room - kNarrow - 8;
  if (switches.size() == 2 && !beside && own >= 80 && (fits(switches[0]) || fits(switches[1]))) {
    const bool leads = fits(switches[0]);
    const Area named(left + (leads ? 12 : kNarrow + 20), top, own - 12, high), other(leads ? left + own + 4 : left + 4, 130, kNarrow + 4, 132);
    out.toggles.push_back({switches[0], leads ? named : other, leads});
    out.toggles.push_back({switches[1], leads ? other : named, !leads});
    return out;
  }
  const size_t columns = std::min(switches.size(), std::max<size_t>(1, static_cast<size_t>(room / kNarrow)));
  const size_t rows = (switches.size() + columns - 1) / columns;
  const size_t across = (switches.size() + rows - 1) / rows;
  const float wide = std::min(room / static_cast<float>(across), 110.0f), each = high / static_cast<float>(rows);
  for (size_t k = 0; k < switches.size(); k++) {
    const float x = left + wide * static_cast<float>(k % across);
    // in one row they stand by the knobs, their names on the same line
    const Area cell = rows == 1 ? Area(x, 130, wide, 132) : Area(x, top + each * static_cast<float>(k / across), wide, each);
    out.toggles.push_back({switches[k], cell.reduced(1, 0), false});
  }
  return out;
}

}  // namespace

std::vector<Page> pages(const std::vector<Control> &controls, int bypass) {
  std::vector<size_t> feet, rest;
  for (size_t k = 0; k < controls.size(); k++) {
    if (static_cast<int>(k) == bypass) continue;
    (controls[k].kind == "footswitch" ? feet : rest).push_back(k);
  }
  std::vector<Page> out;
  for (size_t from = 0; from == 0 || from < rest.size(); from += kPage) {
    std::vector<size_t> knobs, switches;
    for (size_t k = from; k < std::min(rest.size(), from + kPage); k++)
      (controls[rest[k]].isSwitch() ? switches : knobs).push_back(rest[k]);
    out.push_back(page(controls, knobs, switches, feet));
  }
  return out;
}

Page eqPage(size_t count) {
  Page out;
  out.two = true;
  out.radius = 26;
  const size_t bands = count - 1, row = (bands + 1) / 2;
  for (size_t k = 0; k < bands; k++)
    out.dials.push_back({k, {84 + 108 * static_cast<float>(k % row), 132 + 102 * static_cast<float>(k / row)}, 102});
  out.dials.push_back({bands, {540, 173}, 96, 32});
  return out;
}

}  // namespace player
