#include "core.h"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace solum {
namespace {

constexpr int kMostSteps = 12;          // a sample; usual playing takes 1 or 2
// A sample that takes more than a few steps holds an event much shorter than itself: a diode that
// opens, an op-amp that slews. It is taken again in finer steps, at about this rate.
constexpr int kEasySteps = 3;
constexpr double kFinerRate = 768e3;
constexpr int kRetrySteps = 400;        // for a sample that ran out of them: ten stages that fail
// The work is bounded, so that a circuit that can't be solved doesn't take the processor with it:
// this many steps a sample, on average over a stretch of samples. A BD-2 at 5 V needs up to 14.
constexpr int kStretch = 128, kStretchSteps = 24 * kStretch;
// Of those, what finer steps may take: fewer where a step costs more. A BD-2's 30 ports get 6 a
// sample.
constexpr int kFinerWork = 192, kMostFinerSteps = 16;  // ports x steps a sample; steps a sample
constexpr double kTolerance = 1e-3;     // volts the last step may still move a port
constexpr double kFinerTolerance = 2e-3;  // the same in a finer step
constexpr double kMostDrift = 1e-6;     // volts the carried inverse may be out by
constexpr int kUnchecked = 8;           // samples between two looks at that
constexpr double kRunaway = 1e5;        // a state or an output this large is a failure, not a sound
constexpr double kNoDenormals = 1e-25;  // keeps silence out of the processor's slow numbers

constexpr double kSupplyStep = .1, kLeastSupplyStep = 1e-4;  // shares of the supply, at rest

}  // namespace

Core::Core(Circuit circuit, double rate, const Care &care)
    : rate_(rate),
      devices_(std::move(circuit.devices)),
      ports_((int)circuit.ports.size()),
      network_(circuit, rate),
      finer_(std::clamp((int)std::lround(kFinerRate / rate), 1, care.finest)),
      finer_network_(circuit, rate * finer_),
      blocks_([this, &circuit] {
        PortOrder order = order_ports(
            devices_.spans(), [this](int port, int from) { return network_.kernel(port, from); });
        std::vector<int> new_port(ports_);
        for (std::size_t k = 0; k < order.old_port.size(); k++)
          if (order.old_port[k] >= 0) new_port[order.old_port[k]] = (int)k;
        devices_.renumber(new_port);
        network_.reorder_ports(order.old_port);
        finer_network_.reorder_ports(order.old_port);
        owners_.clear();
        for (int old : order.old_port) owners_.push_back(old < 0 ? "" : circuit.owners[old]);
        ports_ = (int)order.old_port.size();
        if (ports_ > kMaxPorts) throw std::invalid_argument("too many nonlinear parts");
        return order.blocks;
      }()),
      solver_(devices_, blocks_, ports_),
      finer_solver_(devices_, blocks_, ports_),
      stretch_steps_(kStretchSteps * care.allowance),
      finer_most_(kStretch * care.allowance *
                  std::min(kFinerWork / std::max(ports_, 1), kMostFinerSteps)),
      lead_limits_(devices_.lead_limits()),
      before_(circuit.reactances.size() + 4, 0.),
      state_(circuit.reactances.size() + 4, 0.),
      held_(padded(ports_), 0.),
      finer_held_(held_),
      driving_(circuit.reactances.size() + ports_ + 10, 0.),
      across_(state_),
      finer_state_(state_),
      finer_across_(state_),
      charge_history_(ports_, 0.),
      held_coulombs_(charge_history_),
      held_farads_(charge_history_),
      held_volts_(charge_history_),
      volts_(ports_ + 4, 0.),
      amps_(ports_ + 4, 0.),
      volts_before_(volts_),
      rest_state_(state_),
      rest_volts_(volts_),
      rest_amps_(amps_),
      rest_kernel_((std::size_t)padded(ports_) * ports_ + 4, 0.),
      rest_open_(ports_ + 4, 0.),
      strain_now_(devices_, ports_, rate) {
  charges_.coulombs = charges_.amps = charge_history_;
  finer_charges_ = charges_;
  for (const auto &k : circuit.knobs) knob_ohms_.push_back(k.drawn_ohms);
  network_.set_knobs(knob_ohms_);
  row_.assign(network_.step().stride + 12, 0.);
  heard_.assign(network_.step().probes, 0.);
  solver_.set_kernel(network_.step().kernel(), network_.step().stride);
  finer_network_.set_knobs(knob_ohms_);
  finer_solver_.set_kernel(finer_network_.step().kernel(), finer_network_.step().stride);
}

