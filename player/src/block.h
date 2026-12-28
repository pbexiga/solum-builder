#pragma once

namespace player {

// One thing in the chain: a pedal, an amp, a cab. Made and destroyed off the audio thread.
class Block {
 public:
  virtual ~Block() = default;
  // `x`: n samples in place, n at most kBlock. For the audio thread.
  virtual void process(double *x, int n) = 0;
};

}  // namespace player
