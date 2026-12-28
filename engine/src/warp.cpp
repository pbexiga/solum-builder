#include "warp.h"

#include <algorithm>
#include <cmath>
#include <numeric>

namespace solum {
namespace {

constexpr int kFiner = 16;
constexpr int kGrid = 512;  // points round the circle the response is laid out on
constexpr double kLowest = 20, kHighest = 21000, kTreble = 2000;
constexpr double kLetGo = .5;     // the strain at which half the filter is left
constexpr double kRelease = .01;  // seconds it takes to come back
constexpr double kSilent = 1e-12;  // a probe that hears less than this has nothing to put back

// Where the two are compared: evenly by octave, and evenly by hertz in the treble.
std::vector<double> comparison_points() {
  std::vector<double> points;
  for (int j = 0; j < 48; j++) points.push_back(kLowest * std::pow(kHighest / kLowest, j / 47.));
  for (int j = 0; j < 24; j++) points.push_back(kTreble + (kHighest - kTreble) * j / 23.);
  std::sort(points.begin(), points.end());
  return points;
}

double interpolated(const std::vector<double> &x, const std::vector<double> &y, double at) {
  const auto above = std::upper_bound(x.begin(), x.end(), at);
  if (above == x.begin()) return y.front();
  if (above == x.end()) return y.back();
  const std::size_t j = (std::size_t)(above - x.begin());
  return y[j - 1] + (at - x[j - 1]) / (x[j] - x[j - 1]) * (y[j] - y[j - 1]);
}

// The minimum-phase filter whose gain's logarithm is `log_gain` at 0, 1, ... kGrid / 2 parts of
// the circle, by its cepstrum.
void minimum_phase(const std::vector<double> &log_gain, double *taps) {
  double cepstrum[kWarpTaps];
  for (int n = 0; n < kWarpTaps; n++) {
    double sum = 0;
    for (int k = 0; k < kGrid; k++)
      sum += log_gain[std::min(k, kGrid - k)] * std::cos(2 * M_PI * ((n * k) % kGrid) / kGrid);
    cepstrum[n] = sum / kGrid * (n == 0 ? 1 : 2);
  }
  taps[0] = std::exp(cepstrum[0]);
  for (int n = 1; n < kWarpTaps; n++) {
    double sum = 0;
    for (int k = 1; k <= n; k++) sum += k * cepstrum[k] * taps[n - k];
    taps[n] = sum / n;
  }
}

}  // namespace

WarpDesigner::WarpDesigner(const Circuit &circuit, double rate, const Care &care)
    : rate_(rate),
      treble_(std::min(care.treble, kHighest)),
      probes_((int)circuit.probes.size()),
      coarse_(circuit, rate), fine_(circuit, rate * kFiner) {}

bool WarpDesigner::set_knobs(const double *ohms) {
  if (!coarse_.set_knobs(ohms)) return false;
  fine_.set_knobs(ohms);
  rested_ = false;
  return true;
}

void WarpDesigner::rest() {
  const bool coarse = coarse_.rest(), fine = fine_.rest();
  found_ = coarse && fine;
  rested_ = true;
}

bool WarpDesigner::design(int probe, double *taps) {
  if (probe < 0 || probe >= probes_) return false;
  if (!rested_) rest();
  if (!found_) {  // the two may be at different points: no telling what one lacks of the other
    std::fill_n(taps, kWarpTaps, 0.);
    taps[0] = 1;
    return true;
  }
  coarse_.set_probes(&probe, 1);
  fine_.set_probes(&probe, 1);
  const std::vector<double> hertz = comparison_points();
  std::vector<double> ratio(hertz.size()), log_gain(kGrid / 2 + 1);
  for (std::size_t j = 0; j < hertz.size(); j++) {
    const double here = std::abs(coarse_.transfer(0, hertz[j]));
    const double meant = std::abs(fine_.transfer(0, hertz[j]));
    ratio[j] = here > kSilent && meant > kSilent ? std::log(meant / here) : 0;
  }
  for (int k = 0; k <= kGrid / 2; k++)
    log_gain[k] = interpolated(hertz, ratio, std::clamp(k * rate_ / kGrid, kLowest, treble_));
  minimum_phase(log_gain, taps);
  return true;
}

WarpFilter::WarpFilter(double rate)
    : now_(kWarpTaps, 0.), past_(2 * kWarpTaps, 0.), release_(1 / (kRelease * rate)) {
  now_[0] = 1;  // until it's set, what comes in goes out
  next_ = now_;
}

void WarpFilter::set(const double *taps) {
  std::copy_n(taps, kWarpTaps, next_.begin());
  changed_ = true;
}

void WarpFilter::fill(double value) {
  std::fill(past_.begin(), past_.end(), value);
  held_ = 0;
  now_ = next_;  // nothing to fade from
  changed_ = false;
}

double WarpFilter::rest_gain() const { return std::accumulate(next_.begin(), next_.end(), 0.); }

void WarpFilter::process(double *volts, const double *strain, int n, int stride) {
  for (int j = 0; j < n; j++, volts += stride) {
    at_ = (at_ + kWarpTaps - 1) % kWarpTaps;
    past_[at_] = past_[at_ + kWarpTaps] = *volts;
    const double *past = &past_[at_];
    double sum = 0, target = 0;
    for (int k = 0; k < kWarpTaps; k++) sum += now_[k] * past[k];
    if (changed_) {
      for (int k = 0; k < kWarpTaps; k++) target += next_[k] * past[k];
      sum += (target - sum) * (j + 1) / n;
    }
    held_ = std::max(strain[j], held_ * (1 - release_));
    const double over = held_ / kLetGo;
    *volts += (sum - *volts) / (1 + over * over);
  }
  if (changed_) now_ = next_;
  changed_ = false;
}

std::complex<double> WarpFilter::transfer(double hertz, double rate) const {
  std::complex<double> sum = 0;
  for (int k = 0; k < kWarpTaps; k++)
    sum += next_[k] * std::polar(1., -2 * M_PI * hertz / rate * k);
  return sum;
}

}  // namespace solum
