#include "pitch.h"

#include <algorithm>
#include <cmath>
#include <complex>

namespace player {
namespace {

constexpr double kTurn = 2 * juce::MathConstants<double>::pi;

double apart(double a, double b) { return std::abs(12 * std::log2(a / b)); }  // semitones

}  // namespace

// ---- the ear ----

Ear::Ear()
    : read_(static_cast<size_t>(kLong * kTimes + kTaps - 1)),
      x_(kLong),
      turned_(2 * static_cast<size_t>(fft_.getSize())) {
  constexpr double cut = 1800 / kRate;  // of the rate
  double sum = 0;
  for (int j = 0; j < kTaps; j++) {
    const double t = j - (kTaps - 1) / 2.0;
    const double hann = .5 + .5 * std::cos(kTurn * t / (kTaps + 1));
    const double tap =
        hann * (juce::exactlyEqual(t, 0.0) ? 2 * cut : std::sin(kTurn * cut * t) / (kTurn / 2 * t));
    filter_[static_cast<size_t>(j)] = static_cast<float>(tap);
    sum += tap;
  }
  for (float &tap : filter_) tap /= static_cast<float>(sum);
  for (int j = 0; j < kPart; j++)
    window_[static_cast<size_t>(j)] =
        static_cast<float>(.5 - .5 * std::cos(kTurn * (j + .5) / kPart));
}

Ear::Heard Ear::hear(const Tape &tape, std::uint64_t end) {
  tape.read(end, read_.data(), static_cast<int>(read_.size()));
  double middle = 0, power = 0;
  for (size_t j = 0; j < x_.size(); j++) {
    float y = 0;
    for (size_t k = 0; k < filter_.size(); k++) y += filter_[k] * read_[j * kTimes + k];
    x_[j] = y;
    middle += y;
  }
  middle /= kLong;
  for (float &x : x_) {
    x -= static_cast<float>(middle);
    power += x * x;
  }
  const double about = repeats();
  return {about > 0 ? measured(about) : 0, std::sqrt(power / kLong)};
}

// McLeod's: how alike the sound and itself later are, 1 at most, for each later there is.
double Ear::repeats() {
  constexpr int most = static_cast<int>(kSlow / kLowest) + 1;
  // the sound times itself later, for every later at once: its power at each frequency, turned back
  std::fill(turned_.begin(), turned_.end(), 0.0f);
  std::copy(x_.begin(), x_.end(), turned_.begin());
  fft_.performRealOnlyForwardTransform(turned_.data());
  for (size_t k = 0; k < turned_.size(); k += 2) {
    turned_[k] = turned_[k] * turned_[k] + turned_[k + 1] * turned_[k + 1];
    turned_[k + 1] = 0;
  }
  fft_.performRealOnlyInverseTransform(turned_.data());
  std::array<double, most + 1> alike;
  double power = 0;
  for (const float x : x_) power += 2.0 * x * x;
  for (int late = 0; late <= most; late++) {
    alike[static_cast<size_t>(late)] =
        power > 0 ? 2 * turned_[static_cast<size_t>(late)] / power : 0;
    const double first = x_[static_cast<size_t>(late)],
                 last = x_[static_cast<size_t>(kLong - 1 - late)];
    power -= first * first + last * last;
  }
  // the top of each hill after the first valley
  std::vector<int> tops;
  bool valley = false;
  int top = 0;
  for (int k = 1; k < most; k++) {
    const auto at = static_cast<size_t>(k);
    if (alike[at] <= 0) {
      if (top > 0) tops.push_back(std::exchange(top, 0));
      valley = true;
    } else if (valley && alike[at] >= alike[at - 1] && alike[at] > alike[at + 1] &&
               (top == 0 || alike[at] > alike[static_cast<size_t>(top)])) {
      top = k;
    }
  }
  if (top > 0) tops.push_back(top);
  double best = 0;
  for (const int each : tops) best = std::max(best, alike[static_cast<size_t>(each)]);
  if (best < kClear) return 0;
  for (const int each : tops) {
    const auto at = static_cast<size_t>(each);
    if (alike[at] < kFirst * best) continue;
    const double before = alike[at - 1], after = alike[at + 1];
    const double hertz = kSlow / (each + .5 * (before - after) / (before - 2 * alike[at] + after));
    return hertz <= kHighest ? hertz : 0;
  }
  return 0;
}

// By how far the partial has turned from one stretch of the sound to a later one.
double Ear::measured(double about) const {
  const auto partial = [&](int from) {
    const std::complex<double> step = std::polar(1.0, -kTurn * about / kSlow);
    std::complex<double> turned = std::polar(1.0, -kTurn * about / kSlow * from), sum = 0;
    for (int j = 0; j < kPart; j++) {
      sum += turned * static_cast<double>(window_[static_cast<size_t>(j)] *
                                          x_[static_cast<size_t>(from + j)]);
      turned *= step;
    }
    return sum;
  };
  const std::complex<double> first = partial(0), later = partial(kApart);
  const double hertz = about + std::arg(later * std::conj(first)) / kTurn * kSlow / kApart;
  return hertz > 0 && apart(hertz, about) < .25 ? hertz : about;  // too weak to go by
}

// ---- what's shown ----

void Tuning::hear(const Ear::Heard &heard, double a, double passed) {
  const double hertz = heard.hertz;
  const bool rises = heard.volts > kRises * std::exchange(volts_, heard.volts);
  const bool same = hertz > 0 && !last_.empty() && apart(hertz, last_.back()) < .5;
  if (hertz <= 0 || heard.volts < (same ? kEnds : kBegins)) {
    another_ = 0;
    quiet_ += passed;
    if (quiet_ > kHolds) return clear();
  } else if (rises) {
    return;  // the pick is still in it
  } else if (same) {
    last_.push_back(hertz);
    if (last_.size() > kMiddle) last_.erase(last_.begin());
    another_ = quiet_ = 0;
  } else if (another_ > 0 && apart(hertz, another_) < .5) {  // twice: it's another string
    last_ = {another_, hertz};
    hertz_ = another_ = quiet_ = 0;
  } else {
    another_ = hertz;
  }
  if (last_.empty()) return;
  std::vector<double> sorted = last_;
  std::sort(sorted.begin(), sorted.end());
  const double middle = sorted[sorted.size() / 2];
  const bool fresh = !any();
  hertz_ = fresh ? middle : hertz_ + (middle - hertz_) * (1 - std::exp(-passed / .08));
  const double at = 69 + 12 * std::log2(hertz_ / a);
  // between two notes it stays with one
  if (fresh || std::abs(at - note_) > .55) note_ = juce::roundToInt(at);
  cents_ = 100 * (at - note_);
  in_ = std::abs(cents_) <= (in_ ? kOut : kIn);
}

juce::String Tuning::name() const {
  static const char *const names[] = {"C",  "C#", "D",  "D#", "E",  "F",
                                      "F#", "G",  "G#", "A",  "A#", "B"};
  return juce::String(names[note_ % 12]).replaceCharacter('#', 0x266f);
}

juce::String Tuning::says() const {
  const int cents = juce::roundToInt(std::abs(cents_));
  return in_ ? juce::String("In tune")
             : juce::String(cents) + (cents == 1 ? " cent " : " cents ") +
                   (cents_ < 0 ? "flat" : "sharp");
}

}  // namespace player
