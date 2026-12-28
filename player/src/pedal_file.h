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
  size_t usualPot = 0;  // the pickup's, of the file's `guitarPots`
  // the filter that takes the real pickup out, with each of `guitarPots`; empty after a buffer
  std::vector<std::vector<double>> taps;
  std::string elements, output;
};

struct PedalFile {
  juce::String name;
  int major = 0, minor = 0;  // the solum-engine version it was written for; 0: before 1.0
  std::vector<Guitar> guitars;  // at least one: the first is after a buffer
  std::vector<Knob> knobs;

  std::vector<Knob> guitarPots;  // the guitar's volume pots offered

  // Which of `guitars` has this name; the first when none has.
  size_t guitarCalled(const juce::String &wanted) const;
  // Which of `guitarPots` has this name; the usual one of `guitar` when none has.
  size_t potCalled(const juce::String &wanted, size_t guitar) const;
};

// Throws std::runtime_error with a message to show.
PedalFile readPedalFile(const juce::File &file);

}  // namespace player
