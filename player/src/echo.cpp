#include "echo.h"

#include <algorithm>
#include <cmath>
#include <iterator>
#include <numbers>

namespace player {
namespace {

constexpr double kLeast = .02, kMost = 2;  // seconds, a beat
constexpr double kHeard = 40;              // dB: as many repeats as Repeats says are within this
constexpr double kMany = 20;               // the most, so each is 2 dB softer than the last at least
constexpr double kDarkest = 500, kOpen = 20000;  // Hz; at the top the filter is out of the way
constexpr double kOver = .03;              // seconds from one time to another
constexpr double kSilent = 1e-6;           // volts, 133 dB under full scale

// Listen's: a strike is this much louder than what was heard around it, and not just noise.
constexpr double kStands = 2.5, kLoud = -45;       // times; dB under full scale
constexpr double kPeak = .003, kAround = .05;      // seconds they take to fall, and to follow
constexpr double kApart = .15;                     // seconds: the strings of one stroke aren't struck at once
constexpr double kWaits = 2.5, kGivesUp = 10;      // seconds: past that it begins again; and it's over

constexpr struct {
  const char *name;
  double beats;
} kNotes[] = {{"1/4", 1}, {"Dotted 1/8", .75}, {"1/4 triplet", 2 / 3.0}, {"1/8", .5}, {"1/8 triplet", 1 / 3.0}, {"1/16", .25}};

Control knob(const char *ref, const char *name, const char *unit, double low, double high, double at) {
  Control out;
  out.ref = ref;
  out.name = name;
  out.unit = unit;
  out.low = low;
  out.high = high;
  out.at = out.usual = at;
  return out;
}

double beatsOf(double note) { return kNotes[std::min(static_cast<size_t>(std::max(0.0, note)), std::size(kNotes) - 1)].beats; }

}  // namespace

std::vector<Control> Echo::controls() {
  Control notes, rings;
  notes.ref = "note";
  notes.name = "Note";
  notes.kind = "selector";
  for (const auto &each : kNotes) notes.positions.add(each.name);
  notes.at = notes.usual = 1;  // with Time, 440 ms: David Gilmour's in Another Brick in the Wall
  rings.ref = "tails";
  rings.name = "Tails";
  rings.kind = "toggle";
  rings.positions = {"Off", "On"};
  rings.at = rings.usual = 1;
  return {knob("time", "Time", "s", kLeast, kMost, .587), notes, knob("repeats", "Repeats", "x", 1, kMany, 5),
          knob("tone", "Tone", "Hz", kDarkest, kOpen, 8000), knob("mix", "Mix", "%", 0, 100, 30), rings};
}

double Echo::between(const std::vector<Control> &controls) { return controls.at(time).at * beatsOf(controls.at(note).at); }

Echo::Echo(const std::vector<Control> &controls) {
  size_t size = 1;
  while (size <= static_cast<size_t>(kMost * kRate)) size *= 2;
  line_.resize(size);
  for (size_t k = 0; k < controls.size(); k++) set(k, controls[k].at);
}

void Echo::set(size_t control, double place) {
  switch (control) {
    case time: time_ = place; return settle();
    case note: note_ = static_cast<size_t>(place); return settle();
    // one is a single echo; the ceiling is far from running away, as nothing in the loop is over 1
    case repeats: return again_.gain.set(place < 1.5 ? 0 : fromDb(-kHeard / std::min(std::round(place), kMany)));
    case tone: opens_ = place >= kOpen ? 1 : 1 - std::exp(-2 * std::numbers::pi * place / kRate); return;
    case mix: mix_ = place / 100; return settle();
    case tails: tails_ = place > .5; return;
    default: return;
  }
}

void Echo::letIn(bool on) {
  on_ = on;
  settle();
}

void Echo::settle() {
  wanted_ = std::max(1, static_cast<int>(std::lround(time_ * beatsOf(static_cast<double>(note_)) * kRate)));
  // up to halfway the repeats come up to the sound, past that the sound goes down
  in_.gain.set(on_ ? 1 : 0);
  dry_.gain.set(on_ ? std::min(1.0, 2 * (1 - mix_)) : 1);
  wet_.gain.set(std::min(1.0, 2 * mix_));
}

void Echo::clear() {
  filled_ = still_ = goes_ = 0;
  dark_ = 0;
}

void Echo::Glide::run(int n) {
  at[0] = at[static_cast<size_t>(last)];
  std::fill_n(at.begin() + 1, n, 1.0);
  gain.process(at.data() + 1, n);
  if (last == 0) at[0] = at[1];  // nothing before it
  last = n;
}

void Echo::Glide::apply(double *x, int n, int times) const {
  for (int j = 0; j < n; j++) {
    const double from = at[static_cast<size_t>(j)], to = at[static_cast<size_t>(j) + 1];
    for (int k = 1; k <= times; k++) x[j * times + k - 1] *= k < times ? from + (to - from) * k / times : to;
  }
}

void Echo::hear(double *guitar, int n) {
  const int began = listened_;  // another by the end: it was told to stop, or to begin again
  int now = began;
  if (now < 0) return;
  static const double falls = std::exp(-1 / (kPeak * kRate)), follows = 1 - std::exp(-1 / (kAround * kRate));
  static const double low = 2 * std::numbers::pi * 20 / kRate, loud = fromDb(kLoud) * fullScaleVolts(kDefaultDbu);
  if (now == 0) {
    strikes_ = 0;
    slow_ = guitar[0];
    peak_ = around_ = 0;
  }
  const auto since = [&](double seconds, int from) { return now - from > seconds * kRate; };
  int count = strikes_;
  for (int j = 0; j < n && count < kStrikes; j++, now++) {
    slow_ += low * (guitar[j] - slow_);
    peak_ = std::max(std::abs(guitar[j] - slow_), peak_ * falls);
    const int last = count == 0 ? 0 : struck_[static_cast<size_t>(count) - 1];
    if (since(kGivesUp, last)) {
      int so = began;
      listened_.compare_exchange_strong(so, -1);
      return;
    }
    if (peak_ > loud && peak_ > kStands * around_ && (count == 0 || since(kApart, last))) {
      if (count > 0 && since(kWaits, last)) count = 0;
      struck_[static_cast<size_t>(count++)] = now;
    }
    around_ += follows * (peak_ - around_);
  }
  if (count == kStrikes && strikes_ < kStrikes) {  // the middle of the times between them: one that's off does nothing
    std::array<int, kStrikes - 1> gaps;
    for (size_t k = 0; k < gaps.size(); k++) gaps[k] = struck_[k + 1] - struck_[k];
    std::sort(gaps.begin(), gaps.end());
    beat_ = (gaps[1] + gaps[2]) / (2 * kRate);
  }
  int so = began;
  if (listened_ != so) return;
  strikes_ = count;
  listened_.compare_exchange_strong(so, now);
}

std::optional<Listener::Found> Echo::learned() {
  if (listened_ <= 0 || strikes_ < kStrikes) return {};
  forget();
  return Found{time, std::clamp(std::round(1000 * beat_) / 1000, kLeast, kMost)};
}

void Echo::process(double *x, int n) {
  static constexpr int kGoes = static_cast<int>(kOver * kRate);
  for (Glide *each : {&in_, &dry_, &wet_, &again_}) each->run(n);
  const int wanted = wanted_;
  const double opens = opens_;
  const int mask = static_cast<int>(line_.size()) - 1;
  if (length_ == 0) length_ = wanted;
  for (int j = 0; j < n; j++) {
    const size_t k = static_cast<size_t>(j) + 1;
    if (goes_ == 0 && wanted != length_) {
      before_ = length_;
      length_ = wanted;
      goes_ = kGoes;
    }
    double repeat = past(length_);
    if (goes_ > 0) {  // never more than either, so that turning Time can't make it grow
      repeat += (past(before_) - repeat) * goes_ / kGoes;
      goes_--;
    }
    dark_ += opens * (repeat - dark_);
    const double in = x[j] * in_.at[k] + again_.at[k] * dark_;
    const double held = std::isfinite(in) ? in : 0;  // a bad one would go round for ever
    line_[static_cast<size_t>(at_)] = held;
    at_ = (at_ + 1) & mask;
    filled_ = std::min(filled_ + 1, mask);
    still_ = std::abs(held) > kSilent ? 0 : std::min(still_ + 1, mask);
    x[j] = wet_.at[k] * dark_;
  }
  const size_t last = static_cast<size_t>(n);
  idle_ = !on_ && in_.at[last] <= 0 && dry_.at[last] >= 1 && goes_ == 0 && still_ > length_;
  if (idle_) clear();
}

}  // namespace player
