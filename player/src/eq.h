#pragma once
#include <array>

#include "block.h"
#include "filters.h"

namespace player {

// What an EQ's picture shows, chosen on each EQ for itself (D-1054).
struct EqView {
  bool spectrum = true, peaks = true;
  bool wide = false;  // 20 Hz to 20 kHz
  juce::var said() const;  // as a file has it
  static EqView read(const juce::var &from, EqView otherwise);
};

// The built-in EQ: a low cut, three bands and a high cut, and a level after them (D-1049). The
// global EQ, after every preset, is another one of these.
class Eq : public Block {
 public:
  // What a new one has, in this order: it changes nothing.
  enum { lowCut, lowHz, lowDb, midHz, midDb, highHz, highDb, highCut, level, flat, kControls };
  static std::vector<Control> controls();

  // A band's controls: a cut has no dB.
  struct Handle {
    const char *name;
    size_t hertz;
    size_t db;  // kControls: none
    bool cuts() const { return db == kControls; }
  };
  static constexpr std::array<Handle, 5> kBands{{{"Low cut", lowCut, kControls},
                                                 {"Low", lowHz, lowDb},
                                                 {"Mid", midHz, midDb},
                                                 {"High", highHz, highDb},
                                                 {"High cut", highCut, kControls}}};

  explicit Eq(const std::vector<Control> &controls)
      : filters_(bands(controls)), level_(fromDb(controls.at(level).at)) {
    filters_.setFlat(controls.at(flat).at > .5);
  }

  void process(double *x, int n) override {
    filters_.process(x, n);
    level_.process(x, n);
  }
  void set(size_t control, double place) override;

  // Its bands with these controls: for Filters::response, the curve to draw.
  static std::vector<Band> bands(const std::vector<Control> &controls);
  // The controls of one that sounds as it does with its bands flat: no band does anything, each
  // where it was. `flat` itself is off.
  static std::vector<Control> flattened(std::vector<Control> controls);

 private:
  Filters filters_;
  Gain level_;
};

}  // namespace player
