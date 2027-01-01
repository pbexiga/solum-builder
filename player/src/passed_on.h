// How loud the sound is after each block of the chain, near enough to draw: for the lines that move with it
// (D-1075). It's worked out from the guitar's level and what the blocks are set to, 15 times a second, not from the sound.
#pragma once
#include <deque>
#include <map>
#include <optional>

#include "rig.h"
#include "theme.h"

namespace player {

class PassedOn {
 public:
  // `guitar`: of the card's full scale; `passed`: seconds since the last. False: nothing moves, so there's nothing to draw.
  bool hear(const Rig &rig, double guitar, double passed);
  Theme::Live after(int id) const;  // a block, or kGuitar

 private:
  struct Each {
    Theme::Live shown;
    double open = 1, tail = 0;  // a gate; a reverb
    std::deque<std::pair<double, double>> line;  // a delay: when, and how loud what it took in was
  };
  static bool show(Each &its, double loud, double open, double passed);
  double repeat(Each &its, const Entry &block, double in, double passed) const;

  std::map<int, Each> all_;  // by their ids
  double now_ = 0;           // seconds
  bool plays_ = false;       // a sound has come in: until then a gate isn't shut, it has nothing to do
};

}  // namespace player
