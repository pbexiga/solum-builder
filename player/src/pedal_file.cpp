#include "pedal_file.h"

#include <algorithm>
#include <stdexcept>

#include "json.h"

namespace player {
namespace {

const char *const kFormat = "solum pedal";
constexpr int kVersion = 1;  // the newest of the file's shapes this player knows

// As the file says, which may be that there's none. A file from before it did: the drawn
// footswitch labelled Bypass, on in its first position.
void findBypass(const juce::var &from, PedalFile &out) {
  const juce::var its = from["bypass"];
  if (from.hasProperty("bypass") && !its.isObject()) return;
  for (size_t k = out.knobs; k < out.controls.size(); k++) {
    const Control &control = out.controls[k];
    if (control.positions.size() != 2) continue;
    if (its.isObject()
            ? control.ref != its["switch"].toString()
            : control.kind != "footswitch" || !control.name.trim().equalsIgnoreCase("bypass"))
      continue;
    out.bypass = static_cast<int>(k);
    if (its.isObject()) out.bypassed = json::number(its["position"]) < .5 ? 0 : 1;
    return;
  }
}

PedalFile read(const juce::var &from) {
  PedalFile out;
  out.name = json::text(from, "name");
  for (const juce::var &type : json::list(from, "type")) out.types.add(type.toString());
  out.circuit = from["circuit"]["id"].toString();
  const juce::StringArray engine =
      juce::StringArray::fromTokens(from["engine"].toString(), ".", "");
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
  findBypass(from, out);
  out.reacts = from["reacts_to_pickup"];
  out.saver = from.getProperty("cpu_saver", true);  // a file from before doesn't say
  return out;
}

}  // namespace

size_t PedalFile::controlCalled(const juce::String &wanted) const {
  size_t k = 0;
  while (k < controls.size() && controls[k].name != wanted) k++;
  return k;
}

// By hand: written again as a whole, its ohms could come out rounded.
std::string renamedPedal(const juce::String &json, const juce::String &name) {
  const std::string text = json.toStdString();
  int depth = 0;
  bool named = false;  // what comes next is it
  for (size_t k = 0; k < text.size(); k++) {
    if (text[k] == '{' || text[k] == '[') depth++;
    if (text[k] == '}' || text[k] == ']') depth--;
    if (text[k] != '"') continue;
    const size_t from = k++;
    while (k < text.size() && text[k] != '"') k += text[k] == '\\' ? size_t{2} : 1;
    if (depth != 1) continue;
    if (named)
      return text.substr(0, from) + juce::JSON::toString(juce::var(name)).toStdString() +
             text.substr(std::min(k + 1, text.size()));
    const size_t next = text.find_first_not_of(" \t\r\n", k + 1);
    named = text.compare(from, k + 1 - from, "\"name\"") == 0 && next != std::string::npos &&
            text[next] == ':';
  }
  throw std::runtime_error("This pedal file is damaged. Write it again from Solum Builder.");
}

static void checkCount(const PedalFile &pedal) {
  size_t count = 0;
  for (size_t k = 0; k < pedal.controls.size(); k++)
    count += static_cast<int>(k) != pedal.bypass && pedal.controls[k].kind != "footswitch";
  if (count > kMostControls)
    throw std::runtime_error(
        "This pedal has " + std::to_string(count) + " knobs and switches, and the player shows " +
        std::to_string(kMostControls) +
        " at most. In Solum Builder, put fixed resistors in place of some, and write it again.");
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
  PedalFile out;
  try {
    out = read(from);
  } catch (const json::Damaged &) {
    throw std::runtime_error("This pedal file is damaged. Write it again from Solum Builder.");
  }
  checkCount(out);
  return out;
}

}  // namespace player
