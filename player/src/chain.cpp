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
  mix_ = heard_ ? kFadeSamples : 0;
  cross_ = 1;
  across_ = true;
  for (Doubler &each : steps_) each.clear();
}

bool Slot::doubled() const {
  if (silent() && (!heard_ || leaving_)) return false;
  for (const Slot *each = this;; each = each->from_.get()) {
    if (each->block->doubled()) return true;
    if (each->across_) return false;
  }
}

void Slot::take(const Lead &lead, const double *guitar, double *out, int n) {
  const int times = block->doubled() ? 2 : 1;
  const auto step = [&]() -> Doubler & { return steps_[static_cast<size_t>(lead.way)]; };
  if (block->plugged() && times > 1)
    step().up(lead.prompt, guitar, out, n);
  else if (block->plugged())
    std::copy_n(guitar, n, out);
  else if (times < lead.times)
    step().down(lead.prompt, lead.x, out, n);
  else
    std::copy_n(lead.x, n * times, out);
}

void Slot::give(const Lead &lead, const double *x, int n) {
  const int times = block->doubled() ? 2 : 1;
  if (times < lead.times)
    steps_[static_cast<size_t>(lead.way)].up(lead.prompt, x, lead.x, n);
  else
    std::copy_n(x, n * times, lead.x);
}

void Slot::add(const Lead &lead, const double *x, int n) {
  block->apply(lead.x, n, lead.times);
  double doubled[2 * kBlock];
  if (lead.times > 1) steps_[static_cast<size_t>(lead.way)].up(lead.prompt, x, doubled, n);
  const double *added = lead.times > 1 ? doubled : x;
  for (int j = 0; j < n * lead.times; j++) lead.x[j] += added[j];
}

bool Slot::rests() {
  const bool idle = block->idle();
  if (rested_ && !idle)
    for (Doubler &each : steps_) each.clear();
  rested_ = idle;
  return idle;
}

void Slot::feed(const Lead &lead, int n) {
  if (block->turnsOnly()) {
    block->weigh(lead.guitar, lead.x, n, lead.times);
    return block->apply(lead.x, n, lead.times);
  }
  if (block->adds()) {
    if (rests()) return;
    double x[kBlock];
    std::copy_n(lead.guitar, n, x);
    block->hear(x, n);
    take(lead, nullptr, x, n);
    block->process(x, n);
    return add(lead, x, n);
  }
  const int times = block->doubled() ? 2 : 1;
  jassert(times <= lead.times);  // a doubled one waits until the chain is
  if (times > lead.times) return;
  if (times == lead.times && !block->plugged()) return block->process(lead.x, n * times);
  double guitar[kBlock], x[2 * kBlock];
  std::copy_n(lead.guitar, n, guitar);
  if (block->plugged()) block->hear(guitar, n);
  take(lead, guitar, x, n);
  block->process(x, n * times);
  give(lead, x, n);
}

// What the block gives, or the one it takes over from until it has. One takes over at a time
// (`may`), as both are worked out while it does; one that has begun goes on to its end, as leaving
// off halfway would be a jump.
void Slot::play(const Lead &lead, int n, bool may) {
  if (across_) return feed(lead, n);
  if (!may && cross_ <= 0) return from_->play(lead, n, false);
  double before[2 * kBlock];
  const int all = n * lead.times;
  std::copy_n(lead.x, all, before);
  from_->play({before, lead.times, lead.way, lead.prompt, lead.guitar}, n, false);
  feed(lead, n);
  for (int j = 0; j < all; j++) {
    cross_ = std::min(1.0, cross_ + 1.0 / (lead.times * kFadeSamples));
    lead.x[j] = before[j] + cross_ * (lead.x[j] - before[j]);
  }
}

// While the chain changes its way: the block hears both, and what it gives goes on by both. Nothing
// takes over meanwhile, so one block is all there is to play.
void Slot::playBoth(const Lead *leads, const double *news, int n) {
  Slot *its = this;
  while (!its->across_) its = its->from_.get();
  if (its->block->turnsOnly()) {  // the same sound by both, and the old way's is whole
    its->block->weigh(leads[0].guitar, leads[0].x, n, leads[0].times);
    for (int k = 0; k < 2; k++) its->block->apply(leads[k].x, n, leads[k].times);
    return;
  }
  if (its->block->adds() && its->rests()) return;
  const int times = its->block->doubled() ? 2 : 1, all = n * times;
  double x[2 * kBlock] = {}, guitar[kBlock], hears[2 * kBlock];
  std::copy_n(leads[0].guitar, n, guitar);
  if (its->block->plugged() || its->block->adds()) its->block->hear(guitar, n);
  for (int k = 0; k < 2; k++) {
    its->take(leads[k], guitar, hears, n);
    for (int j = 0; j < all; j++)
      x[j] += (k == 0 ? 1 - news[j / times] : news[j / times]) * hears[j];
  }
  its->block->process(x, all);
  for (int k = 0; k < 2; k++)
    its->block->adds() ? its->add(leads[k], x, n) : its->give(leads[k], x, n);
}

