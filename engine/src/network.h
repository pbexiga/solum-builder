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
// stored by columns [states | input | 1 | ports], rows [ports | states | probes].
struct StepMatrix {
  int ports = 0, states = 0, probes = 0;
  int stride = 0;  // rows, padded for the vectors
  std::vector<double> data;

  const double *column(int c) const { return data.data() + (std::size_t)c * stride; }
  const double *input() const { return column(states); }
  const double *constant() const { return column(states + 1); }
  const double *kernel() const { return column(states + 2); }
  int columns() const { return states + 2 + ports; }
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
  void set_knobs(const std::vector<double> &ohms);
  const StepMatrix &step() const { return step_; }

  // The circuit at rest with the same knobs; call it before the next three.
  void update_rest() { apply_knobs(resting_, resting_now_); }
  // A port's volts with no device current, and what each port's current adds.
  double rest_open(int port) const { return resting_now_(port, states_ + 1); }
  double rest_kernel(int port, int from) const {
    return resting_now_(port, first_port_column() + from);
  }
  // Every reactance's state at rest, for these port currents.
  void rest_states(const std::vector<double> &amps, std::vector<double> &states) const;
  // The same three, polished on the whole network with the devices' slopes in it. A part fed
  // through a diode (a pedal's reverse protection) sees 1e12 ohms in the reduced equations, and
  // their rounding is worth tens of millivolts there. True when it settled to a microvolt;
  // otherwise nothing is changed.
  bool polish_rest(const DeviceBank &devices, std::vector<double> &volts,
                   std::vector<double> &amps, std::vector<double> &states) const;

 private:
  int first_port_column() const { return states_ + 2; }
  Eigen::MatrixXd reduced(const Circuit &circuit, bool at_rest);
  double rest_history(int j, double volts) const;
  void apply_knobs(const Eigen::MatrixXd &drawn, Eigen::MatrixXd &out);
  void fill_step();

  int states_, ports_, probes_, knobs_;
  std::vector<double> companion_;  // each reactance's conductance in the trapezoidal rule
  std::vector<bool> inductor_;
  std::vector<double> drawn_siemens_;
  // rows [ports probes reactances knobs], columns [reactances input 1 ports knobs]
  Eigen::MatrixXd playing_, resting_;
  // The whole network at rest, the knobs as drawn: matrix x = driven [... 1 ports knobs],
  // [ports probes reactances knobs] = read x.
  Eigen::MatrixXd whole_, whole_driven_, whole_read_;
  // with the knobs taken in: rows and columns without them
  Eigen::MatrixXd playing_now_, resting_now_;
  StepMatrix step_;
  // set_knobs' own room, so a turning knob asks for no memory
  Eigen::VectorXd change_;
  Eigen::MatrixXd loop_, knob_volts_, knob_gain_;
  Eigen::PartialPivLU<Eigen::MatrixXd> knob_lu_;
};

}  // namespace solum
