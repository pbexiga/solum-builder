#pragma once
#include <juce_audio_devices/juce_audio_devices.h>

#include <atomic>
#include <vector>

#include "load.h"
#include "rig.h"

namespace player {

// The rig at the sound card.
class Sound : public juce::AudioIODeviceCallback {
 public:
  void audioDeviceIOCallbackWithContext(const float *const *in, int ins, float *const *out,
                                        int outs, int n,
                                        const juce::AudioIODeviceCallbackContext &) override;
  void audioDeviceAboutToStart(juce::AudioIODevice *device) override;
  void audioDeviceStopped() override { cardRate = 0; }

  Rig rig;
  Load load;
  std::atomic<double> cardRate{0};  // 0: no sound card. It plays only at kRate

 private:
  std::vector<float> guitar_;
};

}  // namespace player
