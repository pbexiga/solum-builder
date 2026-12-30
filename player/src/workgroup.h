// The threads a Mac runs together for a sound card (D-1035).
#pragma once
#include <juce_audio_devices/juce_audio_devices.h>

#include <memory>

namespace player {

// The os_workgroup_t of the thread the card plays from, held for as long as this is. None on Linux,
// at a made-up card, or when it can't be found.
std::shared_ptr<void> workgroupOf(const juce::AudioIODevice &device);

}  // namespace player