bool Core::set_knobs(const double *ohms) {
  if (!std::all_of(ohms, ohms + knobs(), [](double r) { return r > 0 && std::isfinite(r); }))
    return false;
  std::copy_n(ohms, knobs(), knob_ohms_.begin());
  network_.set_knobs(knob_ohms_);
  solver_.set_kernel(network_.step().kernel(), network_.step().stride);
  finer_knobs_moved_ = true;
  return true;
}

void Core::set_probes(const int *which, int count) {
  network_.set_probes(which, count);
  for (int p = 0; p < count; p++) heard_[p] = probe_volts(p);
}

// The ports' volts with this share of the supply up, starting from where they are.
bool Core::settle_with_supply(double share) {
  devices_.set_supply(share);
  for (int k = 0; k < ports_; k++) rest_open_[k] = share * network_.rest_open(k);
  auto within = [&](int steps, double tolerance) {
    return solver_.solve_afresh(rest_open_.data(), volts_.data(), amps_.data(), steps,
                                tolerance) <= steps;
  };
  // a high-gain op-amp's rounding can sit above a microvolt: then a tenth of a millivolt will do
  return within(200, 1e-6) || within(20, 1e-4);
}

// The supply comes up in steps, halved wherever `settle` fails at a share of it.
template <class Settle>
bool Core::raise_supply(Settle settle) {
  std::fill(volts_.begin(), volts_.end(), 0.);
  std::fill(amps_.begin(), amps_.end(), 0.);
  for (double up = 0, step = kSupplyStep; ports_ && up < 1;) {
    const Doubles volts = volts_, amps = amps_;
    const double to = std::min(1., up + step);
    if (settle(to)) {
      up = to;
      step = std::min(kSupplyStep, 2 * step);
      continue;
    }
    volts_ = volts;
    amps_ = amps;
    step /= 2;
    if (step < kLeastSupplyStep) {
      settle(1);
      return false;
    }
  }
  return true;
}

bool Core::rest() {
  network_.update_rest();
  const int stride = padded(ports_);
  for (int c = 0; c < ports_; c++)
    for (int r = 0; r < ports_; r++)
      rest_kernel_[(std::size_t)c * stride + r] = network_.rest_kernel(r, c);
  solver_.set_kernel(rest_kernel_.data(), stride);
  solver_.no_charging();
  raise_supply([this](double share) { return settle_with_supply(share); });
  network_.rest_states(amps_, rest_state_);
  // The short equations' word isn't enough: behind a protection diode they once gave a pedal
  // that was off. The whole network says, and looks for itself when it doesn't agree.
  bool found = network_.polish_rest(devices_, volts_, amps_, rest_state_);
  if (!found) {
    const Doubles volts = volts_, amps = amps_, state = rest_state_;
    found = raise_supply([this](double share) {
      devices_.set_supply(share);
      return network_.settle_rest(devices_, solver_.knees(), share, volts_, amps_, rest_state_);
    });
    if (!found) {
      volts_ = volts;
      amps_ = amps;
      rest_state_ = state;
    }
  }
  rest_volts_ = volts_;
  rest_amps_ = amps_;
  go_to_rest();
  trouble_ = -1;
  stretch_left_ = 0;
  solver_.set_kernel(network_.step().kernel(), network_.step().stride);
  return found;
}

