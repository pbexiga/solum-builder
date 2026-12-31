#include "sound.h"

#include <algorithm>
#include <chrono>

#include "workgroup.h"

namespace player {

void Sound::audioDeviceAboutToStart(juce::AudioIODevice *device) {
  guitar_.assign(static_cast<size_t>(device->getCurrentBufferSizeSamples()), 0.0f);
  load.startAgain();
  buffer_ = device->getCurrentBufferSizeSamples();
  allowed = false;
  if (Edge::takes(device->getCurrentSampleRate())) edge.prepare(device->getCurrentSampleRate(), buffer_);
  team.start({device->getCurrentBufferSizeSamples(), device->getCurrentSampleRate(), workgroupOf(*device)});  // again for every card
  cardRate = device->getCurrentSampleRate();
}

void Sound::audioDeviceIOCallbackWithContext(const float *const *in, int ins, float *const *out,
                                             int outs, int n,
                                             const juce::AudioIODeviceCallbackContext &) {
  asked_++;
  for (int c = 0; c < outs; c++)
    if (out[c] != nullptr) std::fill_n(out[c], n, 0.0f);
  const double rate = cardRate;
  if (n < 1 || !allowed || !Edge::takes(rate)) return;
  if (ins < 1 || in[0] == nullptr || outs < 1 || out[0] == nullptr) return;
  if (n > static_cast<int>(guitar_.size())) return;  // more than the card said it would ask for
  if (load.tooMuch()) {
    out_.set(0);
    if (out_.silent()) {  // and the core is let go
      unheard_ = static_cast<int>(kUnheard * rate);
      return;
    }
  } else if (unheard_ > 0) {
    unheard_ -= n;
  } else {
    out_.set(1);
  }
  using Clock = std::chrono::steady_clock;
  const auto started = Clock::now();
  const int ours = edge.process(in[0], guitar_.data(), n, &team, cores.next(team.ready()));
  const double share = std::chrono::duration<double>(Clock::now() - started).count() * rate / n;
  load.add(share, ours);
  cores.add(share, ours);
  out_.process(guitar_.data(), n);
  for (int c = 0; c < outs; c++)
    if (out[c] != nullptr) std::copy_n(guitar_.data(), n, out[c]);
}

}  // namespace player
