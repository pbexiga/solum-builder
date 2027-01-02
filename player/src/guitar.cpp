#include "guitar.h"

#include <BinaryData.h>

#include "json.h"
#include "levels.h"

namespace player {
namespace {

GuitarParts read() {
  const juce::var from = juce::JSON::parse(
      juce::String::fromUTF8(BinaryData::guitar_json, BinaryData::guitar_jsonSize));
  jassert(static_cast<double>(from["rate"]) == kRate);
  GuitarParts out;
  for (const juce::var &each : json::list(from, "pots")) out.pots.push_back(readKnob(each, 1));
  for (const juce::var &each : json::list(from, "pickups")) {
    Pickup pickup;
    pickup.name = json::text(each, "name");
    pickup.elements = json::text(each, "elements");
    for (const juce::var &taps : json::list(each, "taps"))
      pickup.taps.push_back(json::numbers(taps));
    const juce::String usual = json::text(each, "pot");
    while (out.pots.at(pickup.usualPot).name != usual) pickup.usualPot++;
    out.pickups.push_back(std::move(pickup));
  }
  return out;
}

}  // namespace

const GuitarParts &guitarParts() {
  static const GuitarParts parts = read();
  return parts;
}

std::string Guitar::elements(const std::string &node) const {
  if (buffered()) return "V V_IN " + node + " 0 0 1\n";
  juce::String out;
  for (const juce::String &line : juce::StringArray::fromLines(juce::String(its().elements))) {
    juce::StringArray words = juce::StringArray::fromTokens(line, " ", "");
    for (int w = 2; w < 4 && w < words.size(); w++)
      if (words[w] == "IN") words.set(w, juce::String(node));
    out << words.joinIntoString(" ") << "\n";
  }
  return out.toStdString();
}

Guitar guitarCalled(const juce::String &pickup, const juce::String &pot, double volume) {
  const GuitarParts &parts = guitarParts();
  Guitar out;
  out.volume = juce::jlimit(0.0, 1.0, volume);
  for (size_t p = 0; p < parts.pickups.size(); p++)
    if (parts.pickups[p].name == pickup) out.pickup = static_cast<int>(p);
  if (out.buffered()) return out;
  out.pot = out.its().usualPot;
  for (size_t p = 0; p < parts.pots.size(); p++)
    if (parts.pots[p].name == pot) out.pot = p;
  return out;
}

}  // namespace player
