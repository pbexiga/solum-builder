#include "control.h"

#include <algorithm>
#include <cmath>

#include "json.h"

namespace player {
namespace {

void readResistors(const juce::var &from, size_t least, Control &out) {
  for (const juce::var &each : json::list(from, "resistors")) {
    out.resistors.push_back({json::text(each, "name"), json::numbers(each["ohms"])});
    if (out.resistors.back().ohms.size() < least) throw json::Damaged();
  }
}

}  // namespace

double Control::held(double place) const {
  if (!isSwitch()) return std::clamp(place, low, high);
  return std::clamp(std::round(place), 0.0, static_cast<double>(positions.size() - 1));
}

void Control::ohmsAt(double place, std::vector<double> &ohms) const {
  place = held(place);
  for (const Resistor &resistor : resistors) {
    const std::vector<double> &table = resistor.ohms;
    const double along = isSwitch() ? place : place * static_cast<double>(table.size() - 1);
    const size_t below = std::min(static_cast<size_t>(along), table.size() - 2);
    const double share = along - static_cast<double>(below);
    // at a place of the table exactly, its figure exactly: an open contact is 1e12 ohms
    ohms.push_back(share <= 0   ? table[below]
                   : share >= 1 ? table[below + 1]
                                : table[below] + share * (table[below + 1] - table[below]));
  }
}

Control readKnob(const juce::var &from, double at) {
  Control out;
  out.ref = from["ref"].toString();
  out.name = json::text(from, "name");
  out.at = out.usual = at;
  readResistors(from, 2, out);
  return out;
}

Control readSwitch(const juce::var &from) {
  Control out;
  out.ref = json::text(from, "ref");
  out.name = json::text(from, "name");
  out.kind = json::text(from, "kind");
  for (const juce::var &each : json::list(from, "positions")) out.positions.add(each.toString());
  if (out.positions.size() < 2) throw json::Damaged();
  readResistors(from, static_cast<size_t>(out.positions.size()), out);
  out.at = out.usual = out.held(json::number(from["at"]));
  return out;
}

juce::var placesOf(const std::vector<Control> &controls) {
  auto *out = new juce::DynamicObject();
  for (const Control &control : controls) out->setProperty(control.ref, control.at);
  return out;
}

void putPlaces(const juce::var &saved, std::vector<Control> &controls) {
  for (Control &control : controls)
    if (const juce::Identifier ref(control.ref); saved.hasProperty(ref))
      control.at = control.held(saved[ref]);
}

}  // namespace player
