#pragma once
#include "block.h"
#include "filters.h"

namespace player {

// The built-in EQ: a low cut, three bands and a high cut, and a level after them (D-1049).
class Eq : public Block {
 public:
  // What a new one has, in this order: it changes nothing.
  enum { lowCut, lowHz, lowDb, midHz, midDb, highHz, highDb, highCut, level, kControls };
  static std::vector<Control> controls();

  explicit Eq(const std::vector<Control> &controls) : filters_(bands(controls)), level_(fromDb(controls.at(level).at)) {}

  void process(double *x, int n) override {
    filters_.process(x, n);
    level_.process(x, n);
  }
  void set(size_t control, double place) override;

  // Its bands with these controls: for Filters::response, the curve to draw.
  static std::vector<Band> bands(const std::vector<Control> &controls);

 private:
  Filters filters_;
  Gain level_;
};

}  // namespace player