void Core::go_to_rest() {
  state_ = rest_state_;
  for (int k = 0; k < ports_; k++) held_[k] = network_.port_companion()[k] * rest_volts_[k];
  volts_ = volts_before_ = rest_volts_;
  amps_ = rest_amps_;
  for (int j = 0; j < states(); j++) across_[j] = network_.rest_volts_across(j, state_[j]);
  heard_in_ = 0;
  unchecked_ = 0;
  devices_.set_rest(volts_.data());
  std::fill(charges_.coulombs.begin(), charges_.coulombs.end(), 0.);
  std::fill(charges_.amps.begin(), charges_.amps.end(), 0.);
  solver_.forget();
  finer_solver_.forget();
  strain_now_.rest(volts_);
  for (int p = 0; p < probes(); p++) heard_[p] = probe_volts(p);
}

double Core::probe_volts(int probe) const {
  const StepMatrix &m = network_.step();
  const int row = m.first_probe() + probe;
  double volts = m.constant()[row];
  for (int j = 0; j < m.states; j++) volts += m.column(j)[row] * state_[j];
  for (int k = 0; k < m.ports; k++)
    volts += m.kernel()[(std::size_t)k * m.stride + row] * (amps_[k] - held_[k]);
  return volts;
}

// Start where the ports are heading, but never past a junction's next e-fold.
void Core::lead_ports() {
  for (int j = 0; j < ports_; j += 4) {
    const Vec4 now = load4(&volts_[j]), most = load4(&lead_limits_[j]);
    Vec4 ahead = now - load4(&volts_before_[j]);
    store4(&volts_before_[j], now);
    ahead = ahead > most ? most : ahead;
    store4(&volts_[j], now + (ahead < -most ? -most : ahead));
  }
}

// What the ports get with no device current...
void Core::open_row(const Network &network, double in, const Doubles &state, const Doubles &held) {
  const StepMatrix &m = network.step();
  double *by = driving_.data();
  for (int j = 0; j < m.states; j += 4) store4(by + j, load4(&state[j]));
  by[m.states] = in;
  by[m.states + 1] = 1;
  for (int k = 0; k < ports_; k += 4) store4(by + m.states + 2 + k, -load4(&held[k]));
  std::fill_n(row_.data(), m.first_state(), 0.);
  add_product(row_.data(), m.data.data(), m.first_state(), m.stride, by, m.columns());
}

// ...and the reactances' next states and the probes with it. With the ports' volts only when
// something will ask for them.
void Core::close_row(const Network &network, Doubles &state, Doubles &held, bool with_ports) {
  const StepMatrix &m = network.step();
  double *by = driving_.data() + m.states + 2, *next = row_.data() + m.first_state();
  const Vec4 least = all4(kNoDenormals);
  if (with_ports)
    add_product(row_.data(), m.kernel(), m.first_state(), m.stride, amps_.data(), ports_);
  for (int k = 0; k < ports_; k += 4) {
    const Vec4 before = load4(&held[k]);
    store4(by + k, load4(&amps_[k]) - before);
    store4(&held[k], 2 * load4(network.port_companion() + k) * load4(&volts_[k]) - before + least);
  }
  const int rows = m.rows_after_ports();
  std::fill_n(next, rows, 0.);
  add_product(next, m.data.data() + m.first_state(), rows, m.stride, driving_.data(), m.columns());
  for (int j = 0; j < m.states; j += 4) store4(&state[j], load4(next + j) + least);
}

void Core::start_charging(PortSolver &solver, double rate, const Charges &before) {
  if (!devices_.hold_charge()) return;
  for (int k = 0; k < ports_; k++)
    charge_history_[k] = 2 * rate * before.coulombs[k] + before.amps[k];
  solver.set_charging({2 * rate, charge_history_.data(), held_coulombs_.data(),
                       held_farads_.data(), held_volts_.data()});
}

void Core::finish_charging(double rate, Charges &charges) {
  if (!devices_.hold_charge()) return;
  for (int k = 0; k < ports_; k++) {
    charges.coulombs[k] = held_coulombs_[k] + held_farads_[k] * (volts_[k] - held_volts_[k]);
    charges.amps[k] = 2 * rate * charges.coulombs[k] - charge_history_[k];
  }
}

