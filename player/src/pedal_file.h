// The file `solum live circuit.json --player pedal.solum` writes (docs/maintainer/solum-player/solum-file.md).
#pragma once
#include <juce_core/juce_core.h>

#include <string>
#include <vector>

#include "control.h"

namespace player {

struct PedalFile {
  juce::String name;
  juce::StringArray types;       // what it is (overdrive, fuzz...), the main one first; may be empty
  juce::String circuit;          // the id of the circuit it was written from: its file's name
  int major = 0, minor = 0;      // the solum-engine version it was written for
  std::string elements;          // the element list, but for the guitar
  std::string input, output;     // the nodes the guitar plugs into and the amp is on; no input: ""
  std::vector<Control> controls;  // the knobs, then the switches, each kind as the file has them
  size_t knobs = 0;               // how many of `controls` are knobs
  // The footswitch in `controls` that is the circuit's own bypass, or -1, and its position where
  // the pedal is bypassed (D-1038).
  int bypass = -1, bypassed = 1;
  bool saver = true;    // it plays properly in CPU saver too (D-1041)
  bool reacts = false;  // to the pickup plugged into it, as a fuzz does (D-1037)

  // Which of `controls` has this name; controls.size() when none has.
  size_t controlCalled(const juce::String &wanted) const;
};

// Throws std::runtime_error with a message to show.
PedalFile readPedal(const juce::String &json);
// The same file with another name in it, and nothing else touched.
std::string renamedPedal(const juce::String &json, const juce::String &name);

// "Fuzz Face (AC128)": its name, and which circuit it is.
inline juce::String shortName(const juce::String &name) { return name.upToFirstOccurrenceOf(" (", false, false); }
inline juce::String variant(const juce::String &name) {
  return name.fromFirstOccurrenceOf(" (", false, false).upToLastOccurrenceOf(")", false, false);
}

}  // namespace player
