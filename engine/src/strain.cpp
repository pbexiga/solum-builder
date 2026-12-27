#include "strain.h"

#include <algorithm>
#include <cmath>

namespace solum {
namespace {

constexpr double kMemory = .1;  // seconds
constexpr double kLeastOhms = 1e-3;

}  // namespace

Strain::Strain(const DeviceBank &devices, int ports, double rate)
    : devices_(devices), own_(ports), usual_(ports, 0.), share_(1 / (kMemory * rate)) {
  for (int k = 0; k < ports; k++) own_[k] = 2 * k;
  for (const PortSpan &s : devices.spans())
    if (s.two) own_[s.first + 1]++;
}

void Strain::rest(const std::vector<double> &volts) {
  std::vector<double> amps(volts.size()), slopes(2 * usual_.size() + 2);
  devices_.evaluate(volts.data(), amps.data(), slopes.data());
  for (std::size_t k = 0; k < usual_.size(); k++) usual_[k] = slopes[own_[k]];
}

double Strain::follow(const std::vector<double> &slopes, const std::vector<double> &resistance) {
  double most = 0;
  for (std::size_t k = 0; k < usual_.size(); k++) {
    const double moved = slopes[own_[k]] - usual_[k];
    const double around = std::fabs(usual_[k]) + 1 / (resistance[k] + kLeastOhms);
    most = std::max(most, std::fabs(moved) / around);
    usual_[k] += share_ * moved;
  }
  return most;
}

}  // namespace solum
