#include "order.h"

#include <algorithm>
#include <cmath>

namespace solum {
namespace {

constexpr double kActs = 1e-6;  // less than this isn't an influence
constexpr double kLoop = 1e-4;  // an influence is dropped where its loop with the way back is less

using Table = std::vector<std::vector<char>>;

// The largest effect of device b's currents on device a's volts, against their own resistances.
double influence(PortSpan a, PortSpan b, const std::function<double(int, int)> &kernel) {
  double most = 0;
  for (int p = a.first; p <= a.last(); p++)
    for (int q = b.first; q <= b.last(); q++) {
      const double own_a = std::fabs(kernel(p, p)), own_b = std::fabs(kernel(q, q));
      most = std::max(most, std::fabs(kernel(p, q)) /
                                std::sqrt(std::max(own_a, 1e-3) * std::max(own_b, 1e-3)));
    }
  return most;
}

// reaches[b][a]: b acts on a, directly or through others.
Table reach_table(const std::vector<PortSpan> &spans,
                  const std::function<double(int, int)> &kernel) {
  const int n = (int)spans.size();
  Table reaches(n, std::vector<char>(n, 0));
  for (int a = 0; a < n; a++)
    for (int b = 0; b < n; b++) {
      if (a == b) continue;
      const double there = influence(spans[a], spans[b], kernel);
      const double back = influence(spans[b], spans[a], kernel);
      reaches[b][a] = there > kActs && (there >= back || there * back > kLoop);
    }
  for (int via = 0; via < n; via++)
    for (int a = 0; a < n; a++)
      if (reaches[a][via])
        for (int b = 0; b < n; b++)
          if (reaches[via][b]) reaches[a][b] = 1;
  return reaches;
}

// Groups of devices that reach each other, each after every group that reaches it.
std::vector<std::vector<int>> groups_in_order(const Table &reaches) {
  const int n = (int)reaches.size();
  std::vector<std::vector<int>> groups;
  std::vector<char> done(n, 0);
  for (int left = n; left > 0;)
    for (int a = 0; a < n; a++) {
      if (done[a]) continue;
      std::vector<int> group;
      bool ready = true;
      for (int b = 0; b < n; b++) {
        if (b == a || (reaches[a][b] && reaches[b][a])) group.push_back(b);
        else if (reaches[b][a] && !done[b]) ready = false;
      }
      if (!ready) continue;
      for (int b : group) done[b] = 1;
      left -= (int)group.size();
      groups.push_back(std::move(group));
    }
  return groups;
}

}  // namespace

PortOrder order_ports(const std::vector<PortSpan> &spans,
                      const std::function<double(int, int)> &kernel) {
  PortOrder order;
  int span = 0;
  auto &ports = order.old_port;
  for (const auto &group : groups_in_order(reach_table(spans, kernel))) {
    // Two-port devices start on an even port (see PortSolver): one-port ones make up the numbers.
    std::vector<int> singles, pairs;
    for (int device : group) (spans[device].two ? pairs : singles).push_back(device);
    if (!pairs.empty() && ports.size() % 2 && singles.empty()) ports.push_back(-1);
    PortBlock block{(int)ports.size(), 0, span, 0};
    if (!pairs.empty() && ports.size() % 2) {
      ports.push_back(spans[singles.back()].first);
      singles.pop_back();
    }
    for (int device : pairs) {
      ports.push_back(spans[device].first);
      ports.push_back(spans[device].first + 1);
    }
    for (int device : singles) ports.push_back(spans[device].first);
    block.ports = (int)ports.size() - block.first;
    block.last_span = span += (int)group.size();
    order.blocks.push_back(block);
  }
  return order;
}

}  // namespace solum
