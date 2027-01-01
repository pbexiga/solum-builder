// JACK on Linux, where it's most often PipeWire's: JUCE's own, with PipeWire's library found
// wherever a system keeps it, only real sound cards listed, and the buffer the person chose asked
// for (D-1058).
#pragma once
#include <juce_audio_devices/juce_audio_devices.h>

#include <memory>

namespace player {

void findJack();  // before JUCE looks for it
std::unique_ptr<juce::AudioIODeviceType> betterJack(std::unique_ptr<juce::AudioIODeviceType> its);

}  // namespace player
