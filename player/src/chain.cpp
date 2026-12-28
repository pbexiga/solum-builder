#include "chain.h"

#include <algorithm>
#include <cmath>
#include <utility>

namespace player {

void Chain::setBlocks(Blocks blocks) {
  {
    const juce::SpinLock::ScopedLockType guard(handover_);
    std::swap(next_, blocks);
    fresh_ = true;
  }
  // `blocks`, the ones no longer played, are freed here
}

void Chain::takeNewBlocks() {
  const juce::SpinLock::ScopedTryLockType guard(handover_);
  if (!guard.isLocked() || !fresh_) return;
  std::swap(playing_, next_);
  fresh_ = false;
}

void Chain::process(const float *in, float *out, int n) {
  const juce::ScopedNoDenormals fast;
  takeNewBlocks();
  double x[kBlock];
  for (int done = 0; done < n; done += kBlock) {
    const int part = std::min(kBlock, n - done);
    std::copy_n(in + done, part, x);
    volts_.process(x, part);
    for (const auto &block : playing_) block->process(x, part);
    volume_.process(x, part);
    for (int j = 0; j < part; j++)
      out[done + j] = std::isfinite(x[j]) ? static_cast<float>(std::clamp(x[j], -1.0, 1.0)) : 0;
  }
}

}  // namespace player
