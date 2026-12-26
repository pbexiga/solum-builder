// The nonlinear parts. Each has one or two ports; from the ports' volts it gives their currents
// and the slopes of those currents. `amps[port]` flows into the port; `slopes[2 * port + q]` is
// d amps[port] / d volts of the device's port q.
#pragma once
#include <vector>

#include "simd.h"

namespace solum {

constexpr double kThermalVolts = 0.025864926;  // kT/q at ngspice's 27 C
constexpr int kMaxPorts = 64;

// The ports a device has: `first`, and the one after it when `two`.
struct PortSpan {
  int first;
  bool two;
  int last() const { return first + two; }
};

struct Diode {
  int port;
  double saturation, emission_volts;  // IS, N kT/q
  double knee = 0;
};

// Two equal diodes back to back.
struct DiodePair {
  int port;
  double saturation, emission_volts;
  double knee = 0;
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
  int port;
  double p[kParameters];
  double knee[2] = {0, 0};
};

// Shichman-Hodges. Port 0 is gate-source, port 1 gate-drain.
struct Jfet {
  int port;
  double polarity;  // 1 for N-channel, -1 for P-channel
  double pinch_off, gain, lambda, saturation;   // VTO, BETA, LAMBDA, IS
  double knee[2] = {0, 0};
};

// An op-amp's input pair: volts between its inputs to current, at most the tail's.
struct InputStage {
  int port;
  double conductance, most_amps;
  // The share of the tail current by input volts, tabled, when the pair isn't a plain tanh.
  struct Curve {
    double span = 0, step = 0;
    std::vector<double> share, slope;  // slope a table step
  } curve;
  // Emitter resistors: vd = 2 kT/q t + knee_volts tanh t. Some makers' cards have them a little
  // below 0: knee_volts must be above -2 kT/q.
  static Curve bipolar_curve(double knee_volts);
  // A JFET pair's square law.
  static Curve jfet_curve(double beta, double tail);
};

// What keeps an op-amp's gain node inside its supply: a hard diode to each rail.
struct RailClamp {
  int port;
  double headroom_high, headroom_low;
  double half_supply;  // at rest
  double high = 0, low = 0, knee = 0;
  void set_supply(double share);  // `share` of the supply is up
};

// Dempwolf's triode, two sets of constants blended by plate volts. Port 0 is grid-cathode,
// port 1 plate-cathode.
struct Triode {
  int port;
  struct Space {
    double gain, mu, power, sharpness;
  } high, low;
  double grid_gain, grid_power, grid_sharpness;
  double blend_volts;
};

// Every nonlinear part of a circuit.
class DeviceBank {
 public:
  std::vector<Diode> diodes;
  std::vector<DiodePair> pairs;
  std::vector<Bjt> bjts;
  std::vector<Jfet> jfets;
  std::vector<InputStage> inputs;
  std::vector<RailClamp> clamps;
  std::vector<Triode> triodes;

  // The devices' ports, in port order.
  std::vector<PortSpan> spans() const;
  // Give every port its new number, then get ready to be evaluated.
  void renumber(const std::vector<int> &new_port);

  void evaluate(const double *volts, double *amps, double *slopes) const;
  // Hold back a solver step from `from` to `to` where a device's curve is too sharp to follow.
  // The most a port was moved by.
  double limit(const double *from, double *to) const;
  // Where each junction starts to conduct, for the resistance the circuit shows its port.
  void set_knees(const std::vector<double> &resistance);
  void set_supply(double share);
  // How far each port's start may be moved ahead of the last sample: about an e-fold.
  std::vector<double> lead_limits() const;

 private:
  struct BjtFour {
    Vec4 p[Bjt::kParameters];
    int port[4];
    int count = 0;
  };
  std::vector<BjtFour> fours_;

  template <class Visit>
  void each_port(Visit visit);
  void evaluate_bjts(const BjtFour &q, const double *volts, double *amps, double *slopes) const;
  void evaluate_junctions(const double *volts, double *amps, double *slopes) const;
};

}  // namespace solum
