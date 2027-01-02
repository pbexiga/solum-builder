#pragma once
#include <juce_audio_devices/juce_audio_devices.h>

#include <atomic>
#include <vector>

#include "edge.h"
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
  // Samples the card asks for at a time, as many as they are at the player's rate; 0: it isn't
  // playing.
  int buffer() const {
    const double rate = cardRate;
    return Edge::takes(rate) ? juce::roundToInt(buffer_ * kRate / rate) : 0;
  }
  int cardBuffer() const { return buffer_; }  // the card's own samples, as it said at its start
  // A tone at the left, then at the right, however the player is set; one output has both.
  void test() { testing_ = true; }
  // how often the card has asked for sound, ever: while it plays this goes up
  int asked() const { return asked_; }

  Rig rig;
  Load load;
  Cores cores;
  Team team;
  Edge edge{rig.chain};
  std::atomic<double> cardRate{0};  // 0: no sound card
  // Silent until this is set, again for every card: Cards sees to it that it's the right one.
  std::atomic<bool> allowed{false};

 private:
  static constexpr double kUnheard = .5;  // seconds
  void addTest(float *const *out, int outs, int n, double rate);
  static constexpr double kTone = .4, kToneLevel = .1;  // seconds a side, of full scale
  std::atomic<bool> testing_{false};
  int tested_ = -1;  // samples of it so far; under 0: none plays
  std::vector<float> guitar_;
  std::atomic<int> buffer_{0}, asked_{0};
  Gain out_{1};
  int unheard_ = 0;  // samples left of them
};

}  // namespace player
