#pragma once
#include <array>
#include <atomic>

#include "block.h"
#include "levels.h"

namespace player {

// The built-in EQ: a low cut, three bands and a high cut.
class Eq : public Block {
 public:
  // What a new one has, in this order: it changes nothing.
  enum { lowCut, lowHz, lowDb, midHz, midDb, highHz, highDb, highCut, kControls };
  static std::vector<Control> controls();

  explicit Eq(const std::vector<Control> &controls);

  void process(double *x, int n) override;
  void set(size_t control, double place) override;

  // How much louder `hertz` comes out, in dB, with these controls: the curve to draw.
  static double response(const std::vector<Control> &controls, double hertz);

 private:
  // A second-order section as two integrators, which stays quiet while it's turned (Simper's).
  // Its response is the usual biquad's.
  struct Section {
    double a1 = 0, a2 = 0, a3 = 0;  // from its frequency and width
    double dry = 1, band = 0, low = 0;  // the input, and what each integrator adds to it
    double one = 0, two = 0;  // what they hold

    double run(double v0) {
      const double v3 = v0 - two, v1 = a1 * one + a2 * v3, v2 = two + a2 * one + a3 * v3;
      one = 2 * v1 - one;
      two = 2 * v2 - two;
      return dry * v0 + band * v1 + low * v2;
    }
  };
  using Sections = std::array<Section, 5>;
  using Places = std::array<double, kControls>;

  static void shape(const Places &at, Sections &sections);
  void glide(int samples);

  std::array<std::atomic<double>, kControls> wanted_;
  Places at_{};  // the audio thread's, and the next
  Sections sections_;
  bool started_ = false;
};

}  // namespace player
