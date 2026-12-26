#include "core.h"

#include <algorithm>
#include <cmath>

namespace solum {
namespace {

constexpr int kMostSteps = 12;          // a sample; usual playing takes 1 or 2
constexpr double kTolerance = 1e-3;     // volts the last step may still move a port
constexpr double kMostDrift = 1e-6;     // volts the carried inverse may be out by
constexpr double kRunaway = 1e5;        // a state or an output this large is a failure, not a sound
constexpr double kNoDenormals = 1e-25;  // keeps silence out of the processor's slow numbers

constexpr double kSupplyStep = .1, kLeastSupplyStep = 1e-4;  // shares of the supply, at rest

}  // namespace

Core::Core(Circuit circuit, double rate)
    : rate_(rate),
      devices_(std::move(circuit.devices)),
      ports_((int)circuit.ports.size()),
      network_(circuit, rate),
      blocks_([this] {
        PortOrder order = order_ports(
            devices_.spans(), [this](int port, int from) { return network_.kernel(port, from); });
        std::vector<int> new_port(order.old_port.size());
        for (std::size_t k = 0; k < new_port.size(); k++) new_port[order.old_port[k]] = (int)k;
        devices_.renumber(new_port);
        network_.reorder_ports(order.old_port);
        return order.blocks;
      }()),
      solver_(devices_, blocks_, ports_),
      lead_limits_(devices_.lead_limits()),
      state_(circuit.reactances.size(), 0.),
      volts_(ports_ + 4, 0.),
      amps_(ports_ + 4, 0.),
      volts_before_(volts_),
      rest_state_(state_),
      rest_volts_(volts_),
      rest_amps_(amps_),
      rest_kernel_((std::size_t)padded(ports_) * ports_ + 4, 0.),
      rest_open_(ports_ + 4, 0.) {
  for (const auto &k : circuit.knobs) knob_ohms_.push_back(k.drawn_ohms);
  network_.set_knobs(knob_ohms_);
  row_.assign(network_.step().stride + 8, 0.);
  solver_.set_kernel(network_.step().kernel(), network_.step().stride);
}

bool Core::set_knobs(const double *ohms) {
  if (!std::all_of(ohms, ohms + knobs(), [](double r) { return r > 0 && std::isfinite(r); }))
    return false;
  std::copy_n(ohms, knobs(), knob_ohms_.begin());
  network_.set_knobs(knob_ohms_);
  solver_.set_kernel(network_.step().kernel(), network_.step().stride);
  return true;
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

bool Core::rest() {
  network_.update_rest();
  const int stride = padded(ports_);
  for (int c = 0; c < ports_; c++)
    for (int r = 0; r < ports_; r++)
      rest_kernel_[(std::size_t)c * stride + r] = network_.rest_kernel(r, c);
  solver_.set_kernel(rest_kernel_.data(), stride);
  std::fill(volts_.begin(), volts_.end(), 0.);
  std::fill(amps_.begin(), amps_.end(), 0.);

  // the supply comes up in steps, halved wherever one fails
  bool found = true;
  for (double up = 0, step = kSupplyStep; ports_ && up < 1;) {
    const std::vector<double> volts = volts_, amps = amps_;
    const double to = std::min(1., up + step);
    if (settle_with_supply(to)) {
      up = to;
      step = std::min(kSupplyStep, 2 * step);
      continue;
    }
    volts_ = volts;
    amps_ = amps;
    step /= 2;
    if (step < kLeastSupplyStep) {
      found = false;
      settle_with_supply(1);
      break;
    }
  }
  network_.rest_states(amps_, rest_state_);
  found |= network_.polish_rest(devices_, volts_, amps_, rest_state_);
  rest_volts_ = volts_;
  rest_amps_ = amps_;
  go_to_rest();
  solver_.set_kernel(network_.step().kernel(), network_.step().stride);
  return found;
}

void Core::go_to_rest() {
  state_ = rest_state_;
  volts_ = volts_before_ = rest_volts_;
  amps_ = rest_amps_;
  solver_.forget();
}

double Core::probe_volts(int probe) const {
  const StepMatrix &m = network_.step();
  const int row = m.ports + m.states + probe;
  double volts = m.constant()[row];
  for (int j = 0; j < m.states; j++) volts += m.column(j)[row] * state_[j];
  for (int k = 0; k < m.ports; k++) volts += m.kernel()[(std::size_t)k * m.stride + row] * amps_[k];
  return volts;
}

void Core::solve_ports(const double *open) {
  // start where the ports are heading, but never past a junction's next e-fold
  for (int j = 0; j < ports_; j += 4) {
    const Vec4 now = load4(&volts_[j]), most = load4(&lead_limits_[j]);
    Vec4 ahead = now - load4(&volts_before_[j]);
    store4(&volts_before_[j], now);
    ahead = ahead > most ? most : ahead;
    store4(&volts_[j], now + (ahead < -most ? -most : ahead));
  }
  const int steps = solver_.solve(open, volts_.data(), amps_.data(), kMostSteps, kTolerance);
  counts_.steps += std::min(steps, kMostSteps);
  counts_.unsettled += steps > kMostSteps;
}

void Core::run(const double *in, double *out, int n) {
  const StepMatrix &m = network_.step();
  const int rows = m.stride;
  double *row = row_.data();
  for (int t = 0; t < n; t++) {
    for (int r = 0; r < rows; r++) row[r] = m.input()[r] * in[t] + m.constant()[r];
    add_product(row, m.column(0), rows, rows, state_.data(), m.states);
    if (ports_) {
      const long long unsettled = counts_.unsettled;
      solve_ports(row);
      add_product(row, m.kernel(), rows, rows, amps_.data(), ports_);
      if (counts_.unsettled == unsettled) {
        // `row` now has the ports' volts from the network itself: how far the inverse is out
        double drift = 0;
        for (int j = 0; j < ports_; j++) drift = std::max(drift, std::fabs(row[j] - volts_[j]));
        if (drift > kMostDrift) solver_.forget();
      }
    }
    const double *next = row + ports_;
    double *probes = row + ports_ + m.states;
    for (int j = 0; j < m.states; j++) state_[j] = next[j] + kNoDenormals;
    bool failed = false;  // written so that a NaN counts
    for (int j = 0; j < m.states + m.probes; j++) failed |= !(std::fabs(next[j]) < kRunaway);
    if (failed) {
      go_to_rest();
      std::fill(probes, probes + m.probes, 0.);
      counts_.resets++;
    }
    for (int j = 0; j < m.probes; j++) *out++ = probes[j];
  }
  counts_.samples += n;
}

std::complex<double> Core::transfer(int probe, double hertz) const {
  using Eigen::MatrixXd;
  const StepMatrix &m = network_.step();
  const Eigen::Map<const MatrixXd, 0, Eigen::OuterStride<>> step(
      m.data.data(), m.ports + m.states + m.probes, m.columns(), Eigen::OuterStride<>(m.stride));
  MatrixXd linear = step.leftCols(m.states + 1);  // by states and input
  if (m.ports) {
    std::vector<double> amps(m.ports), slopes(2 * m.ports + 2);
    devices_.evaluate(volts_.data(), amps.data(), slopes.data());
    MatrixXd g = MatrixXd::Zero(m.ports, m.ports);
    for (const PortSpan &s : devices_.spans())
      for (int q = s.first; q <= s.last(); q++)
        for (int c = 0; c <= s.two; c++) g(q, s.first + c) = slopes[2 * q + c];
    const MatrixXd kernel = step.block(0, m.states + 2, m.ports, m.ports);
    const MatrixXd loop = MatrixXd::Identity(m.ports, m.ports) - kernel * g;
    linear += step.rightCols(m.ports) * g *
              loop.partialPivLu().solve(MatrixXd(step.block(0, 0, m.ports, m.states + 1)));
  }
  const std::complex<double> z = std::polar(1., 2 * M_PI * hertz / rate_);
  const int out = m.ports + m.states + probe;
  Eigen::MatrixXcd a = -linear.block(m.ports, 0, m.states, m.states).cast<std::complex<double>>();
  a.diagonal().array() += z;
  const Eigen::VectorXcd driven = linear.block(m.ports, m.states, m.states, 1)
                                      .cast<std::complex<double>>();
  const Eigen::VectorXcd state = a.partialPivLu().solve(driven);
  std::complex<double> heard = linear(out, m.states);
  for (int j = 0; j < m.states; j++) heard += linear(out, j) * state(j);
  return heard;
}

}  // namespace solum
