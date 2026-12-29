#include "sound.h"

#include <algorithm>

namespace player {

void Sound::audioDeviceAboutToStart(juce::AudioIODevice *device) {
  guitar_.assign(static_cast<size_t>(device->getCurrentBufferSizeSamples()), 0.0f);
  load.startAgain();
  cardRate = device->getCurrentSampleRate();
}

void Sound::audioDeviceIOCallbackWithContext(const float *const *in, int ins, float *const *out,
                                             int outs, int n,
                                             const juce::AudioIODeviceCallbackContext &) {
  for (int c = 0; c < outs; c++)
    if (out[c] != nullptr) std::fill_n(out[c], n, 0.0f);
  if (n < 1 || !juce::approximatelyEqual(cardRate.load(), kRate)) return;
  if (ins < 1 || in[0] == nullptr || outs < 1 || out[0] == nullptr) return;
  if (n > static_cast<int>(guitar_.size())) return;  // more than the card said it would ask for
  const auto started = Load::Clock::now();
  rig.chain.process(in[0], guitar_.data(), n);
  load.add(started, n);
  for (int c = 0; c < outs; c++)
    if (out[c] != nullptr) std::copy_n(guitar_.data(), n, out[c]);
}

}  // namespace player