void Slot::inherit() {
  if (!begun_ && !across_) mix_ = from_->mix_;
  begun_ = true;
  for (Slot *each = this; !each->across_; each = each->from_.get())
    if (each->cross_ >= 1) {
      each->across_ = true;
      break;
    }
}

void Slot::begin(bool &crossing, bool ready) {
  const bool heard = !silent() || (heard_ && !leaving_);
  may_ = !crossing && !across_ && heard && ready;
  comes_ = heard_ && !leaving_ && (ready || !silent());
  quiet_ = silent() && !comes_;
  crossing = crossing || may_;
}

void Slot::process(const Lead *leads, int count, const double *news, int n) {
  using Clock = std::chrono::steady_clock;
  const auto started = Clock::now();
  fade(leads, count, news, n);
  took_ = std::chrono::duration<double>(Clock::now() - started).count();
  const double lasts = n / kRate;
  share_ = share_ + (took_ / lasts - share_) * std::min(1.0, lasts / kShareOver);
}

void Slot::fade(const Lead *leads, int count, const double *news, int n) {
  if (quiet_) {
    if (!across_) {  // nobody hears it: no need to fade
      cross_ = 1;
      across_ = true;
    }
    if (silence_ <= 0) return;
    silence_ -= n;
    double nothing[2 * kBlock] = {};
    return block->process(nothing, block->doubled() ? 2 * n : n);
  }
  silence_ = static_cast<int>(block->tail() * kRate);
  double past[2][2 * kBlock];
  for (int k = 0; k < count; k++) std::copy_n(leads[k].x, n * leads[k].times, past[k]);
  if (count > 1)
    playBoth(leads, news, n);
  else
    play(leads[0], n, may_);
  if (mix_ >= kFadeSamples && comes_) return;
  const int way = comes_ ? 1 : -1;
  const auto mixed = [&](double samples) {
    return std::clamp((mix_ + way * samples) / kFadeSamples, 0.0, 1.0);
  };
  for (int k = 0; k < count; k++) {
    const Lead &lead = leads[k];
    for (int j = 0; j < n * lead.times; j++)
      lead.x[j] = past[k][j] + mixed((j + 1.0) / lead.times) * (lead.x[j] - past[k][j]);
  }
  mix_ = std::clamp(mix_ + way * n, 0, kFadeSamples);
  if (silent() && !leaving_) block->clear();  // one that's leaving may only be moving
}

// ---- the way through the slots ----

namespace {
constexpr int kFill = 64;  // samples until a new way's filters are full
// samples it takes to go over to it, long enough for one 31 samples late
constexpr int kOver = 240;
}  // namespace

void Chain::Wiring::settle(const Slots &slots, bool prompt) {
  changed_ = -1;
  Way &its = ways_[now_];
  its.stretch = {0, -1, prompt};
  its.ends.clear();
  look(slots, prompt);
  if (!changing()) return;
  now_ = 1 - now_;
  changed_ = -1;
}

void Chain::Wiring::look(const Slots &slots, bool prompt) {
  if (changing()) {
    if (changed_ < kFill + kOver) return;
    now_ = 1 - now_;
    changed_ = -1;
  }
  const int count = static_cast<int>(slots.size());
  const auto at = [&](int k) -> Slot & { return *slots[static_cast<size_t>(k)]; };
  Stretch wanted{count, -1, prompt};
  for (int k = 0; k < count; k++)
    if (at(k).doubled()) {
      wanted.first = std::min(wanted.first, k);
      wanted.last = k;
    }
  Stretch &now = ways_[now_].stretch;
  if (wanted == now) return;
  // nothing's heard of its ends moving past what's silent
  bool heard = !now.any() || !wanted.any() || now.prompt != wanted.prompt;
  for (int k = 0; k < count && !heard; k++)
    heard = now.holds(k) != wanted.holds(k) && !at(k).silent() && !at(k).doubled();
  if (!heard) {
    now = wanted;
    return;
  }
  if (std::any_of(slots.begin(), slots.end(), [](const auto &slot) { return slot->midway(); }))
    return;
  Way &next = ways_[1 - now_];
  next.stretch = wanted;
  next.ends.clear();
  for (const auto &slot : slots)
    for (Slot *each = slot.get();; each = each->from_.get()) {
      each->clearSteps(static_cast<int>(1 - now_));
      if (each->across_) break;
    }
  changed_ = 0;
}

