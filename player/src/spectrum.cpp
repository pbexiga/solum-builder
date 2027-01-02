#include "spectrum.h"

#include <algorithm>
#include <cmath>

namespace player {

namespace {
constexpr float kNothing = -120;  // dB
}

Spectrum::Size::Size(int times)
    : fft(kOrder + times - 1), window(static_cast<size_t>(fft.getSize())), x(2 * window.size()) {
  const int n = fft.getSize();
  for (int j = 0; j < n; j++)  // Hann; a sine comes out as its own peak
    window[static_cast<size_t>(j)] =
        static_cast<float>((1 - std::cos(2 * juce::MathConstants<double>::pi * j / n)) * 2 / n);
  const double bin = kRate * times / n, half = std::pow(2.0, 1 / 24.0);
  for (size_t k = 0; k < kPoints; k++) {
    const double hertz = kLow * std::pow(kHigh / kLow, static_cast<double>(k) / (kPoints - 1));
    from[k] = static_cast<int>(std::ceil(hertz / half / bin));
    to[k] = static_cast<int>(std::floor(hertz * half / bin));
    middle[k] = static_cast<float>(hertz / bin);
  }
}

void Spectrum::clear() {
  now_.fill(kNothing);
  held_.fill(kNothing);
  stood_.fill(0);
}

void Spectrum::look(const Tape &tape, std::uint64_t end, double passed, double full) {
  const int times = tape.times();
  std::unique_ptr<Size> &made = sizes_[static_cast<size_t>(times - 1)];
  if (made == nullptr) made = std::make_unique<Size>(times);
  Size &its = *made;
  const int n = its.fft.getSize();
  tape.read(end, its.x.data(), n);
  for (size_t j = 0; j < its.window.size(); j++)
    its.x[j] *= its.window[j] / static_cast<float>(full);
  its.fft.performFrequencyOnlyForwardTransform(its.x.data(), true);
  Curve fresh;
  for (size_t k = 0; k < kPoints; k++) {
    float high;
    if (its.to[k] > its.from[k]) {
      high = *std::max_element(its.x.begin() + its.from[k], its.x.begin() + its.to[k] + 1);
    } else {  // between two bins
      const float bin = std::floor(its.middle[k]), part = its.middle[k] - bin;
      const auto j = static_cast<size_t>(bin);
      high = its.x[j] + part * (its.x[j + 1] - its.x[j]);
    }
    fresh[k] = juce::Decibels::gainToDecibels(high, kNothing);
  }
  Curve smooth;  // a point with its neighbours
  const auto point = [&](size_t k, int by) {
    return fresh[static_cast<size_t>(std::clamp(static_cast<int>(k) + by, 0, kPoints - 1))];
  };
  for (size_t k = 0; k < kPoints; k++)
    smooth[k] =
        .4f * fresh[k] + .2f * (point(k, -1) + point(k, 1)) + .1f * (point(k, -2) + point(k, 2));
  fall(smooth, passed);
}

void Spectrum::quiet(double passed) {
  Curve none;
  none.fill(kNothing);
  fall(none, passed);
}

void Spectrum::fall(const Curve &fresh, double passed) {
  const auto falls = static_cast<float>(kFalls * passed),
             sinks = static_cast<float>(kSinks * passed), some = static_cast<float>(passed);
  for (size_t k = 0; k < kPoints; k++) {
    now_[k] = std::max({fresh[k], now_[k] - falls, kNothing});
    stood_[k] += some;
    if (now_[k] >= held_[k]) {
      held_[k] = now_[k];
      stood_[k] = 0;
    } else if (stood_[k] > static_cast<float>(kHolds)) {
      held_[k] = std::max(now_[k], held_[k] - sinks);
    }
  }
}

std::vector<float> Across::heights(const Spectrum::Curve &of, juce::Rectangle<float> area) const {
  const double from = Spectrum::at(low()), to = Spectrum::at(high());
  const int steps = juce::roundToInt(area.getWidth());
  std::vector<float> out;
  for (int k = 0; k <= steps; k++) {
    const double point = std::min(from + (to - from) * k / steps, Spectrum::kPoints - 1.001);
    const auto j = static_cast<size_t>(point);
    const double db = of[j] + (point - static_cast<double>(j)) * (of[j + 1] - of[j]);
    out.push_back(area.getBottom() - area.getHeight() * static_cast<float>(std::clamp(
                                                            (db - Spectrum::kFloor) /
                                                                (Spectrum::kTop - Spectrum::kFloor),
                                                            0.0, 1.0)));
  }
  return out;
}

}  // namespace player
