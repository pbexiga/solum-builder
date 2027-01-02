#include "sound.h"

#include <algorithm>
#include <chrono>
#include <cmath>

#include "workgroup.h"

namespace player {

void Sound::audioDeviceAboutToStart(juce::AudioIODevice *device) {
  guitar_.assign(static_cast<size_t>(device->getCurrentBufferSizeSamples()), 0.0f);
  load.startAgain();
  buffer_ = device->getCurrentBufferSizeSamples();
  tested_ = -1;
  allowed = false;
  if (Edge::takes(device->getCurrentSampleRate()))
    edge.prepare(device->getCurrentSampleRate(), buffer_);
  // again for every card
  team.start({device->getCurrentBufferSizeSamples(), device->getCurrentSampleRate(),
              workgroupOf(*device)});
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
  addTest(out, outs, n, rate);
}

void Sound::addTest(float *const *out, int outs, int n, double rate) {
  if (testing_.exchange(false)) tested_ = 0;
  if (tested_ < 0) return;
  const int each = juce::roundToInt(kTone * rate);
  for (int j = 0; j < n && tested_ >= 0; j++) {
    const int side = tested_ / each, at = tested_ % each;
    // no click at its ends
    const double t = at / rate, ends = std::min({1.0, t / .01, (kTone - t) / .01});
    const float x = static_cast<float>(kToneLevel * ends *
                                       std::sin(2 * juce::MathConstants<double>::pi * 440 * t));
    if (outs < 2)
      out[0][j] += x;
    else if (out[side] != nullptr)
      out[side][j] += x;
    if (++tested_ >= 2 * each) tested_ = -1;
  }
}

}  // namespace player
