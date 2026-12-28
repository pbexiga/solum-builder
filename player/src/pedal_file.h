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

// The pedal with one of the guitars offered plugged in.
struct Guitar {
  juce::String name;
  std::vector<double> taps;  // the filter that takes the real pickup out; empty after a buffer
  std::string elements, output;
};

struct PedalFile {
  juce::String name;
  std::string engine;  // the checksum of the solum-engine source it was checked with
  std::vector<Guitar> guitars;  // at least one: the first is after a buffer
  std::vector<Knob> knobs;

  // Which of `guitars` has this name; the first when none has.
  size_t guitarCalled(const juce::String &wanted) const;
};

// Throws std::runtime_error with a message to show.
PedalFile readPedalFile(const juce::File &file);

}  // namespace player
