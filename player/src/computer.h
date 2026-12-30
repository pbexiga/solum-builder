// What the player asks of the computer itself: its cores, real-time priority, how busy it is.
#pragma once
#include <juce_core/juce_core.h>

namespace player {

// Its real cores, not the halves the system counts; only the quick ones where it has two kinds.
int realCores();

// Gives the thread that calls it the priority the sound card's own has. False when the system
// won't. Takes a few milliseconds.
bool becomeRealtime();

// How busy all of it is, with every program on it.
class Computer {
 public:
  struct Use {
    bool known = false;
    double cpu = 0;            // of all its cores, since the last look
    double used = 0, all = 0;  // memory, in GB
  };
  Use look();

 private:
  double busy_ = 0, total_ = 0;
};

}  // namespace player
