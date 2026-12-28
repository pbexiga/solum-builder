#include "pedal_file.h"

#include <stdexcept>

namespace player {
namespace {

const char *const kFormat = "solum-player pedal";

[[noreturn]] void damaged() {
  throw std::runtime_error("This pedal file is damaged. Write it again from Solum Builder.");
}

std::string text(const juce::var &from, const char *key) {
  const juce::var value = from[key];
  if (!value.isString()) damaged();
  return value.toString().toStdString();
}

const juce::Array<juce::var> &list(const juce::var &from, const char *key) {
  const juce::Array<juce::var> *value = from[key].getArray();
  if (value == nullptr) damaged();
  return *value;
}

double number(const juce::var &value) {
  if (!value.isDouble() && !value.isInt() && !value.isInt64()) damaged();
  return value;
}

std::vector<double> numbers(const juce::var &from, const char *key) {
  std::vector<double> out;
  for (const juce::var &value : list(from, key)) out.push_back(number(value));
  return out;
}

Knob knob(const juce::var &from) {
  Knob out{text(from, "name"), number(from["at"]), {}};
  for (const juce::var &resistor : list(from, "resistors")) {
    out.resistors.push_back({text(resistor, "name"), numbers(resistor, "ohms")});
    if (out.resistors.back().ohms.size() < 2) damaged();
  }
  return out;
}

}  // namespace

size_t PedalFile::guitarCalled(const juce::String &wanted) const {
  for (size_t g = 0; g < guitars.size(); g++)
    if (guitars[g].name == wanted) return g;
  return 0;
}

PedalFile readPedalFile(const juce::File &file) {
  const juce::var from = juce::JSON::parse(file);
  if (from["format"].toString() != kFormat)
    throw std::runtime_error(
        "This isn't a pedal for solum-player. Write one with: "
        "solum live circuit.json --player pedal.solum");
  PedalFile out;
  out.name = text(from, "name");
  out.engine = text(from, "engine");
  for (const juce::var &each : list(from, "guitars"))
    out.guitars.push_back({text(each, "name"), numbers(each, "taps"), text(each, "elements"),
                           text(each, "output")});
  if (out.guitars.empty()) damaged();
  for (const juce::var &each : list(from, "knobs")) out.knobs.push_back(knob(each));
  return out;
}

}  // namespace player
