// What a pedal's type looks like: its colour, its art and its icon.
#pragma once
#include <juce_graphics/juce_graphics.h>

#include "rig.h"

namespace player::art {

enum class Look {
  overdrive,
  distortion,
  fuzz,
  boost,
  compressor,
  modulation,
  delay,
  octave,
  eq,
  preamp,
  filter,
  amp,
  cab,
  other,
  pedal,
  gate,
  builtIn,
  reverb
};

Look lookOf(const Entry &entry);  // by its kind and its first type; `other` for one not known
Look lookOf(Kind kind);  // `other` for a pedal
Look lookOf(const juce::StringArray &types);  // a pedal's
juce::Colour colourOf(Look look);  // as it is before a theme: what's drawn asks Theme::colour
// What's said of it: "Overdrive", "Amp", "Built in"; a type not known as it's written.
juce::String wordOf(const Entry &entry);
juce::String wordOf(const juce::StringArray &types);

// The engraving in a pedal's title: what the type does to a note, turned up line by line.
// `fades`: over how much of its left end the lines come out of nothing, in pixels.
void engrave(juce::Graphics &g, juce::Rectangle<float> area, Look look, juce::Colour colour,
             float fades = 0);
// For a whole window's ground: the same, as large as that; an amp's is a note that swells and
// rounds off, a cab's the rings from its cone.
void behind(juce::Graphics &g, juce::Rectangle<float> area, Look look, juce::Colour colour);
// The icon, in a square of 48 by 48 scaled into `area`; `line`: its width in that square.
void icon(juce::Graphics &g, juce::Rectangle<float> area, Look look, const juce::FillType &colour,
          float line = 2.8f);
// A note as it's written, by its name ("Dotted 1/8"), its head standing on `foot`. How wide it is;
// without `g` only that.
float note(juce::Graphics *g, juce::Point<float> foot, const juce::String &name,
           juce::Colour colour);
// For a pedal of any type: their colours, one into the next, down `area`.
juce::FillType anyType(juce::Rectangle<float> area);

}  // namespace player::art
