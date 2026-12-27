#include "solver.h"

#include <algorithm>
#include <cmath>

namespace solum {
namespace {

constexpr double kConducting = 1e-5;
constexpr double kPivot = 1e-9;      // smaller than this isn't divided by
constexpr double kSettled = 1e-9;    // volts the limiter may move a port by in a last step
// Newton's error after a step goes by the step's square over the volts its port's curve bends in: a
// millivolt on a junction (26 mV) leaves as much as this many on a port that is nearly straight.
constexpr double kStraighter = 20;
constexpr double kSlack = .1;        // how far slopes may drift before the inverse follows them
constexpr double kTightSlack = 1e-3; // the same once a sample is slow to settle
constexpr int kLooseSteps = 3;
constexpr double kSecondPass = 1e-5; // volts; a drift worth more is put in the step itself
constexpr int kStageSteps = 20;      // more only cycles: half the stage gets there sooner
constexpr double kLeastStage = 1e-6;
constexpr double kMostMoved = .75;   // with more of the devices moving, solving afresh is cheaper

// Solve A x = x over the ports in `on` (those that conduct: the others' columns are the
// identity's to within 1e-5), then the ports in `off` from them. A by rows of W. The pivots stay
// on the diagonal: I - K G has them well away from 0 in these circuits. False if one isn't.
template <int W>
bool eliminate(double *__restrict a, double *__restrict x, const int *on, int n_on, const int *off,
               int n_off) {
  double inverse[kMaxPorts];
  for (int j = 0; j < n_on; j++) {
    const int c = on[j];
    const double *pivot = a + c * W;
    if (!(std::fabs(pivot[c]) > kPivot)) return false;
    inverse[j] = 1 / pivot[c];
    for (int k = j + 1; k < n_on; k++) {
      const int r = on[k];
      double *row = a + r * W;
      const double f = row[c] * inverse[j];
      x[r] -= f * x[c];
      for (int q = c & ~3; q < W; q += 4) store4(row + q, load4(row + q) - f * load4(pivot + q));
    }
  }
  for (int j = n_on - 1; j >= 0; j--) {
    const double *row = a + on[j] * W;
    double sum = x[on[j]];
    for (int k = j + 1; k < n_on; k++) sum -= row[on[k]] * x[on[k]];
    x[on[j]] = sum * inverse[j];
  }
  for (int j = 0; j < n_off; j++) {
    const double *row = a + off[j] * W;
    double sum = x[off[j]];
    for (int k = 0; k < n_on; k++) sum -= row[on[k]] * x[on[k]];
    x[off[j]] = sum;
  }
  return true;
}

// The same with the row's width known to the compiler: about a third faster.
template <int W>
bool eliminate_rows_of(int width, double *a, double *x, const int *on, int n_on, const int *off,
                       int n_off) {
  if constexpr (W > kMaxPorts) return false;
  else if (width == W) return eliminate<W>(a, x, on, n_on, off, n_off);
  else return eliminate_rows_of<W + 4>(width, a, x, on, n_on, off, n_off);
}

// A two-port device's slopes, or anything else that's two by two.
struct Two {
  double m00, m01, m10, m11;
  double largest() const {
    return std::max(std::max(std::fabs(m00), std::fabs(m01)),
                    std::max(std::fabs(m10), std::fabs(m11)));
  }
};

// How far a device's slopes have drifted from those the inverse was made for...
Two drift_of(const double *now, const double *then) {
  return {now[0] - then[0], now[1] - then[1], now[2] - then[2], now[3] - then[3]};
}
// ...and what that's worth with every loop around the device counted, so a high-gain loop
// can't hide it: the inverse's own block times the drift.
Two drift_in_loop(const double *column0, const double *column1, int k, const Two &d) {
  return {column0[k] * d.m00 + column1[k] * d.m10, column0[k] * d.m01 + column1[k] * d.m11,
          column0[k + 1] * d.m00 + column1[k + 1] * d.m10,
          column0[k + 1] * d.m01 + column1[k + 1] * d.m11};
}

}  // namespace

PortSolver::PortSolver(DeviceBank &devices, std::vector<PortBlock> blocks, int ports)
    : devices_(devices),
      blocks_(std::move(blocks)),
      spans_(devices.spans()),
      ports_(ports),
      partner_(ports, -1),
      side_(ports, 0),
      slopes_(2 * ports + 2, 0.),
      own_resistance_(ports, 0.),
      block_resistance_(ports, 0.),
      inverse_((std::size_t)padded(ports) * ports + 4, 0.),
      inverse_slopes_(slopes_.size(), 0.),
      resistance_(ports, 0.) {
  for (const PortSpan &s : spans_)
    if (s.two) {
      partner_[s.first] = s.first + 1;
      partner_[s.first + 1] = s.first;
      side_[s.first + 1] = 1;
    }
  std::size_t at = 0;
  for (const PortBlock &b : blocks_) {
    rows_at_.push_back(at);
    at += 3 * (std::size_t)b.ports * padded(b.ports);
  }
  rows_.assign(at + 4, 0.);
}

void PortSolver::set_kernel(const double *kernel, int stride) {
  kernel_ = kernel;
  stride_ = stride;
  for (int k = 0; k < ports_; k++)
    own_resistance_[k] = std::fabs(kernel[(std::size_t)k * stride + k]);
  devices_.set_knees(own_resistance_);
  straights_ = devices_.straights();
  fill_rows();
  for (int k = 0; k < ports_; k++) {
    const double *column = kernel + (std::size_t)k * stride;
    resistance_[k] = 0;
    for (int j = 0; j < ports_; j++) resistance_[k] = std::max(resistance_[k], std::fabs(column[j]));
  }
  stale_ = true;
}

void PortSolver::fill_rows() {
  std::fill(block_resistance_.begin(), block_resistance_.end(), 0.);
  for (std::size_t n = 0; n < blocks_.size(); n++) {
    const PortBlock &b = blocks_[n];
    const int width = padded(b.ports);
    double *own = &rows_[rows_at_[n]], *partner = own + b.ports * width;
    double *identity = partner + b.ports * width;
    for (int r = 0; r < b.ports; r++)
      for (int c = 0; c < b.ports; c++) {
        const int port = b.first + c, at = r * width + c;
        const double k = kernel_[(std::size_t)port * stride_ + b.first + r];
        own[at] = k;
        identity[at] = r == c;
        block_resistance_[port] = std::max(block_resistance_[port], std::fabs(k));
        if (partner_[port] >= 0)
          partner[at] = kernel_[(std::size_t)partner_[port] * stride_ + b.first + r];
      }
  }
}

double PortSolver::conduction(int port, const Doubles &resistance) const {
  const int partner = partner_[port], side = side_[port];
  double g = std::fabs(slopes_[2 * port + side]) * resistance[port];
  if (partner >= 0) g += std::fabs(slopes_[2 * partner + side]) * resistance[partner];
  return g;
}

bool PortSolver::settled(const double *volts, const double *step, const Doubles &resistance,
                         double tolerance) const {
  for (int j = 0; j < ports_; j++) {
    const double moved = std::fabs(step[j]);
    if (moved < tolerance) continue;
    const Straight &s = straights_[j];
    if (moved < kStraighter * tolerance && s.at(volts[j]) && s.at(volts[j] - step[j])) continue;
    if (conduction(j, resistance) > kConducting) return false;
  }
  return true;
}

int PortSolver::solve_afresh(const double *open, double *volts, double *amps, int most_steps,
                             double tolerance) {
  for (int step = 1; step <= most_steps; step++) {
    evaluate(volts);
    if (afresh_step(open, volts, amps, tolerance)) return step;
  }
  return most_steps + 1;
}

int PortSolver::solve_in_stages(const double *open, double *volts, double *amps, int most_steps,
                                double tolerance) {
  alignas(32) double from[kRoom], sum[kRoom] = {}, to[kRoom] = {}, solved[kRoom];
  // the `open` that `volts` are the solution of, by the kernel now: a knob may have moved it
  evaluate(volts);
  add_product(sum, kernel_, padded(ports_), stride_, work_.device_amps, ports_);
  for (int j = 0; j < ports_; j++) from[j] = volts[j] - sum[j];

  std::copy_n(volts, ports_, solved);
  int spent = 0;
  for (double done = 0, stage = 1; done < 1;) {
    const double share = std::min(1., done + stage);
    for (int j = 0; j < ports_; j++) to[j] = from[j] + share * (open[j] - from[j]);
    const int most = std::min(kStageSteps, most_steps - spent);
    const int steps = solve_afresh(to, volts, amps, most, tolerance);
    spent += std::min(steps, most);
    if (steps <= most) {
      std::copy_n(volts, ports_, solved);
      done = share;
      stage *= 2;
      continue;
    }
    std::copy_n(solved, ports_, volts);
    stage /= 2;
    if (spent >= most_steps || stage < kLeastStage) return most_steps + 1;
  }
  return spent;
}

// One Newton step, block by block in signal order. The residual is exact; the Jacobian leaves out
// what a later block does to an earlier one. True when it has settled.
bool PortSolver::afresh_step(const double *open, double *volts, double *amps, double tolerance) {
  double *residual = work_.residual, *step = work_.step, *next = work_.next;
  const double *device_amps = work_.device_amps;
  for (int j = 0; j < padded(ports_); j += 4)
    store4(residual + j, load4(open + j) - load4(volts + j));
  add_product(residual, kernel_, padded(ports_), stride_, device_amps, ports_);
  for (std::size_t n = 0; n < blocks_.size(); n++) {
    const PortBlock &b = blocks_[n];
    block_step(b, &rows_[rows_at_[n]]);
    const int after = b.first + b.ports;
    if (after == ports_) break;
    for (int d = b.first_span; d < b.last_span; d++) {  // what this step does to later blocks
      const PortSpan s = spans_[d];
      for (int q = s.first; q <= s.last(); q++) {
        const double change = slopes_[2 * q] * step[s.first] +
                              (s.two ? slopes_[2 * q + 1] * step[s.first + 1] : 0);
        const double *column = kernel_ + (std::size_t)q * stride_;
        for (int j = after; j < ports_; j++) residual[j] += column[j] * change;
      }
    }
  }
  for (int j = 0; j < ports_; j++) next[j] = volts[j] + step[j];
  const double held_back = devices_.limit(volts, next);
  for (int j = 0; j < ports_; j++) step[j] = next[j] - volts[j];
  const bool last = held_back < kSettled && settled(next, step, block_resistance_, tolerance);
  times_slopes(slopes_.data(), step, amps);
  for (int j = 0; j < ports_; j++) {
    amps[j] += device_amps[j];
    volts[j] = next[j];
  }
  return last;
}

// (I - K G) step = residual, for one block.
void PortSolver::block_step(const PortBlock &b, const double *rows) {
  const int n = b.ports, width = padded(n);
  const double *own = rows, *partner = own + n * width, *identity = partner + n * width;
  double *matrix = work_.matrix, *step = work_.step;
  double *own_slope = work_.own_slope, *cross_slope = work_.cross_slope;
  int on[kMaxPorts], off[kMaxPorts], n_on = 0, n_off = 0;
  for (int j = 0; j < n; j++) {
    const int port = b.first + j;
    own_slope[j] = slopes_[2 * port + side_[port]];
    cross_slope[j] = partner_[port] >= 0 ? slopes_[2 * partner_[port] + side_[port]] : 0;
    step[port] = work_.residual[port];
    if (conduction(port, block_resistance_) > kConducting) on[n_on++] = j;
    else off[n_off++] = j;
  }
  for (int r = 0; r < n; r++)
    for (int q = 0; q < width; q += 4) {
      const int at = r * width + q;
      store4(matrix + at, load4(identity + at) - load4(own + at) * load4(own_slope + q) -
                              load4(partner + at) * load4(cross_slope + q));
    }
  if (!eliminate_rows_of<4>(width, matrix, step + b.first, on, n_on, off, n_off))
    std::fill(step + b.first, step + b.first + n, 0.);
}

// With B = (I - K G0)^-1 K carried from sample to sample, G0 the slopes it was made for:
//   next volts = open + B (amps(volts) + G0 (open - volts))
// and for a device whose slopes moved by D, J its ports:
//   B' = B + B_J D (I - B_JJ D)^-1 B^J
int PortSolver::solve(const double *open, double *volts, double *amps, int most_steps,
                      double tolerance) {
  for (int step = 1; step <= most_steps; step++) {
    evaluate(volts);
    if (stale_) start_inverse();
    const double slack = step <= kLooseSteps ? kSlack : kTightSlack;
    if (step > 1 && devices_moved(slack) > kMostMoved * (double)spans_.size()) {
      if (afresh_step(open, volts, amps, tolerance)) return step;
      continue;
    }
    follow_slopes(slack);
    if (stale_) continue;
    if (carried_step(open, volts, amps, tolerance)) return step;
  }
  return most_steps + 1;
}

// With nothing conducting the inverse is the kernel itself; every device then moves.
void PortSolver::start_inverse() {
  const int rows = padded(ports_);
  std::fill(inverse_.begin(), inverse_.end(), 0.);
  std::fill(inverse_slopes_.begin(), inverse_slopes_.end(), 0.);
  for (int c = 0; c < ports_; c++)
    std::copy_n(kernel_ + (std::size_t)c * stride_, ports_, &inverse_[(std::size_t)c * rows]);
  stale_ = false;
}

int PortSolver::devices_moved(double slack) const {
  int moved = 0;
  for (const PortSpan &s : spans_) {
    const int k = s.first;
    const double *column0 = &inverse_[(std::size_t)k * padded(ports_)];
    if (s.two) {
      const Two drift = drift_of(&slopes_[2 * k], &inverse_slopes_[2 * k]);
      moved += drift_in_loop(column0, column0 + padded(ports_), k, drift).largest() > slack;
    } else {
      moved += std::fabs((slopes_[2 * k] - inverse_slopes_[2 * k]) * column0[k]) > slack;
    }
  }
  return moved;
}

// Put the inverse right for every device whose slopes have drifted by more than `slack`. Leaves
// it stale when it can't be.
void PortSolver::follow_slopes(double slack) {
  for (const PortSpan &s : spans_) {
    if (s.two) follow_two(s.first, slack);
    else follow_one(s.first, slack);
    if (stale_) return;
  }
}

void PortSolver::follow_one(int k, double slack) {
  const int rows = padded(ports_);
  double *inverse = inverse_.data();
  const double *own = inverse + (std::size_t)k * rows;
  const double drift = slopes_[2 * k] - inverse_slopes_[2 * k], in_loop = drift * own[k];
  if (std::fabs(in_loop) <= slack) return;
  if (std::fabs(1 - in_loop) < kPivot) {
    stale_ = true;
    return;
  }
  alignas(32) double scaled[kRoom];
  const double scale = drift / (1 - in_loop);
  for (int j = 0; j < rows; j += 4) store4(scaled + j, load4(own + j) * scale);
  for (int c = 0; c < ports_; c++) {
    double *column = inverse + (std::size_t)c * rows;
    const double x = column[k];
    if (x == 0) continue;
    for (int j = 0; j < rows; j += 4) store4(column + j, load4(column + j) + load4(scaled + j) * x);
  }
  inverse_slopes_[2 * k] = slopes_[2 * k];
}

void PortSolver::follow_two(int k, double slack) {
  const int rows = padded(ports_);
  double *inverse = inverse_.data();
  const double *own0 = inverse + (std::size_t)k * rows, *own1 = own0 + rows;
  const Two d = drift_of(&slopes_[2 * k], &inverse_slopes_[2 * k]);
  const Two m = drift_in_loop(own0, own1, k, d);
  if (m.largest() <= slack) return;
  const double a = 1 - m.m00, b = 1 - m.m11, determinant = a * b - m.m01 * m.m10;
  if (std::fabs(determinant) < kPivot) {
    stale_ = true;
    return;
  }
  const double w = 1 / determinant;
  const Two x = {(d.m00 * b + d.m01 * m.m10) * w, (d.m00 * m.m01 + d.m01 * a) * w,
                 (d.m10 * b + d.m11 * m.m10) * w, (d.m10 * m.m01 + d.m11 * a) * w};
  alignas(32) double scaled0[kRoom], scaled1[kRoom];
  for (int j = 0; j < rows; j += 4) {
    store4(scaled0 + j, load4(own0 + j) * x.m00 + load4(own1 + j) * x.m10);
    store4(scaled1 + j, load4(own0 + j) * x.m01 + load4(own1 + j) * x.m11);
  }
  for (int c = 0; c < ports_; c++) {
    double *column = inverse + (std::size_t)c * rows;
    const double x0 = column[k], x1 = column[k + 1];
    for (int j = 0; j < rows; j += 4)
      store4(column + j,
             load4(column + j) + load4(scaled0 + j) * x0 + load4(scaled1 + j) * x1);
  }
  std::copy_n(&slopes_[2 * k], 4, &inverse_slopes_[2 * k]);
}

bool PortSolver::carried_step(const double *open, double *volts, double *amps, double tolerance) {
  const int n = ports_, rows = padded(n);
  const double *device_amps = work_.device_amps;
  double *next = work_.next, *step = work_.step;
  double *total = work_.total, *missed = work_.missed, *kept = work_.kept;
  for (int j = 0; j < n; j++) {
    step[j] = open[j] - volts[j];
    next[j] = open[j];
  }
  times_slopes(inverse_slopes_.data(), step, total);
  for (int j = 0; j < n; j++) total[j] += device_amps[j];
  add_product(next, inverse_.data(), rows, rows, total, n);

  // what the drift too small for the inverse to follow would have added
  for (int j = 0; j < n; j++) step[j] = next[j] - volts[j];
  double *drift = work_.drift;
  for (int j = 0; j < 2 * n; j += 4)
    store4(drift + j, load4(&slopes_[j]) - load4(&inverse_slopes_[j]));
  times_slopes(drift, step, missed);
  double worth = 0;
  for (int j = 0; j < n; j++) worth = std::max(worth, std::fabs(missed[j]) * resistance_[j]);
  const bool second_pass = worth > kSecondPass;
  if (second_pass) add_product(next, inverse_.data(), rows, rows, missed, n);

  const double held_back = devices_.limit(volts, next);
  for (int j = 0; j < n; j++) step[j] = next[j] - volts[j];
  const bool last = held_back < kSettled && settled(next, step, resistance_, tolerance);
  times_slopes(inverse_slopes_.data(), step, kept);
  for (int j = 0; j < n; j++) {
    amps[j] = device_amps[j] + kept[j] + (second_pass ? missed[j] : 0);
    volts[j] = next[j];
  }
  return last;
}

// y = slopes x, device by device.
void PortSolver::times_slopes(const double *slopes, const double *x, double *y) const {
  for (const PortSpan &s : spans_) {
    const int k = s.first;
    const double *g = slopes + 2 * k;
    if (s.two) {
      y[k] = g[0] * x[k] + g[1] * x[k + 1];
      y[k + 1] = g[2] * x[k] + g[3] * x[k + 1];
    } else {
      y[k] = g[0] * x[k];
    }
  }
}

}  // namespace solum
