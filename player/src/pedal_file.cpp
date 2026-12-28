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

std::vector<double> numbers(const juce::var &from) {
  const juce::Array<juce::var> *values = from.getArray();
  if (values == nullptr) damaged();
  std::vector<double> out;
  for (const juce::var &value : *values) out.push_back(number(value));
  return out;
}

Knob knob(const juce::var &from, double at) {
  Knob out{text(from, "name"), at, {}};
  for (const juce::var &resistor : list(from, "resistors")) {
    out.resistors.push_back({text(resistor, "name"), numbers(resistor["ohms"])});
    if (out.resistors.back().ohms.size() < 2) damaged();
  }
  return out;
}

Guitar guitar(const juce::var &from, const PedalFile &file) {
  Guitar out;
  out.name = text(from, "name");
  out.elements = text(from, "elements");
  out.output = text(from, "output");
  for (const juce::var &taps : list(from, "taps")) out.taps.push_back(numbers(taps));
  if (out.taps.empty()) return out;
  const juce::String usual = text(from, "pot");
  while (out.usualPot < file.guitarPots.size() && file.guitarPots[out.usualPot].name != usual)
    out.usualPot++;
  if (out.usualPot == file.guitarPots.size() || out.taps.size() != file.guitarPots.size()) damaged();
  return out;
}

}  // namespace

size_t PedalFile::guitarCalled(const juce::String &wanted) const {
  for (size_t g = 0; g < guitars.size(); g++)
    if (guitars[g].name == wanted) return g;
  return 0;
}

size_t PedalFile::potCalled(const juce::String &wanted, size_t guitar) const {
  for (size_t p = 0; p < guitarPots.size(); p++)
    if (guitarPots[p].name == wanted) return p;
  return guitars.at(guitar).usualPot;
}

PedalFile readPedalFile(const juce::File &file) {
  const juce::var from = juce::JSON::parse(file);
  if (from["format"].toString() != kFormat)
    throw std::runtime_error(
        "This isn't a pedal for solum-player. Write one with: "
        "solum live circuit.json --player pedal.solum");
  PedalFile out;
  out.name = text(from, "name");
  const juce::StringArray version = juce::StringArray::fromTokens(from["engine"].toString(), ".", "");
  if (version.size() == 2) {  // before 1.0 it was a checksum
    out.major = version[0].getIntValue();
    out.minor = version[1].getIntValue();
  }
  for (const juce::var &each : list(from, "guitar_pots")) out.guitarPots.push_back(knob(each, 1));
  for (const juce::var &each : list(from, "guitars")) out.guitars.push_back(guitar(each, out));
  if (out.guitars.empty()) damaged();
  for (const juce::var &each : list(from, "knobs"))
    out.knobs.push_back(knob(each, number(each["at"])));
  return out;
}

}  // namespace player
