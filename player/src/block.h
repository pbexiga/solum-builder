#pragma once
#include <cstddef>
#include <vector>

#include "control.h"

namespace player {

// One thing in the chain: a pedal, an amp, a cab, an EQ. Volts in, volts out. Made and destroyed
// off the audio thread.
class Block {
 public:
  virtual ~Block() = default;
  // `x`: n samples in place, n at most kBlock. For the audio thread.
  virtual void process(double *x, int n) = 0;
  // Puts one of its controls somewhere, by its place in the list it was made with. Any thread.
  virtual void set(size_t control, double place) = 0;
  // Samples it delays the sound by.
  virtual int delay() const { return 0; }
  // Seconds what it last heard can go on sounding: switched off it's played silence for as long,
  // so nothing old comes out when it's switched on again.
  virtual double tail() const { return 0.5; }
};

}  // namespace player
