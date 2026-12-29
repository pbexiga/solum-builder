#include "pedal_file.h"

#include <stdexcept>

#include "json.h"

namespace player {
namespace {

const char *const kFormat = "solum pedal";
constexpr int kVersion = 1;  // the newest of the file's shapes this player knows

PedalFile read(const juce::var &from) {
  PedalFile out;
  out.name = json::text(from, "name");
  for (const juce::var &type : json::list(from, "type")) out.types.add(type.toString());
  const juce::var circuit = from["circuit"];
  out.circuit = circuit["id"].toString() + " v" + circuit["version"][0].toString() + "." +
                circuit["version"][1].toString();
  const juce::StringArray engine = juce::StringArray::fromTokens(from["engine"].toString(), ".", "");
  if (engine.size() != 2) throw json::Damaged();
  out.major = engine[0].getIntValue();
  out.minor = engine[1].getIntValue();
  out.elements = json::text(from, "elements");
  if (from["input"].isString()) out.input = json::text(from, "input");
  out.output = json::text(from, "output");
  for (const juce::var &each : json::list(from, "knobs"))
    out.controls.push_back(readKnob(each, json::number(each["at"])));
  out.knobs = out.controls.size();
  for (const juce::var &each : json::list(from, "switches"))
    out.controls.push_back(readSwitch(each));
  return out;
}

}  // namespace

size_t PedalFile::controlCalled(const juce::String &wanted) const {
  size_t k = 0;
  while (k < controls.size() && controls[k].name != wanted) k++;
  return k;
}

PedalFile readPedal(const juce::String &json) {
  const juce::var from = juce::JSON::parse(json);
  const juce::String format = from["format"].toString();
  if (format == "solum-player pedal")
    throw std::runtime_error(
        "This pedal file is from before its format was settled. Write it again from its circuit: "
        "solum live circuit.json --player pedal.solum");
  if (format != kFormat)
    throw std::runtime_error(
        "This isn't a pedal for solum-player. Write one with: "
        "solum live circuit.json --player pedal.solum");
  if (static_cast<int>(from["version"]) > kVersion)
    throw std::runtime_error("This pedal file is for a newer solum-player. Update the player.");
  try {
    return read(from);
  } catch (const json::Damaged &) {
    throw std::runtime_error("This pedal file is damaged. Write it again from Solum Builder.");
  }
}

PedalFile readPedalFile(const juce::File &file) { return readPedal(file.loadFileAsString()); }

}  // namespace player
