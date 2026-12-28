#include "devices.h"

#include <algorithm>
#include <cmath>

namespace solum {
namespace {

constexpr double kTriodeStep = 2;  // volts a grid may rise in one solver step
constexpr double kTriodeLead = 1;
constexpr double kGateLead = 1;
constexpr double kAtBend = .1;  // this near it, in KSUBTHRES, a MOSFET is at its bend
constexpr double kEFolds = 1.2;  // see lead_limits
constexpr double kLeastDrag = .1;  // THETA's divisor, far past where a gate is driven
constexpr double kShut = 8;  // e-folds under its knee, a junction adds nothing to its port's curve
constexpr double kPlateStraight = 2;  // volts: above it a plate's curve bends over several volts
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

// Where a one-port device's slope goes: by whether its port is odd, as a pair's do.
int own_slope(int port) { return 2 * port + port % 2; }

// A value and its slopes to a device's two port volts.
struct Sloped {
  double value, d0, d1;
};
Sloped operator+(Sloped x, Sloped y) { return {x.value + y.value, x.d0 + y.d0, x.d1 + y.d1}; }
Sloped operator-(Sloped x, Sloped y) { return {x.value - y.value, x.d0 - y.d0, x.d1 - y.d1}; }
Sloped operator*(Sloped x, Sloped y) {
  return {x.value * y.value, x.d0 * y.value + x.value * y.d0, x.d1 * y.value + x.value * y.d1};
}
Sloped chained(double value, double slope, Sloped x) { return {value, slope * x.d0, slope * x.d1}; }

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
  store4(slopes + 2 * k, Vec4{source * kPerThermalVolt + id.d0, id.d1, -id.d0,
                                   drain * kPerThermalVolt - id.d1});
}

void evaluate_mosfet(const Mosfet &d, const double *volts, double *amps, double *slopes) {
  const int k = d.port;
  const double gs = d.polarity * volts[k], gd = d.polarity * volts[k + 1], ds = gs - gd;
  const bool reversed = ds < 0;
  const double sign = reversed ? -1 : 1;

  // the gate's volts past the threshold, fading out below it
  const double z = ((reversed ? gd : gs) - d.threshold - d.shift) / d.softness;
  const double e = z > 40 ? 0 : std::exp(z), on = z > 40 ? 1 : e / (1 + e);
  const double over = d.softness * (z > 40 ? z : std::log1p(e));

  const double across = d.triode * std::fabs(ds);
  const bool saturated = over <= across;
  const double shape = saturated ? .5 * over * over : across * (over - .5 * across);
  const double by_over = (saturated ? over : across) * on;
  const double by_across = saturated ? 0 : (over - across) * d.triode;

  // as ngspice has it, LAMBDA and THETA see the volts with their sign, reversed too
  const double drag = std::max(1 + d.theta * gs, kLeastDrag);
  const double gain = d.gain * std::max(1 + d.lambda * ds, 0.) / drag;
  const double by_lambda = shape * d.gain * d.lambda / drag;
  const double id = sign * gain * shape;
  const double by_gd =
      sign * (gain * ((reversed ? by_over : 0) - sign * by_across) - by_lambda);
  const double by_gs = sign * (gain * ((reversed ? 0 : by_over) + sign * by_across) + by_lambda -
                               gain * shape * d.theta / drag);
  amps[k] = d.polarity * id;
  amps[k + 1] = -d.polarity * id;
  slopes[2 * k] = by_gs;
  slopes[2 * k + 1] = by_gd;
  slopes[2 * k + 2] = -by_gs;
  slopes[2 * k + 3] = -by_gd;
}

// `exponentials`: of the inputs' volts (without their sign), and of the bias pin's.
void evaluate_ota(const Ota &d, const double *volts, const double *exponentials, double *amps,
                  double *slopes) {
  const int k = d.port;
  const double q = 2 / (1 + exponentials[0]);  // 1 - tanh
  const double steered = volts[k] < 0 ? q - 1 : 1 - q;
  const double conducted = d.saturation * exponentials[1], bias = conducted - d.saturation;
  const double by_pin = conducted * d.per_volt;
  amps[k] = bias * steered;
  amps[k + 1] = bias;
  slopes[2 * k] = bias * q * (2 - q) * (.5 * kPerThermalVolt);
  slopes[2 * k + 1] = by_pin * steered;
  slopes[2 * k + 2] = 0;
  slopes[2 * k + 3] = by_pin;
}

void evaluate_tabled(const InputStage &d, const double *volts, double *amps, double *slopes) {
  const InputStage::Curve &c = d.curve;
  const int k = d.port, last = (int)c.share.size() - 1;
  const double x = (volts[k] + c.span) / c.step;
  if (!(x > 0 && x < last)) {
    amps[k] = volts[k] < 0 ? -d.most_amps : d.most_amps;
    slopes[own_slope(k)] = 0;
    return;
  }
  // a cubic through both ends' values and slopes
  const int j = (int)x;
  const double f = x - j, rise = c.share[j + 1] - c.share[j], m0 = c.slope[j], m1 = c.slope[j + 1];
  const double c2 = 3 * rise - 2 * m0 - m1, c3 = m0 + m1 - 2 * rise;
  amps[k] = d.most_amps * (c.share[j] + f * (m0 + f * (c2 + f * c3)));
  slopes[own_slope(k)] = d.most_amps * (m0 + f * (2 * c2 + 3 * f * c3)) / c.step;
}

constexpr double kNearOne = .07;  // the series' next term is then under 1e-9

Vec4 bounded_exp(Vec4 x) {
  const Vec4 top = all4(200.), bottom = all4(-300.);
  x = x > top ? top : x;
  return exp4(x < bottom ? bottom : x);
}

// ln(1 + e), right for an e far below 1 too.
Vec4 log_of_one_more(Vec4 e) {
  const Vec4 sum = 1. + e, kept = sum - 1.;
  return kept == 0. ? e : log4(sum) * e / kept;
}

void evaluate_triode(const Triode &t, const double *volts, double *amps, double *slopes) {
  const int k = t.port;
  const Sloped plate{volts[k + 1], 0, 1};
  const Sloped forward = volts[k + 1] >= 0 ? plate : Sloped{0, 0, 0};
  Vec4 z = t.sharpness * (volts[k] + t.by_plate * volts[k + 1]);
  z[Triode::kSpare] = -forward.value / kPlateCutOff;
  const Vec4 e = bounded_exp(z), base = log_of_one_more(e) * t.per_sharpness;
  const Vec4 value = t.gain * bounded_exp(t.power * log4(base));
  const Vec4 by_grid = value * t.power * e / (base * (1. + e)), by_plate = by_grid * t.by_plate;
  auto lane = [&](int n) { return Sloped{value[n], by_grid[n], by_plate[n]}; };

  const double x = forward.value / t.blend_volts, share = 1 / (1 + x * x);
  const Sloped blend = chained(share, -2 * x / t.blend_volts * share * share, forward);
  const Sloped low = lane(Triode::kLow), high = lane(Triode::kHigh), grid = lane(Triode::kGrid);
  Sloped cathode = high + blend * (low - high) - grid;
  if (cathode.value < 0) cathode = {0, 0, 0};
  const double off = e[Triode::kSpare];
  const Sloped plate_amps = cathode * chained(1 - off, off / kPlateCutOff, forward);
  amps[k] = grid.value;
  amps[k + 1] = plate_amps.value;
  store4(slopes + 2 * k, Vec4{grid.d0, 0, plate_amps.d0, plate_amps.d1});
}

void junction_volts(const int *port, Vec4 polarity, const double *volts, Vec4 *v) {
  for (int side = 0; side < 2; side++) {
    v[side] = Vec4{volts[port[0] + side], volts[port[1] + side], volts[port[2] + side],
                   volts[port[3] + side]};
    v[side] = polarity * v[side];
  }
}

// What a transistor's junction holds at `v`: ngspice's depletion charge, its capacitance a
// straight line past FC.
struct Stored {
  Vec4 coulombs, farads;
};
Stored stored(const Vec4 *c, Vec4 straight, Vec4 v) {
  const Vec4 farads = c[0], barrier = c[1], grading = c[2];
  const Vec4 bend = straight * barrier, below = v < bend ? v : bend, past = v - below;
  const Vec4 left = 1. - below / barrier, held = farads * exp4(-grading * log4(left));
  const Vec4 rise = held * grading / (barrier * left);  // of the straight line, a volt
  return {(farads - held * left) * barrier / (1. - grading) + past * (held + .5 * rise * past),
          held + rise * past};
}
// Both junctions; `forward` and `slope` are the current that crosses the base, and its slope.
void stored_in_both(const Vec4 *charge, const Vec4 *v, Vec4 forward, Vec4 slope, Stored *held) {
  const Vec4 straight = charge[Bjt::kStraightFrom], transit = charge[Bjt::kTransit];
  held[0] = stored(charge + Bjt::kEmitterFarads, straight, v[0]);
  held[1] = stored(charge + Bjt::kCollectorFarads, straight, v[1]);
  held[0].coulombs += transit * forward;
  held[0].farads += transit * slope;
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

// ngspice's DevCapVDMOS: a tanh with the gate above the drain, an arctangent below.
double Mosfet::gate_drain_farads(double volts) const {
  const double x = bend * volts;
  return middle + swing * (x > 0 ? std::tanh(x) : std::atan(x));
}

double Mosfet::gate_drain_coulombs(double volts) const {
  const double x = bend * volts;
  const double area = x > 0 ? x + std::log1p(std::exp(-2 * x)) - std::log(2.)
                            : x * std::atan(x) - .5 * std::log1p(x * x);
  return middle * volts + swing * area / bend;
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
  for (auto &d : mosfets) visit(d.port, true);
  for (auto &d : inputs) visit(d.port, false);
  for (auto &d : otas) visit(d.port, true);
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
  for (Diode &d : diodes) d.per_volt = 1 / d.emission_volts;
  for (DiodePair &d : pairs) d.per_volt = 1 / d.emission_volts;
  for (RailClamp &d : clamps) d.per_volt = 1 / d.emission_volts;
  for (Ota &d : otas) d.per_volt = 1 / d.emission_volts;
  for (InputStage &d : inputs) d.per_volt = 2 * d.conductance / d.most_amps;
  for (Triode &t : triodes) t.per_sharpness = 1. / t.sharpness;
  list_exponents();
  fours_.clear();
  std::stable_partition(bjts.begin(), bjts.end(), [](const Bjt &d) { return d.holds_charge(); });
  for (const Bjt &d : bjts) {
    if (fours_.empty() || fours_.back().count == 4 || fours_.back().charged != d.holds_charge())
      fours_.push_back({});
    BjtFour &q = fours_.back();
    q.charged = d.holds_charge();
    for (int lane = q.count; lane < 4; lane++) {  // an unused lane repeats the last transistor
      q.port[lane] = d.port;
      for (int c = 0; c < Bjt::kParameters; c++) q.p[c][lane] = d.p[c];
      for (int c = 0; c < Bjt::kChargeParameters; c++) q.charge[c][lane] = d.charge[c];
    }
    q.count++;
  }
  for (BjtFour &q : fours_) {
    Vec4 c = all4(1.);
    for (int n = 0; n < 7; n++)
      q.binomial[n] = c = c * (q.p[Bjt::kKneePower] - (double)n) / (n + 1.);
  }
}

void DeviceBank::evaluate(const double *volts, double *amps, double *slopes,
                          const Charging *charging) const {
  for (const BjtFour &q : fours_) evaluate_bjts(q, volts, amps, slopes, charging);
  evaluate_junctions(volts, amps, slopes);
  for (const Triode &t : triodes) evaluate_triode(t, volts, amps, slopes);
  for (const Mosfet &d : mosfets) {
    evaluate_mosfet(d, volts, amps, slopes);
    if (!charging || d.swing == 0) continue;
    const int k = d.port + 1;
    const double v = d.polarity * volts[k];
    const double coulombs = d.polarity * (d.gate_drain_coulombs(v) - d.rest_coulombs -
                                          d.rest_farads * (v - d.rest_volts));
    const double farads = d.gate_drain_farads(v) - d.rest_farads;
    amps[k] += charging->conductance * coulombs - charging->history[k];
    slopes[2 * k + 1] += charging->conductance * farads;
    charging->coulombs[k] = coulombs;
    charging->farads[k] = farads;
    charging->volts[k] = volts[k];
  }
}

bool DeviceBank::hold_charge() const {
  return std::any_of(bjts.begin(), bjts.end(), [](const Bjt &d) { return d.holds_charge(); }) ||
         std::any_of(mosfets.begin(), mosfets.end(), [](const Mosfet &d) { return d.swing != 0; });
}

void DeviceBank::set_rest(const double *volts) {
  for (Mosfet &d : mosfets) {
    d.rest_volts = d.polarity * volts[d.port + 1];
    d.rest_coulombs = d.gate_drain_coulombs(d.rest_volts);
    d.rest_farads = d.gate_drain_farads(d.rest_volts);
  }
  for (BjtFour &q : fours_) {
    Vec4 v[2];
    junction_volts(q.port, q.p[Bjt::kPolarity], volts, v);
    const Vec4 forward = q.p[Bjt::kSaturation] * bounded_exp(v[0] * q.p[Bjt::kForwardSlope]);
    Stored held[2];
    stored_in_both(q.charge, v, forward, forward * q.p[Bjt::kForwardSlope], held);
    for (int side = 0; side < 2; side++) {
      q.rest_volts[side] = v[side];
      q.rest_coulombs[side] = held[side].coulombs;
      q.rest_farads[side] = held[side].farads;
    }
  }
}

void DeviceBank::evaluate_bjts(const BjtFour &q, const double *volts, double *amps,
                               double *slopes, const Charging *charging) const {
  const Vec4 *p = q.p;
  Vec4 v[2];
  junction_volts(q.port, p[Bjt::kPolarity], volts, v);
  const Vec4 vbe = v[0], vbc = v[1];

  // The two junctions. More than 3 thermal volts in reverse ngspice takes a cubic, not the
  // exponential: worth 0.9 dB in a germanium Tone Bender, and ngspice is the reference.
  constexpr double kE = 2.718281828459045;
  const Vec4 cube = all4(27. / (kE * kE * kE));
  const Vec4 xf = vbe * p[Bjt::kForwardSlope], xr = vbc * p[Bjt::kReverseSlope];
  const Vec4 deep_f = -cube / (xf * xf * xf), deep_r = -cube / (xr * xr * xr);
  Vec4 ef = bounded_exp(xf), er = bounded_exp(xr), sf = ef, sr = er;
  ef = xf < -3. ? deep_f : ef;
  const Vec4 over_f = 1. / xf, over_r = 1. / xr;
  sf = xf < -3. ? -3. * deep_f * over_f : sf;
  er = xr < -3. ? deep_r : er;
  sr = xr < -3. ? -3. * deep_r * over_r : sr;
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
  const Vec4 power = p[Bjt::kKneePower];
  const Vec4 u = a - 1.;
  Vec4 root;
  if (largest(u) < kNearOne && largest(-u) < kNearOne) {
    // a^power by its series, the waiting for a logarithm and an exponential saved
    const Vec4 *c = q.binomial, u2 = u * u, u4 = u2 * u2;
    root = (1. + c[0] * u) + u2 * (c[1] + c[2] * u) +
           u4 * ((c[3] + c[4] * u) + u2 * (c[5] + c[6] * u));
  } else {
    root = exp4(power * log4(a));
  }
  const Vec4 half = .5 * (1. + root);
  const Vec4 qb = q1 * half, over_qb = 1. / qb, d_root = 2. * q1 * power * root / a;
  const Vec4 dqb_e = q1 * q1 * early_r * half + d_root * gf * knee_f;
  const Vec4 dqb_c = q1 * q1 * early_f * half + d_root * gr * knee_r;

  // What crosses from collector to emitter, and its slopes.
  const Vec4 through = (forward - reverse) * over_qb;
  const Vec4 by_vbe = (gf - through * dqb_e) * over_qb, by_vbc = (-gr - through * dqb_c) * over_qb;

  const Vec4 i0 = p[Bjt::kPolarity] * (ibe + through), i1 = p[Bjt::kPolarity] * (ibc - through);
  const Vec4 g00 = gbe + by_vbe, g01 = by_vbc, g10 = -by_vbe, g11 = gbc - by_vbc;
  // each transistor's four slopes side by side
  auto low = [](Vec4 x, Vec4 y) { return __builtin_shufflevector(x, y, 0, 4, 2, 6); };
  auto high = [](Vec4 x, Vec4 y) { return __builtin_shufflevector(x, y, 1, 5, 3, 7); };
  const Vec4 a02 = low(g00, g01), a13 = high(g00, g01), b02 = low(g10, g11), b13 = high(g10, g11);
  const Vec4 of[4] = {
      __builtin_shufflevector(a02, b02, 0, 1, 4, 5), __builtin_shufflevector(a13, b13, 0, 1, 4, 5),
      __builtin_shufflevector(a02, b02, 2, 3, 6, 7), __builtin_shufflevector(a13, b13, 2, 3, 6, 7)};
  for (int lane = 0; lane < q.count; lane++) {
    const int k = q.port[lane];
    amps[k] = i0[lane];
    amps[k + 1] = i1[lane];
    store4(slopes + 2 * k, of[lane]);
  }
  if (!charging || !q.charged) return;
  Stored held[2];
  stored_in_both(q.charge, v, ef, gf, held);
  for (int side = 0; side < 2; side++) {
    const Vec4 farads = held[side].farads - q.rest_farads[side];
    const Vec4 coulombs = p[Bjt::kPolarity] * (held[side].coulombs - q.rest_coulombs[side] -
                                               q.rest_farads[side] * (v[side] - q.rest_volts[side]));
    for (int lane = 0; lane < q.count; lane++) {
      const int k = q.port[lane] + side;
      amps[k] += charging->conductance * coulombs[lane] - charging->history[k];
      slopes[2 * k + side] += charging->conductance * farads[lane];
      charging->coulombs[k] = coulombs[lane];
      charging->farads[k] = farads[lane];
      charging->volts[k] = volts[k];
    }
  }
}

// The devices made of plain exponentials, all of which are taken in one go.
// In the order evaluate_junctions takes their exponentials.
void DeviceBank::list_exponents() {
  exponents_.clear();
  int n = 0;
  auto add = [&](int port, double per_volt, double offset = 0, bool without_sign = false) {
    if (n % 4 == 0) exponents_.emplace_back();
    ExponentFour &q = exponents_.back();
    const int lane = n++ % 4;
    q.port[lane] = port;
    q.keep[lane] = without_sign ? 0x7fffffffffffffffLL : -1;
    q.per_volt[lane] = per_volt;
    q.offset[lane] = offset;
  };
  for (const Diode &d : diodes) add(d.port, d.per_volt);
  for (const DiodePair &d : pairs) add(d.port, d.per_volt, 0, true);
  for (const InputStage &d : inputs) add(d.port, d.per_volt, 0, true);
  for (const RailClamp &d : clamps) {
    add(d.port, d.per_volt, -d.high * d.per_volt);
    add(d.port, -d.per_volt, -d.low * d.per_volt);
  }
  for (const Jfet &d : jfets)
    for (int side = 0; side < 2; side++) add(d.port + side, d.polarity * kPerThermalVolt);
  for (const Ota &d : otas) {
    add(d.port, kPerThermalVolt, 0, true);
    add(d.port + 1, d.per_volt);
  }
}

void DeviceBank::evaluate_junctions(const double *volts, double *amps, double *slopes) const {
  alignas(32) double exponentials[2 * kMaxPorts + 4];
  double *out = exponentials;
  for (const ExponentFour &q : exponents_) {
    const Vec4 v = {volts[q.port[0]], volts[q.port[1]], volts[q.port[2]], volts[q.port[3]]};
    store4(out, bounded_exp((Vec4)((Int4)v & q.keep) * q.per_volt + q.offset));
    out += 4;
  }

  const double *e = exponentials;
  for (const Diode &d : diodes) {
    const double q = d.saturation * *e++;
    amps[d.port] = q - d.saturation;
    slopes[own_slope(d.port)] = q * d.per_volt;
  }
  for (const DiodePair &d : pairs) {
    const double q = *e++, back = 1 / q, c = d.saturation * (q - back);
    amps[d.port] = volts[d.port] < 0 ? -c : c;
    slopes[own_slope(d.port)] = d.saturation * (q + back) * d.per_volt;
  }
  for (const InputStage &d : inputs) {
    const double q = 2 / (1 + *e++), share = 1 - q;  // tanh, from its exponential
    if (!d.curve.share.empty()) {
      evaluate_tabled(d, volts, amps, slopes);
      continue;
    }
    amps[d.port] = volts[d.port] < 0 ? -d.most_amps * share : d.most_amps * share;
    slopes[own_slope(d.port)] = d.conductance * q * (2 - q);
  }
  for (const RailClamp &d : clamps) {
    const double up = d.saturation * *e++, down = d.saturation * *e++;
    amps[d.port] = up - down;
    slopes[own_slope(d.port)] = (up + down) * d.per_volt;
  }
  for (const Jfet &d : jfets) {
    evaluate_jfet(d, volts, e, amps, slopes);
    e += 2;
  }
  for (const Ota &d : otas) {
    evaluate_ota(d, volts, e, amps, slopes);
    e += 2;
  }
}

double DeviceBank::limit(const double *from, double *to, const Doubles &knees) const {
  double moved = 0;
  auto set = [&](int port, double x) {
    moved = std::max(moved, std::fabs(x - to[port]));
    to[port] = x;
  };
  auto junction = [&](int port, double polarity, double emission_volts) {
    set(port, polarity * limited(polarity * to[port], polarity * from[port], emission_volts,
                                 knees[port]));
  };
  for (const Diode &d : diodes) junction(d.port, 1, d.emission_volts);
  for (const DiodePair &d : pairs) {
    const double s = to[d.port] < 0 ? -1 : 1;
    set(d.port, s * limited(s * to[d.port], std::max(s * from[d.port], 0.), d.emission_volts,
                            knees[d.port]));
  }
  for (const Bjt &d : bjts) {
    junction(d.port, d.p[Bjt::kPolarity], 1 / d.p[Bjt::kForwardSlope]);
    junction(d.port + 1, d.p[Bjt::kPolarity], 1 / d.p[Bjt::kReverseSlope]);
  }
  for (const Jfet &d : jfets) {
    junction(d.port, d.polarity, kThermalVolts);
    junction(d.port + 1, d.polarity, kThermalVolts);
  }
  // its channel bends where either end crosses the threshold: stop there on the way over
  for (const Mosfet &d : mosfets)
    for (int port = d.port; port <= d.port + 1; port++) {
      const double bend = d.polarity * (d.threshold + d.shift);
      const double x = to[port] - bend, old = from[port] - bend;
      if (x * old < 0 && std::fabs(x) > d.softness && std::fabs(old) > kAtBend * d.softness)
        set(port, bend);
    }
  for (const RailClamp &d : clamps) {
    const double x = to[d.port], old = from[d.port], knee = knees[d.port];
    if (x - d.high > knee)
      set(d.port, std::min(x, d.high + limited(x - d.high, old - d.high, d.emission_volts, knee)));
    else if (-d.low - x > knee)
      set(d.port, std::max(x, -d.low - limited(-d.low - x, -d.low - old, d.emission_volts, knee)));
  }
  // each half of a tanh is a curve Newton can follow: stop at the centre between them
  auto tanh_halves = [&](int port, double wide) {
    const double x = to[port], old = from[port];
    if (x * old < 0 && (std::fabs(x) > wide || std::fabs(old) > wide)) set(port, 0);
  };
  for (const InputStage &d : inputs) tanh_halves(d.port, .5 * d.most_amps / d.conductance);
  for (const Ota &d : otas) {
    tanh_halves(d.port, kThermalVolts);
    junction(d.port + 1, 1, d.emission_volts);
  }
  for (const Triode &d : triodes) {
    set(d.port, std::min(to[d.port], from[d.port] + kTriodeStep));
    // the plate's curve bends at 0 V: stop there
    if (to[d.port + 1] < 0 && from[d.port + 1] > 0) set(d.port + 1, 0);
  }
  return moved;
}

void DeviceBank::free_steps(Doubles &most, Doubles &floor) const {
  for (const Diode &d : diodes) most[d.port] = 2 * d.emission_volts;
  for (const DiodePair &d : pairs) most[d.port] = 2 * d.emission_volts;
  for (const Bjt &d : bjts) {
    most[d.port] = 2 / d.p[Bjt::kForwardSlope];
    most[d.port + 1] = 2 / d.p[Bjt::kReverseSlope];
  }
  for (const Jfet &d : jfets) most[d.port] = most[d.port + 1] = 2 * kThermalVolts;
  for (const Mosfet &d : mosfets) most[d.port] = most[d.port + 1] = d.softness;
  for (const InputStage &d : inputs) most[d.port] = .5 * d.most_amps / d.conductance;
  for (const Ota &d : otas) most[d.port] = kThermalVolts, most[d.port + 1] = 2 * d.emission_volts;
  for (const RailClamp &d : clamps) most[d.port] = 2 * d.emission_volts;
  for (const Triode &d : triodes) {
    most[d.port] = kTriodeStep;
    most[d.port + 1] = HUGE_VAL;
    floor[d.port + 1] = 0;
  }
}

void DeviceBank::find_knees(const Doubles &resistance, Doubles &knees) const {
  auto junction = [&](int port, double saturation, double emission_volts) {
    knees[port] = knee_of(resistance[port], saturation, emission_volts);
  };
  for (const Diode &d : diodes) junction(d.port, d.saturation, d.emission_volts);
  for (const DiodePair &d : pairs) junction(d.port, d.saturation, d.emission_volts);
  for (const Bjt &d : bjts) {
    junction(d.port, d.p[Bjt::kSaturation], 1 / d.p[Bjt::kForwardSlope]);
    junction(d.port + 1, d.p[Bjt::kSaturation], 1 / d.p[Bjt::kReverseSlope]);
  }
  for (const Jfet &d : jfets)
    for (int q = 0; q < 2; q++) junction(d.port + q, d.saturation, kThermalVolts);
  for (const Ota &d : otas) junction(d.port + 1, d.saturation, d.emission_volts);
  for (const RailClamp &d : clamps) junction(d.port, d.saturation, d.emission_volts);
}

void DeviceBank::set_supply(double share) {
  for (RailClamp &d : clamps) d.set_supply(share);
  list_exponents();
}

Doubles DeviceBank::lead_limits() const {
  Doubles lead(kMaxPorts + 4, 0.);
  for (const Diode &d : diodes) lead[d.port] = kEFolds * d.emission_volts;
  for (const DiodePair &d : pairs) lead[d.port] = kEFolds * d.emission_volts;
  for (const Bjt &d : bjts) {
    lead[d.port] = kEFolds * 1 / d.p[Bjt::kForwardSlope];
    lead[d.port + 1] = kEFolds * 1 / d.p[Bjt::kReverseSlope];
  }
  for (const Jfet &d : jfets) lead[d.port] = lead[d.port + 1] = kEFolds * kThermalVolts;
  for (const Mosfet &d : mosfets) lead[d.port] = lead[d.port + 1] = kEFolds * kGateLead;
  for (const InputStage &d : inputs) lead[d.port] = kEFolds * .5 * d.most_amps / d.conductance;
  for (const Ota &d : otas) {
    lead[d.port] = kEFolds * kThermalVolts;
    lead[d.port + 1] = kEFolds * d.emission_volts;
  }
  for (const RailClamp &d : clamps) lead[d.port] = kEFolds * d.emission_volts;
  for (const Triode &d : triodes) lead[d.port] = lead[d.port + 1] = kEFolds * kTriodeLead;
  return lead;
}

// A transistor's collector and a triode's plate: every other port bends within a volt.
void DeviceBank::find_straights(const Doubles &knees, std::vector<Straight> &found) const {
  for (const Bjt &d : bjts)
    found[d.port + 1] = {d.p[Bjt::kPolarity], knees[d.port + 1] - kShut / d.p[Bjt::kReverseSlope]};
  for (const Triode &d : triodes) found[d.port + 1] = {-1, -kPlateStraight};
}

}  // namespace solum
