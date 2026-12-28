// The linear part of the circuit, solved once: what every port, probe, reactance and knob sees
// of every state, source and port.
#pragma once
#include <Eigen/Dense>
#include <vector>

#include "circuit.h"

namespace solum {

// A step of the discretised circuit:
//   port volts   = kernel amps + open-circuit volts
//   next states  = by the same matrix, from [states, input, 1, amps]
//   probe volts  = likewise
// stored by columns [states | input | 1 | ports], rows [ports, padded | states | probes heard].
struct StepMatrix {
  int ports = 0, states = 0, probes = 0;
  int stride = 0;  // rows with every probe heard, padded for the vectors
  Doubles data;

  const double *column(int c) const { return data.data() + (std::size_t)c * stride; }
  const double *input() const { return column(states); }
  const double *constant() const { return column(states + 1); }
  const double *kernel() const { return column(states + 2); }
  int columns() const { return states + 2 + ports; }
  int first_state() const { return padded(ports); }
  int first_probe() const { return first_state() + states; }
  int rows_after_ports() const { return padded(states + probes); }
};

class Network {
 public:
  // Throws std::invalid_argument when the circuit has no solution.
  Network(const Circuit &circuit, double rate);

  // Port k from now on is what was port `old_port[k]`.
  void reorder_ports(const std::vector<int> &old_port);
  // How much a port's current moves another port's volts, playing.
  double kernel(int port, int from) const { return playing_(port, first_port_column() + from); }

  // The step with these ohms at the knobs.
  void set_knobs(const Doubles &ohms);
  // Which of the circuit's probes the step has, in this order.
  void set_probes(const int *which, int count);
  const StepMatrix &step() const { return step_; }

  double rest_volts_across(int j, double state) const {
    return inductor_[j] ? 0 : state / companion_[j];
  }
  // The volts across every reactance, from its states a sample apart...
  void volts_across(const double *state, const double *next, double *across) const {
    for (int j = 0; j < states_; j += 4)
      store4(across + j,
             (load4(next + j) + load4(&sign_[j]) * load4(state + j)) * load4(&over_[j]));
  }
  // ...and our states as `other`'s, the same circuit at another rate, with these volts across.
  void states_at(const Network &other, const double *state, const double *volts,
                 double *out) const {
    for (int j = 0; j < states_; j += 4)
      store4(out + j, load4(state + j) + (load4(&other.companion_[j]) - load4(&companion_[j])) *
                                             load4(volts + j));
  }

  // The capacitors across the ports: 2 C / step, what multiplies the volts in the trapezoidal rule.
  // Their history flows like the port's own current, so the matrix needs neither row nor column
  // for them.
  const double *port_companion() const { return port_companion_.data(); }

  // The circuit at rest with the same knobs; call it before the next three.
  void update_rest() { apply_knobs(resting_, resting_now_); }
  // A port's volts with no device current, and what each port's current adds.
  double rest_open(int port) const { return resting_now_(port, states_ + 1); }
  double rest_kernel(int port, int from) const {
    return resting_now_(port, first_port_column() + from);
  }
  // Every reactance's state at rest, for these port currents.
  void rest_states(const Doubles &amps, Doubles &states) const;
  // The operating point on the whole network with the devices' slopes in it, from `volts` near
  // it. A part fed through a diode (a pedal's reverse protection) sees 1e12 ohms in the reduced
  // equations: their rounding is worth tens of millivolts there, and can pass for an answer that
  // isn't one. True when it settled to a microvolt; otherwise nothing is changed.
  bool polish_rest(const DeviceBank &devices, Doubles &volts,
                   Doubles &amps, Doubles &states) const;
  // The same from nothing, at this share of the supply: as many rounds as it takes, each no
  // longer than the devices' curves let it be.
  bool settle_rest(const DeviceBank &devices, const Doubles &knees, double share, Doubles &volts,
                   Doubles &amps, Doubles &states) const;

 private:
  int first_port_column() const { return states_ + 2; }
  // `knees` null: from near it.
  bool rest_rounds(const DeviceBank &devices, double share, const Doubles *knees,
                   Doubles &volts, Doubles &amps,
                   Doubles &states) const;
  Eigen::MatrixXd reduced(const Circuit &circuit, bool at_rest);
  double rest_history(int j, double volts) const;
  void apply_knobs(const Eigen::MatrixXd &drawn, Eigen::MatrixXd &out);
  void fill_step();
  void fill_probes();

  int states_, ports_, probes_, knobs_;
  Doubles companion_;  // each reactance's conductance in the trapezoidal rule
  std::vector<bool> inductor_;
  Doubles port_companion_;
  Doubles sign_, over_;  // -1 for an inductor, else 1; 1 / (2 companion)
  Doubles drawn_siemens_;
  // rows [ports probes reactances knobs], columns [reactances input 1 ports knobs]
  Eigen::MatrixXd playing_, resting_;
  // The whole network at rest, the knobs as drawn: matrix x = driven [... 1 ports knobs],
  // [ports probes reactances knobs] = read x.
  Eigen::MatrixXd whole_, whole_driven_, whole_read_;
  // with the knobs taken in: rows and columns without them
  Eigen::MatrixXd playing_now_, resting_now_;
  StepMatrix step_;
  std::vector<int> heard_;  // of the circuit's probes, those in the step
  // set_knobs' own room, so a turning knob asks for no memory
  Eigen::VectorXd change_;
  Eigen::MatrixXd loop_, knob_volts_, knob_gain_;
  Eigen::PartialPivLU<Eigen::MatrixXd> knob_lu_;
};

}  // namespace solum
