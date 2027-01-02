#include "reverb.h"

#include <algorithm>
#include <cmath>

#include "spring.h"

namespace player {
namespace {

constexpr int kOver = static_cast<int>(.03 * kRate);  // samples from one type to another
constexpr double kLow = 100;  // Hz: under it nothing's added, or it's mud
constexpr double kLift = 2500, kWide = .5, kMostLift = 9;  // the wash's Tone: Hz, Q, dB each way
constexpr double kWashTone = 3500;  // Hz: where its treble dies in half the time, whatever Tone is

// Each one's name and where its own knobs start, to tune by ear with what makes its sound, below.
constexpr struct {
  const char *ref, *name;
  double decay, tone, pre;  // seconds, Hz (the wash's: dB), seconds
} kNamed[Reverb::kTypes] = {{"room", "Room", .5, 6000, .005},   {"hall", "Hall", 2.2, 5000, .025},
                            {"church", "Church", 5, 4000, .04}, {"plate", "Plate", 1.2, 6000, .01},
                            {"spring", "Spring", 2, 6000, 0},   {"wash", "Serein", 7, 0, .02}};

TankIs soundOf(size_t type) {
  TankIs out;
  switch (type) {
    case Reverb::room:
      out.early = {{0, .45},     {3.1, -.35}, {5.3, .31},  {8.9, .25},
                   {12.7, -.21}, {17.3, .18}, {21.1, -.15}};
      out.blur = {1.9, 2.7, 4.1, 5.9};
      out.blurred = .6;
      out.shortest = 9;
      out.longest = 27;
      out.moves = 3;
      out.hertz = .7;
      out.trim = 1.5;
      break;
    case Reverb::hall:
      out.early = {{0, .21},    {11.3, .18}, {17.9, -.15}, {26.3, .15},
                   {37.1, .12}, {49.7, -.1}, {61.3, .09}};
      out.blur = {2.3, 4.7, 7.9, 12.1, 17.3};
      out.blurred = .62;
      out.shortest = 33;
      out.longest = 89;
      out.moves = 7;
      out.hertz = .5;
      out.trim = 1.8;
      break;
    case Reverb::church:
      out.early = {{0, .09}, {19.1, .09}, {33.7, -.08}, {52.9, .08}, {71.3, .07}, {93.1, -.06}};
      out.blur = {3.1, 6.1, 11.3, 19.7, 34.3};
      out.blurred = .66;
      out.shortest = 57;
      out.longest = 149;
      out.moves = 9;
      out.hertz = .35;
      out.trim = 2.5;
      break;
    case Reverb::wash:
      out.blur = {3.7, 8.3, 17.9, 31.3};
      out.blurred = .68;
      out.shortest = 41;
      out.longest = 193;
      out.moves = 3;
      out.hertz = .37;
      out.through = .25;
      out.swells = true;
      out.trim = 1.2;
      break;
    case Reverb::plate:
    default:
      out.blur = {1.7, 2.9, 4.3, 7.7};
      out.blurred = .68;
      out.shortest = 17;
      out.longest = 53;
      out.moves = 5;
      out.hertz = .9;
      out.trim = 3;
  }
  return out;
}

Control knob(const juce::String &ref, const char *name, const char *unit, double low, double high,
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

std::vector<Control> Reverb::controls() {
  Control types, rings, many;
  types.ref = "type";
  types.name = "Type";
  types.kind = "selector";
  for (const auto &each : kNamed) types.positions.add(each.name);
  types.at = types.usual = plate;
  rings.ref = "tails";
  rings.name = "Tails";
  rings.kind = "toggle";
  rings.positions = {"Off", "On"};
  rings.at = rings.usual = 1;
  many.ref = "springs";
  many.name = "Springs";
  many.kind = "selector";
  many.positions = {"2", "3", "5"};
  std::vector<Control> out{types,
                           knob("mix", "Mix", "%", 0, 100, 20),
                           rings,
                           knob("swell", "Swell", "s", 0, Tank::kMostSwell, .6),
                           knob("motion", "Motion", "%", 0, 100, 35),
                           many,
                           knob("dwell", "Dwell", "%", 0, 100, 30)};
  for (const auto &each : kNamed) {
    const juce::String its = juce::String(each.ref) + " ";
    const bool washes = &each == &kNamed[wash];  // with names of its own, too; the refs stay plain
    out.push_back(knob(its + "decay", washes ? "Linger" : "Decay", "s", .2, 10, each.decay));
    out.push_back(washes ? knob(its + "tone", "Light", "dB", -kMostLift, kMostLift, each.tone)
                         : knob(its + "tone", "Tone", "Hz", 500, Tank::kNoTone, each.tone));
    out.back().centred = washes;
    out.push_back(knob(its + "pre-delay", washes ? "Distance" : "Pre-delay", "s", 0, Tank::kMostPre,
                       each.pre));
  }
  return out;
}

Reverb::Reverb(const std::vector<Control> &controls)
    : low_({{Band::lowCut, kLow}}), lift_({{Band::bell, kLift, 0, kWide}}) {
  for (size_t k = 0; k < kTypes; k++) {
    if (k == spring)
      each_[k].tank = std::make_unique<Springs<2>>();
    else
      each_[k].tank = std::make_unique<Net>(soundOf(k));
  }
  each_[kTypes].tank = std::make_unique<Springs<3>>();
  each_[kTypes + 1].tank = std::make_unique<Springs<5>>();
  each_[wash].tank->setTone(kWashTone);
  for (size_t k = 0; k < controls.size(); k++) set(k, controls[k].at);
}

void Reverb::set(size_t control, double place) {
  switch (control) {
    case type:
    case springs:
      (control == type ? type_ : springs_) = std::min(static_cast<size_t>(std::max(0.0, place)),
                                                      control == type ? size_t{kTypes} - 1 : 2);
      wanted_ = type_ == spring && springs_ > 0 ? kTypes + springs_ - 1 : type_;
      return;
    case mix:
      return setMix(place);
    case tails:
      return setTails(place > .5);
    case swell:
      return each_[wash].tank->setSwell(place);
    case motion:
      return each_[wash].tank->setAmount(place / 100);
    case dwell:
      for (const size_t k : {size_t{spring}, size_t{kTypes}, size_t{kTypes} + 1})
        each_[k].tank->setAmount(place / 100);
      return;
    default:
      break;
  }
  if (control >= kControls) return;
  if (control == own(wash, tone)) return lift_.setDb(0, place);
  const size_t whose = (control - kShared) / kOwn, which = (control - kShared) % kOwn;
  for (size_t k = 0; k < kTanks; k++) {
    if (k != whose && !(whose == spring && k >= kTypes)) continue;
    Tank &its = *each_[k].tank;
    if (which == decay)
      its.setDecay(place);
    else if (which == tone)
      its.setTone(place);
    else
      its.setPreDelay(place);
  }
}

void Reverb::clear() {
  low_.clear();
  lift_.clear();
  for (Each &each : each_) {
    each.tank->clear();
    each.share = 0;
  }
  started_ = false;
}

void Reverb::process(double *x, int n) {
  runGains(n);
  for (int j = 0; j < n; j++)
    x[j] = std::isfinite(x[j]) ? x[j] * in_.at[static_cast<size_t>(j) + 1] : 0;
  low_.process(x, n);
  float in[kBlock], hears[kBlock], out[kBlock];
  for (int j = 0; j < n; j++) in[j] = static_cast<float>(x[j]);
  std::fill_n(x, n, 0.0);
  const size_t wanted = wanted_;
  if (!started_) each_[wanted].share = kOver;
  started_ = true;
  bool silent = true;
  for (size_t k = 0; k < kTanks; k++) {
    Each &its = each_[k];
    if (k != wanted && its.share == 0) continue;
    double shares[kBlock], one[kBlock];
    // what it hears comes in as gently: the start of a sound is heard later
    for (int j = 0; j < n; j++) {
      its.share = std::clamp(its.share + (k == wanted ? 1 : -1), 0, kOver);
      shares[j] = static_cast<double>(its.share) / kOver;
      hears[j] = static_cast<float>(in[j] * shares[j]);
    }
    its.tank->run(hears, out, n);
    std::copy_n(out, n, one);
    if (k == wash) lift_.process(one, n);
    for (int j = 0; j < n; j++) x[j] += one[j] * shares[j];
    if (its.share == 0) {
      its.tank->clear();
      if (k == wash) lift_.clear();
    } else
      silent = silent && its.tank->silent();
  }
  for (int j = 0; j < n; j++) x[j] *= wet_.at[static_cast<size_t>(j) + 1];
  rest(n, silent);
}

}  // namespace player
