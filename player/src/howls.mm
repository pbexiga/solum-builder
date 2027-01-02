#include "howls.h"

#include <CoreAudio/CoreAudio.h>

#include <vector>

namespace player {
namespace {

// 0: it doesn't say.
UInt32 asked(AudioObjectID device, AudioObjectPropertySelector what,
             AudioObjectPropertyScope side) {
  const AudioObjectPropertyAddress where{what, side, kAudioObjectPropertyElementMain};
  UInt32 out = 0, size = sizeof out;
  return AudioObjectGetPropertyData(device, &where, 0, nullptr, &size, &out) == noErr ? out : 0;
}

// The one in the computer itself, and not its jack.
bool isOwn(const juce::String &name, bool input) {
  const AudioObjectPropertyScope side =
      input ? kAudioObjectPropertyScopeInput : kAudioObjectPropertyScopeOutput;
  AudioObjectPropertyAddress what{kAudioHardwarePropertyDevices, kAudioObjectPropertyScopeGlobal,
                                  kAudioObjectPropertyElementMain};
  UInt32 size = 0;
  if (AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &what, 0, nullptr, &size) != noErr)
    return false;
  std::vector<AudioObjectID> all(size / sizeof(AudioObjectID));
  if (AudioObjectGetPropertyData(kAudioObjectSystemObject, &what, 0, nullptr, &size, all.data()) !=
      noErr)
    return false;
  all.resize(size / sizeof(AudioObjectID));
  for (const AudioObjectID each : all) {
    CFStringRef called = nullptr;
    what.mSelector = kAudioObjectPropertyName;
    size = sizeof called;
    if (AudioObjectGetPropertyData(each, &what, 0, nullptr, &size, &called) != noErr ||
        called == nullptr)
      continue;
    const juce::String its = juce::String::fromCFString(called);
    CFRelease(called);
    if (its != name) continue;
    AudioObjectPropertyAddress streams{kAudioDevicePropertyStreams, side,
                                       kAudioObjectPropertyElementMain};
    // its other half
    if (AudioObjectGetPropertyDataSize(each, &streams, 0, nullptr, &size) != noErr || size == 0)
      continue;
    if (asked(each, kAudioDevicePropertyTransportType, kAudioObjectPropertyScopeGlobal) !=
        kAudioDeviceTransportTypeBuiltIn)
      return false;
    const UInt32 source = asked(each, kAudioDevicePropertyDataSource, side);
    // else the jack's: 'hdpn', 'emic', 'line'
    return source == 0 || source == (input ? 'imic' : 'ispk');
  }
  return false;
}

}  // namespace

bool howls(const juce::String &input, const juce::String &output) {
  return isOwn(output, false) && isOwn(input, true);
}

}  // namespace player
