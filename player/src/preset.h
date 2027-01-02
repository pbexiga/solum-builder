// A preset's file, .solumpreset (docs/maintainer/solum-player/solumpreset-file.md), and finding the
// files it hasn't in it.
#pragma once
#include <juce_core/juce_core.h>

#include <optional>
#include <vector>

#include "shelf.h"
#include "source.h"

namespace player {

inline constexpr const char *kPresetEnding = about(Shelf::presets).ending;
inline constexpr int kLongestName = 40;  // of a preset or a group, in letters

struct Preset {
  juce::String name;
  Package holds;
};

// Both throw std::runtime_error with a message to show. Writing goes to a new file beside the old,
// then swaps them, so there's never half a preset. Returns what the file is known by.
Preset readPreset(const juce::File &file);
juce::String writePreset(const juce::File &file, const juce::String &name, const Package &holds);

// Its name and what it's known by, read from the start of the file alone; none when it isn't a
// preset. Changed by anything saved in it, and by nothing else.
struct Glance {
  juce::String name, checksum;
};
std::optional<Glance> glance(const juce::File &file);

// As it's typed or read: one line, no longer than it may be.
juce::String nameFrom(const juce::String &words);

// Where a file is, as a preset says it: from the home folder, and with no user name in it, or
// nothing at all.
juce::String placeOf(const juce::File &file, const juce::File &home,
                     const juce::StringArray &users);

// The amp and cab files taken out of it, for passing it on: their names stay.
void leaveFilesOut(Package &holds);
juce::String print(const Package &holds);  // all that's in it, to compare
// Of which kind of block (pedal, amp, cab) is one of its files?
juce::String kindOf(const Package &holds, size_t file);

// A file that's in neither the preset nor anywhere it's looked for.
struct Lost {
  size_t which = 0;  // of the package's files
  juce::String kind;
  Source other;  // one of the same name that isn't the same, when there is one
};
// Looks for what isn't in `holds` where it was, in `beside` and in `library`, by its contents: a
// renamed one is found. Fills in those found. The rest are returned, but for those the person has
// left out.
std::vector<Lost> findFiles(Package &holds, const juce::File &beside, const juce::File &library);

}  // namespace player
