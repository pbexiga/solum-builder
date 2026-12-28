#include "network.h"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace solum {
namespace {

using Eigen::MatrixXd;
using Eigen::VectorXd;

constexpr double kNodeLeak = 1e-12;     // siemens from every node to ground: none can float
constexpr double kRestInductor = 1e4;   // an inductor at rest: nearly a short, in siemens

constexpr int kPolishRounds = 20, kSettleRounds = 200;
constexpr double kPolished = 1e-6;     // volts a port still moves by when the rest is found
constexpr double kPolishReach = 1;     // further than this isn't polishing

void stamp(MatrixXd &m, NodePair at, double siemens) {
  if (at.a >= 0) m(at.a, at.a) += siemens;
  if (at.b >= 0) m(at.b, at.b) += siemens;
  if (at.a >= 0 && at.b >= 0) {
    m(at.a, at.b) -= siemens;
    m(at.b, at.a) -= siemens;
  }
}

// x[a] += value, x[b] -= value: a row that reads a pair, or a column that drives one.
template <class Vector>
void stamp_pair(Vector &&x, NodePair at, double value) {
  if (at.a >= 0) x(at.a) += value;
  if (at.b >= 0) x(at.b) -= value;
}

// The nodal equations without the reactances and the knobs, and their right-hand sides.
struct Nodal {
  MatrixXd matrix;
  VectorXd input, constant;

  explicit Nodal(const Circuit &c) {
    const int size = c.nodes + (int)(c.voltage_sources.size() + c.followers.size() +
                                     c.midpoints.size());
    matrix = MatrixXd::Zero(size, size);
    input = constant = VectorXd::Zero(size);
    for (int n = 0; n < c.nodes; n++) matrix(n, n) += kNodeLeak;
    for (const auto &r : c.resistors) stamp(matrix, r.at, r.siemens);
    for (const auto &t : c.transconductances) {
      for (const auto &[row, sign] : {std::pair{t.out.a, 1.}, std::pair{t.out.b, -1.}})
        if (row >= 0) stamp_pair(matrix.row(row), t.in, sign * t.siemens);
    }
    int branch = c.nodes;  // each held node adds its unknown current and its equation
    for (const auto &v : c.voltage_sources) {
      stamp_pair(matrix.col(branch), v.at, 1);
      stamp_pair(matrix.row(branch), v.at, 1);
      constant(branch) = v.volts;
      input(branch++) = v.signal;
    }
    for (const auto &f : c.followers) {
      stamp_pair(matrix.col(branch), {f.out, kGround}, 1);
      stamp_pair(matrix.row(branch), {f.out, f.in}, 1);
      branch++;
    }
    for (const auto &m : c.midpoints) {
      stamp_pair(matrix.col(branch), {m.out, kGround}, 1);
      stamp_pair(matrix.row(branch), {m.out, kGround}, 1);
      stamp_pair(matrix.row(branch), {kGround, m.high}, .5);
      stamp_pair(matrix.row(branch), {kGround, m.low}, .5);
      branch++;
    }
    for (const auto &i : c.current_sources) stamp_pair(constant, i.at, -i.amps);
  }
};

}  // namespace

Network::Network(const Circuit &circuit, double rate)
    : states_((int)circuit.reactances.size()),
      ports_((int)circuit.ports.size()),
      probes_((int)circuit.probes.size()),
      knobs_((int)circuit.knobs.size()) {
  for (const auto &r : circuit.reactances) {
    companion_.push_back(r.inductor ? 1 / rate / (2 * r.value) : 2 * r.value / (1 / rate));
    inductor_.push_back(r.inductor);
  }
  for (int j = 0; j < states_; j++) {
    sign_.push_back(inductor_[j] ? -1 : 1);
    over_.push_back(1 / (2 * companion_[j]));
  }
  for (Doubles *x : {&sign_, &over_, &companion_}) x->resize(padded(states_), 0.);
  for (double farads : circuit.farads) port_companion_.push_back(2 * farads / (1 / rate));
  port_companion_.resize(padded(ports_), 0.);
  for (int p = 0; p < probes_; p++) heard_.push_back(p);
  for (const auto &k : circuit.knobs) drawn_siemens_.push_back(1 / k.drawn_ohms);
  resting_ = reduced(circuit, true);
  playing_ = reduced(circuit, false);
  if (!resting_.allFinite() || !playing_.allFinite())
    throw std::invalid_argument("the circuit has no solution: two sources may be fighting");
}

