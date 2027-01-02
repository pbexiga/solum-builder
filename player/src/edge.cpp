#include "edge.h"

#include <algorithm>
#include <cmath>
#include <iterator>
#include <numbers>
#include <numeric>

namespace player {
namespace {

using Complex = std::complex<double>;

// The filter: an elliptic one of the 11th order, 0.01 dB of ripple, 96 dB down, its edge at 1
// rad/s, as a sum of responses that die away. Each pole and its weight, from SciPy:
//   z, p, k = scipy.signal.ellipap(11, 0.01, 96)
//   weight of q in p = k * prod(q - z) / prod(q - o for the other o in p)
struct Pole {
  Complex at, weight;
};
constexpr double kEdgeHertz = 20000;
const Pole kPole[] = {
    {{-0.447357311302047, 0}, {1.02751516331124, 0}},
    {{-0.3978888864448, 0.396319141596025}, {-0.755062905277388, -0.485359974343929}},
    {{-0.287211554540366, 0.698201597568737}, {0.214944162025606, 0.570417547085504}},
    {{-0.176010338264484, 0.885566325029726}, {0.122913270059713, -0.305260544146365}},
    {{-0.0906197135625623, 0.985884693990088}, {-0.127191819927273, 0.0459692328656306}},
    {{-0.0275223593968733, 1.02841912684369}, {0.0307280511115182, 0.0167455917691799}},
};
constexpr double kTurn = 2 * std::numbers::pi * kEdgeHertz;

double mirrored(const Pole &its) { return its.at.imag() > 0 ? 2 : 1; }  // it stands for two

}  // namespace

Converter::Converter(int from, int to)
    : in_(to / std::gcd(from, to)), out_(from / std::gcd(from, to)), since_(in_) {
  static_assert(std::size(kPole) == kPoles);
  weights_.resize(static_cast<size_t>(in_));
  for (size_t k = 0; k < kPoles; k++) {
    const Complex at = kTurn * kPole[k].at,
                  weight = mirrored(kPole[k]) * kTurn / from * kPole[k].weight;
    falls_[k] = std::exp(at / static_cast<double>(from));
    for (size_t step = 0; step < weights_.size(); step++)
      weights_[step][k] =
          weight * std::exp(at * (static_cast<double>(step) / (static_cast<double>(from) * in_)));
    half_ += weight.real() / 2;
  }
}

double Converter::delay() {
  static const double seconds = [] {
    double sum = 0;
    for (const Pole &each : kPole)
      sum += mirrored(each) * (each.weight / (each.at * each.at)).real();
    return sum / kTurn;
  }();
  return seconds;
}

void Converter::put(double x) {
  for (size_t k = 0; k < kPoles; k++) state_[k] = state_[k] * falls_[k] + x;
  last_ = x;
  since_ -= in_;
}

double Converter::take() {
  const Row &weights = weights_[static_cast<size_t>(since_)];
  // the filter jumps up at that moment, and half of a jump counts
  double y = since_ == 0 ? -half_ * last_ : 0;
  for (size_t k = 0; k < kPoles; k++)
    y += weights[k].real() * state_[k].real() - weights[k].imag() * state_[k].imag();
  since_ += out_;
  return y;
}

void Edge::prepare(double rate, int most) {
  ins_.clear();
  outs_.clear();
  const int card = static_cast<int>(std::lround(rate)), ours = static_cast<int>(kRate);
  if (card == ours) return;
  ins_.emplace_back(card, ours);
  outs_.emplace_back(ours, card);
  guitar_.assign(static_cast<size_t>(std::ceil(most * kRate / card)) + 1, 0.0f);
  sound_ = guitar_;
}

int Edge::process(const float *in, float *out, int n, Team *team, int threads) {
  if (ins_.empty()) {
    chain_.process(in, out, n, team, threads);
    return n;
  }
  const juce::ScopedNoDenormals fast;
  Converter &way = ins_.front(), &back = outs_.front();
  // what's of a moment up to the last sample's, and no more: then all of it is used up on the way
  // back
  size_t made = 0;
  for (int j = 0; j < n; j++) {
    while (!way.wants()) guitar_[made++] = static_cast<float>(way.take());
    way.put(in[j]);
    if (way.exact()) guitar_[made++] = static_cast<float>(way.take());
  }
  if (made > 0)
    chain_.process(guitar_.data(), sound_.data(), static_cast<int>(made), team, threads);
  size_t used = 0;
  for (int j = 0; j < n; j++) {
    while (back.wants() && used < made) back.put(sound_[used++]);
    out[j] = static_cast<float>(std::clamp(back.take(), -1.0, 1.0));
  }
  return static_cast<int>(made);
}

}  // namespace player
