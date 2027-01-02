// The window's keys: what each one does, and how they're listed (D-1081). What they do it with is
// the window's; Esc is too, as it's also what closes each thing that opens.
#pragma once
#include <juce_gui_basics/juce_gui_basics.h>

#include <optional>
#include <vector>

namespace player {

struct Key {
  enum class Does {
    before,
    next,
    block,
    bypass,
    mute,
    tuner,
    globalEq,
    add,
    library,
    presets,
    presetBefore,
    presetNext,
    newPreset,
    save,
    saveAs
  };
  Does does;
  int block = 0;  // which, from 1; 0: the guitar
  // held down, it goes on
  bool again() const { return does == Does::before || does == Does::next; }
};
std::optional<Key> keyOf(const juce::KeyPress &press);

struct Listed {
  juce::String keys, does;
};
std::vector<Listed> listedKeys();  // Esc too

}  // namespace player
