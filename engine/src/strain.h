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
  void rest(const Doubles &volts);
  // One sample on. `slopes` as DeviceBank::evaluate leaves them, `conductance`: what each port
  // sees, in siemens.
  double follow(const Doubles &slopes, const Doubles &conductance);

 private:
  const DeviceBank &devices_;
  std::vector<int> own_;       // where each port's own slope is
  Doubles usual_;  // the ports' own slopes, averaged over the last tenth of a second
  double share_;               // of a new slope in that average
};

}  // namespace solum