void Chain::Wiring::follow(const Slots &from, const Slots &to) {
  Stretch &now = ways_[now_].stretch;
  if (!now.any()) return;
  const auto place = [&](int slot) {
    const Slot *its = from[static_cast<size_t>(slot)].get();
    return static_cast<int>(
        std::find_if(to.begin(), to.end(),
                     [&](const auto &each) { return each.get() == its || each->replaces(its); }) -
        to.begin());
  };
  now.first = place(now.first);
  now.last = place(now.last);
}

void Chain::Wiring::begin(const double *x, int n) {
  std::copy_n(x, n, guitar_);
  std::copy_n(x, n, ways_[now_].x);
  if (!changing()) return;
  std::copy_n(x, n, ways_[1 - now_].x);
  for (int j = 0; j < n; j++)
    news_[j] = std::clamp(static_cast<double>(changed_ + j + 1 - kFill) / kOver, 0.0, 1.0);
}

void Chain::Wiring::stage(const Slots &slots, int slot, int at, int n, Watched *watched) {
  Lead leads[2];
  const int count = changing() ? 2 : 1;
  const size_t which[] = {now_, 1 - now_};
  for (int k = 0; k < count; k++) {
    Way &way = ways_[which[k]];
    const Stretch &its = way.stretch;
    if (its.any() && slot == its.first)
      way.ends.up(its.prompt, way.x + at, way.doubled + 2 * at, n);
    const bool in = its.holds(slot);
    leads[k] = {in ? way.doubled + 2 * at : way.x + at, in ? 2 : 1, static_cast<int>(which[k]),
                its.prompt, guitar_ + at};
  }
  // while the way changes both have the same sound
  const bool taped = watched != nullptr && watched->taped;  // both or neither
  const auto hear = [&](Side &side) {
    side.peak.see(leads[0].x, n * leads[0].times);
    side.loudness.hear(leads[0].x, n, leads[0].times);
    if (taped) side.tape.write(leads[0].x, n, leads[0].times);
  };
  if (watched != nullptr) hear(watched->in);
  slots[static_cast<size_t>(slot)]->process(leads, count, news_ + at, n);
  if (watched != nullptr) hear(watched->after);
  for (int k = 0; k < count; k++) {
    Way &way = ways_[which[k]];
    const Stretch &its = way.stretch;
    if (its.any() && slot == its.last)
      way.ends.down(its.prompt, way.doubled + 2 * at, way.x + at, n);
  }
}

void Chain::Wiring::end(double *x, int n) {
  const double *old = ways_[now_].x;
  if (!changing()) {
    std::copy_n(old, n, x);
    return;
  }
  const double *fresh = ways_[1 - now_].x;
  for (int j = 0; j < n; j++) x[j] = old[j] + news_[j] * (fresh[j] - old[j]);
  changed_ += n;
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
  Wiring &wiring = wirings_[wired_];
  if (wiring.changing()) return;
  // silent, and no end of the stretch, which `look` moves away from it
  for (size_t k = 0; k < playing_.size(); k++)
    if (playing_[k]->leaving_ && (!playing_[k]->silent() || wiring.ends(static_cast<int>(k))))
      return;
  wiring.follow(playing_, coming_);
  std::swap(playing_, coming_);
  waiting_ = false;
  if (started_) return;
  for (const auto &slot : playing_) slot->settle();
  wiring.settle(playing_, prompt_);
}

void Chain::Line::settle() const {
  for (const auto &slot : slots) slot->settle();
}

