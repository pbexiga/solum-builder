#include "circuit.h"

#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>

namespace solum {
namespace {

// our own op-amp cards' clamps: IS, and N kT/q
constexpr double kLeastSeries = 1e-3;  // ohms: less in series with a device is a wire
constexpr double kClampSaturation = 1e-15, kClampVolts = 0.05 * kThermalVolts;

std::vector<std::string> words_of(const std::string &text) {
  std::istringstream stream(text);
  std::vector<std::string> words;
  for (std::string word; stream >> word;) words.push_back(word);
  return words;
}

// One line of the list, read from left to right.
class Element {
 public:
  explicit Element(std::vector<std::string> words) : words_(std::move(words)) {}
  char kind() const { return words_[0].size() == 1 ? words_[0][0] : '?'; }
  const std::string &name() const { return words_.size() > 1 ? words_[1] : words_[0]; }

  const std::string &word() {
    if (next_ >= words_.size()) fail("has too few values");
    return words_[next_++];
  }
  double number() {
    const std::string &text = word();
    char *end = nullptr;
    const double x = std::strtod(text.c_str(), &end);
    if (end == text.c_str() || *end || !std::isfinite(x)) fail("has '" + text + "' for a number");
    return x;
  }
  double positive() {
    const double x = number();
    if (!(x > 0)) fail("has a value that must be above 0");
    return x;
  }
  void done() const {
    if (next_ != words_.size()) fail("has too many values");
  }
  [[noreturn]] void fail(const std::string &what) const {
    throw std::invalid_argument("element " + name() + " " + what);
  }

 private:
  std::vector<std::string> words_;
  std::size_t next_ = 2;
};

class Reader {
 public:
  Reader(const std::string &elements, const std::string &probes, const std::string &knobs) {
    knob_names_ = words_of(knobs);
    circuit_.knobs.assign(knob_names_.size(), {{kGround, kGround}, 0});
    std::istringstream lines(elements);
    for (std::string line; std::getline(lines, line);) {
      std::vector<std::string> words = words_of(line);
      if (words.empty()) continue;
      Element element(std::move(words));
      reading_ = element.name();
      if (!names_.insert(element.kind() + element.name()).second) element.fail("is there twice");
      read(element);
      element.done();
    }
    for (std::size_t j = 0; j < knob_names_.size(); j++)
      if (circuit_.knobs[j].drawn_ohms == 0)
        throw std::invalid_argument("no resistor called " + knob_names_[j]);
    for (const std::string &name : words_of(probes)) {
      if (name != "0" && !nodes_.count(name))
        throw std::invalid_argument("no node called " + name);
      circuit_.probes.push_back(node(name));
    }
    if (circuit_.probes.empty()) throw std::invalid_argument("no probe was asked for");
    if (circuit_.ports.size() > (std::size_t)kMaxPorts)
      throw std::invalid_argument("too many nonlinear parts: " +
                                  std::to_string(circuit_.ports.size()) + " ports, at most " +
                                  std::to_string(kMaxPorts));
  }

  Circuit take() {
    give_ports_their_capacitors();
    return std::move(circuit_);
  }

 private:
  // A capacitor right across a port, whichever way round, is the port's own.
  void give_ports_their_capacitors() {
    circuit_.farads.assign(circuit_.ports.size(), 0.);
    std::erase_if(circuit_.reactances, [this](const Circuit::Reactance &r) {
      if (r.inductor) return false;
      for (std::size_t p = 0; p < circuit_.ports.size(); p++) {
        const NodePair at = circuit_.ports[p];
        const auto &drive = circuit_.drives[p];
        const bool across =
            (at.a == r.at.a && at.b == r.at.b) || (at.a == r.at.b && at.b == r.at.a);
        // its current must flow where the port's does
        const bool alone = drive.size() == 1 && drive[0].share == 1 &&
                           drive[0].at.a == at.a && drive[0].at.b == at.b;
        if (!across || !alone) continue;
        circuit_.farads[p] += r.value;
        return true;
      }
      return false;
    });
  }

  int node(const std::string &name) {
    if (name == "0") return kGround;
    const auto [at, is_new] = nodes_.try_emplace(name, circuit_.nodes);
    if (is_new) circuit_.nodes++;
    return at->second;
  }
  int node(Element &e) { return node(e.word()); }
  NodePair node_pair(Element &e) {
    const int a = node(e);
    return {a, node(e)};
  }

