#include "adds.h"

namespace player {

void Glide::run(int n) {
  at[0] = at[static_cast<size_t>(last)];
  std::fill_n(at.begin() + 1, n, 1.0);
  gain.process(at.data() + 1, n);
  if (last == 0) at[0] = at[1];  // nothing before it
  last = n;
}

void Glide::apply(double *x, int n, int times) const {
  for (int j = 0; j < n; j++) {
    const double from = at[static_cast<size_t>(j)], to = at[static_cast<size_t>(j) + 1];
    for (int k = 1; k <= times; k++)
      x[j * times + k - 1] *= k < times ? from + (to - from) * k / times : to;
  }
}

void Adds::letIn(bool on) {
  on_ = on;
  settle();
}

void Adds::setMix(double percent) {
  mix_ = percent / 100;
  settle();
}

// Up to halfway what it adds comes up to the sound, past that the sound goes down.
void Adds::settle() {
  in_.gain.set(on_ ? 1 : 0);
  dry_.gain.set(on_ ? std::min(1.0, 2 * (1 - mix_)) : 1);
  wet_.gain.set(std::min(1.0, 2 * mix_));
}

void Adds::runGains(int n) {
  for (Glide *each : {&in_, &dry_, &wet_}) each->run(n);
}

void Adds::rest(int n, bool silent) {
  const size_t last = static_cast<size_t>(n);
  idle_ = !on_ && in_.at[last] <= 0 && dry_.at[last] >= 1 && silent;
  if (idle_) clear();
}

}  // namespace player
