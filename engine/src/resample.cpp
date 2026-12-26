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

}  // namespace

HalfBand::HalfBand(double rate) {
  // Kaiser's window: its length for this drop over the room between 20 kHz and its image
  const double room = (rate - 2 * kTopOfHearing) / (2 * rate);
  const double length = (kDecibelsDown - 7.95) / (14.36 * room);
  const int k = std::max((int)std::ceil((length - 3) / 4), 0);
  latency_ = 2 * k + 1;
  const double beta = .1102 * (kDecibelsDown - 8.7), widest = latency_ + 1;
  for (int j = -latency_; j <= latency_; j += 2) {
    const double x = j / widest, window = bessel_i0(beta * std::sqrt(1 - x * x)) / bessel_i0(beta);
    taps_.push_back(std::sin(M_PI * j / 2) / (M_PI * j) * window);
  }
  const double sum = std::accumulate(taps_.begin(), taps_.end(), 0.);
  for (double &t : taps_) t *= .5 / sum;
}

Upsampler::Upsampler(const HalfBand &filter) : past_(2 * filter.taps().size(), 0.) {
  for (double t : filter.taps()) taps_.push_back(2 * t);  // half the samples in are zeros
}

void Upsampler::fill(double value) { std::fill(past_.begin(), past_.end(), value); }

void Upsampler::process(const double *in, double *out, int n) {
  const int size = (int)taps_.size(), middle = size / 2 - 1;
  for (int j = 0; j < n; j++) {
    at_ = (at_ + size - 1) % size;
    const double *past = push(past_, at_, in[j]);
    *out++ = dot(taps_.data(), past, taps_.size());
    *out++ = past[middle];
  }
}

Downsampler::Downsampler(const HalfBand &filter)
    : taps_(filter.taps()), even_(2 * taps_.size(), 0.), odd_(2 * taps_.size(), 0.) {}

void Downsampler::fill(double value) {
  std::fill(even_.begin(), even_.end(), value);
  std::fill(odd_.begin(), odd_.end(), value);
}

void Downsampler::process(const double *in, double *out, int n, int stride) {
  const int size = (int)taps_.size(), middle = size / 2 - 1;
  for (int j = 0; j < n; j++, in += 2, out += stride) {
    at_ = (at_ + size - 1) % size;
    // the middle tap falls on an odd sample; the newest of those comes after this even one
    const double centre = odd_[(at_ + 1) % size + middle];
    const double *even = push(even_, at_, in[0]);
    push(odd_, at_, in[1]);
    *out = dot(taps_.data(), even, taps_.size()) + .5 * centre;
  }
}

}  // namespace solum
