// The guitars the player offers: a buffer, or a pickup the first pedal loads.
#pragma once
#include <juce_core/juce_core.h>

#include <string>
#include <vector>

#include "control.h"

namespace player {

struct Pickup {
  juce::String name;
  size_t usualPot = 0;  // of `GuitarParts::pots`
  // the filter that takes the real pickup out, with each of the pots
  std::vector<std::vector<double>> taps;
  std::string elements;  // it, its cable and its volume pot, up to the pedal's input
};

// What player/data/guitar.json holds (solum/realtime/pedal.py writes it).
struct GuitarParts {
  std::vector<Pickup> pickups;
  std::vector<Control> pots;  // the volume pots
};
const GuitarParts &guitarParts();

inline constexpr int kBuffered = -1;

// What's plugged into the first pedal.
struct Guitar {
  int pickup = kBuffered;  // of `GuitarParts::pickups`
  size_t pot = 0;          // of `GuitarParts::pots`, for a pickup
  double volume = 1;       // that pot's place, 0 to 1

  bool buffered() const { return pickup == kBuffered; }
  const Pickup &its() const { return guitarParts().pickups.at(static_cast<size_t>(pickup)); }
  // Its lines for the element list, plugged in at `node`.
  std::string elements(const std::string &node) const;
};

// Those with these names: buffered when there's no such pickup, its usual pot when no such pot.
Guitar guitarCalled(const juce::String &pickup, const juce::String &pot, double volume);

}  // namespace player
