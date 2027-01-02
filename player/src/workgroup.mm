#include "workgroup.h"

#include <CoreAudio/CoreAudio.h>
#include <juce_audio_basics/native/juce_AudioWorkgroup_mac.h>

#include <vector>

namespace player {

// JUCE plays through a device of its own making, even with one card, and keeps both that and its
// workgroup's handle to itself. So: whichever of the system's devices has the same workgroup.
std::shared_ptr<void> workgroupOf(const juce::AudioIODevice &device) {
  const juce::AudioWorkgroup wanted = device.getWorkgroup();
  if (!wanted) return nullptr;
  AudioObjectPropertyAddress what{kAudioHardwarePropertyDevices, kAudioObjectPropertyScopeGlobal,
                                  kAudioObjectPropertyElementMain};
  UInt32 size = 0;
  if (AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &what, 0, nullptr, &size) != noErr)
    return nullptr;
  std::vector<AudioObjectID> all(size / sizeof(AudioObjectID));
  if (AudioObjectGetPropertyData(kAudioObjectSystemObject, &what, 0, nullptr, &size, all.data()) !=
      noErr)
    return nullptr;
  all.resize(size / sizeof(AudioObjectID));
  what.mSelector = kAudioDevicePropertyIOThreadOSWorkgroup;
  for (const AudioObjectID each : all) {
    os_workgroup_t its = nullptr;
    size = sizeof its;
    if (AudioObjectGetPropertyData(each, &what, 0, nullptr, &size, &its) != noErr || its == nullptr)
      continue;
    std::shared_ptr<void> held((void *)its, [](void *group) { os_release((os_workgroup_t)group); });
    if (juce::makeRealAudioWorkgroup(its) == wanted) return held;
  }
  return nullptr;
}

}  // namespace player