MatrixXd Network::reduced(const Circuit &c, bool at_rest) {
  const Nodal nodal(c);
  MatrixXd matrix = nodal.matrix;
  for (int j = 0; j < states_; j++) {
    const double open = inductor_[j] ? kRestInductor : 0;
    stamp(matrix, c.reactances[j].at, at_rest ? open : companion_[j]);
  }
  if (!at_rest)
    for (int p = 0; p < ports_; p++) stamp(matrix, c.ports[p], port_companion_[p]);
  for (int j = 0; j < knobs_; j++) stamp(matrix, c.knobs[j].at, drawn_siemens_[j]);

  // a capacitor's history current flows into its first node, an inductor's out of it
  MatrixXd driven = MatrixXd::Zero(matrix.rows(), states_ + 2 + ports_ + knobs_);
  int column = 0;
  for (int j = 0; j < states_; j++)
    stamp_pair(driven.col(column++), c.reactances[j].at, inductor_[j] ? -1. : 1.);
  driven.col(column++) = nodal.input;
  driven.col(column++) = nodal.constant;
  for (const auto &flows : c.drives) {
    for (const auto &f : flows) stamp_pair(driven.col(column), f.at, -f.share);
    column++;
  }
  for (const auto &k : c.knobs) stamp_pair(driven.col(column++), k.at, -1);

  MatrixXd read = MatrixXd::Zero(ports_ + probes_ + states_ + knobs_, matrix.rows());
  int row = 0;
  for (const NodePair &p : c.ports) stamp_pair(read.row(row++), p, 1);
  for (int p : c.probes) stamp_pair(read.row(row++), {p, kGround}, 1);
  for (const auto &r : c.reactances) stamp_pair(read.row(row++), r.at, 1);
  for (const auto &k : c.knobs) stamp_pair(read.row(row++), k.at, 1);

  const Eigen::PartialPivLU<MatrixXd> lu(matrix);
  MatrixXd solved = lu.solve(driven);
  solved += lu.solve(driven - matrix * solved);  // refined: conductances span 1e-12 to 1e4
  const MatrixXd result = read * solved;
  if (at_rest) {
    whole_ = std::move(matrix);
    whole_driven_ = std::move(driven);
    whole_read_ = std::move(read);
  }
  return result;
}

void Network::reorder_ports(const std::vector<int> &old_port) {
  const int before = ports_, now = (int)old_port.size();
  auto rows = [&](const MatrixXd &m) {
    MatrixXd out = MatrixXd::Zero(m.rows() - before + now, m.cols());
    for (int k = 0; k < now; k++)
      if (old_port[k] >= 0) out.row(k) = m.row(old_port[k]);
    out.bottomRows(m.rows() - before) = m.bottomRows(m.rows() - before);
    return out;
  };
  auto columns = [&](const MatrixXd &m) {
    const int first = first_port_column(), after = (int)m.cols() - first - before;
    MatrixXd out = MatrixXd::Zero(m.rows(), m.cols() - before + now);
    out.leftCols(first) = m.leftCols(first);
    for (int k = 0; k < now; k++)
      if (old_port[k] >= 0) out.col(first + k) = m.col(first + old_port[k]);
    out.rightCols(after) = m.rightCols(after);
    return out;
  };
  playing_ = columns(rows(playing_));
  resting_ = columns(rows(resting_));
  whole_read_ = rows(whole_read_);
  whole_driven_ = columns(whole_driven_);
  Doubles companion(padded(now), 0.);
  for (int k = 0; k < now; k++)
    if (old_port[k] >= 0) companion[k] = port_companion_[old_port[k]];
  port_companion_ = std::move(companion);
  ports_ = now;
}

void Network::set_knobs(const Doubles &ohms) {
  change_.resize(knobs_);
  for (int j = 0; j < knobs_; j++) change_(j) = 1 / ohms[j] - drawn_siemens_[j];
  apply_knobs(playing_, playing_now_);
  fill_step();
}

// A knob's change from its drawn value is a current source worth change x its volts, which is a
// correction of as many columns as there are knobs.
void Network::apply_knobs(const MatrixXd &drawn, MatrixXd &out) {
  const int rows = ports_ + probes_ + states_, columns = first_port_column() + ports_;
  out.resize(rows, columns);
  out.noalias() = drawn.topLeftCorner(rows, columns);
  if (!knobs_) return;
  loop_.setIdentity(knobs_, knobs_);
  loop_.noalias() -= drawn.block(rows, columns, knobs_, knobs_) * change_.asDiagonal();
  knob_lu_.compute(loop_);
  knob_volts_.noalias() = knob_lu_.solve(drawn.block(rows, 0, knobs_, columns));
  knob_gain_.noalias() = drawn.block(0, columns, rows, knobs_) * change_.asDiagonal();
  out.noalias() += knob_gain_ * knob_volts_;
}

