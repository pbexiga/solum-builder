#pragma once
#include <cstddef>
#include <optional>
#include <vector>

#include "control.h"

namespace player {

// One thing in the chain: a pedal, an amp, a cab, an EQ, a gate, a delay. Volts in, volts out. Made and destroyed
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
  // It adds to the sound, which goes past it at the chain's own rate, wherever it stands, with no
  // delay: `process` is given a copy at the player's rate and leaves there what's to be added, and
  // `apply` then turns the sound itself, as above.
  // Before that it's let `hear` the guitar as it came into the chain, to go by.
  virtual bool adds() const { return false; }
  // Bypassed by its switch it goes on being played, taking in nothing new, until what it holds has
  // rung out: then it's `idle`, and isn't asked for anything. `letIn`: whether the switch is on; not
  // for the audio thread, as `ringsOn` isn't.
  virtual bool ringsOn() const { return false; }
  virtual void letIn(bool) {}
  virtual bool idle() const { return false; }
  // Seconds what it last heard can go on sounding: switched off it's played silence for as long,
  // so nothing old comes out when it's switched on again.
  virtual double tail() const { return 0.5; }
  // Forgets what it holds, for one that holds too much for that. For the audio thread, once it's silent.
  virtual void clear() {}
};

// A block that can find where one of its controls belongs by listening to the guitar. Any thread but
// the audio's, all of it.
class Listener {
 public:
  struct Found {
    size_t control;
    double place;
  };
  virtual ~Listener() = default;
  virtual void learn() = 0;             // begins, again if it was at it
  virtual void forget() = 0;            // gives up
  virtual double learning() const = 0;  // how far it is, 0 to 1; under 0: it isn't
  virtual int listened() const = 0;     // samples since it began: they stand still when no sound card plays
  virtual std::optional<Found> learned() = 0;  // once; nothing before it's done
};

}  // namespace player
