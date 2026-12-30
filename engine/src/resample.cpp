#include "resample.h"

#include <algorithm>
#include <cmath>
#include <numeric>

namespace solum {
namespace {

constexpr double kDecibelsDown = 80;

double bessel_i0(double x) {
  double sum = 1, term = 1;
  for (int k = 1; term > 1e-17 * sum; k++) sum += term *= (x / (2 * k)) * (x / (2 * k));
  return sum;
}

// A delay line written twice over, so the last `size` values are always side by side.
double *push(std::vector<double> &line, int at, double value) {
  const std::size_t size = line.size() / 2;
  line[at] = line[at + size] = value;
  return &line[at];
}

double dot(const double *a, const double *b, std::size_t n) {
  double sum[4] = {0, 0, 0, 0};
  std::size_t k = 0;
  for (; k + 4 <= n; k += 4)
    for (int q = 0; q < 4; q++) sum[q] += a[k + q] * b[k + q];
  for (; k < n; k++) sum[0] += a[k] * b[k];
  return sum[0] + sum[1] + sum[2] + sum[3];
}

// The filter as loud at every frequency as `taps` (symmetric, an odd number of them) that delays
// each the least: its zeros outside the unit circle moved inside. By way of the cepstrum, from
// plain sums, as there are few taps.
std::vector<double> least_delay(const std::vector<double> &taps) {
  constexpr int kPoints = 2048;       // twice as many change no tap by 1e-6
  constexpr double kQuietest = 1e-6;  // where the curve touches zero its logarithm must not
  const int size = (int)taps.size(), middle = size / 2;
  std::vector<double> cepstrum(size, 0.), waves(size, 1.), out(size, 0.);
  for (int p = 0; p < kPoints; p++) {
    const double turn = (p + .5) * M_PI / kPoints;
    double loud = taps[middle];
    const double once = std::cos(turn);
    for (int k = 1; k < size; k++) {
      waves[k] = k == 1 ? once : 2 * once * waves[k - 1] - waves[k - 2];
      if (k <= middle) loud += 2 * taps[middle + k] * waves[k];
    }
    const double log = std::log(std::max(std::fabs(loud), kQuietest)) / kPoints;
    for (int k = 0; k < size; k++) cepstrum[k] += log * waves[k];
  }
  // the exponential of a power series, a term at a time
  out[0] = std::exp(cepstrum[0]);
  for (int n = 1; n < size; n++) {
    for (int k = 1; k <= n; k++) out[n] += 2 * k * cepstrum[k] * out[n - k];
    out[n] /= n;
  }
  return out;
}

// Up and back down through `taps`, for a low note, in samples of the lower rate.
double low_delay(const std::vector<double> &taps) {
  double sum = 0, late = 0;
  for (std::size_t k = 0; k < taps.size(); k++) sum += taps[k], late += (double)k * taps[k];
  return late / sum;
}

std::vector<double> doubled(std::vector<double> taps) {
  for (double &t : taps) t *= 2;
  return taps;
}

}  // namespace

HalfBand::HalfBand(double rate, bool prompt) {
  // Kaiser's window: its length for this drop over the room between 20 kHz and its image
  const double room = (rate - 2 * kTopOfHearing) / (2 * rate);
  const double length = (kDecibelsDown - 7.95) / (14.36 * room);
  const int k = std::max((int)std::ceil((length - 3) / 4), 0);
  latency_ = 2 * k + 1;
  const double beta = .1102 * (kDecibelsDown - 8.7), widest = latency_ + 1;
  for (int j = -latency_; j <= latency_; j += 2) {
    const double x = j / widest, window = bessel_i0(beta * std::sqrt(1 - x * x)) / bessel_i0(beta);
    even_.push_back(std::sin(M_PI * j / 2) / (M_PI * j) * window);
  }
  const double sum = std::accumulate(even_.begin(), even_.end(), 0.);
  for (double &t : even_) t *= .5 / sum;
  if (!prompt) return;
  std::vector<double> all(2 * latency_ + 1, 0.);
  for (std::size_t k = 0; k < even_.size(); k++) all[2 * k] = even_[k];
  all[latency_] = .5;
  all = least_delay(all);
  latency_ = (int)std::lround(low_delay(all));
  odd_.assign(even_.size(), 0.);  // one more than there are
  for (std::size_t k = 0; k < all.size(); k++) (k % 2 ? odd_ : even_)[k / 2] = all[k];
}

Upsampler::Upsampler(const HalfBand &filter)  // half the samples in are zeros
    : even_taps_(doubled(filter.even())),
      odd_taps_(doubled(filter.odd())),
      past_(2 * even_taps_.size(), 0.) {}

void Upsampler::fill(double value) { std::fill(past_.begin(), past_.end(), value); }

void Upsampler::process(const double *in, double *out, int n) {
  const int size = (int)even_taps_.size(), middle = size / 2 - 1;
  for (int j = 0; j < n; j++) {
    at_ = (at_ + size - 1) % size;
    const double *past = push(past_, at_, in[j]);
    *out++ = dot(even_taps_.data(), past, size);
    *out++ = odd_taps_.empty() ? past[middle] : dot(odd_taps_.data(), past, size);
  }
}

Downsampler::Downsampler(const HalfBand &filter)
    : even_taps_(filter.even()),
      odd_taps_(filter.odd()),
      even_(2 * even_taps_.size(), 0.),
      odd_(even_) {}

void Downsampler::fill(double value) {
  std::fill(even_.begin(), even_.end(), value);
  std::fill(odd_.begin(), odd_.end(), value);
}

void Downsampler::process(const double *in, double *out, int n, int stride) {
  const int size = (int)even_taps_.size(), middle = size / 2 - 1;
  for (int j = 0; j < n; j++, in += 2, out += stride) {
    // the odd taps fall on odd samples; the newest of those comes after this even one
    const double *odd = &odd_[at_];
    const double odds = odd_taps_.empty() ? .5 * odd[middle] : dot(odd_taps_.data(), odd, size);
    at_ = (at_ + size - 1) % size;
    const double *even = push(even_, at_, in[0]);
    push(odd_, at_, in[1]);
    *out = dot(even_taps_.data(), even, size) + odds;
  }
}

}  // namespace solum