void Network::fill_step() {
  StepMatrix &m = step_;
  m.ports = ports_;
  m.states = states_;
  m.stride = (m.first_probe() + probes_ + 7) & ~7;
  m.data.assign((std::size_t)m.stride * m.columns(), 0);
  for (int c = 0; c < m.columns(); c++) {
    double *out = m.data.data() + (std::size_t)c * m.stride;
    for (int r = 0; r < ports_; r++) out[r] = playing_now_(r, c);
    out += m.first_state();
    for (int r = 0; r < states_; r++) {
      const double history = c == r ? (inductor_[r] ? 1. : -1.) : 0.;
      *out++ = 2 * companion_[r] * playing_now_(ports_ + probes_ + r, c) + history;
    }
  }
  fill_probes();
}

void Network::fill_probes() {
  StepMatrix &m = step_;
  m.probes = (int)heard_.size();
  for (int c = 0; c < m.columns(); c++) {
    double *out = m.data.data() + (std::size_t)c * m.stride + m.first_probe();
    for (int p : heard_) *out++ = playing_now_(ports_ + p, c);
    std::fill_n(out, probes_ - m.probes, 0.);  // rows are taken four at a time
  }
}

void Network::set_probes(const int *which, int count) {
  heard_.assign(which, which + count);  // never more than at first: asks for no memory
  fill_probes();
}

double Network::rest_history(int j, double volts) const {
  return (inductor_[j] ? kRestInductor : companion_[j]) * volts;
}

void Network::rest_states(const Doubles &amps, Doubles &states) const {
  for (int j = 0; j < states_; j++) {
    const int row = ports_ + probes_ + j;
    double volts = resting_now_(row, states_ + 1);
    for (int q = 0; q < ports_; q++) volts += resting_now_(row, first_port_column() + q) * amps[q];
    states[j] = rest_history(j, volts);
  }
}

bool Network::polish_rest(const DeviceBank &devices, Doubles &volts,
                          Doubles &amps, Doubles &states) const {
  return rest_rounds(devices, 1, nullptr, volts, amps, states);
}

bool Network::settle_rest(const DeviceBank &devices, const Doubles &knees, double share, Doubles &volts,
                          Doubles &amps, Doubles &states) const {
  return rest_rounds(devices, share, &knees, volts, amps, states);
}

bool Network::rest_rounds(const DeviceBank &devices, double share, const Doubles *knees,
                          Doubles &volts, Doubles &amps,
                          Doubles &states) const {
  MatrixXd linear = whole_;
  for (int j = 0; j < knobs_; j++)
    linear -= whole_driven_.col(first_port_column() + ports_ + j) * change_(j) *
              whole_read_.row(ports_ + probes_ + states_ + j);
  const auto drives = whole_driven_.middleCols(first_port_column(), ports_);
  const auto reads = whole_read_.topRows(ports_);
  Doubles now = volts, device_amps(amps.size()), slopes(2 * ports_ + 8);
  const int rounds = knees ? kSettleRounds : kPolishRounds;
  for (int round = 0; round < rounds; round++) {
    devices.evaluate(now.data(), device_amps.data(), slopes.data());
    MatrixXd conductance = MatrixXd::Zero(ports_, ports_);
    for (const PortSpan &s : devices.spans())
      for (int q = s.first; q <= s.last(); q++)
        for (int c = 0; c <= s.two; c++)
          conductance(q, s.first + c) = slopes[2 * q + (s.first + c) % 2];
    const Eigen::Map<const VectorXd> at(now.data(), ports_), flowing(device_amps.data(), ports_);
    const VectorXd source = flowing - conductance * at;  // the devices' lines, at 0 volts
    const Eigen::PartialPivLU<MatrixXd> lu(linear - drives * conductance * reads);
    const VectorXd solution =
        lu.solve(share * whole_driven_.col(states_ + 1) + drives * source);
    const VectorXd next = reads * solution;
    const double moved = ports_ ? (next - at).cwiseAbs().maxCoeff() : 0;
    if (!std::isfinite(moved) || (!knees && moved >= kPolishReach)) return false;
    const VectorXd current = source + conductance * next;
    const Doubles before = now;
    std::copy_n(next.data(), ports_, now.begin());
    if (knees && devices.limit(before.data(), now.data(), *knees) > kPolished) continue;
    if (moved > kPolished) continue;
    volts = now;
    std::copy_n(current.data(), ports_, amps.begin());
    const VectorXd across = whole_read_.middleRows(ports_ + probes_, states_) * solution;
    for (int j = 0; j < states_; j++) states[j] = rest_history(j, across(j));
    return true;
  }
  return false;
}

}  // namespace solum