void Core::spend(int steps) {
  counts_.steps += steps;
  steps_left_ -= steps;
}

bool Core::solve_ports(int most_steps) {
  const int steps =
      solver_.solve(row_.data(), volts_.data(), amps_.data(), most_steps, kTolerance);
  spend(std::min(steps, most_steps));
  return steps <= most_steps;
}

// From the last solved sample. A half-solved one must never reach the next: a BD-2 went to a
// million volts so.
bool Core::solve_in_stages() {
  counts_.retried++;
  volts_ = volts_before_;
  const int most = std::min(kRetrySteps, std::max(steps_left_, 1));
  const int steps =
      solver_.solve_in_stages(row_.data(), volts_.data(), amps_.data(), most, kTolerance);
  spend(std::min(steps, most));
  if (steps > most) {
    trouble_ = solver_.furthest();
    volts_ = volts_before_;
  }
  solver_.forget();
  return steps <= most;
}

// The sample again from the one before it, the input moving evenly over it. On failure state_ is
// as it was.
bool Core::solve_in_finer_steps(double in) {
  if (finer_knobs_moved_) {
    finer_network_.set_knobs(knob_ohms_);
    finer_solver_.set_kernel(finer_network_.step().kernel(), finer_network_.step().stride);
    finer_knobs_moved_ = false;
  }
  network_.states_at(finer_network_, state_.data(), across_.data(), finer_state_.data());
  volts_ = volts_before_;
  const double *ours = network_.port_companion(), *finers = finer_network_.port_companion();
  for (int k = 0; k < ports_; k++) finer_held_[k] = held_[k] + (finers[k] - ours[k]) * volts_[k];
  finer_charges_ = charges_;
  for (int k = 1; k <= finer_; k++) {
    start_charging(finer_solver_, finer_ * rate_, finer_charges_);
    open_row(finer_network_, heard_in_ + (in - heard_in_) * k / finer_, finer_state_, finer_held_);
    const int steps = finer_solver_.solve(row_.data(), volts_.data(), amps_.data(), kMostSteps,
                                          kFinerTolerance);
    spend(std::min(steps, kMostSteps));
    finer_left_ -= std::min(steps, kMostSteps);
    if (steps > kMostSteps) {
      finer_solver_.forget();
      return false;
    }
    finish_charging(finer_ * rate_, finer_charges_);
    std::swap(finer_state_, finer_across_);  // the states before this step
    // drifted() asks after the last
    close_row(finer_network_, finer_state_, finer_held_, k == finer_);
    finer_network_.volts_across(finer_across_.data(), finer_state_.data(), finer_across_.data());
  }
  if (drifted()) finer_solver_.forget();
  across_ = finer_across_;
  charges_ = finer_charges_;
  for (int k = 0; k < ports_; k++) held_[k] = finer_held_[k] + (ours[k] - finers[k]) * volts_[k];
  finer_network_.states_at(network_, finer_state_.data(), across_.data(), state_.data());
  counts_.finer++;
  return true;
}

// `row_` closed has the ports' volts from the network itself: whether the carried inverse is out.
bool Core::drifted() const {
  double most = 0;
  for (int j = 0; j < ports_; j++) most = std::max(most, std::fabs(row_[j] - volts_[j]));
  return most > kMostDrift;
}

Core::Solved Core::solve_sample(double in) {
  open_row(network_, in, state_, held_);
  bool in_stages = false;
  if (ports_) {
    if (steps_left_ <= 0) return Solved::no;
    lead_ports();
    start_charging(solver_, rate_, charges_);
    const bool may_be_finer = finer_ > 1 && finer_left_ > 0;
    if (!solve_ports(may_be_finer ? kEasySteps : kMostSteps)) {
      if (may_be_finer) {
        if (solve_in_finer_steps(in)) return Solved::in_finer_steps;
        open_row(network_, in, state_, held_);
        start_charging(solver_, rate_, charges_);
      }
      if (!solve_in_stages()) return Solved::no;
      in_stages = true;
    }
  }
  finish_charging(rate_, charges_);
  std::swap(before_, state_);
  const bool check = !in_stages && ++unchecked_ >= kUnchecked;
  close_row(network_, state_, held_, check);
  network_.volts_across(before_.data(), state_.data(), across_.data());
  if (check) {
    unchecked_ = 0;
    if (drifted()) solver_.forget();
  }
  return Solved::at_once;
}

