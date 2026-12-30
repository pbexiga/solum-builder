#pragma once
#include <juce_audio_devices/juce_audio_devices.h>

#include <atomic>
#include <vector>

#include "load.h"
#include "rig.h"
#include "team.h"

namespace player {

// The rig at the sound card.
class Sound : public juce::AudioIODeviceCallback {
 public:
  void audioDeviceIOCallbackWithContext(const float *const *in, int ins, float *const *out,
                                        int outs, int n,
                                        const juce::AudioIODeviceCallbackContext &) override;
  void audioDeviceAboutToStart(juce::AudioIODevice *device) override;
  void audioDeviceStopped() override { cardRate = 0; }

  // After it was too much (`load.tooMuch`): it plays again, once it has been worked out unheard for
  // a moment, so nothing old comes out.
  void playAgain() { load.startAgain(); }
  // Samples the card asks for at a time; 0: it isn't playing.
  int buffer() const { return juce::approximatelyEqual(cardRate.load(), kRate) ? buffer_.load() : 0; }

  Rig rig;
  Load load;
  Cores cores;
  Team team;
  std::atomic<double> cardRate{0};  // 0: no sound card. It plays only at kRate

 private:
  static constexpr double kUnheard = .5;  // seconds
  std::vector<float> guitar_;
  std::atomic<int> buffer_{0};
  Gain out_{1};
  int unheard_ = 0;  // samples left of them
};

}  // namespace player
