#include "devices.h"

#include <algorithm>
#include <cmath>

namespace solum {
namespace {

constexpr double kClampVolts = 0.05 * kThermalVolts;  // N kT/q of the app's own op-amp clamps
constexpr double kClampSaturation = 1e-15;
constexpr double kTriodeStep = 2;  // volts a grid may rise in one solver step
constexpr double kTriodeLead = 1;
constexpr double kEFolds = 1.2;  // see lead_limits
constexpr double kPlateCutOff = .1;  // volts over which a triode's current starts at 0 V

// Where a junction conducts: the volts at which its slope meets the resistance its port sees.
double knee_of(double resistance, double saturation, double emission_volts) {
  const double r = std::max(resistance, 1e-3);
  return std::max(emission_volts * std::log(emission_volts / (saturation * r) + 1e-30), 0.);
}

// A step up past the knee is taken along the junction's own curve (the volts at which it carries
// the current Newton predicted), but never short of the knee.
double limited(double to, double from, double emission_volts, double knee) {
  if (to > knee && to - from > 2 * emission_volts)
    return std::min(to, std::max(knee, from + emission_volts *
                                                  std::log(1 + (to - from) / emission_volts)));
  return to;
}

// A value and its slopes to a device's two port volts.
struct Sloped {
  double value, d0, d1;
};
Sloped operator+(Sloped x, Sloped y) { return {x.value + y.value, x.d0 + y.d0, x.d1 + y.d1}; }
Sloped operator-(Sloped x, Sloped y) { return {x.value - y.value, x.d0 - y.d0, x.d1 - y.d1}; }
Sloped operator*(Sloped x, Sloped y) {
  return {x.value * y.value, x.d0 * y.value + x.value * y.d0, x.d1 * y.value + x.value * y.d1};
}
Sloped operator*(double c, Sloped x) { return {c * x.value, c * x.d0, c * x.d1}; }
Sloped chained(double value, double slope, Sloped x) { return {value, slope * x.d0, slope * x.d1}; }

// gain (ln(1 + exp(sharpness x)) / sharpness)^power
Sloped soft_power(Sloped x, double sharpness, double power, double gain) {
  const double z = sharpness * x.value;
  const double log_term = z > 40 ? z : std::log1p(std::exp(z));
  const double sigmoid = z > 40 ? 1 : 1 / (1 + std::exp(-z));
  const double base = std::max(log_term / sharpness, 1e-300), value = gain * std::pow(base, power);
  return chained(value, value * power / base * sigmoid, x);
}

void evaluate_triode(const Triode &t, const double *volts, double *amps, double *slopes) {
  const int k = t.port;
  const Sloped grid{volts[k], 1, 0}, plate{volts[k + 1], 0, 1};
  const Sloped forward = volts[k + 1] >= 0 ? plate : Sloped{0, 0, 0};
  const double x = forward.value / t.blend_volts, share = 1 / (1 + x * x);
  const Sloped blend = chained(share, -2 * x / t.blend_volts * share * share, forward);
  auto space = [&](const Triode::Space &s) {
    return soft_power((1 / s.mu) * plate + grid, s.sharpness, s.power, s.gain);
  };
  const Sloped low = space(t.low), high = space(t.high);
  const Sloped grid_amps = soft_power(grid, t.grid_sharpness, t.grid_power, t.grid_gain);
  Sloped cathode = blend * low + (Sloped{1, 0, 0} - blend) * high - grid_amps;
  if (cathode.value < 0) cathode = {0, 0, 0};
  const double off = std::exp(-forward.value / kPlateCutOff);
  const Sloped plate_amps = cathode * chained(1 - off, off / kPlateCutOff, forward);
  amps[k] = grid_amps.value;
  slopes[2 * k] = grid_amps.d0;
  slopes[2 * k + 1] = grid_amps.d1;
  amps[k + 1] = plate_amps.value;
  slopes[2 * k + 2] = plate_amps.d0;
  slopes[2 * k + 3] = plate_amps.d1;
}

// A JFET's channel current for gate volts above and below, already of N polarity.
Sloped channel(const Jfet &j, double gs, double gd) {
  const bool reversed = gd > gs;
  const double over = (reversed ? gd : gs) - j.pinch_off, ds = std::fabs(gs - gd);
  const double modulation = 1 + j.lambda * ds;
  double amps = 0, by_gate = 0, by_drain = 0;
  if (over > 0) {
    if (ds < over) {  // the resistive region
      const double q = ds * (2 * over - ds);
      amps = j.gain * q * modulation;
      by_gate = j.gain * 2 * ds * modulation;
      by_drain = j.gain * (2 * (over - ds) * modulation + q * j.lambda);
    } else {
      amps = j.gain * over * over * modulation;
      by_gate = j.gain * 2 * over * modulation;
      by_drain = j.gain * over * over * j.lambda;
    }
  }
  if (reversed) return {-amps, by_drain, -(by_gate + by_drain)};
  return {amps, by_gate + by_drain, -by_drain};
}

void evaluate_jfet(const Jfet &j, const double *volts, const double *exponentials, double *amps,
                   double *slopes) {
  const int k = j.port;
  const double s = j.polarity;
  const double source = j.saturation * exponentials[0], drain = j.saturation * exponentials[1];
  const Sloped id = channel(j, s * volts[k], s * volts[k + 1]);
  amps[k] = s * (source - j.saturation + id.value);
  amps[k + 1] = s * (drain - j.saturation - id.value);
  slopes[2 * k] = source / kThermalVolts + id.d0;
  slopes[2 * k + 1] = id.d1;
  slopes[2 * k + 2] = -id.d0;
  slopes[2 * k + 3] = drain / kThermalVolts - id.d1;
}

void evaluate_tabled(const InputStage &d, const double *volts, double *amps, double *slopes) {
  const InputStage::Curve &c = d.curve;
  const int k = d.port, last = (int)c.share.size() - 1;
  const double x = (volts[k] + c.span) / c.step;
  if (!(x > 0 && x < last)) {
    amps[k] = volts[k] < 0 ? -d.most_amps : d.most_amps;
    slopes[2 * k] = 0;
    return;
  }
  // a cubic through both ends' values and slopes
  const int j = (int)x;
  const double f = x - j, rise = c.share[j + 1] - c.share[j], m0 = c.slope[j], m1 = c.slope[j + 1];
  const double c2 = 3 * rise - 2 * m0 - m1, c3 = m0 + m1 - 2 * rise;
  amps[k] = d.most_amps * (c.share[j] + f * (m0 + f * (c2 + f * c3)));
  slopes[2 * k] = d.most_amps * (m0 + f * (2 * c2 + 3 * f * c3)) / c.step;
}

InputStage::Curve empty_curve(double span, int steps) {
  InputStage::Curve c;
  c.span = span;
  c.step = 2 * span / steps;
  c.share.reserve(steps + 1);
  c.slope.reserve(steps + 1);
  return c;
}
constexpr int kCurveSteps = 1024;

}  // namespace

InputStage::Curve InputStage::bipolar_curve(double knee_volts) {
  Curve c = empty_curve(24 * kThermalVolts + std::fabs(knee_volts), kCurveSteps);
  for (int j = 0; j <= kCurveSteps; j++) {
    const double x = -c.span + j * c.step;
    double t = x / (2 * kThermalVolts + std::max(knee_volts, 0.));
    for (int k = 0; k < 60; k++) {
      const double h = std::tanh(t), off = 2 * kThermalVolts * t + knee_volts * h - x;
      const double slope = 2 * kThermalVolts + knee_volts * (1 - h * h);
      t -= std::min(std::max(off / slope, -1.), 1.);
    }
    const double share = std::tanh(t), left = 1 - share * share;
    c.share.push_back(share);
    c.slope.push_back(left / (2 * kThermalVolts + knee_volts * left) * c.step);
  }
  return c;
}

InputStage::Curve InputStage::jfet_curve(double beta, double tail) {
  Curve c = empty_curve(std::sqrt(tail / beta), kCurveSteps);
  for (int j = 0; j <= kCurveSteps; j++) {
    const double x = -c.span + j * c.step;
    const double q = std::sqrt(std::max(2 * tail / beta - x * x, 1e-30));
    c.share.push_back(beta * x * q / tail);
    c.slope.push_back(beta * (q - x * x / q) / tail * c.step);
  }
  return c;
}

void RailClamp::set_supply(double share) {
  high = std::max(share * half_supply - headroom_high, .01);
  low = std::max(share * half_supply - headroom_low, .01);
}

template <class Visit>
void DeviceBank::each_port(Visit visit) {
  for (auto &d : diodes) visit(d.port, false);
  for (auto &d : pairs) visit(d.port, false);
  for (auto &d : bjts) visit(d.port, true);
  for (auto &d : jfets) visit(d.port, true);
  for (auto &d : inputs) visit(d.port, false);
  for (auto &d : clamps) visit(d.port, false);
  for (auto &d : triodes) visit(d.port, true);
}

std::vector<PortSpan> DeviceBank::spans() const {
  std::vector<PortSpan> found;
  const_cast<DeviceBank *>(this)->each_port(
      [&](int port, bool two) { found.push_back({port, two}); });
  std::sort(found.begin(), found.end(), [](PortSpan a, PortSpan b) { return a.first < b.first; });
  return found;
}

void DeviceBank::renumber(const std::vector<int> &new_port) {
  each_port([&](int &port, bool) { port = new_port[port]; });
  fours_.clear();
  for (const Bjt &d : bjts) {
    if (fours_.empty() || fours_.back().count == 4) fours_.push_back({});
    BjtFour &q = fours_.back();
    for (int lane = q.count; lane < 4; lane++) {  // an unused lane repeats the last transistor
      q.port[lane] = d.port;
      for (int c = 0; c < Bjt::kParameters; c++) q.p[c][lane] = d.p[c];
    }
    q.count++;
  }
}

void DeviceBank::evaluate(const double *volts, double *amps, double *slopes) const {
  for (const BjtFour &q : fours_) evaluate_bjts(q, volts, amps, slopes);
  evaluate_junctions(volts, amps, slopes);
  for (const Triode &t : triodes) evaluate_triode(t, volts, amps, slopes);
}

void DeviceBank::evaluate_bjts(const BjtFour &q, const double *volts, double *amps,
                               double *slopes) const {
  const Vec4 *p = q.p;
  auto bounded_exp = [](Vec4 x) {
    const Vec4 top = all4(200.), bottom = all4(-300.);
    x = x > top ? top : x;
    return exp4(x < bottom ? bottom : x);
  };
  Vec4 vbe, vbc;
  for (int lane = 0; lane < 4; lane++) {
    vbe[lane] = volts[q.port[lane]];
    vbc[lane] = volts[q.port[lane] + 1];
  }
  vbe = p[Bjt::kPolarity] * vbe;
  vbc = p[Bjt::kPolarity] * vbc;

  // The two junctions. More than 3 thermal volts in reverse ngspice takes a cubic, not the
  // exponential: worth 0.9 dB in a germanium Tone Bender, and ngspice is the reference.
  constexpr double kE = 2.718281828459045;
  const Vec4 cube = all4(27. / (kE * kE * kE));
  const Vec4 xf = vbe * p[Bjt::kForwardSlope], xr = vbc * p[Bjt::kReverseSlope];
  const Vec4 deep_f = -cube / (xf * xf * xf), deep_r = -cube / (xr * xr * xr);
  Vec4 ef = bounded_exp(xf), er = bounded_exp(xr), sf = ef, sr = er;
  ef = xf < -3. ? deep_f : ef;
  sf = xf < -3. ? -3. * deep_f / xf : sf;
  er = xr < -3. ? deep_r : er;
  sr = xr < -3. ? -3. * deep_r / xr : sr;
  const Vec4 is = p[Bjt::kSaturation];
  ef *= is;
  er *= is;
  sf *= is;
  sr *= is;
  const Vec4 forward = ef - is, reverse = er - is;
  const Vec4 gf = sf * p[Bjt::kForwardSlope], gr = sr * p[Bjt::kReverseSlope];

  // Base currents, the leakage junctions included.
  const Vec4 leak_e = p[Bjt::kEmitterLeak] * bounded_exp(vbe * p[Bjt::kEmitterLeakSlope]);
  const Vec4 leak_c = p[Bjt::kCollectorLeak] * bounded_exp(vbc * p[Bjt::kCollectorLeakSlope]);
  const Vec4 ibe = forward * p[Bjt::kForwardLoss] + leak_e - p[Bjt::kEmitterLeak];
  const Vec4 gbe = gf * p[Bjt::kForwardLoss] + leak_e * p[Bjt::kEmitterLeakSlope];
  const Vec4 ibc = reverse * p[Bjt::kReverseLoss] + leak_c - p[Bjt::kCollectorLeak];
  const Vec4 gbc = gr * p[Bjt::kReverseLoss] + leak_c * p[Bjt::kCollectorLeakSlope];

  // The base charge: Early voltages (q1) and high-level injection.
  const Vec4 early_f = p[Bjt::kForwardEarly], early_r = p[Bjt::kReverseEarly];
  const Vec4 knee_f = p[Bjt::kForwardKnee], knee_r = p[Bjt::kReverseKnee];
  const Vec4 q1 = 1. / (1. - vbc * early_f - vbe * early_r);
  Vec4 a = 1. + 4. * (forward * knee_f + reverse * knee_r);
  a = a > 1e-9 ? a : all4(1e-9);
  const Vec4 power = p[Bjt::kKneePower], root = exp4(power * log4(a)), half = .5 * (1. + root);
  const Vec4 qb = q1 * half, over_qb = 1. / qb, d_root = 2. * q1 * power * root / a;
  const Vec4 dqb_e = q1 * q1 * early_r * half + d_root * gf * knee_f;
  const Vec4 dqb_c = q1 * q1 * early_f * half + d_root * gr * knee_r;

  // What crosses from collector to emitter, and its slopes.
  const Vec4 through = (forward - reverse) * over_qb;
  const Vec4 by_vbe = (gf - through * dqb_e) * over_qb, by_vbc = (-gr - through * dqb_c) * over_qb;

  const Vec4 i0 = p[Bjt::kPolarity] * (ibe + through), i1 = p[Bjt::kPolarity] * (ibc - through);
  const Vec4 g00 = gbe + by_vbe, g11 = gbc - by_vbc;
  for (int lane = 0; lane < q.count; lane++) {
    const int k = q.port[lane];
    amps[k] = i0[lane];
    amps[k + 1] = i1[lane];
    slopes[2 * k] = g00[lane];
    slopes[2 * k + 1] = by_vbc[lane];
    slopes[2 * k + 2] = -by_vbe[lane];
    slopes[2 * k + 3] = g11[lane];
  }
}

// The devices made of plain exponentials, all of which are taken in one go.
void DeviceBank::evaluate_junctions(const double *volts, double *amps, double *slopes) const {
  alignas(32) double exponents[2 * kMaxPorts + 4], exponentials[2 * kMaxPorts + 4];
  double *x = exponents;
  for (const Diode &d : diodes) *x++ = volts[d.port] / d.emission_volts;
  for (const DiodePair &d : pairs) *x++ = std::fabs(volts[d.port]) / d.emission_volts;
  for (const InputStage &d : inputs)
    *x++ = 2 * d.conductance / d.most_amps * std::fabs(volts[d.port]);
  for (const RailClamp &d : clamps) {
    *x++ = (volts[d.port] - d.high) / kClampVolts;
    *x++ = (-d.low - volts[d.port]) / kClampVolts;
  }
  for (const Jfet &d : jfets) {
    *x++ = d.polarity * volts[d.port] / kThermalVolts;
    *x++ = d.polarity * volts[d.port + 1] / kThermalVolts;
  }
  const int count = (int)(x - exponents);
  for (int j = count; j < padded(count); j++) exponents[j] = 0;
  for (int j = 0; j < count; j++) exponents[j] = std::min(std::max(exponents[j], -300.), 200.);
  for (int j = 0; j < count; j += 4) store4(exponentials + j, exp4(load4(exponents + j)));

  const double *e = exponentials;
  for (const Diode &d : diodes) {
    const double q = d.saturation * *e++;
    amps[d.port] = q - d.saturation;
    slopes[2 * d.port] = q / d.emission_volts;
  }
  for (const DiodePair &d : pairs) {
    const double q = *e++, back = 1 / q, c = d.saturation * (q - back);
    amps[d.port] = volts[d.port] < 0 ? -c : c;
    slopes[2 * d.port] = d.saturation * (q + back) / d.emission_volts;
  }
  for (const InputStage &d : inputs) {
    const double q = 2 / (1 + *e++), share = 1 - q;  // tanh, from its exponential
    if (!d.curve.share.empty()) {
      evaluate_tabled(d, volts, amps, slopes);
      continue;
    }
    amps[d.port] = volts[d.port] < 0 ? -d.most_amps * share : d.most_amps * share;
    slopes[2 * d.port] = d.conductance * q * (2 - q);
  }
  for (const RailClamp &d : clamps) {
    const double up = kClampSaturation * *e++, down = kClampSaturation * *e++;
    amps[d.port] = up - down;
    slopes[2 * d.port] = (up + down) / kClampVolts;
  }
  for (const Jfet &d : jfets) {
    evaluate_jfet(d, volts, e, amps, slopes);
    e += 2;
  }
}

double DeviceBank::limit(const double *from, double *to) const {
  double moved = 0;
  auto set = [&](int port, double x) {
    moved = std::max(moved, std::fabs(x - to[port]));
    to[port] = x;
  };
  auto junction = [&](int port, double polarity, double emission_volts, double knee) {
    set(port, polarity * limited(polarity * to[port], polarity * from[port], emission_volts, knee));
  };
  for (const Diode &d : diodes) junction(d.port, 1, d.emission_volts, d.knee);
  for (const DiodePair &d : pairs) {
    const double s = to[d.port] < 0 ? -1 : 1;
    set(d.port, s * limited(s * to[d.port], std::max(s * from[d.port], 0.), d.emission_volts,
                            d.knee));
  }
  for (const Bjt &d : bjts) {
    junction(d.port, d.p[Bjt::kPolarity], 1 / d.p[Bjt::kForwardSlope], d.knee[0]);
    junction(d.port + 1, d.p[Bjt::kPolarity], 1 / d.p[Bjt::kReverseSlope], d.knee[1]);
  }
  for (const Jfet &d : jfets) {
    junction(d.port, d.polarity, kThermalVolts, d.knee[0]);
    junction(d.port + 1, d.polarity, kThermalVolts, d.knee[1]);
  }
  for (const RailClamp &d : clamps) {
    const double x = to[d.port], old = from[d.port];
    if (x - d.high > d.knee)
      set(d.port, std::min(x, d.high + limited(x - d.high, old - d.high, kClampVolts, d.knee)));
    else if (-d.low - x > d.knee)
      set(d.port, std::max(x, -d.low - limited(-d.low - x, -d.low - old, kClampVolts, d.knee)));
  }
  for (const InputStage &d : inputs) {
    // each half of a tanh is a curve Newton can follow: stop at the centre between them
    const double wide = .5 * d.most_amps / d.conductance, x = to[d.port], old = from[d.port];
    if (x * old < 0 && (std::fabs(x) > wide || std::fabs(old) > wide)) set(d.port, 0);
  }
  for (const Triode &d : triodes) {
    set(d.port, std::min(to[d.port], from[d.port] + kTriodeStep));
    // the plate's curve bends at 0 V: stop there
    if (to[d.port + 1] < 0 && from[d.port + 1] > 0) set(d.port + 1, 0);
  }
  return moved;
}

void DeviceBank::set_knees(const std::vector<double> &resistance) {
  auto knee = [&](int port, double saturation, double emission_volts) {
    return knee_of(resistance[port], saturation, emission_volts);
  };
  for (Diode &d : diodes) d.knee = knee(d.port, d.saturation, d.emission_volts);
  for (DiodePair &d : pairs) d.knee = knee(d.port, d.saturation, d.emission_volts);
  for (Bjt &d : bjts) {
    d.knee[0] = knee(d.port, d.p[Bjt::kSaturation], 1 / d.p[Bjt::kForwardSlope]);
    d.knee[1] = knee(d.port + 1, d.p[Bjt::kSaturation], 1 / d.p[Bjt::kReverseSlope]);
  }
  for (Jfet &d : jfets)
    for (int q = 0; q < 2; q++) d.knee[q] = knee(d.port + q, d.saturation, kThermalVolts);
  for (RailClamp &d : clamps) d.knee = knee(d.port, kClampSaturation, kClampVolts);
}

void DeviceBank::set_supply(double share) {
  for (RailClamp &d : clamps) d.set_supply(share);
}

std::vector<double> DeviceBank::lead_limits() const {
  std::vector<double> lead(kMaxPorts + 4, 0.);
  for (const Diode &d : diodes) lead[d.port] = kEFolds * d.emission_volts;
  for (const DiodePair &d : pairs) lead[d.port] = kEFolds * d.emission_volts;
  for (const Bjt &d : bjts) {
    lead[d.port] = kEFolds * 1 / d.p[Bjt::kForwardSlope];
    lead[d.port + 1] = kEFolds * 1 / d.p[Bjt::kReverseSlope];
  }
  for (const Jfet &d : jfets) lead[d.port] = lead[d.port + 1] = kEFolds * kThermalVolts;
  for (const InputStage &d : inputs) lead[d.port] = kEFolds * .5 * d.most_amps / d.conductance;
  for (const RailClamp &d : clamps) lead[d.port] = kEFolds * kClampVolts;
  for (const Triode &d : triodes) lead[d.port] = lead[d.port + 1] = kEFolds * kTriodeLead;
  return lead;
}

}  // namespace solum
