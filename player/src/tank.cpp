#include "tank.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <numbers>

namespace player {
namespace {

constexpr double kPi = std::numbers::pi;
// samples from one Pre-delay or Swell to another
constexpr int kOver = static_cast<int>(.03 * kRate);
constexpr double kTurns = .02;  // seconds, the time constant Decay, Tone and Motion glide with
constexpr float kSilent = 1e-6f;  // volts, 133 dB under full scale
constexpr double kNoSwell = .02;  // seconds: under this it begins at once
constexpr double kMotion = 60;  // samples each way, at most
constexpr float kMostVolts = 1e4f;

int samplesIn(double seconds) { return static_cast<int>(std::lround(seconds * kRate)); }

// Keeps the energy, and each goes to all (Hadamard's matrix).
template <size_t N>
void spread(std::array<float, N> &v) {
  for (size_t half = 1; half < N; half *= 2) {
    std::array<float, N> to;
    for (size_t k = 0; k < N; k++)
      to[k] = (k & half) != 0 ? v[k ^ half] - v[k] : v[k] + v[k ^ half];
    v = to;
  }
  const float same = 1 / std::sqrt(static_cast<float>(N));
  for (float &each : v) each *= same;
}

}  // namespace

// ---- a line ----

void Past::size(int samples) {
  int size = 1;
  while (size < samples + kBlock + 8) size *= 2;
  at_.assign(static_cast<size_t>(size), 0);
  mask_ = size - 1;
}

void Past::write(const float *x, int n) {
  for (int j = 0; j < n; j++) at_[static_cast<size_t>((now_ + j) & mask_)] = x[j];
  now_ = (now_ + n) & mask_;
  filled_ = std::min(filled_ + n, mask_);
}

void Past::read(float *out, int samples, int n) const {
  const int none = std::clamp(samples - filled_, 0, n);  // from before it was cleared
  std::fill_n(out, none, 0.f);
  for (int j = none; j < n; j++) out[j] = at(j - samples);
}

void Past::add(float *out, int samples, float gain, int n) const {
  for (int j = std::clamp(samples - filled_, 0, n); j < n; j++) out[j] += gain * at(j - samples);
}

void Past::slide(float *out, int apart, float from, float by, int n) const {
  const bool full = filled_ > static_cast<int>(from + std::abs(by) * static_cast<float>(n)) + 3;
  for (int j = 0; j < n; j++) {
    const float ago = from + by * static_cast<float>(j + 1);
    const int whole = static_cast<int>(ago);
    const float f = ago - static_cast<float>(whole), less = f - 1, lesser = f - 2, more = f + 1;
    const int k = j - whole;
    const auto one = [&](int which) { return full || which + filled_ >= 0 ? at(which) : 0.f; };
    out[j * apart] = -f * less * lesser / 6 * one(k + 1) + more * less * lesser / 2 * one(k) -
                     more * f * lesser / 2 * one(k - 1) + more * f * less / 6 * one(k - 2);
  }
}

// ---- what all of them do ----

Tank::Tank(const TankIs &is) : is_(is) {
  double longest = 0;
  for (const TankIs::Tap &each : is.early) longest = std::max(longest, each.ms / 1000);
  line_.size(samplesIn(kMostPre + std::max(longest, is.swells ? kMostSwell : 0)) + kBlock);
}

Tank::Loss Tank::lossOver(double samples) const {
  const double left = std::pow(10, -3 * samples / (kRate * seconds_));
  if (octave_ >= std::log2(kNoTone)) return {static_cast<float>(left), 1};
  // one pole that takes off, at Tone, as much again as the rest loses
  const double energy = left * left,
               b = (1 - energy * std::cos(2 * kPi * std::exp2(octave_) / kRate)) / (1 - energy);
  return {static_cast<float>(left), static_cast<float>(1 - (b - std::sqrt(b * b - 1)))};
}

// A swell is many echoes, each a little louder than the last, that the blurs then run together.
void Tank::aim(Feed &feed, double pre, double swell) const {
  feed.pre = pre;
  feed.swell = swell;
  const int first = samplesIn(pre);
  for (size_t k = 0; k < is_.early.size(); k++)
    feed.early[k] = first + samplesIn(is_.early[k].ms / 1000);
  feed.lates = 1;
  feed.late[0] = first;
  feed.gain[0] = 1;
  if (!is_.swells || swell < kNoSwell) return;
  feed.lates = kSwells;
  unsigned seed = 7;
  const auto random = [&seed] {
    seed = seed * 1664525 + 1013904223;
    return static_cast<double>(seed >> 8) / (1 << 24);
  };
  double energy = 0;
  for (size_t k = 0; k < kSwells; k++) {
    const double there = (static_cast<double>(k) + random()) / kSwells;
    feed.late[k] = first + samplesIn(there * swell);
    feed.gain[k] = static_cast<float>(random() < .5 ? -there : there);
    energy += there * there;
  }
  for (float &each : feed.gain) each /= static_cast<float>(std::sqrt(energy));
}

void Tank::feed(const Feed &from, float *late, float *early, int n) const {
  std::fill_n(late, n, 0.f);
  std::fill_n(early, n, 0.f);
  // the run has been written already, so as to be read with no delay
  for (size_t k = 0; k < static_cast<size_t>(from.lates); k++)
    line_.add(late, from.late[k] + n, from.gain[k], n);
  for (size_t k = 0; k < is_.early.size(); k++)
    line_.add(early, from.early[k] + n, static_cast<float>(is_.early[k].gain), n);
}

void Tank::heard(const float *x, int n) {
  float most = 0;
  for (int j = 0; j < n; j++) most = std::max(most, std::abs(x[j]));
  if (most > kSilent) still_ = 0;
}

void Tank::run(const float *x, float *out, int n) {
  static const double share = 1 - std::exp(-kStep / (kTurns * kRate));
  for (int done = 0; done < n;) {
    if (at_ == 0) {
      const auto towards = [&](double &now, double to) {
        const double before = now;
        now += (to - now) * share;
        if (!started_ || std::abs(to - now) < 1e-4) now = to;
        return now < before || now > before;
      };
      const bool decay = towards(seconds_, decay_), tone = towards(octave_, std::log2(tone_));
      if (const double pre = pre_, swell = swell_; !started_) {
        aim(feeds_[fed_], pre, swell);
      } else if (goes_ == 0 && (std::abs(pre - feeds_[fed_].pre) > 1e-9 ||
                                std::abs(swell - feeds_[fed_].swell) > 1e-9)) {
        fed_ = 1 - fed_;
        aim(feeds_[fed_], pre, swell);
        goes_ = kOver;
      }
      plan(decay || tone || !started_);
      started_ = true;
    }
    const int part = std::min(kStep - at_, n - done);
    float in[kStep], late[kStep], early[kStep];
    for (int j = 0; j < part; j++) {  // a bad one would go round for ever
      const float one = x[done + j];
      in[j] = std::isfinite(one) ? std::clamp(one, -kMostVolts, kMostVolts) : 0;
    }
    still_ = std::min(still_ + part, 1 << 24);
    heard(in, part);
    line_.write(in, part);
    feed(feeds_[fed_], late, early, part);
    if (goes_ > 0) {
      float oldLate[kStep], oldEarly[kStep];
      feed(feeds_[1 - fed_], oldLate, oldEarly, part);
      for (int j = 0; j < part && goes_ > 0; j++, goes_--) {
        const float old = static_cast<float>(goes_) / kOver;
        late[j] += (oldLate[j] - late[j]) * old;
        early[j] += (oldEarly[j] - early[j]) * old;
      }
    }
    std::copy_n(early, part, out + done);
    step(late, out + done, part);
    at_ = (at_ + part) % kStep;
    done += part;
  }
}

void Tank::clear() {
  line_.clear();
  goes_ = 0;
  still_ = 0;
  forget();
}

// ---- the lines ----

Net::Net(const TankIs &is) : Tank(is) {
  for (const double ms : is.blur) {
    Blur &its = blurs_.emplace_back();
    its.samples = std::max(kStep, samplesIn(ms / 1000));
    its.ms = ms;
    its.line.size(its.samples);
  }
  double blurs = 0;
  for (const Blur &each : blurs_) blurs += each.samples;
  const double moves = is.swells ? kMotion : is.moves;
  for (size_t k = 0; k < kLines; k++) {
    const double which = static_cast<double>(k);
    // evenly in octaves, each a little off so that none is a multiple of another
    const double off = 1 + .021 * std::sin(12.9898 * (which + 1));
    length_[k] = std::round(is.shortest * std::pow(is.longest / is.shortest, which / (kLines - 1)) *
                            off * kRate / 1000);
    lines_[k].size(static_cast<int>(length_[k] + moves) + 4);
    phase_[k] = std::fmod(which * .381966, 1);
    turns_[k] = is.hertz * (1 + .13 * std::sin(7.7 * which)) * kStep / kRate;
  }
  reach_ = (kMostPre + (is.swells ? kMostSwell : 0) + .1) * kRate + blurs + length_.back() + moves;
}

double Net::depth() const {
  return is_.swells ? is_.moves + amount_ * (kMotion - is_.moves) : is_.moves;
}

void Net::plan(bool moved) {
  static const double share = 1 - std::exp(-kStep / (kTurns * kRate));
  left_ = leftTo_;
  opens_ = opensTo_;
  loud_ = loudTo_;
  if (moved) {
    double energy = 0;  // left after one time round, on average
    for (size_t k = 0; k < kLines; k++) {
      const Loss its = lossOver(length_[k]);
      leftTo_[k] = its.left;
      opensTo_[k] = its.opens;
      energy += its.left * its.left / kLines;
    }
    // each blur dies in half of Decay at most, or a short one would never be heard
    for (Blur &each : blurs_)
      each.gain =
          static_cast<float>(std::min(is_.blurred, std::pow(10, -3 * each.ms / (500 * seconds_))));
    double early = 0;
    for (const TankIs::Tap &each : is_.early) early += each.gain * each.gain;
    // what a click gives in all, so that every type and Decay is as loud
    loudTo_ = static_cast<float>(fromDb(is_.trim) / std::sqrt(early + is_.through * is_.through +
                                                              energy / (1 - energy) / kLines));
  }
  if (!started_) {
    left_ = leftTo_;
    opens_ = opensTo_;
    loud_ = loudTo_;
    depth_ = depth();
    for (size_t k = 0; k < kLines; k++)
      fromTo_[k] = static_cast<float>(length_[k] + depth_ * std::sin(2 * kPi * phase_[k]));
  }
  depth_ += (depth() - depth_) * share;
  from_ = fromTo_;
  loudBy_ = (loudTo_ - loud_) / kStep;
  for (size_t k = 0; k < kLines; k++) {
    leftBy_[k] = (leftTo_[k] - left_[k]) / kStep;
    opensBy_[k] = (opensTo_[k] - opens_[k]) / kStep;
    phase_[k] = std::fmod(phase_[k] + turns_[k], 1);
    fromTo_[k] = static_cast<float>(length_[k] + depth_ * std::sin(2 * kPi * phase_[k]));
    fromBy_[k] = (fromTo_[k] - from_[k]) / kStep;
  }
}

void Net::step(const float *late, float *out, int n) {
  static const float same = 1 / std::sqrt(static_cast<float>(kLines));
  float x[kStep], back[kLines][kStep];
  std::array<Each, kStep> wide;
  std::copy_n(late, n, x);
  for (Blur &each : blurs_) {
    float old[kStep], in[kStep];
    each.line.read(old, each.samples, n);
    for (int j = 0; j < n; j++) {
      in[j] = x[j] + each.gain * old[j];
      x[j] = old[j] - each.gain * in[j];
    }
    each.line.write(in, n);
  }
  for (size_t k = 0; k < kLines; k++) {
    lines_[k].slide(&wide[0][k], kLines, from_[k], fromBy_[k], n);
    from_[k] += fromBy_[k] * static_cast<float>(n);
  }
  const float through = static_cast<float>(is_.through);
  for (int j = 0; j < n; j++) {
    Each &v = wide[static_cast<size_t>(j)];
    for (size_t k = 0; k < kLines; k++) {
      left_[k] += leftBy_[k];
      opens_[k] += opensBy_[k];
      dark_[k] += opens_[k] * (left_[k] * v[k] - dark_[k]);
    }
    float sum = 0;
    for (size_t k = 0; k < kLines; k++) sum += (k * 5 / 3 & 1) != 0 ? -dark_[k] : dark_[k];
    v = dark_;
    spread(v);
    loud_ += loudBy_;
    out[j] = loud_ * (out[j] + through * x[j] + same * sum);
    for (size_t k = 0; k < kLines; k++) back[k][j] = v[k] + same * x[j];
  }
  for (size_t k = 0; k < kLines; k++) {
    lines_[k].write(back[k], n);
    heard(back[k], n);
  }
}

void Net::forget() {
  for (Blur &each : blurs_) each.line.clear();
  for (Past &each : lines_) each.clear();
  dark_ = {};
}

}  // namespace player
