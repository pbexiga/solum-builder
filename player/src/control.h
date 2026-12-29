#pragma once
#include <juce_core/juce_core.h>

#include <string>
#include <vector>

namespace player {

struct Resistor {
  std::string name;  // in the element list
  // a knob's: evenly along its turn, from one end to the other. A switch's: at each position
  std::vector<double> ohms;
};

// Something a hand changes: a knob, turned from 0 to 1, or a switch, at one of its positions.
struct Control {
  juce::String ref, name;  // the part's in the circuit (VR1, SW1), and what's written by it
  double at = 0;           // where it's drawn: 0 to 1, or the position's place in `positions`
  std::vector<Resistor> resistors;
  juce::StringArray positions;  // a switch's names; empty: a knob
  juce::String kind;            // a switch's: toggle, selector, dip or footswitch

  bool isSwitch() const { return !positions.isEmpty(); }
  // The nearest place it can be at.
  double held(double place) const;
  // Each resistor's ohms with it there, added to `ohms`.
  void ohmsAt(double place, std::vector<double> &ohms) const;
};

// From a file's JSON. They throw json::Damaged.
Control readKnob(const juce::var &from, double at);
Control readSwitch(const juce::var &from);

}  // namespace player
