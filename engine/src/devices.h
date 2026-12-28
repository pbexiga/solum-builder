// The nonlinear parts. Each has one or two ports; from the ports' volts it gives their currents
// and the slopes of those currents. `amps[port]` flows into the port; `slopes[2 * port + q]` is
// d amps[port] / d volts of the even (q 0) or odd (q 1) port of the pair it is in. A device
// with two ports has them on such a pair.
#pragma once
#include <vector>

#include "simd.h"

namespace solum {

constexpr double kThermalVolts = 0.025864926;  // kT/q at ngspice's 27 C
constexpr double kPerThermalVolt = 1 / kThermalVolts;
constexpr int kMaxPorts = 64;

// The ports a device has: `first`, and the one after it when `two`.
struct PortSpan {
  int first;
  bool two;
  int last() const { return first + two; }
};

// Where a port's current is nearly a straight line of its volts: `sign` x volts under `below`.
struct Straight {
  double sign, below;
  bool at(double volts) const { return sign * volts < below; }
};

struct Diode {
  int port;
  double saturation, emission_volts;  // IS, N kT/q
  double per_volt = 0;  // 1 / emission_volts, see DeviceBank::renumber
};

// Two equal diodes back to back.
struct DiodePair {
  int port;
  double saturation, emission_volts;
  double per_volt = 0;  // 1 / emission_volts, see DeviceBank::renumber
};

// Gummel-Poon. Port 0 is base-emitter, port 1 base-collector.
struct Bjt {
  enum Parameter {
    kPolarity,       // 1 for NPN, -1 for PNP
    kSaturation,     // IS
    kForwardSlope,   // 1 / (NF kT/q)
    kReverseSlope,   // 1 / (NR kT/q)
    kForwardLoss,    // 1 / BF
    kReverseLoss,    // 1 / BR
    kEmitterLeak,    // ISE
    kEmitterLeakSlope,    // 1 / (NE kT/q)
    kCollectorLeak,       // ISC
    kCollectorLeakSlope,  // 1 / (NC kT/q)
    kForwardEarly,        // 1 / VAF
    kReverseEarly,        // 1 / VAR
    kForwardKnee,         // 1 / IKF
    kReverseKnee,         // 1 / IKR
    kKneePower,           // NKF
    kParameters
  };
  // The charge its two junctions hold.
  enum Charge {
    kEmitterFarads,       // CJE, at 0 V
    kEmitterBarrier,      // VJE
    kEmitterGrading,      // MJE
    kCollectorFarads,     // CJC
    kCollectorBarrier,    // VJC
    kCollectorGrading,    // MJC
    kStraightFrom,        // FC: past this share of its barrier a capacitance is a straight line
    kTransit,             // TF, seconds
    kChargeParameters
  };
  int port;
  double p[kParameters];
  double charge[kChargeParameters];
  bool holds_charge() const {
    return charge[kEmitterFarads] > 0 || charge[kCollectorFarads] > 0 || charge[kTransit] > 0;
  }
};

// Shichman-Hodges. Port 0 is gate-source, port 1 gate-drain.
struct Jfet {
  int port;
  double polarity;  // 1 for N-channel, -1 for P-channel
  double pinch_off, gain, lambda, saturation;   // VTO, BETA, LAMBDA, IS
};

// ngspice's VDMOS, without its body diode (a diode of its own). Port 0 is gate-source, port 1
// gate-drain.
struct Mosfet {
  int port;
  double polarity;  // 1 for N-channel, -1 for P-channel
  double threshold, gain, lambda, theta;  // VTO of an N-channel, KP, LAMBDA, THETA
  double softness, shift;                 // KSUBTHRES, SUBSHIFT: how it turns on
  double triode;                          // MTRIODE
  // The gate-drain capacitance falls from one value to another as the drain rises past the gate;
  // with `swing` 0 it stays as it rests.
  double swing = 0, middle = 0, bend = 1;  // farads either side of `middle`, and A
  double rest_volts = 0, rest_coulombs = 0, rest_farads = 0;
  double gate_drain_farads(double volts) const;
  double gate_drain_coulombs(double volts) const;
};

// An op-amp's input pair: volts between its inputs to current, at most the tail's.
struct InputStage {
  int port;
  double conductance, most_amps;
  // The share of the tail current by input volts, tabled, when the pair isn't a plain tanh.
  struct Curve {
    double span = 0, step = 0;
    Doubles share, slope;  // slope a table step
  } curve;
  // Emitter resistors: vd = 2 kT/q t + knee_volts tanh t. Some makers' cards have them a little
  // below 0: knee_volts must be above -2 kT/q.
  static Curve bipolar_curve(double knee_volts);
  // A JFET pair's square law.
  static Curve jfet_curve(double beta, double tail);
  double per_volt = 0;  // 2 conductance / most_amps
};

// An OTA. Port 0 is its inputs, port 1 its bias pin's junction to V-. The current into the pin is
// what the inputs share out: port 1 takes all of it, port 0 what they steer to the output.
struct Ota {
  int port;
  double saturation, emission_volts;  // the pin's junction: IS, N kT/q
  double per_volt = 0;  // 1 / emission_volts, see DeviceBank::renumber
};

// What keeps an op-amp's output inside its supply: a diode to each rail.
struct RailClamp {
  int port;
  double saturation, emission_volts;  // IS, N kT/q
  double headroom_high, headroom_low;
  double half_supply;  // at rest
  double high = 0, low = 0;
  void set_supply(double share);  // `share` of the supply is up
  double per_volt = 0;  // 1 / emission_volts, see DeviceBank::renumber
};

// Dempwolf's triode. Port 0 is grid-cathode, port 1 plate-cathode. Three currents of one form,
// gain (ln(1 + exp(sharpness x)) / sharpness)^power with x = grid volts + by_plate plate volts,
// side by side so they are worked out at once: the cathode's at high plate volts and at low,
// blended by them, and the grid's.
struct Triode {
  enum Lane { kHigh, kLow, kGrid, kSpare };
  int port;
  Vec4 gain, by_plate, power, sharpness;
  double blend_volts;
  Vec4 per_sharpness = {};
};

// Playing, a transistor's junctions (and a MOSFET's gate-drain capacitance) also take the current
// that changes their charge. The linear
// network has each junction's capacitance where it rests; what the devices add is the charge
// beyond that, by the trapezoidal rule: conductance x charge - history.
struct Charging {
  double conductance;     // 2 x the rate
  const double *history;  // by port: conductance x the charge before + the current before
  // By port, left by the last evaluation: the charge, its slope and the volts they are at.
  double *coulombs, *farads, *volts;
};

// Every nonlinear part of a circuit.
class DeviceBank {
 public:
  std::vector<Diode> diodes;
  std::vector<DiodePair> pairs;
  std::vector<Bjt> bjts;
  std::vector<Jfet> jfets;
  std::vector<Mosfet> mosfets;
  std::vector<InputStage> inputs;
  std::vector<Ota> otas;
  std::vector<RailClamp> clamps;
  std::vector<Triode> triodes;

