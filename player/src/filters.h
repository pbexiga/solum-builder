#pragma once
#include <atomic>
#include <vector>

#include "control.h"
#include "levels.h"

namespace player {

// A band of an equaliser. At 0 dB, or for a cut at the end of its range, it changes nothing.
struct Band {
  enum Shape { lowCut, bell, highCut } shape = bell;
  double hertz = 1000;
  double db = 0;     // a bell's
  double width = 0;  // a bell's Q; the cuts are Butterworth's, 12 dB an octave
};

// Where a cut is off.
inline constexpr double kLowCutOff = 20, kHighCutOff = 20000;  // Hz
// The knobs that turn them, off as they start.
Control lowCutControl();
Control highCutControl();

// Bands one after another, any of which may be moved while it plays: each glides there. One that
// changes nothing costs nothing, and one that stands still is run over the whole block at once.
class Filters {
 public:
  explicit Filters(const std::vector<Band> &bands);

  // Any thread.
  void setHertz(size_t band, double hertz);
  void setDb(size_t band, double db);
  void setFlat(bool flat) { flat_ = flat; }  // the bells at 0 dB and the cuts off, wherever they're set

  void process(double *x, int n);  // the audio thread
  void clear();                    // the same: forgets the sound it holds

  // How much louder `hertz` comes out, in dB: the curve to draw.
  static double response(const std::vector<Band> &bands, double hertz);

 private:
  // A second-order section as two integrators, which stays quiet while it's turned (Simper's).
  // Its response is the usual biquad's.
  struct Section {
    double a1 = 0, a2 = 0, a3 = 0;  // from its frequency and width
    double dry = 1, band = 0, low = 0;  // the input, and what each integrator adds to it
    double one = 0, two = 0;  // what they hold
    bool idle = true;         // it changes nothing

    double run(double v0) {
      const double v3 = v0 - two, v1 = a1 * one + a2 * v3, v2 = two + a2 * one + a3 * v3;
      one = 2 * v1 - one;
      two = 2 * v2 - two;
      return dry * v0 + band * v1 + low * v2;
    }
    // `octave`: its frequency's, log2 of the hertz. Coming in, it starts settled on `now`.
    void shape(Band::Shape shape, double octave, double db, double width, double now = 0);
  };
  struct Each {
    explicit Each(const Band &band);
    const Band::Shape shape;
    const double width;
    std::atomic<double> toOctave, toDb;
    double octave = 0, db = 0;  // the audio thread's, and the next
    Section section;
  };

  bool moves(const Each &each) const;  // it isn't where it's going yet; asked once a block
  void glide(Each &each, double now, int samples);  // `now`: the sound that reaches it

  std::vector<Each> bands_;
  std::atomic<bool> flat_{false};
  bool started_ = false;
};

}  // namespace player
