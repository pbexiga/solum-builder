// Whether a sound card's input would hear its output: a computer's own microphone beside its own speakers,
// which an amp only makes howl (D-1080). Headphones in its jack aren't its speakers.
#pragma once
#include <juce_core/juce_core.h>

namespace player {

// By the names they're chosen by. What the system doesn't tell is taken as no: it's only ever asked about a
// computer's own, so a separate microphone by separate speakers isn't found.
bool howls(const juce::String &input, const juce::String &output);

}  // namespace player
