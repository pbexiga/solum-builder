#include "strain.h"

namespace solum {
namespace {

constexpr double kMemory = .1;  // seconds

}  // namespace

Strain::Strain(const DeviceBank &devices, int ports, double rate)
    : devices_(devices), own_(ports), usual_(ports + 4, 0.), share_(1 / (kMemory * rate)) {
  for (int k = 0; k < ports; k++) own_[k] = 2 * k + k % 2;
}

void Strain::rest(const Doubles &volts) {
  Doubles amps(volts.size()), slopes(2 * usual_.size() + 8);
  devices_.evaluate(volts.data(), amps.data(), slopes.data());
  for (std::size_t k = 0; k < own_.size(); k++) usual_[k] = slopes[own_[k]];
}

double Strain::follow(const Doubles &slopes, const Doubles &conductance) {
  const int ports = (int)own_.size();
  alignas(32) double now[kMaxPorts + 4];
  for (int k = 0; k < ports; k++) now[k] = slopes[own_[k]];
  for (int k = ports; k < padded(ports); k++) now[k] = 0;
  Vec4 most{};
  for (int k = 0; k < ports; k += 4) {
    const Vec4 usual = load4(&usual_[k]), moved = load4(now + k) - usual;
    most = max4(most, abs4(moved) / (abs4(usual) + load4(&conductance[k])));
    store4(&usual_[k], usual + share_ * moved);
  }
  return largest(most);
}

}  // namespace solum
