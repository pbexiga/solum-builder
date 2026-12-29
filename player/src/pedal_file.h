// The file `solum live circuit.json --player pedal.solum` writes (docs/solum-file.md).
#pragma once
#include <juce_core/juce_core.h>

#include <string>
#include <vector>

#include "control.h"

namespace player {

struct PedalFile {
  juce::String name;
  juce::StringArray types;       // what it is (overdrive, fuzz...), the main one first; may be empty
  juce::String circuit;          // the id and version of the circuit it was written from
  int major = 0, minor = 0;      // the solum-engine version it was written for
  std::string elements;          // the element list, but for the guitar
  std::string input, output;     // the nodes the guitar plugs into and the amp is on; no input: ""
  std::vector<Control> controls;  // the knobs, then the switches, each kind as the file has them
  size_t knobs = 0;               // how many of `controls` are knobs

  // Which of `controls` has this name; controls.size() when none has.
  size_t controlCalled(const juce::String &wanted) const;
};

// They throw std::runtime_error with a message to show.
PedalFile readPedal(const juce::String &json);
PedalFile readPedalFile(const juce::File &file);

}  // namespace player
