#include "gate.h"

#include <algorithm>
#include <cmath>
#include <numbers>

namespace player {
namespace {

// To tune by ear, all of these with a new one's controls.
constexpr double kOpens = .001;  // seconds from closed to open
constexpr double kApart = 5;  // dB it opens above where it closes
constexpr double kAbove = 3;  // dB Listen puts the threshold above the loudest it heard
constexpr double kHold = .025;  // seconds a peak counts for: longer than a low B's cycle
constexpr double kLets = .02;  // seconds, the time constant it falls with after that
constexpr double kSilence = 90;  // dB down, where it goes to nothing
constexpr double kLowest = 20;  // Hz it hears from
// seconds; `kSkips`: of them, for the mouse's click to die
constexpr double kLearns = 2, kSkips = .2;

constexpr double kLeast = -100;  // dB, the lowest threshold
constexpr int kLearn = static_cast<int>(kLearns * kRate), kSkip = static_cast<int>(kSkips * kRate);

double voltsAt(double db) { return fromDb(db) * fullScaleVolts(kDefaultDbu); }

Control knob(const char *ref, const char *name, const char *unit, double low, double high,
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

}  // namespace

std::vector<Control> Gate::controls() {
  Control mode;
  mode.ref = "classic";
  mode.name = "Classic";
  mode.kind = "toggle";
  mode.positions = {"Off", "On"};
  return {mode, knob("threshold", "Threshold", "dB", kLeast, 0, -68),
          knob("decay", "Decay", "s", .01, 2, .2),
          knob("classic threshold", "Threshold", "dB", kLeast, 0, -45),
          knob("classic decay", "Decay", "s", .01, 2, .2)};
}

Gate::Gate(const std::vector<Control> &controls) {
  for (size_t k = 0; k < controls.size(); k++) set(k, controls[k].at);
}

void Gate::set(size_t control, double place) {
  if (control == classic) {
    if (classic_.exchange(place > .5) != (place > .5)) forget();  // it was the other way's
  } else if (control < kControls) {
    Way &its = ways_[control >= classicThreshold ? 1 : 0];
    if (control == threshold || control == classicThreshold)
      its.closes = voltsAt(place);
    else
      its.falls = fromDb(-kSilence / (place * kRate));
  }
}

double Gate::loudest(const double *x, int n) {
  static const double share = 2 * std::numbers::pi * kLowest / kRate;
  double out = 0;
  for (int j = 0; j < n; j++) {
    slow_ += (x[j] - slow_) * share / n;
    out = std::max(out, std::abs(x[j] - slow_));
  }
  return out;
}

void Gate::listen() {
  int so = listened_;
  if (so < 0 || so >= kLearn) return;
  if (so == 0)
    most_ = 0;
  else if (so >= kSkip)
    most_ = std::max(most_.load(), level_);
  listened_.compare_exchange_strong(so, so + 1);  // unless it was told to forget, or to begin again
}

void Gate::turn(double falls) {
  if (!open_) {
    rise_ = 0;
    gain_ *= falls;
    if (gain_ < fromDb(-kSilence)) gain_ = 0;
  } else if (gain_ < 1) {
    if (rise_ <= 0) from_ = gain_;
    rise_ = std::min(1.0, rise_ + 1 / (kOpens * kRate));
    gain_ = rise_ < 1 ? from_ + (1 - from_) * (.5 - .5 * std::cos(std::numbers::pi * rise_)) : 1;
  }
}

void Gate::weigh(const double *guitar, const double *x, int n, int times) {
  static const double lets = std::exp(-1 / (kLets * kRate)), apart = fromDb(kApart);
  const bool own = classic_;
  const Way &way = ways_[own ? 1 : 0];
  const double closes = way.closes, falls = way.falls;
  gains_[0] = gain_;
  for (int j = 0; j < n; j++) {
    const double now = own ? loudest(x + j * times, times) : loudest(guitar + j, 1);
    if (now >= level_) {
      level_ = now;
      held_ = static_cast<int>(kHold * kRate);
    } else if (held_ > 0) {
      held_--;
    } else {
      level_ = std::max(now, level_ * lets);
    }
    if (level_ >= closes * apart)
      open_ = true;
    else if (level_ < closes)
      open_ = false;
    turn(falls);
    gains_[static_cast<size_t>(j) + 1] = gain_;
    listen();
  }
  shown_ = open_;
}

void Gate::apply(double *x, int n, int times) {
  for (int j = 0; j < n; j++) {
    const double from = gains_[static_cast<size_t>(j)], to = gains_[static_cast<size_t>(j) + 1];
    for (int k = 1; k <= times; k++)
      x[j * times + k - 1] *= k < times ? from + (to - from) * k / times : to;
  }
}

double Gate::learning() const {
  const int so = listened_;
  return so < 0 ? -1 : static_cast<double>(so) / kLearn;
}

std::optional<Listener::Found> Gate::learned() {
  if (listened_ < kLearn) return {};
  forget();
  const double db =
      20 * std::log10(std::max(most_.load(), 1e-9) / fullScaleVolts(kDefaultDbu)) + kAbove;
  return Found{classic_ ? classicThreshold : threshold,
               std::clamp(std::round(10 * db) / 10, kLeast, 0.0)};
}

}  // namespace player