  // The far side of a device's own series resistance, or the node itself when it has none to speak
  // of: a MOSFET card's microohm drowns the rest of the circuit in rounding.
  int behind(int from, double ohms) {
    if (ohms < kLeastSeries) return from;
    const int inside = node("_inside" + std::to_string(insides_++));
    circuit_.resistors.push_back({{from, inside}, 1 / ohms});
    return inside;
  }
  void capacitor(int a, int b, double farads) {
    if (farads > 0) circuit_.reactances.push_back({{a, b}, farads, false});
  }
  // The next port, driven where it's read unless told otherwise.
  int port(NodePair read_at) { return port(read_at, {{read_at}}); }
  int port(NodePair read_at, std::vector<Circuit::Flow> flows) {
    circuit_.ports.push_back(read_at);
    circuit_.drives.push_back(std::move(flows));
    circuit_.owners.push_back(reading_);
    return (int)circuit_.ports.size() - 1;
  }

  void read(Element &e) {
    switch (e.kind()) {
      case 'R': return read_resistor(e);
      case 'C': { const NodePair at = node_pair(e); return capacitor(at.a, at.b, e.number()); }
      case 'L': { const NodePair at = node_pair(e);
        circuit_.reactances.push_back({at, e.positive(), true}); return; }
      case 'V': { const NodePair at = node_pair(e); const double volts = e.number();
        circuit_.voltage_sources.push_back({at, volts, e.number()}); return; }
      case 'I': { const NodePair at = node_pair(e);
        circuit_.current_sources.push_back({at, e.number()}); return; }
      case 'G': { const NodePair at = node_pair(e), seen = node_pair(e);
        circuit_.transconductances.push_back({at, seen, e.number()}); return; }
      case 'D': return read_diode(e);
      case 'Q': return read_bjt(e);
      case 'J': return read_jfet(e);
      case 'M': return read_mosfet(e);
      case 'T': return read_triode(e);
      case 'O': return read_opamp(e);
      case 'P': return read_macromodel_opamp(e);
      case 'A': return read_ota(e);
      default: e.fail("is of a kind the engine doesn't know");
    }
  }

  void read_resistor(Element &e) {
    const NodePair at = node_pair(e);
    const double ohms = e.positive();
    const auto knob = std::find(knob_names_.begin(), knob_names_.end(), e.name());
    if (knob != knob_names_.end())
      circuit_.knobs[(std::size_t)(knob - knob_names_.begin())] = {at, ohms};
    else
      circuit_.resistors.push_back({at, 1 / ohms});
  }

  void read_diode(Element &e) {
    const int anode = node(e), cathode = node(e);
    const double saturation = e.positive(), emission_volts = e.positive() * kThermalVolts;
    const int inside = behind(anode, e.number());
    const double farads = e.number();
    const bool pair = e.number() != 0;
    const int at = port({inside, cathode});
    if (pair) circuit_.devices.pairs.push_back({at, saturation, emission_volts});
    else circuit_.devices.diodes.push_back({at, saturation, emission_volts});
    capacitor(inside, cathode, farads);
  }

  void read_bjt(Element &e) {
    const int collector = node(e), base = node(e), emitter = node(e);
    Bjt d{};
    d.p[Bjt::kPolarity] = e.number() < 0 ? -1 : 1;
    d.p[Bjt::kSaturation] = e.positive();
    d.p[Bjt::kForwardSlope] = 1 / (e.positive() * kThermalVolts);
    d.p[Bjt::kReverseSlope] = 1 / (e.positive() * kThermalVolts);
    d.p[Bjt::kForwardLoss] = 1 / e.positive();
    d.p[Bjt::kReverseLoss] = 1 / e.positive();
    d.p[Bjt::kEmitterLeak] = e.number();
    d.p[Bjt::kEmitterLeakSlope] = 1 / (e.positive() * kThermalVolts);
    d.p[Bjt::kCollectorLeak] = e.number();
    d.p[Bjt::kCollectorLeakSlope] = 1 / (e.positive() * kThermalVolts);
    for (int c = Bjt::kForwardEarly; c <= Bjt::kKneePower; c++) d.p[c] = e.number();
    const double re = e.number(), rc = e.number(), rb = e.number();
    const int c = behind(collector, rc), b = behind(base, rb), em = behind(emitter, re);
    capacitor(b, em, e.number());
    capacitor(b, c, e.number());
    for (double &x : d.charge) x = e.number();
    if (!(d.charge[Bjt::kEmitterBarrier] > 0 && d.charge[Bjt::kCollectorBarrier] > 0 &&
          d.charge[Bjt::kEmitterGrading] < 1 && d.charge[Bjt::kCollectorGrading] < 1 &&
          d.charge[Bjt::kStraightFrom] < 1))
      e.fail("has an impossible junction capacitance");
    d.port = port({b, em});
    port({b, c});
    circuit_.devices.bjts.push_back(d);
  }

