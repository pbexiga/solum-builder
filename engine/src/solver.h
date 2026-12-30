// Newton's method on the circuit's nonlinear ports, once a sample:
//   volts = open + K amps(volts)
// `open`: the ports' volts with no device current. K: the kernel, what each port's current adds
// to every port's volts.
#pragma once
#include <cstdint>
#include <vector>

#include "devices.h"

namespace solum {

// Devices that act on each other: solved together. The ports `first` to `first + ports`.
struct PortBlock {
  int first, ports;
  int first_span, last_span;  // in DeviceBank::spans(), last not included
};

class PortSolver {
 public:
  // `blocks`: in signal order. A block acts on later ones only.
  PortSolver(DeviceBank &devices, std::vector<PortBlock> blocks, int ports);

  // A new kernel, by columns `stride` apart; `stride` is at least the padded port count.
  void set_kernel(const double *kernel, int stride);

  // What the devices' charges need of this sample; none until it's first set.
  void set_charging(const Charging &charging) {
    charging_ = charging;
    charged_ = true;
  }
  void no_charging() { charged_ = false; }

  // Both start from `volts` and leave the solution there and in `amps`. They give the steps
  // used, or most_steps + 1 when they ran out.
  // For playing: carries the inverse of the Jacobian from sample to sample.
  int solve(const double *open, double *volts, double *amps, int most_steps, double tolerance);
  // For the operating point: every step solved from nothing.
  int solve_afresh(const double *open, double *volts, double *amps, int most_steps,
                   double tolerance);
  // For a sample `solve` ran out of steps on: from the solved `volts` of the sample before, move
  // `open` to this one's in stages, each solved afresh and halved when it fails.
  int solve_in_stages(const double *open, double *volts, double *amps, int most_steps,
                      double tolerance);
  // After one of these ran out: the port that conducts and was still moving most, or -1.
  int furthest() const;

  // The devices' slopes where they were last evaluated, and what each port sees, in siemens.
  const Doubles &slopes() const { return slopes_; }
  const Doubles &own_conductance() const { return own_conductance_; }

  // By port, for the kernel as last set (see DeviceBank::find_knees).
  const Doubles &knees() const { return knees_; }

  // Forget the carried inverse: the next solve starts from the kernel.
  void forget() { stale_ = true; }

 private:
  static constexpr int kRoom = kMaxPorts + 8;
  static constexpr int kPending = 8;  // corrections written into the inverse together

  void evaluate(const double *volts) {
    devices_.evaluate(volts, work_.device_amps, slopes_.data(), charged_ ? &charging_ : nullptr);
  }
  void fill_rows();
  // How strongly a port conducts now, against the resistance it sees. Below kConducting its
  // equation is linear, so its volts are already exact.
  double conduction(int port, const Doubles &resistance) const;
  // Whether this step, which has just reached `volts`, was the last one needed.
  bool settled(const double *volts, const double *step, const Doubles &resistance,
               double tolerance) const;

  // One step each, from work_.device_amps and slopes_ at `volts`. True when it has settled.
  bool afresh_step(const double *open, double *volts, double *amps, double tolerance);
  bool carried_step(const double *open, double *volts, double *amps, double tolerance);
  void block_step(const PortBlock &b, const double *rows);

  void start_inverse();
  void find_moved(double slack);
  int pairs_moved() const;
  void follow_slopes();
  void follow(int port);
  void follow_both(int pair);
  void followed(int port);
  void add_column(double *to, int c, double x) const;
  void take_row(double *to, int r) const;
  void write_corrections();
  void measure_within();
  void through(const double *g0, const double *g1, const double *x, const double *z,
               double *y) const;

  DeviceBank &devices_;
  Charging charging_{};
  bool charged_ = false;
  std::vector<PortBlock> blocks_;
  std::vector<PortSpan> spans_;
  int ports_;
  std::vector<int> partner_;  // a port's other port in its device, or -1
  Doubles knees_;
  std::vector<Straight> straights_;  // by port

  const double *kernel_ = nullptr;
  int stride_ = 0;
  Doubles slopes_;  // the devices' now, as DeviceBank::evaluate leaves them

  // The kernel by rows, block by block: K, K with each device's two columns swapped, identity.
  Doubles rows_;
  std::vector<std::size_t> rows_at_;
  Doubles own_resistance_;    // the kernel's diagonal
  Doubles own_conductance_;
  Doubles block_resistance_;  // the largest in a port's column within its block

  // (I - K G)^-1 K by columns, for the slopes G it was last put right for.
  Doubles inverse_, followed_[2];
  // corrections to the inverse not written into it yet: left right^T for each
  alignas(64) double left_[kPending][kRoom], right_[kPending][kRoom];
  int pending_ = 0;
  Doubles within_[2];  // the inverse from the even and the odd port of a port's pair
  std::uint64_t moved_ = 0;  // the ports whose devices' slopes to them have moved
  Doubles free_, floor_;
  Doubles resistance_;  // the largest in a port's column of K
  bool stale_ = true;

  // A step's room, kept here so it isn't cleared every time. Padding stays 0 where it's read.
  struct Work {
    alignas(64) double device_amps[kRoom], next[kRoom], step[kRoom], residual[kRoom];
    alignas(64) double total[kRoom], missed[kRoom], kept[kRoom];
    alignas(64) double drift[2][kRoom], zero[kRoom];
    alignas(64) double own_slope[kRoom], cross_slope[kRoom];
    alignas(64) double matrix[kMaxPorts * kMaxPorts];
  } work_{};
};

}  // namespace solum
