#pragma once
#include <juce_core/juce_core.h>

#include <string>
#include <vector>

namespace player {

inline constexpr size_t kPage = 10;         // the most knobs and switches at a time on a pedal's card
inline constexpr size_t kMostControls = 2 * kPage;  // and in all, but for footswitches: `MOST_CONTROLS` in solum/realtime/pedal.py

struct Resistor {
  std::string name;  // in the element list
  // a knob's: evenly along its turn, from one end to the other. A switch's: at each position
  std::vector<double> ohms;
};

// Something a hand changes: a knob, or a switch at one of its positions.
struct Control {
  // `ref` is its address in its block, which a preset keeps: a pedal's part (VR1, SW1), or a word
  juce::String ref, name;  // `name`: what's written by it
  double at = 0;           // where it is: along its range, or the position's place in `positions`
  double low = 0, high = 1;          // a knob's range: a pedal's is its turn
  juce::String unit;                 // dB, Hz; empty: a pedal's knob
  double usual = 0;                  // where a double click puts it
  std::vector<Resistor> resistors;   // a pedal's
  juce::StringArray positions;  // a switch's names; empty: a knob
  bool centred = false;         // a knob that changes nothing in its middle, and is drawn from there
  juce::String kind;            // a switch's: toggle, selector, dip or footswitch

  bool isSwitch() const { return !positions.isEmpty(); }
  // The nearest place it can be at.
  double held(double place) const;
  // Each resistor's ohms with it there, added to `ohms`.
  void ohmsAt(double place, std::vector<double> &ohms) const;
};

// Where they are, by their `ref`; and put there again, those that `saved` has.
juce::var placesOf(const std::vector<Control> &controls);
void putPlaces(const juce::var &saved, std::vector<Control> &controls);

// From a file's JSON. They throw json::Damaged.
Control readKnob(const juce::var &from, double at);
Control readSwitch(const juce::var &from);

}  // namespace player
