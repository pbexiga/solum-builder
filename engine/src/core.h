// The circuit at one rate: its state, moved on a sample at a time.
#pragma once
#include <complex>
#include <string>
#include <vector>

#include "../solum_engine.h"
#include "circuit.h"
#include "network.h"
#include "order.h"
#include "solver.h"

namespace solum {

class Core {
 public:
  Core(Circuit circuit, double rate);
  Core(const Core &) = delete;  // the solver holds on to the devices and the kernel
  Core &operator=(const Core &) = delete;

  int states() const { return (int)state_.size(); }
  int ports() const { return ports_; }
  int probes() const { return network_.step().probes; }
  int knobs() const { return (int)knob_ohms_.size(); }

  // False when an ohms isn't above 0: nothing changes.
  bool set_knobs(const double *ohms);
  // Go to the operating point. False when it wasn't found to the last microvolt.
  bool rest();
  // A probe's volts with no input, from the state now.
  double probe_volts(int probe) const;
  // `out`: n x probes.
  void run(const double *in, double *out, int n);
  // The discrete circuit linearised at the present point: just what a small signal hears.
  std::complex<double> transfer(int probe, double hertz) const;
  const solum_engine_counts &counts() const { return counts_; }

 private:
  bool settle_with_supply(double share);
  void raise_supply();
  void go_to_rest();
  void solve_ports(const double *open);

  double rate_;
  DeviceBank devices_;
  int ports_;
  Network network_;
  std::vector<PortBlock> blocks_;
  PortSolver solver_;
  std::vector<double> knob_ohms_;
  std::vector<double> lead_limits_;

  std::vector<double> state_;            // the reactances' history
  std::vector<double> volts_, amps_;     // the ports'
  std::vector<double> volts_before_;     // one sample ago
  std::vector<double> rest_state_, rest_volts_, rest_amps_;
  std::vector<double> rest_kernel_, rest_open_;
  std::vector<double> row_;  // a step's results: ports, states, probes
  solum_engine_counts counts_{};
};

}  // namespace solum
