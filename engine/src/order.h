// Which devices act on each other, and which only pass the signal on. An op-amp's output doesn't
// feel what it drives, so a pedal falls into blocks that are cheaper solved one after the other.
#pragma once
#include <functional>
#include <vector>

#include "solver.h"

namespace solum {

struct PortOrder {
  std::vector<PortBlock> blocks;  // in signal order
  std::vector<int> old_port;      // old_port[k]: which port becomes port k; -1: none, a filler
};

// `kernel(port, from)`: how much a port's current moves another port's volts.
PortOrder order_ports(const std::vector<PortSpan> &spans,
                      const std::function<double(int, int)> &kernel);

}  // namespace solum
