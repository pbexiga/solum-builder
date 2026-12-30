// The four kinds of file the person's library keeps, each in a folder of its own (D-1033).
#pragma once
#include <juce_core/juce_core.h>

#include <optional>

namespace player {

enum class Shelf { presets, pedals, amps, cabs };

struct ShelfIs {
  Shelf shelf;
  const char *folder, *ending;
  const char *one, *a;  // "amp", "an amp"

  juce::String many() const { return juce::String(folder).toLowerCase(); }
  juce::String pattern() const { return juce::String("*") + ending; }
  juce::String lastFolder() const { return juce::String(one) + " folder"; }  // what the last one opened from is remembered by
};
inline constexpr ShelfIs kShelves[] = {{Shelf::presets, "Presets", ".solumpreset", "preset", "a preset"},
                                       {Shelf::pedals, "Pedals", ".solum", "pedal", "a pedal"},
                                       {Shelf::amps, "Amps", ".nam", "amp", "an amp"},
                                       {Shelf::cabs, "Cabs", ".wav", "cab", "a cab"}};

inline constexpr const ShelfIs &about(Shelf shelf) { return kShelves[static_cast<size_t>(shelf)]; }

// Where a file belongs, by its ending; one that's none of them: nothing.
inline std::optional<Shelf> shelfOf(const juce::File &file) {
  for (const ShelfIs &each : kShelves)
    if (file.hasFileExtension(each.ending)) return each.shelf;
  return {};
}

// By its word: "amp".
inline const ShelfIs &shelfCalled(const juce::String &one) {
  for (const ShelfIs &each : kShelves)
    if (one == each.one) return each;
  return about(Shelf::pedals);
}

// A name without what some system won't have in a file's.
inline juce::String legalName(const juce::String &name) {
  return name.replaceCharacters("\r\n\t", "   ").removeCharacters("\"<>:|?*\\/");
}

// As it was typed, with its ending: "Plexi v1.2" keeps its .2.
inline juce::File withEnding(const juce::File &file, const char *ending) {
  return file.hasFileExtension(ending) ? file : file.getSiblingFile(file.getFileName() + ending);
}

}  // namespace player