  void read_jfet(Element &e) {
    const int drain = node(e), gate = node(e), source = node(e);
    Jfet d{};
    d.polarity = e.number() < 0 ? -1 : 1;
    d.pinch_off = e.number();
    d.gain = e.positive();
    d.lambda = e.number();
    d.saturation = e.positive();
    const int dr = behind(drain, e.number()), so = behind(source, e.number());
    capacitor(gate, so, e.number());
    capacitor(gate, dr, e.number());
    d.port = port({gate, so});
    port({gate, dr});
    circuit_.devices.jfets.push_back(d);
  }

  void read_mosfet(Element &e) {
    const int drain = node(e), gate = node(e), source = node(e);
    Mosfet d{};
    d.polarity = e.number() < 0 ? -1 : 1;
    d.threshold = d.polarity * e.number();
    d.gain = e.positive();
    d.lambda = e.number();
    d.theta = e.number();
    d.softness = e.positive();
    d.shift = e.number();
    d.triode = e.positive();
    const int dr = behind(drain, e.number()), so = behind(source, e.number());
    const int g = behind(gate, e.number());
    capacitor(g, so, e.number());
    capacitor(g, dr, e.number());
    const double least = e.number(), most = e.number();
    d.swing = (most - least) / (1 + std::acos(0.));  // from its tanh's 1 to its arctangent's -pi/2
    d.middle = most - d.swing;
    d.bend = e.positive();
    d.port = port({g, so});
    port({g, dr});
    circuit_.devices.mosfets.push_back(d);
  }

  void read_triode(Element &e) {
    const int plate = node(e), grid = node(e), cathode = node(e);
    Triode d{};
    d.power = d.sharpness = all4(1.);
    auto space = [&](Triode::Lane lane) {
      d.gain[lane] = e.positive();
      d.by_plate[lane] = 1 / e.positive();
      d.power[lane] = e.positive();
      d.sharpness[lane] = e.positive();
    };
    space(Triode::kHigh);
    d.gain[Triode::kGrid] = e.positive();
    d.power[Triode::kGrid] = e.positive();
    d.sharpness[Triode::kGrid] = e.positive();
    space(Triode::kLow);
    d.blend_volts = e.positive();
    capacitor(grid, cathode, e.number());
    capacitor(grid, plate, e.number());
    capacitor(plate, cathode, e.number());
    d.port = port({grid, cathode});
    port({plate, cathode});
    circuit_.devices.triodes.push_back(d);
  }

  struct OpampPins {
    int plus, minus, high, low, out;
  };
  OpampPins read_pins(Element &e) {
    const int plus = node(e), minus = node(e), high = node(e), low = node(e);
    return {plus, minus, high, low, node(e)};
  }

  // What the supply and the inputs give an op-amp besides its signal: the inputs' bias amps.
  double draw_current(Element &e, const OpampPins &pins) {
    circuit_.current_sources.push_back({{pins.high, pins.low}, e.number()});
    const double bias = e.number();
    if (bias != 0) {
      circuit_.current_sources.push_back({{pins.plus, kGround}, bias});
      circuit_.current_sources.push_back({{pins.minus, kGround}, bias});
    }
    const double across_supply = e.number();
    if (across_supply > 0)
      circuit_.resistors.push_back({{pins.high, pins.low}, 1 / across_supply});
    return bias;
  }
  // The input pair: its tail's current goes to `into`, and the bias currents go with it from
  // one input to the other.
  void input_stage(InputStage &input, const OpampPins &pins, NodePair into, double bias) {
    const NodePair across{pins.plus, pins.minus};
    input.port = port(across, {{into}, {across, std::fabs(bias) / input.most_amps}});
    circuit_.devices.inputs.push_back(std::move(input));
  }

  InputStage::Curve read_curve(Element &e) {
    const double knee = e.number(), tail = e.number();
    const std::string &kind = e.word();
    if (kind != "bjt" && kind != "jfet") e.fail("has an input stage that isn't bjt or jfet");
    if (knee == 0) return {};  // a plain tanh
    const bool possible = kind == "bjt" ? knee > -2 * kThermalVolts : knee < 0 && tail > 0;
    if (!possible) e.fail("has an impossible input stage");
    return kind == "bjt" ? InputStage::bipolar_curve(knee) : InputStage::jfet_curve(-knee, tail);
  }

