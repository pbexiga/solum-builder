// The element list, read: a circuit's linear network, its nonlinear devices and what's asked of it.
#pragma once
#include <string>
#include <vector>

#include "devices.h"

namespace solum {

constexpr int kGround = -1;

// Two nodes; what's measured or driven goes from the first to the second.
struct NodePair {
  int a, b;
};

struct Circuit {
  struct Resistor {
    NodePair at;
    double siemens;
  };
  struct Reactance {  // a capacitor (farads) or an inductor (henries)
    NodePair at;
    double value;
    bool inductor;
  };
  struct VoltageSource {
    NodePair at;
    double volts, signal;  // `signal`: how much of the input it adds
  };
  struct CurrentSource {
    NodePair at;
    double amps;
  };
  struct Transconductance {  // amps from out.a to out.b for volts across `in`
    NodePair out, in;
    double siemens;
  };
  struct Follower {  // `out` held at `in`'s volts
    int out, in;
  };
  struct Midpoint {  // `out` held halfway between two nodes
    int out, high, low;
  };
  struct Knob {
    NodePair at;
    double drawn_ohms;
  };

  int nodes = 0;
  std::vector<Resistor> resistors;
  std::vector<Reactance> reactances;
  std::vector<VoltageSource> voltage_sources;
  std::vector<CurrentSource> current_sources;
  std::vector<Transconductance> transconductances;
  std::vector<Follower> followers;
  std::vector<Midpoint> midpoints;
  std::vector<Knob> knobs;
  std::vector<int> probes;

  DeviceBank devices;
  std::vector<NodePair> ports;   // where each port's volts are read
  // Where its current flows: through the same pair, but in op-amps and OTAs, where shares of it
  // flow between other nodes too.
  struct Flow {
    NodePair at;
    double share = 1;
  };
  std::vector<std::vector<Flow>> drives;
  std::vector<std::string> owners;  // the element each port is of, by name
  std::vector<double> farads;    // across each port: it needs no state of its own in the matrix
};

// Throws std::invalid_argument, saying what's wrong with which element.
Circuit read_circuit(const std::string &elements, const std::string &probes,
                     const std::string &knobs);

}  // namespace solum