  // The devices' ports, in port order.
  std::vector<PortSpan> spans() const;
  bool hold_charge() const;
  // Give every port its new number, then get ready to be evaluated.
  void renumber(const std::vector<int> &new_port);

  // Without `charging` as at rest, where no charge moves.
  void evaluate(const double *volts, double *amps, double *slopes,
                const Charging *charging = nullptr) const;
  // The circuit rests here: from here on, charges are what's beyond the capacitance at rest.
  void set_rest(const double *volts);
  // Hold back a solver step from `from` to `to` where a device's curve is too sharp to follow.
  // `knees`: see below. The most a port was moved by.
  double limit(const double *from, double *to, const Doubles &knees) const;
  // How far a port may move without `limit` holding it back, and the volts under which it may.
  void free_steps(Doubles &most, Doubles &floor) const;
  // By port, the volts where its junction starts to conduct, for the resistance the circuit shows
  // it. That goes by the rate, so each solver keeps its own: the devices are shared.
  void find_knees(const Doubles &resistance, Doubles &knees) const;
  void set_supply(double share);
  // How far each port's start may be moved ahead of the last sample: about an e-fold.
  Doubles lead_limits() const;
  // By port.
  void find_straights(const Doubles &knees, std::vector<Straight> &found) const;

 private:
  struct BjtFour {
    Vec4 p[Bjt::kParameters];
    Vec4 charge[Bjt::kChargeParameters];
    Vec4 binomial[7];  // of (1 + u)^kKneePower
    Vec4 rest_volts[2] = {}, rest_coulombs[2] = {}, rest_farads[2] = {};
    int port[4];
    int count = 0;
    bool charged = false;  // all of them hold charge, or none
  };
  std::vector<BjtFour> fours_;
  // Four of the exponentials the other junctions need: of volts x per_volt + offset, their sign
  // dropped where `keep` drops it.
  struct ExponentFour {
    Vec4 per_volt, offset;
    Int4 keep;
    int port[4];
  };
  std::vector<ExponentFour> exponents_;

  template <class Visit>
  void each_port(Visit visit);
  void evaluate_bjts(const BjtFour &q, const double *volts, double *amps, double *slopes,
                     const Charging *charging) const;
  void list_exponents();
  void evaluate_junctions(const double *volts, double *amps, double *slopes) const;
};

}  // namespace solum
