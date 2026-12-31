#pragma once
#include <cstddef>
#include <vector>

#include "control.h"

namespace player {

// One thing in the chain: a pedal, an amp, a cab, an EQ, a gate. Volts in, volts out. Made and destroyed
// off the audio thread.
class Block {
 public:
  virtual ~Block() = default;
  // `x`: n samples in place, n at most kBlock, or twice that when it's `doubled`. For the audio thread.
  virtual void process(double *x, int n) = 0;
  // The guitar's cable goes into it: it's given the guitar itself, whatever is before it, and `hear`
  // makes of those volts, at the player's rate, what `process` takes.
  virtual bool plugged() const { return false; }
  virtual void hear(double *, int) {}
  // Puts one of its controls somewhere, by its place in the list it was made with. Any thread.
  virtual void set(size_t control, double place) = 0;
  // It plays at twice the player's rate; the chain takes the sound there and back.
  virtual bool doubled() const { return false; }
  // It only turns the level, so it takes the sound at the chain's own rate, wherever it stands, and
  // adds no delay. Instead of `process`: `weigh` finds the levels for n samples at the player's rate,
  // from the guitar as it came into the chain and from the sound that reaches it, `times` as many;
  // `apply` then turns the sound by them, twice over while the chain changes its way.
  virtual bool turnsOnly() const { return false; }
  virtual void weigh(const double * /*guitar*/, const double * /*x*/, int /*n*/, int /*times*/) {}
  virtual void apply(double * /*x*/, int /*n*/, int /*times*/) {}
  // Seconds what it last heard can go on sounding: switched off it's played silence for as long,
  // so nothing old comes out when it's switched on again.
  virtual double tail() const { return 0.5; }
};

}  // namespace player
