// What the player asks of the computer itself: its cores, real-time priority, how busy it is.
#pragma once
#include <juce_core/juce_core.h>

#include <memory>

namespace player {

// Its real cores, not the halves the system counts; only the quick ones where it has two kinds.
int realCores();

// A sound card, as the threads that help its own need to know it.
struct Pace {
  int buffer = 0;  // samples at a time
  double rate = 0;
  std::shared_ptr<void> group;  // on a Mac, the os_workgroup_t its own thread is in (`workgroup`)
};

// Gives the thread that makes it the priority the sound card's own has, and on a Mac a place in its
// workgroup, until the same thread lets it go. Takes a few milliseconds.
class Realtime {
 public:
  explicit Realtime(const Pace &pace);
  ~Realtime();
  bool given() const { return given_; }  // false when the system won't

 private:
  struct Joined;
  std::unique_ptr<Joined> joined_;
  bool given_ = false;
};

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
  double share(double busy, double total);  // of the time counted since the last one
  double busy_ = 0, total_ = 0;
};

}  // namespace player
