#include "chain.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <utility>

namespace player {
namespace {
constexpr double kShareOver = .3;  // seconds a block's share is an average of
}

// ---- a slot ----

bool Slot::replaces(const Slot *other) const {
  for (const Slot *each = this; each != nullptr && !each->across_; each = each->from_.get())
    if (each->from_.get() == other) return true;
  return false;
}

bool Slot::midway() const {
  for (const Slot *each = this; each != nullptr && !each->across_; each = each->from_.get())
    if (each->cross_ > 0) return true;
  return false;
}

void Slot::settle() {
  begun_ = true;
  mix_ = heard_ ? 1 : 0;
  cross_ = 1;
  across_ = true;
}

// What the block gives, or the one it takes over from until it has. One takes over at a time
// (`may`), as both are worked out while it does; one that has begun goes on to its end, as leaving
// off halfway would be a jump.
void Slot::play(double *x, int n, bool may) {
  if (across_) return block->process(x, n);
  if (!may && cross_ <= 0) return from_->play(x, n, false);
  double before[kBlock];
  std::copy_n(x, n, before);
  from_->play(before, n, false);
  block->process(x, n);
  for (int j = 0; j < n; j++) {
    cross_ = std::min(1.0, cross_ + 1.0 / kFadeSamples);
    x[j] = before[j] + cross_ * (x[j] - before[j]);
  }
  if (cross_ >= 1) across_ = true;
}

void Slot::begin(bool &crossing) {
  if (!begun_) {
    begun_ = true;
    if (!across_) mix_ = from_->mix_;
  }
  const bool heard = !silent() || (heard_ && !leaving_);
  may_ = !crossing && !across_ && heard;
  crossing = crossing || may_;
}

void Slot::process(double *x, int n) {
  using Clock = std::chrono::steady_clock;
  const auto started = Clock::now();
  fade(x, n);
  took_ = std::chrono::duration<double>(Clock::now() - started).count();
  const double lasts = n / kRate;
  share_ = share_ + (took_ / lasts - share_) * std::min(1.0, lasts / kShareOver);
}

void Slot::fade(double *x, int n) {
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
  play(x, n, may_);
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
    std::swap(freshLine_ ? nextLine_.slots : next_, slots);
    if (!freshLine_) fresh_ = true;
  }
  // `slots`, never to be played or no longer, are freed here
}

void Chain::setAll(Slots slots, double guitar, double volumeDb, How how) {
  levels_ = std::make_shared<Levels>();
  setGuitarLevel(guitar);
  setVolume(volumeDb);
  Line line{std::move(slots), levels_, how};
  Slots old;
  const juce::SpinLock::ScopedLockType guard(handover_);
  std::swap(nextLine_, line);
  std::swap(next_, old);  // meant for what goes away
  freshLine_ = true;
  fresh_ = false;
}

void Chain::tidy() {
  Slots played;
  Line line;
  const juce::SpinLock::ScopedLockType guard(handover_);
  if (!fresh_) std::swap(next_, played);
  if (!freshLine_) std::swap(nextLine_, line);
}

bool Chain::takeLine() {
  if (crossing_) return true;
  const juce::SpinLock::ScopedTryLockType guard(handover_);
  if (!guard.isLocked() || waiting_) return false;
  if (!freshLine_) {
    // what the last one took over from, given back for tidy to free
    if (line_.levels != nullptr && nextLine_.levels == nullptr) std::swap(line_, nextLine_);
    return false;
  }
  std::swap(line_, nextLine_);  // and the same here, if it's still held
  freshLine_ = false;
  crossed_ = 0;
  crossing_ = true;
  return true;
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

void Chain::Line::settle() const {
  for (const auto &slot : slots) slot->settle();
}

void Chain::play(const Slots &slots, Levels &levels, double *x, int n) {
  levels.guitar.process(x, n);
  bool crossing = std::any_of(slots.begin(), slots.end(), [](const auto &slot) { return slot->midway(); });
  for (const auto &slot : slots) slot->begin(crossing);
  const int count = static_cast<int>(slots.size());
  const Team::Does one = [](const void *of, int stage, double *y, int m) { (*static_cast<const Slots *>(of))[static_cast<size_t>(stage)]->process(y, m); };
  if (team_ != nullptr && threads_ > 1 && count > 1 && count <= Team::kStages && n > piece_) {
    team_->run(one, &slots, count, x, n, piece_, threads_);
  } else {
    for (int at = 0; at < n; at += kBlock)
      for (int stage = 0; stage < count; stage++) one(&slots, stage, x + at, std::min(kBlock, n - at));
  }
  levels.volume.process(x, n);
}

// One line giving way to another. In a dip only one of them is worked out at a time.
void Chain::cross(double *x, int n) {
  const bool dip = line_.how == How::dip;
  const int begins = dip ? kFadeSamples : kWarm;               // when the new one is heard
  const int ends = dip ? kFadeSamples : kWarm + kFadeSamples;  // when the old one no longer is
  const int over = begins + kFadeSamples;
  for (int done = 0; done < n;) {
    const int next = crossed_ < begins ? begins : over;
    const int part = std::min(n - done, next - crossed_);
    double old[kRun] = {}, fresh[kRun] = {};
    if (crossed_ < ends) {
      std::copy_n(x + done, part, old);
      play(playing_, *heard_, old, part);
    }
    if (crossed_ == (dip ? begins : 0)) line_.settle();
    if (!dip || crossed_ >= begins) {
      std::copy_n(x + done, part, fresh);
      play(line_.slots, *line_.levels, fresh, part);
    }
    for (int j = 0; j < part; j++) {
      crossed_++;
      const double in = std::clamp(static_cast<double>(crossed_ - begins) / kFadeSamples, 0.0, 1.0);
      const double out = std::clamp(static_cast<double>(ends - crossed_) / kFadeSamples, 0.0, 1.0);
      x[done + j] = out * old[j] + in * fresh[j];
    }
    done += part;
    if (crossed_ < over) continue;
    arrive();
    if (done < n) play(playing_, *heard_, x + done, n - done);
    return;
  }
}

void Chain::arrive() {
  std::swap(playing_, line_.slots);
  std::swap(heard_, line_.levels);
  crossing_ = false;
}

void Chain::process(double *x, int n) {
  bool another = takeLine();
  if (another && !started_) {  // nothing has been heard yet: no need to fade
    line_.settle();
    arrive();
    another = false;
  }
  if (!another) takeSlots();
  volts_.process(x, n);
  if (another) cross(x, n);
  else play(playing_, *heard_, x, n);
  mute_.process(x, n);
}

void Chain::process(const float *in, float *out, int n, Team *team, int threads) {
  const juce::ScopedNoDenormals fast;
  team_ = team;
  threads_ = threads;
  piece_ = n <= 32 ? 8 : 16;
  double x[kRun];
  for (int done = 0; done < n; done += kRun) {
    const int part = std::min(kRun, n - done);
    std::copy_n(in + done, part, x);
    process(x, part);
    started_ = true;
    for (int j = 0; j < part; j++)
      out[done + j] = std::isfinite(x[j]) ? static_cast<float>(std::clamp(x[j], -1.0, 1.0)) : 0;
  }
}

}  // namespace player
