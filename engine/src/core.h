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
#include "strain.h"

namespace solum {

// How finely a circuit is played: normal mode, but where light mode says otherwise.
struct Care {
  int finest = 8;         // the most parts a hard sample is taken in
  int allowance = 1;      // times the solver steps a sample may take, on average
  double treble = 21000;  // hertz: where the warp filter stops putting the treble right
};

class Core {
 public:
  Core(Circuit circuit, double rate, const Care &care = {});
  Core(const Core &) = delete;  // the solver holds on to the devices and the kernel
  Core &operator=(const Core &) = delete;

  int states() const { return network_.step().states; }
  int ports() const { return ports_; }
  int probes() const { return network_.step().probes; }  // heard now
  int knobs() const { return (int)knob_ohms_.size(); }

  // False when an ohms isn't above 0: nothing changes.
  bool set_knobs(const double *ohms);
  // Which of the circuit's probes are heard, and in what order; all of them at first. Below, a
  // probe is its place among those.
  void set_probes(const int *which, int count);
  // Go to the operating point. False when it wasn't found.
  bool rest();
  // A probe's volts with no input, from the state now.
  double probe_volts(int probe) const;
  // `out`: n x probes.
  void run(const double *in, double *out, int n);
  // How far from a small signal each of the last run's samples was (see Strain).
  const Doubles &strain() const { return strain_; }
  // The discrete circuit linearised at the present point: just what a small signal hears.
  std::complex<double> transfer(int probe, double hertz) const;
  const solum_engine_counts &counts() const { return counts_; }
  // The element that was furthest from settling the last time a sample couldn't be solved, since
  // the last rest(); "" when there was none.
  const char *trouble() const { return trouble_ < 0 ? "" : owners_[trouble_].c_str(); }

 private:
  // One sample's results in `row_`; the ports' in volts_ and amps_, the reactances' in state_.
  enum class Solved { no, at_once, in_finer_steps };

  template <class Settle>
  bool raise_supply(Settle settle);
  bool settle_with_supply(double share);
  void go_to_rest();
  Solved solve_sample(double in);
  // The junctions' charges, before a step by `solver` and after it.
  struct Charges {
    Doubles coulombs, amps;
  };
  void start_charging(PortSolver &solver, double rate, const Charges &before);
  void finish_charging(double rate, Charges &charges);
  void open_row(const Network &network, double in, const Doubles &state, const Doubles &held);
  // Without the ports' volts when nothing will ask for them.
  void close_row(const Network &network, Doubles &state, Doubles &held, bool with_ports);
  void lead_ports();
  bool solve_ports(int most_steps);
  bool solve_in_stages();
  bool solve_in_finer_steps(double in);
  bool drifted() const;
  void spend(int steps);

  double rate_;
  DeviceBank devices_;
  int ports_;
  std::vector<std::string> owners_;  // by port, the element's name
  int trouble_ = -1;                 // a port, see trouble()
  Network network_;
  int finer_;                // steps a hard sample is taken in
  Network finer_network_;    // the same circuit at that many times the rate
  std::vector<PortBlock> blocks_;
  PortSolver solver_, finer_solver_;
  int stretch_steps_;        // solver steps a stretch of samples may take, see kStretch
  int finer_most_;           // and of those, the ones in finer steps
  bool finer_knobs_moved_ = false;
  Doubles knob_ohms_;
  Doubles lead_limits_;

  Doubles before_;                       // the states a step ago, its room
  int unchecked_ = 0;                    // samples since the inverse was checked
  Doubles state_;                        // the reactances' history
  Doubles held_, finer_held_;  // and that of the capacitors across the ports
  Doubles driving_;                      // what a step's matrix multiplies, see StepMatrix
  Doubles across_;                       // the volts across them
  Doubles finer_state_, finer_across_;
  Charges charges_, finer_charges_;
  Doubles charge_history_;
  Doubles held_coulombs_, held_farads_, held_volts_;// see Charging
  double heard_in_ = 0;                  // the input at the last sample solved
  Doubles volts_, amps_;                 // the ports'
  Doubles volts_before_;                 // one sample ago
  Doubles rest_state_, rest_volts_, rest_amps_;
  Doubles rest_kernel_, rest_open_;
  Doubles row_;                          // a step's results: ports, padded, states, probes
  Doubles heard_;                        // the probes' volts at the last sample solved
  int stretch_left_ = 0, steps_left_ = 0, finer_left_ = 0;  // samples and steps, see kStretch
  Strain strain_now_;
  Doubles strain_;
  solum_engine_counts counts_{};
};

}  // namespace solum
