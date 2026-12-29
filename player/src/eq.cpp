#include "eq.h"

#include <algorithm>
#include <cmath>
#include <complex>
#include <numbers>

namespace player {
namespace {

constexpr double kBandWidth = 0.7;               // the bands' Q: about two octaves
constexpr double kCutWidth = std::numbers::sqrt2 / 2;  // Butterworth, 12 dB an octave
constexpr double kGentlest = 20, kHighest = 20000;     // Hz: a cut there is off
constexpr int kTurnEvery = 16;                   // samples between a gliding control's steps
constexpr double kThere = 1e-4;                  // of a decibel, or of an octave

Control control(const char *ref, const char *name, const char *unit, double low, double high,
                double at) {
  Control out;
  out.ref = ref;
  out.name = name;
  out.unit = unit;
  out.low = low;
  out.high = high;
  out.at = out.usual = at;
  return out;
}

bool inHertz(size_t k) { return k != Eq::lowDb && k != Eq::midDb && k != Eq::highDb; }

// Where a frequency glides is its octave.
double along(size_t k, double place) { return inHertz(k) ? std::log2(place) : place; }

}  // namespace

std::vector<Control> Eq::controls() {
  return {control("low cut", "Low cut", "Hz", kGentlest, 1000, kGentlest),
          control("low hz", "Low", "Hz", 40, 1000, 200),
          control("low db", "Low", "dB", -12, 12, 0),
          control("mid hz", "Mid", "Hz", 100, 8000, 750),
          control("mid db", "Mid", "dB", -12, 12, 0),
          control("high hz", "High", "Hz", 500, 15000, 3200),
          control("high db", "High", "dB", -12, 12, 0),
          control("high cut", "High cut", "Hz", 1000, kHighest, kHighest)};
}

Eq::Eq(const std::vector<Control> &controls) {
  for (size_t k = 0; k < kControls; k++) set(k, controls.at(k).at);
}

void Eq::set(size_t control, double place) { wanted_.at(control) = along(control, place); }

void Eq::shape(const Places &at, Sections &sections) {
  const auto place = [&](size_t s, double octave, double k) {
    const double g = std::tan(std::numbers::pi * std::exp2(octave) / kRate);
    sections[s].a1 = 1 / (1 + g * (g + k));
    sections[s].a2 = g * sections[s].a1;
    sections[s].a3 = g * sections[s].a2;
  };
  // a cut comes in over its first tenth of an octave, so it has no step where it's switched off
  constexpr double kIn = 0.1;
  const double low = std::clamp((at[lowCut] - std::log2(kGentlest)) / kIn, 0.0, 1.0);
  const double high = std::clamp((std::log2(kHighest) - at[highCut]) / kIn, 0.0, 1.0);
  place(0, at[lowCut], 1 / kCutWidth);
  sections[0].dry = 1;
  sections[0].band = -low / kCutWidth;
  sections[0].low = -low;
  place(4, at[highCut], 1 / kCutWidth);
  sections[4].dry = 1 - high;
  sections[4].band = 0;
  sections[4].low = high;
  for (const auto &[s, hz, db] : {std::array<size_t, 3>{1, lowHz, lowDb}, {2, midHz, midDb},
                                  {3, highHz, highDb}}) {
    const double a = std::pow(10, at[db] / 40), k = 1 / (kBandWidth * a);
    place(s, at[hz], k);
    sections[s].dry = 1;
    sections[s].band = k * (a * a - 1);
    sections[s].low = 0;
  }
}

double Eq::response(const std::vector<Control> &controls, double hertz) {
  Places at{};
  for (size_t k = 0; k < kControls; k++) at[k] = along(k, controls.at(k).at);
  Sections sections;
  shape(at, sections);
  // each integrator is i tan(pi f / rate) over its section's own g
  const std::complex<double> s(0, std::tan(std::numbers::pi * hertz / kRate));
  double db = 0;
  for (const Section &each : sections) {
    const double g = each.a2 / each.a1, k = (1 / each.a1 - 1) / g - g;
    const std::complex<double> below = s * s + k * g * s + g * g;
    db += 20 * std::log10(std::abs(each.dry + (each.band * g * s + each.low * g * g) / below));
  }
  return db;
}

void Eq::glide(int samples) {
  bool moved = !started_;
  const double share = 1 - std::exp(-samples / (kRate * kFade));
  for (size_t k = 0; k < kControls; k++) {
    const double to = wanted_[k];
    if (juce::exactlyEqual(at_[k], to)) continue;
    at_[k] += (to - at_[k]) * share;
    if (!started_ || std::abs(at_[k] - to) < kThere) at_[k] = to;
    moved = true;
  }
  started_ = true;
  if (moved) shape(at_, sections_);
}

void Eq::process(double *x, int n) {
  for (int done = 0; done < n; done += kTurnEvery) {
    const int part = std::min(kTurnEvery, n - done);
    glide(part);
    for (Section &section : sections_)
      for (int j = done; j < done + part; j++) x[j] = section.run(x[j]);
  }
}

}  // namespace player
