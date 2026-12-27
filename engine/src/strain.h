// How far the circuit is from a small signal: 0 when its parts' slopes stand where they usually
// do, 1 and up when a part has all but changed what the circuit is (a diode that conducts).
#pragma once
#include <vector>

#include "devices.h"

namespace solum {

class Strain {
 public:
  Strain(const DeviceBank &devices, int ports, double rate);
  // At the operating point: the slopes there are the usual ones.
  void rest(const std::vector<double> &volts);
  // One sample on. `slopes` as DeviceBank::evaluate leaves them, `resistance` what each port sees.
  double follow(const std::vector<double> &slopes, const std::vector<double> &resistance);

 private:
  const DeviceBank &devices_;
  std::vector<int> own_;       // where each port's own slope is
  std::vector<double> usual_;  // the ports' own slopes, averaged over the last tenth of a second
  double share_;               // of a new slope in that average
};

}  // namespace solum
