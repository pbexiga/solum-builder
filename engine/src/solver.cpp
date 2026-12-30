#include "solver.h"

#include <algorithm>
#include <bit>
#include <cmath>
#include <cstdint>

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
constexpr int kLastPasses = 2;       // see carried_step
constexpr double kWorthwhile = 1e-5; // volts; a pass worth less is left out
constexpr double kLeastOhms = 1e-3;  // keeps a port with none out of a division
constexpr int kStageSteps = 40;      // a grid goes up 2 V a step, and what a square wave asks of it is 80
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


}  // namespace

PortSolver::PortSolver(DeviceBank &devices, std::vector<PortBlock> blocks, int ports)
    : devices_(devices),
      blocks_(std::move(blocks)),
      spans_(devices.spans()),
      ports_(ports),
      partner_(ports, -1),
      knees_(ports, 0.),
      straights_(ports, {1, -HUGE_VAL}),
      slopes_(2 * ports + 8, 0.),
      own_resistance_(ports, 0.),
      own_conductance_(ports + 4, 1.),
      block_resistance_(ports, 0.),
      inverse_((std::size_t)padded(ports) * ports + 4, 0.),
      followed_{Doubles(ports + 4, 0.), Doubles(ports + 4, 0.)},
      within_{Doubles(ports + 4, 0.), Doubles(ports + 4, 0.)},
      free_(ports + 4, HUGE_VAL),
      floor_(ports + 4, -HUGE_VAL),
      resistance_(ports + 4, 0.) {
  for (const PortSpan &s : spans_)
    if (s.two) {
      partner_[s.first] = s.first + 1;
      partner_[s.first + 1] = s.first;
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
  devices_.find_knees(own_resistance_, knees_);
  for (int k = 0; k < ports_; k++) own_conductance_[k] = 1 / (own_resistance_[k] + kLeastOhms);
  devices_.find_straights(knees_, straights_);
  devices_.free_steps(free_, floor_);
  fill_rows();
  for (int k = 0; k < ports_; k++) {
    const double *column = kernel + (std::size_t)k * stride;
    resistance_[k] = 0;
    for (int j = 0; j < ports_; j++)
      resistance_[k] = std::max(resistance_[k], std::fabs(column[j]));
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
  const int partner = partner_[port], side = port % 2;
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

int PortSolver::furthest() const {
  int found = -1;
  double most = 0;
  for (int j = 0; j < ports_; j++) {
    const double moved = std::fabs(work_.step[j]);
    if (moved > most && conduction(j, block_resistance_) > kConducting) most = moved, found = j;
  }
  return found;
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
        const double change = slopes_[2 * q] * step[q & ~1] + slopes_[2 * q + 1] * step[q | 1];
        const double *column = kernel_ + (std::size_t)q * stride_;
        for (int j = after; j < ports_; j++) residual[j] += column[j] * change;
      }
    }
  }
  for (int j = 0; j < ports_; j++) next[j] = volts[j] + step[j];
  const double held_back = devices_.limit(volts, next, knees_);
  for (int j = 0; j < ports_; j++) step[j] = next[j] - volts[j];
  const bool last = held_back < kSettled && settled(next, step, block_resistance_, tolerance);
  for (int j = 0; j < ports_; j++) {
    const int pair = j & ~1;
    amps[j] = device_amps[j] + slopes_[2 * j] * step[pair] + slopes_[2 * j + 1] * step[pair + 1];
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
    own_slope[j] = slopes_[2 * port + port % 2];
    cross_slope[j] = partner_[port] >= 0 ? slopes_[2 * partner_[port] + port % 2] : 0;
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
    find_moved(slack);
    if (moved_) {
      if (step > 1 && pairs_moved() > kMostMoved * (double)spans_.size()) {
        if (afresh_step(open, volts, amps, tolerance)) return step;
        continue;
      }
      follow_slopes();
    }
    if (stale_) continue;
    if (carried_step(open, volts, amps, tolerance)) return step;
  }
  return most_steps + 1;
}

// With nothing conducting the inverse is the kernel itself; every device then moves.
void PortSolver::start_inverse() {
  const int rows = padded(ports_);
  std::fill(inverse_.begin(), inverse_.end(), 0.);
  for (int c = 0; c < ports_; c++)
    std::copy_n(kernel_ + (std::size_t)c * stride_, ports_, &inverse_[(std::size_t)c * rows]);
  for (Doubles &g : followed_) std::fill(g.begin(), g.end(), 0.);
  pending_ = 0;
  measure_within();
  stale_ = false;
}