  // Our own op-amp: input stage into an integrator, clamped hard to the supply, then a follower
  // with an output resistance.
  void read_opamp(Element &e) {
    const OpampPins pins = read_pins(e);
    const int gain = node("_gain" + e.name()), middle = node("_middle" + e.name());
    const int follower = node("_follower" + e.name());
    circuit_.midpoints.push_back({middle, pins.high, pins.low});
    circuit_.followers.push_back({follower, gain});
    InputStage input{};
    input.conductance = e.positive();
    input.most_amps = e.positive();
    const double ohms = e.positive(), farads = e.positive();
    RailClamp clamp{};
    clamp.saturation = kClampSaturation;
    clamp.emission_volts = kClampVolts;
    clamp.headroom_high = e.number();
    clamp.headroom_low = e.number();
    circuit_.resistors.push_back({{follower, pins.out}, 1 / e.positive()});
    circuit_.resistors.push_back({{gain, middle}, 1 / ohms});
    capacitor(gain, middle, farads);
    const double bias = draw_current(e, pins);
    clamp.half_supply = e.number();
    input.curve = read_curve(e);
    input_stage(input, pins, {middle, gain}, bias);
    clamp.port = port({gain, middle});
    circuit_.devices.clamps.push_back(clamp);
  }

  // A maker's macromodel (Boyle's): the input stage into the second one's input node, which the
  // compensation capacitor, an element of its own, ties to that stage's output. The clamps hold
  // the output by turning the second stage back, so its input winds up meanwhile, and what it
  // takes to unwind is heard: a BD-2's last op-amp drifted by 0.4 V without.
  void read_macromodel_opamp(Element &e) {
    const OpampPins pins = read_pins(e);
    const int first = node(e), second = node(e), middle = node("_middle" + e.name());
    circuit_.midpoints.push_back({middle, pins.high, pins.low});
    InputStage input{};
    input.conductance = e.positive();
    input.most_amps = e.positive();
    circuit_.resistors.push_back({{first, kGround}, 1 / e.positive()});
    circuit_.resistors.push_back({{second, middle}, 1 / e.positive()});
    circuit_.transconductances.push_back({{second, middle}, {first, kGround}, e.positive()});
    RailClamp clamp{};
    clamp.saturation = e.positive();
    clamp.emission_volts = e.positive() * kThermalVolts;
    clamp.headroom_high = e.number();
    clamp.headroom_low = e.number();
    circuit_.resistors.push_back({{second, pins.out}, 1 / e.positive()});
    const double bias = draw_current(e, pins);
    clamp.half_supply = e.number();
    input.curve = read_curve(e);
    input_stage(input, pins, {first, kGround}, bias);
    clamp.port = port({pins.out, middle}, {{{second, middle}}});
    circuit_.devices.clamps.push_back(clamp);
  }

  // An OTA: the current into its bias pin, split by the inputs between the output's two halves,
  // one from V+ into it and one from it to V-. Each input's base takes its loss of the current,
  // more or less of it as they steer. A half whose share is 0 is off.
  void read_ota(Element &e) {
    const OpampPins pins = read_pins(e);
    const int bias = node(e), middle = node("_middle" + e.name());
    circuit_.midpoints.push_back({middle, pins.high, pins.low});
    Ota d{};
    d.saturation = e.positive();
    d.emission_volts = e.positive() * kThermalVolts;
    const int inside = behind(bias, e.number());
    const double loss = e.number(), drawn = e.number();
    const double source = e.number() / 2, sink = e.number() / 2;
    d.port = port({pins.plus, pins.minus}, {{{pins.high, pins.out}, source},
                                            {{pins.low, pins.out}, sink},
                                            {{pins.plus, pins.minus}, loss}});
    port({inside, pins.low}, {{{inside, pins.low}},
                              {{pins.high, pins.out}, source},
                              {{pins.out, pins.low}, sink},
                              {{pins.high, pins.low}, drawn},
                              {{pins.plus, pins.low}, loss},
                              {{pins.minus, pins.low}, loss}});
    circuit_.devices.otas.push_back(d);
    RailClamp clamp{};
    clamp.saturation = kClampSaturation;
    clamp.emission_volts = kClampVolts;
    clamp.headroom_high = e.number();
    clamp.headroom_low = e.number();
    clamp.half_supply = e.number();
    clamp.port = port({pins.out, middle});
    circuit_.devices.clamps.push_back(clamp);
  }

  Circuit circuit_;
  std::map<std::string, int> nodes_;
  std::set<std::string> names_;  // each after its kind
  std::vector<std::string> knob_names_;
  std::string reading_;  // the element's name
  int insides_ = 0;
};

}  // namespace

Circuit read_circuit(const std::string &elements, const std::string &probes,
                     const std::string &knobs) {
  return Reader(elements, probes, knobs).take();
}

}  // namespace solum
