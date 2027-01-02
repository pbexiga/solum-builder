#pragma once
#include <algorithm>
#include <array>
#include <atomic>

#include "block.h"
#include "levels.h"

namespace player {

// A gain that's told apart from what it turns: its place at each sample of the last run.
struct Glide {
  Gain gain;
  std::array<double, kBlock + 1> at{};  // after the one before it
  int last = 0;  // samples it ran for; 0: never
  void run(int n);
  void apply(double *x, int n, int times) const;
};

// What the delay and the reverb share (D-1050): the sound goes past them, turned by Mix alone, and
// *Tails*, the block's own switch, lets what they hold ring out once they're bypassed.
class Adds : public Block {
 public:
  bool adds() const override { return true; }
  void apply(double *x, int n, int times) override { dry_.apply(x, n, times); }
  double tail() const override { return 0; }  // they're cleared
  bool ringsOn() const override { return tails_; }
  void letIn(bool on) override;
  bool idle() const override { return idle_ && !on_; }

 protected:
  void setMix(double percent);
  void setTails(bool on) { tails_ = on; }
  // the audio thread's: before each run, and after it. `silent`: nothing it holds can be heard any
  // more.
  void runGains(int n);
  void rest(int n, bool silent);

  Glide in_, wet_;  // of what it's given, and of what it adds

 private:
  void settle();
  double mix_ = 0;  // for whoever sets it
  std::atomic<bool> on_{true}, tails_{true};
  Glide dry_;
  bool idle_ = false;  // off, and rung out
};

}  // namespace player
