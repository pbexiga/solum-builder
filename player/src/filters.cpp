#include "filters.h"

#include <algorithm>
#include <cmath>
#include <complex>
#include <numbers>

namespace player {
namespace {

constexpr int kTurnEvery = 4;  // samples between a gliding band's steps
constexpr double kThere = 1e-4;  // of a decibel, or of an octave

Control cut(const char *ref, const char *name, double low, double high, double off) {
  Control out;
  out.ref = ref;
  out.name = name;
  out.unit = "Hz";
  out.low = low;
  out.high = high;
  out.at = out.usual = off;
  return out;
}

// in octaves
double offOf(Band::Shape cut) { return std::log2(cut == Band::lowCut ? kLowCutOff : kHighCutOff); }

}  // namespace

Control lowCutControl() { return cut("low cut", "Low cut", kLowCutOff, 500, kLowCutOff); }
Control highCutControl() { return cut("high cut", "High cut", 2000, kHighCutOff, kHighCutOff); }

Filters::Each::Each(const Band &band)
    : shape(band.shape), width(band.width), toOctave(std::log2(band.hertz)), toDb(band.db) {}

Filters::Filters(const std::vector<Band> &bands) : bands_(bands.begin(), bands.end()) {}

void Filters::setHertz(size_t band, double hertz) { bands_.at(band).toOctave = std::log2(hertz); }
void Filters::setDb(size_t band, double db) { bands_.at(band).toDb = db; }

void Filters::Section::shape(Band::Shape shape, double octave, double db, double width,
                             double now) {
  constexpr double kCut = std::numbers::sqrt2;  // Butterworth's, 1 / Q
  // a cut comes in over its first tenth of an octave, so it has no step where it's switched off
  constexpr double kIn = 0.1;
  double k = kCut;
  if (shape == Band::lowCut) {
    const double in = std::clamp((octave - std::log2(kLowCutOff)) / kIn, 0.0, 1.0);
    dry = 1;
    band = -in * kCut;
    low = -in;
  } else if (shape == Band::highCut) {
    const double in = std::clamp((std::log2(kHighCutOff) - octave) / kIn, 0.0, 1.0);
    dry = 1 - in;
    band = 0;
    low = in;
  } else {
    const double a = std::pow(10, db / 40);
    k = 1 / (width * a);
    dry = 1;
    band = k * (a * a - 1);
    low = 0;
  }
  const double g = std::tan(std::numbers::pi * std::exp2(octave) / kRate);
  a1 = 1 / (1 + g * (g + k));
  a2 = g * a1;
  a3 = g * a2;
  const bool was = idle;
  idle = juce::exactlyEqual(band, 0.0) && juce::exactlyEqual(low, 0.0);
  if (was && !idle) {
    one = 0;
    two = shape == Band::highCut ? now : 0;  // what it adds goes on from the sound without it
  }
}

double Filters::response(const std::vector<Band> &bands, double hertz) {
  // each integrator is i tan(pi f / rate) over its section's own g
  const std::complex<double> s(0, std::tan(std::numbers::pi * hertz / kRate));
  double db = 0;
  for (const Band &band : bands) {
    Section its;
    its.shape(band.shape, std::log2(band.hertz), band.db, band.width);
    const double g = its.a2 / its.a1, k = (1 / its.a1 - 1) / g - g;
    const std::complex<double> below = s * s + k * g * s + g * g;
    db += 20 * std::log10(std::abs(its.dry + (its.band * g * s + its.low * g * g) / below));
  }
  return db;
}

void Filters::glide(Each &each, double now, int samples) {
  const double share = 1 - std::exp(-samples / (kRate * kFade));
  const auto towards = [&](double &at, double to) {
    if (juce::exactlyEqual(at, to)) return false;
    at += (to - at) * share;
    if (!started_ || std::abs(at - to) < kThere) at = to;
    return true;
  };
  const bool hertz = towards(each.octave, flat_ && each.shape != Band::bell ? offOf(each.shape)
                                                                            : each.toOctave.load()),
             db = towards(each.db, flat_ ? 0.0 : each.toDb.load());
  if (hertz || db || !started_)
    each.section.shape(each.shape, each.octave, each.db, each.width, now);
}

void Filters::clear() {
  for (Each &each : bands_) each.section.one = each.section.two = 0;
}

// Whether the band isn't where it's going yet.
bool Filters::moves(const Each &each) const {
  const bool flat = flat_;
  const double octave = flat && each.shape != Band::bell ? offOf(each.shape) : each.toOctave.load();
  return !juce::exactlyEqual(each.octave, octave) ||
         !juce::exactlyEqual(each.db, flat ? 0.0 : each.toDb.load());
}

void Filters::process(double *x, int n) {
  for (Each &each : bands_) {
    const bool moving = !started_ || moves(each);
    const int step = moving ? kTurnEvery : n;
    for (int done = 0; done < n; done += step) {
      const int part = std::min(step, n - done);
      if (moving) glide(each, x[done], part);
      if (each.section.idle) continue;
      Section its = each.section;  // its own, so that the compiler can keep it in registers
      for (int j = done; j < done + part; j++) x[j] = its.run(x[j]);
      each.section = its;
    }
  }
  if (n > 0) started_ = true;
}

}  // namespace player
