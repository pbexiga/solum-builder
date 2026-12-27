#include "mute.h"

#include <algorithm>
#include <cmath>

namespace solum {
namespace {

// All in seconds. A sample now and then that isn't solved can't be heard: a millisecond of them
// close together can.
constexpr double kMostLost = 1e-3, kLately = .05;
constexpr double kFadeOut = 2e-3, kFadeIn = .02;
constexpr double kClean = .25;  // without trouble before it opens again

}  // namespace

void Mute::clear() {
  lost_ = clean_ = 0;
  gain_ = 1;
  muted_ = false;
}

void Mute::watch(int n, double lost, bool reset) {
  const double seconds = n / rate_;
  lost_ = lost_ * std::exp(-seconds / kLately) + lost;
  clean_ = lost > 0 || reset ? 0 : clean_ + seconds;
  if (reset) gain_ = 0;  // what led to it may be anything: no fade
  if (reset || lost_ > kMostLost) {
    times_ += !muted_;
    muted_ = true;
  } else if (muted_ && clean_ >= kClean) {
    muted_ = false;
  }
}

void Mute::process(double *volts, int n, int probes) {
  if (!muted_ && gain_ == 1) return;
  const double step = muted_ ? -1 / (kFadeOut * rate_) : 1 / (kFadeIn * rate_);
  for (int t = 0; t < n; t++, volts += probes) {
    gain_ = std::clamp(gain_ + step, 0., 1.);
    for (int p = 0; p < probes; p++) volts[p] *= gain_;
  }
}

}  // namespace solum