void Chain::play(const Slots &slots, Levels &levels, Wiring &wiring, double *x, int n) {
  levels.guitar.process(x, n);
  for (const auto &slot : slots) slot->inherit();
  wiring.look(slots, prompt_);
  bool crossing = wiring.changing() || std::any_of(slots.begin(), slots.end(),
                                                   [](const auto &slot) { return slot->midway(); });
  const int count = static_cast<int>(slots.size());
  for (int k = 0; k < count; k++) {
    Slot &slot = *slots[static_cast<size_t>(k)];
    slot.begin(crossing, !slot.doubled() || wiring.readyFor(k));
  }
  wiring.begin(x, n);
  struct Row {
    const Slots &slots;
    Wiring &wiring;
    const double *start;
    std::array<const Block *, kWatched> watched;  // as the run begins
    Heard &heard;
  };
  const Row row{slots,
                wiring,
                x,
                {heard.blocks[0].block, heard.blocks[1].block, heard.blocks[2].block},
                heard};
  const Team::Does one = [](const void *of, int stage, double *y, int m) {
    const Row &its = *static_cast<const Row *>(of);
    const auto which = std::find(its.watched.begin(), its.watched.end(),
                                 its.slots[static_cast<size_t>(stage)]->block.get());
    its.wiring.stage(its.slots, stage, static_cast<int>(y - its.start), m,
                     which == its.watched.end()
                         ? nullptr
                         : &its.heard.blocks[static_cast<size_t>(which - its.watched.begin())]);
  };
  if (team_ != nullptr && threads_ > 1 && count > 1 && count <= Team::kStages && n > piece_) {
    team_->run(one, &row, count, x, n, piece_, threads_);
  } else {
    for (int at = 0; at < n; at += kBlock)
      for (int stage = 0; stage < count; stage++)
        one(&row, stage, x + at, std::min(kBlock, n - at));
  }
  wiring.end(x, n);
  levels.volume.process(x, n);
}

// One line giving way to another. In a dip only one of them is worked out at a time.
void Chain::cross(double *x, int n) {
  const bool dip = line_.how == How::dip;
  const int begins = dip ? kFadeSamples : kWarm;  // when the new one is heard
  const int ends = dip ? kFadeSamples : kWarm + kFadeSamples;  // when the old one no longer is
  const int over = begins + kFadeSamples;
  for (int done = 0; done < n;) {
    const int next = crossed_ < begins ? begins : over;
    const int part = std::min(n - done, next - crossed_);
    double old[kRun] = {}, fresh[kRun] = {};
    if (crossed_ < ends) {
      std::copy_n(x + done, part, old);
      play(playing_, *heard_, wirings_[wired_], old, part);
    }
    if (crossed_ == (dip ? begins : 0)) {
      line_.settle();
      wirings_[1 - wired_].settle(line_.slots, prompt_);
    }
    if (!dip || crossed_ >= begins) {
      std::copy_n(x + done, part, fresh);
      play(line_.slots, *line_.levels, wirings_[1 - wired_], fresh, part);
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
    if (done < n) play(playing_, *heard_, wirings_[wired_], x + done, n - done);
    return;
  }
}

void Chain::arrive() {
  std::swap(playing_, line_.slots);
  std::swap(heard_, line_.levels);
  wired_ = 1 - wired_;
  crossing_ = false;
}

void Chain::process(double *x, int n) {
  bool another = takeLine();
  if (another && !started_) {  // nothing has been heard yet: no need to fade
    line_.settle();
    arrive();
    wirings_[wired_].settle(playing_, prompt_);
    another = false;
  }
  if (!another) takeSlots();
  volts_.process(x, n);
  if (heard.guitarTaped) heard.guitarTape.write(x, n, 1);
  if (another)
    cross(x, n);
  else
    play(playing_, *heard_, wirings_[wired_], x, n);
  output.process(x, n);
  mute_.process(x, n);
}

void Chain::process(const float *in, float *out, int n, Team *team, int threads) {
  const juce::ScopedNoDenormals fast;
  team_ = team;
  threads_ = threads;
  piece_ = n <= 32 ? 8 : 16;
  heard.guitar.see(in, n);
  double x[kRun];
  for (int done = 0; done < n; done += kRun) {
    const int part = std::min(kRun, n - done);
    std::copy_n(in + done, part, x);
    process(x, part);
    started_ = true;
    heard.out.see(x, part);
    if (heard.outTaped) heard.outTape.write(x, part, 1);
    for (int j = 0; j < part; j++)
      out[done + j] = std::isfinite(x[j]) ? static_cast<float>(std::clamp(x[j], -1.0, 1.0)) : 0;
  }
}

}  // namespace player