void Core::run(const double *in, double *out, int n) {
  const StepMatrix &m = network_.step();
  strain_.assign(n, 0.);
  for (int t = 0; t < n; t++, out += m.probes) {
    if (stretch_left_-- <= 0) {
      stretch_left_ = kStretch - 1;
      steps_left_ = stretch_steps_;
      finer_left_ = finer_most_;
    }
    bool failed = !std::isfinite(in[t]);
    if (!failed) {
      const Solved solved = solve_sample(in[t]);
      if (solved == Solved::no) {  // the circuit stands still for this sample
        counts_.unsolved++;
        std::copy_n(heard_.data(), m.probes, out);
        continue;
      }
      heard_in_ = in[t];
      const PortSolver &solver = solved == Solved::at_once ? solver_ : finer_solver_;
      strain_[t] = strain_now_.follow(solver.slopes(), solver_.own_conductance());
      const double *next = row_.data() + m.first_state();
      std::copy_n(next + m.states, m.probes, heard_.data());
      // written so that a NaN counts
      for (int j = 0; j < m.states + m.probes; j++) failed |= !(std::fabs(next[j]) < kRunaway);
    }
    if (failed) {
      go_to_rest();
      counts_.resets++;
    }
    std::copy_n(heard_.data(), m.probes, out);
  }
  counts_.samples += n;
}

std::complex<double> Core::transfer(int probe, double hertz) const {
  using Eigen::MatrixXd;
  const StepMatrix &m = network_.step();
  const Eigen::Map<const MatrixXd, 0, Eigen::OuterStride<>> step(
      m.data.data(), m.first_probe() + m.probes, m.columns(), Eigen::OuterStride<>(m.stride));
  const std::complex<double> z = std::polar(1., 2 * M_PI * hertz / rate_);
  Eigen::MatrixXcd linear =  // by states and input
      step.leftCols(m.states + 1).cast<std::complex<double>>();
  if (m.ports) {
    Doubles amps(m.ports + 4), slopes(2 * m.ports + 8);
    devices_.evaluate(volts_.data(), amps.data(), slopes.data());
    Eigen::MatrixXcd g = Eigen::MatrixXcd::Zero(m.ports, m.ports);
    for (const PortSpan &s : devices_.spans())
      for (int q = s.first; q <= s.last(); q++)
        for (int c = 0; c <= s.two; c++) g(q, s.first + c) = slopes[2 * q + (s.first + c) % 2];
    // a capacitor across a port: its history now is 2 companion volts / (z + 1)
    for (int k = 0; k < m.ports; k++) g(k, k) -= 2 * network_.port_companion()[k] / (z + 1.);
    const MatrixXd kernel = step.block(0, m.states + 2, m.ports, m.ports);
    const Eigen::MatrixXcd loop = Eigen::MatrixXcd::Identity(m.ports, m.ports) - kernel * g;
    linear += step.rightCols(m.ports) * g *
              loop.partialPivLu().solve(Eigen::MatrixXcd(linear.topRows(m.ports)));
  }
  const int out = m.first_probe() + probe;
  Eigen::MatrixXcd a = -linear.block(m.first_state(), 0, m.states, m.states);
  a.diagonal().array() += z;
  const Eigen::VectorXcd driven = linear.block(m.first_state(), m.states, m.states, 1);
  const Eigen::VectorXcd state = a.partialPivLu().solve(driven);
  std::complex<double> heard = linear(out, m.states);
  for (int j = 0; j < m.states; j++) heard += linear(out, j) * state(j);
  return heard;
}

}  // namespace solum