// The slopes' drift since the inverse last followed them, and the columns of it that are worth
// more than `slack` with every loop around them counted, so a high-gain loop can't hide one: the
// inverse's own block of a pair times the drift.
void PortSolver::find_moved(double slack) {
  std::uint64_t rows[2] = {0, 0};
  for (int j = 0; j < ports_; j += kWide) {  // a port's two slopes are side by side
    const Wide a = load_wide(&slopes_[2 * j]), b = load_wide(&slopes_[2 * j + kWide]);
    const Wide drift[2] = {evens_of(a, b) - load_wide(&followed_[0][j]),
                           odds_of(a, b) - load_wide(&followed_[1][j])};
    const Wide from_even = load_wide(&within_[0][j]), from_odd = load_wide(&within_[1][j]);
    for (int q = 0; q < 2; q++) {
      store_wide(work_.drift[q] + j, drift[q]);
      const Wide worth = abs_wide(from_even * evens(drift[q]) + from_odd * odds(drift[q]));
      rows[q] |= (std::uint64_t)above(worth, slack) << j;
    }
  }
  constexpr std::uint64_t kEven = 0x5555555555555555;
  moved_ = ((rows[0] | rows[0] >> 1) & kEven) | ((rows[1] | rows[1] >> 1) & kEven) << 1;
}

int PortSolver::pairs_moved() const {
  return std::popcount((moved_ | moved_ >> 1) & 0x5555555555555555);
}

void PortSolver::follow_slopes() {
  for (std::uint64_t left = moved_; left;) {
    const int port = std::countr_zero(left), pair = port & ~1;
    if ((left >> pair & 3) == 3) follow_both(pair);
    else follow(port);
    if (stale_) return;
    left &= ~(3ULL << pair);
  }
  write_corrections();
}

// Column `c` of the inverse times `x`, and one of its rows, the corrections waiting counted.
void PortSolver::add_column(double *to, int c, double x) const {
  const int rows = padded(ports_);
  const double *column = &inverse_[(std::size_t)c * rows];
  for (int j = 0; j < rows; j += 4) store4(to + j, load4(to + j) + load4(column + j) * x);
  for (int k = 0; k < pending_; k++) {
    const double *u = left_[k];
    const double w = right_[k][c] * x;
    for (int j = 0; j < rows; j += 4) store4(to + j, load4(to + j) + load4(u + j) * w);
  }
}
void PortSolver::take_row(double *to, int r) const {
  const int rows = padded(ports_);
  const double *at = &inverse_[r];
  for (int c = 0; c < ports_; c++, at += rows) to[c] = *at;
  for (int c = ports_; c < rows; c++) to[c] = 0;
  for (int k = 0; k < pending_; k++) {
    const double w = left_[k][r];
    for (int j = 0; j < rows; j += 4) store4(to + j, load4(to + j) + load4(right_[k] + j) * w);
  }
}

// Slopes to one port moved by d: B' = B + B d (1 - B^c d)^-1 B^c.
void PortSolver::follow(int c) {
  if (pending_ + 1 > kPending) write_corrections();
  const int rows = padded(ports_), pair = c & ~1;
  double *u = left_[pending_];
  const double *drift = work_.drift[c % 2];
  for (int j = 0; j < rows; j += 4) store4(u + j, all4(0));
  for (int p = pair; p < pair + 2; p++)
    if (drift[p] != 0) add_column(u, p, drift[p]);
  const double left = 1 - u[c];
  if (std::fabs(left) < kPivot) {
    stale_ = true;
    return;
  }
  const double over = 1 / left;
  for (int j = 0; j < rows; j += 4) store4(u + j, load4(u + j) * over);
  take_row(right_[pending_], c);
  pending_++;
  followed(c);
}

// To both ports of a pair.
void PortSolver::follow_both(int c) {
  if (pending_ + 2 > kPending) write_corrections();
  const int rows = padded(ports_);
  double *u = left_[pending_], *v = left_[pending_ + 1];
  for (int j = 0; j < rows; j += 4) store4(u + j, all4(0)), store4(v + j, all4(0));
  for (int p = c; p < c + 2; p++) {
    if (work_.drift[0][p] != 0) add_column(u, p, work_.drift[0][p]);
    if (work_.drift[1][p] != 0) add_column(v, p, work_.drift[1][p]);
  }
  const double a = 1 - u[c], b = 1 - v[c + 1], m01 = v[c], m10 = u[c + 1];
  const double determinant = a * b - m01 * m10;
  if (std::fabs(determinant) < kPivot) {
    stale_ = true;
    return;
  }
  const double w = 1 / determinant;
  for (int j = 0; j < rows; j += 4) {
    const Vec4 x = load4(u + j) * w, y = load4(v + j) * w;
    store4(u + j, x * b + y * m10);
    store4(v + j, x * m01 + y * a);
  }
  take_row(right_[pending_], c);
  take_row(right_[pending_ + 1], c + 1);
  pending_ += 2;
  followed(c);
  followed(c + 1);
}

