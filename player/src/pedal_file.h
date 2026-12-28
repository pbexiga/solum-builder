// The file `solum live circuit.json --player pedal.solum` writes (solum/realtime/pedal.py).
#pragma once
#include <juce_core/juce_core.h>

#include <string>
#include <vector>

namespace player {

struct KnobResistor {
  std::string name;
  std::vector<double> ohms;  // evenly along the knob's turn, from one end to the other
};

struct Knob {
  juce::String name;
  double at = 0;  // where it's drawn, 0 to 1
  std::vector<KnobResistor> resistors;
};

struct PedalFile {
  juce::String name;
  std::string engine;          // the checksum of the solum-engine source it was checked with
  std::vector<double> guitar;  // the filter that takes the guitar's pickup out; may be empty
  std::string elements, output;
  std::vector<Knob> knobs;
};

// Throws std::runtime_error with a message to show.
PedalFile readPedalFile(const juce::File &file);

}  // namespace player
