#include "spring.h"

#include <algorithm>
#include <cmath>
#include <numbers>

namespace player {
namespace {

// To tune by ear.
constexpr float kBends = .62f;   // how much later the high notes come
constexpr double kTop = 4700;    // Hz, for each of the three cuts: about 4.3 kHz in all
constexpr double kMs[] = {41, 53.7, 46.3, 35.9, 60.7};  // there and back, the first two, three or all
constexpr float kEach[] = {1, -.8f, .9f, -.75f, .7f};    // how loud each is
constexpr double kLeast = .3, kMost = 10;  // how hard Dwell drives them, at its ends
constexpr double kFalls = 1.5;             // seconds, the time constant the level it goes by falls with
constexpr double kTrim = 2;      // dB

// One stage. The springs' samples lie in turn, and what it needs of its own is at least ten before:
// so eight can be worked out at once.
template <int kPast> void along(const float *__restrict in, float *__restrict out, int to) {
  for (int k = kPast; k < to; k++) out[k] = kBends * (in[k] - out[k - kPast]) + in[k - kPast];
}

}  // namespace

template <size_t kSprings> Springs<kSprings>::Springs() : Tank({}), soft_({{Band::highCut, kTop}}), top_({{Band::highCut, kTop}, {Band::highCut, kTop}, {Band::highCut, kTop}}) {
  for (size_t k = 0; k < kSprings; k++) {
    samples_[k] = static_cast<int>(kMs[k] * kRate / 1000);
    back_[k].size(samples_[k]);
  }
  reach_ = (kMostPre + .3) * kRate;
}

template <size_t kSprings> void Springs<kSprings>::plan(bool moved) {
  left_ = leftTo_;
  opens_ = opensTo_;
  loud_ = loudTo_;
  if (const double wanted = amount_; std::abs(wanted - dwell_) > 1e-6) {
    dwell_ = started_ ? dwell_ + (wanted - dwell_) * .05 : wanted;
    if (std::abs(wanted - dwell_) < 1e-3) dwell_ = wanted;
    much_ = kLeast * std::pow(kMost / kLeast, dwell_);
    double energy = 0;  // of a tone half as loud as the loudest, driven
    for (int k = 0; k < 16; k++) energy += std::pow(std::tanh(much_ / 2 * std::sin(std::numbers::pi * (k + .5) / 16)), 2) / 2;
    evens_ = 1 / std::sqrt(energy);
  }
  if (moved) {
    double loud = 0;
    for (size_t k = 0; k < kSprings; k++) {
      // the stages' own delay, for low notes
      const Loss its = lossOver(samples_[k] + kStages * kApart * (1 - kBends) / (1 + kBends));
      leftTo_[k] = -its.left;
      opensTo_[k] = its.opens;
      loud += kEach[k] * kEach[k] / (1 - its.left * its.left);
    }
    loudTo_ = static_cast<float>(fromDb(kTrim) / std::sqrt(loud));
  }
  if (!started_) {
    left_ = leftTo_;
    opens_ = opensTo_;
    loud_ = loudTo_;
  }
  loudBy_ = (loudTo_ - loud_) / kStep;
  for (size_t k = 0; k < kSprings; k++) {
    leftBy_[k] = (leftTo_[k] - left_[k]) / kStep;
    opensBy_[k] = (opensTo_[k] - opens_[k]) / kStep;
  }
}

// Harder in, and the springs' driver gives way: from clean to splashing.
template <size_t kSprings> void Springs<kSprings>::drive(double *x, int n) {
  static const double falls = std::exp(-1 / (kFalls * kRate));
  for (int j = 0; j < n; j++) {
    level_ = std::max(std::abs(x[j]), level_ * falls);
    if (level_ > 1e-9) x[j] = level_ * evens_ * std::tanh(much_ * x[j] / level_);
  }
}

template <size_t kSprings> void Springs<kSprings>::step(const float *late, float *out, int n) {
  double x[kStep];
  std::copy_n(late, n, x);
  soft_.process(x, n);
  drive(x, n);
  top_.process(x, n);
  constexpr int kMany = static_cast<int>(kSprings);
  float ways[2][static_cast<size_t>(kPast + kMany * kStep)], one[kStep];
  float *in = ways[0], *to = ways[1];
  for (size_t k = 0; k < kSprings; k++) {
    back_[k].read(one, samples_[k], n);  // each is as long as it is before anything's heard
    for (int j = 0; j < n; j++) in[kPast + kMany * j + static_cast<int>(k)] = one[j];
  }
  const int all = kMany * n;
  for (size_t stage = 0; stage < kStages; stage++) {
    std::copy_n(held_[stage].data(), kPast, in);
    std::copy_n(held_[stage + 1].data(), kPast, to);  // not yet this run's
    along<kPast>(in, to, kPast + all);
    std::copy_n(in + all, kPast, held_[stage].data());
    std::swap(in, to);
  }
  std::copy_n(in + all, kPast, held_[kStages].data());
  for (int j = 0; j < n; j++) {
    loud_ += loudBy_;
    out[j] = 0;
    for (int k = 0; k < kMany; k++) out[j] += loud_ * kEach[k] * in[kPast + kMany * j + k];
  }
  for (size_t k = 0; k < kSprings; k++) {
    for (int j = 0; j < n; j++) {
      left_[k] += leftBy_[k];
      opens_[k] += opensBy_[k];
      dark_[k] += opens_[k] * (left_[k] * in[kPast + kMany * j + static_cast<int>(k)] - dark_[k]);
      one[j] = static_cast<float>(x[j]) + dark_[k];
    }
    back_[k].write(one, n);
    heard(one, n);
  }
}

template <size_t kSprings> void Springs<kSprings>::forget() {
  soft_.clear();
  level_ = 0;
  top_.clear();
  for (Past &each : back_) each.clear();
  held_ = {};
  dark_ = {};
}

template class Springs<2>;
template class Springs<3>;
template class Springs<5>;

}  // namespace player
