#include "chain.h"

#include <algorithm>
#include <cmath>
#include <utility>

namespace player {

// ---- a slot ----

bool Slot::replaces(const Slot *other) const {
  for (const Slot *each = this; each != nullptr && !each->across_; each = each->from_.get())
    if (each->from_.get() == other) return true;
  return false;
}

void Slot::settle() {
  begun_ = true;
  mix_ = heard_ ? 1 : 0;
  cross_ = 1;
  across_ = true;
}

// What the block gives, or the one it takes over from until it has. One takes over at a time
// (`crossing`: another one is at it), as both are worked out while it does.
void Slot::play(double *x, int n, bool &crossing) {
  if (across_) return block->process(x, n);
  if (crossing) {
    bool held = true;
    return from_->play(x, n, held);
  }
  crossing = true;
  double before[kBlock];
  std::copy_n(x, n, before);
  bool held = true;
  from_->play(before, n, held);
  block->process(x, n);
  for (int j = 0; j < n; j++) {
    cross_ = std::min(1.0, cross_ + 1.0 / kFadeSamples);
    x[j] = before[j] + cross_ * (x[j] - before[j]);
  }
  if (cross_ >= 1) across_ = true;
}

void Slot::process(double *x, int n, bool &crossing) {
  if (!begun_) {
    begun_ = true;
    if (!across_) mix_ = from_->mix_;
  }
  const double to = heard_ && !leaving_ ? 1 : 0;
  if (silent() && to <= 0) {
    if (!across_) {  // nobody hears it: no need to fade
      cross_ = 1;
      across_ = true;
    }
    if (silence_ <= 0) return;
    silence_ -= n;
    double nothing[kBlock] = {};
    return block->process(nothing, n);
  }
  silence_ = static_cast<int>(block->tail() * kRate);
  double past[kBlock];
  std::copy_n(x, n, past);
  play(x, n, crossing);
  if (mix_ >= 1 && to >= 1) return;
  const double step = (to > mix_ ? 1.0 : -1.0) / kFadeSamples;
  for (int j = 0; j < n; j++) {
    mix_ = std::clamp(mix_ + step, 0.0, 1.0);
    x[j] = past[j] + mix_ * (x[j] - past[j]);
  }
}

// ---- the chain ----

void Chain::setSlots(Slots slots) {
  {
    const juce::SpinLock::ScopedLockType guard(handover_);
    std::swap(next_, slots);
    fresh_ = true;
  }
  // `slots`, never to be played or no longer, are freed here
}

void Chain::tidy() {
  Slots played;
  const juce::SpinLock::ScopedLockType guard(handover_);
  if (!fresh_) std::swap(next_, played);
}

void Chain::takeSlots() {
  if (const juce::SpinLock::ScopedTryLockType guard(handover_); guard.isLocked()) {
    if (fresh_) {
      std::swap(coming_, next_);
      fresh_ = false;
      waiting_ = true;
      for (const auto &slot : playing_)
        slot->leaving_ = std::none_of(coming_.begin(), coming_.end(), [&](const auto &each) {
          return each == slot || each->replaces(slot.get());
        });
    } else if (!waiting_ && next_.empty()) {
      std::swap(coming_, next_);
    }
  }
  if (!waiting_) return;
  for (const auto &slot : playing_)
    if (slot->leaving_ && !slot->silent()) return;
  std::swap(playing_, coming_);
  waiting_ = false;
  if (!started_)
    for (const auto &slot : playing_) slot->settle();
}

void Chain::process(double *x, int n) {
  takeSlots();
  volts_.process(x, n);
  guitar_.process(x, n);
  bool crossing = false;
  for (const auto &slot : playing_) slot->process(x, n, crossing);
  volume_.process(x, n);
}

void Chain::process(const float *in, float *out, int n) {
  const juce::ScopedNoDenormals fast;
  double x[kBlock];
  for (int done = 0; done < n; done += kBlock) {
    const int part = std::min(kBlock, n - done);
    std::copy_n(in + done, part, x);
    process(x, part);
    started_ = true;
    for (int j = 0; j < part; j++)
      out[done + j] = std::isfinite(x[j]) ? static_cast<float>(std::clamp(x[j], -1.0, 1.0)) : 0;
  }
}

}  // namespace player