// The inverse has the slopes to port `c` as they are now.
void PortSolver::followed(int c) {
  const int pair = c & ~1, q = c % 2;
  for (int p = pair; p < pair + 2; p++) {
    followed_[q][p] = slopes_[2 * p + q];
    work_.drift[q][p] = 0;
  }
}

void PortSolver::write_corrections() {
  if (!pending_) return;
  const int rows = padded(ports_);
  for (int k = 0; k < pending_;) {
    const double *u = left_[k], *y = right_[k];
    const int many = std::min(pending_ - k, 4);
    if (many == 4) add_outer<4>(inverse_.data(), rows, rows, ports_, u, y, kRoom);
    else if (many == 3) add_outer<3>(inverse_.data(), rows, rows, ports_, u, y, kRoom);
    else if (many == 2) add_outer<2>(inverse_.data(), rows, rows, ports_, u, y, kRoom);
    else add_outer<1>(inverse_.data(), rows, rows, ports_, u, y, kRoom);
    k += many;
  }
  pending_ = 0;
  measure_within();
}

// The inverse between the two ports of each pair.
void PortSolver::measure_within() {
  const std::size_t rows = padded(ports_);
  for (int j = 0; j < ports_; j += 2) {
    const double *even = &inverse_[j * rows + j], *odd = even + rows;
    std::copy_n(even, 2, &within_[0][j]);
    if (j + 1 < ports_) std::copy_n(odd, 2, &within_[1][j]);
  }
}

// y = z + slopes x, slopes[q][port] a port's to the even (0) or odd (1) port of its pair.
void PortSolver::through(const double *g0, const double *g1, const double *x, const double *z,
                         double *y) const {
  for (int j = 0; j < ports_; j += kWide) {
    const Wide v = load_wide(x + j);
    store_wide(y + j,
               load_wide(z + j) + load_wide(g0 + j) * evens(v) + load_wide(g1 + j) * odds(v));
  }
}

bool PortSolver::carried_step(const double *open, double *volts, double *amps, double tolerance) {
  const int rows = padded(ports_);
  const double *device_amps = work_.device_amps;
  const double *g0 = followed_[0].data(), *g1 = followed_[1].data();
  double *next = work_.next, *step = work_.step, *total = work_.total, *missed = work_.missed;
  for (int j = 0; j < rows; j += kWide) {
    store_wide(next + j, load_wide(open + j));
    store_wide(step + j, load_wide(open + j) - load_wide(volts + j));
  }
  through(g0, g1, step, device_amps, total);
  add_product(next, inverse_.data(), rows, rows, total, ports_);

  // what the drift too small for the inverse to follow would have added
  for (int j = 0; j < rows; j += kWide)
    store_wide(step + j, load_wide(next + j) - load_wide(volts + j));
  through(work_.drift[0], work_.drift[1], step, work_.zero, missed);
  add_product(next, inverse_.data(), rows, rows, missed, ports_);

  Wide far = wide(0), moved = wide(0);
  for (int j = 0; j < rows; j += kWide) {
    const Wide to = load_wide(next + j), by = to - load_wide(volts + j), size = abs_wide(by);
    store_wide(step + j, by);
    moved = max_wide(moved, size);
    far = max_wide(far, max_wide(size - load_wide(&free_[j]), load_wide(&floor_[j]) - to));
  }
  bool last = true;
  if (largest_of(far) > 0) {
    last = devices_.limit(volts, next, knees_) < kSettled;
    for (int j = 0; j < ports_; j++) step[j] = next[j] - volts[j];
    moved = wide(tolerance);
  }
  if (last && largest_of(moved) >= tolerance) last = settled(next, step, resistance_, tolerance);
  // The answer: again for what the drift does to its own correction, volts and amps together.
  for (int pass = 0; last && pass < kLastPasses; pass++) {
    double *wanted = work_.kept, *more = work_.residual;
    through(work_.drift[0], work_.drift[1], step, work_.zero, wanted);
    Wide worth = wide(0);
    for (int j = 0; j < rows; j += kWide) {
      const Wide by = load_wide(wanted + j) - load_wide(missed + j);
      store_wide(more + j, by);
      worth = max_wide(worth, abs_wide(by) * load_wide(&resistance_[j]));
    }
    if (largest_of(worth) < kWorthwhile) break;
    add_product(next, inverse_.data(), rows, rows, more, ports_);
    for (int j = 0; j < rows; j += kWide) {
      store_wide(missed + j, load_wide(wanted + j));
      store_wide(step + j, load_wide(next + j) - load_wide(volts + j));
    }
  }
  for (int j = 0; j < rows; j += kWide) store_wide(volts + j, load_wide(next + j));
  if (!last) return false;
  through(g0, g1, step, device_amps, amps);
  for (int j = 0; j < rows; j += kWide)
    store_wide(amps + j, load_wide(amps + j) + load_wide(missed + j));
  return true;
}

}  // namespace solum
