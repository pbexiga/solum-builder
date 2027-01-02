// How loud it is, for the window: what the audio thread's peaks (`Peak`) look like to the eye.
#pragma once
#include <algorithm>

#include "chain.h"

namespace player {

// A peak that's seen at once, sinks slowly, and leaves its highest standing for a moment.
class Meter {
 public:
  static constexpr double kSinks = 30;  // dB a second
  static constexpr double kStands = 1.5, kSays = 2;  // seconds: the highest, and that it clipped

  // `peak`: the highest since the last time, `passed` seconds ago. At `limit` it clips.
  void see(double peak, double passed, double limit = 1e9) {
    const double sunk = fromDb(-kSinks * passed);
    now_ = std::max(peak, now_ * sunk);
    stood_ += passed;
    if (peak >= highest_) {
      highest_ = peak;
      stood_ = 0;
    } else if (stood_ > kStands) {
      highest_ = std::max(now_, highest_ * sunk);
    }
    clipped_ = peak >= limit ? kSays : std::max(0.0, clipped_ - passed);
  }
  double now() const { return now_; }
  double highest() const { return highest_; }
  bool clips() const { return clipped_ > 0; }

 private:
  double now_ = 0, highest_ = 0, stood_ = 0, clipped_ = 0;
};

// A sound card's own largest number, less what its last bits may miss it by.
inline constexpr double kCardFull = .999;

// How loud a sound has been lately, to the ear.
class Loud {
 public:
  static constexpr double kOver = .4;  // seconds it's an average of
  void see(double energy, double passed) {
    power_ = power_ * std::exp(-passed / kOver) + energy / kOver;
  }
  double volts() const { return std::sqrt(power_); }

 private:
  double power_ = 0;
};

struct Meters {
  struct Side {
    Meter peak;
    Loud loud;
    void look(Chain::Side &side, double passed) {
      peak.see(side.peak.take(), passed);
      loud.see(side.loudness.take(), passed);
    }
  };
  struct Levels {  // of a block, in volts
    Side in, after;
  };
  Meter guitar, out;  // of the sound card's full scale
  enum { card, amp, cab };  // which block: the one on the large card
  std::array<Levels, Chain::kWatched> blocks;
  // Another block is watched: nothing of the last one's is left.
  void turnTo(Chain &chain, size_t which) {
    blocks[which].in.look(chain.heard.blocks[which].in, 0);
    blocks[which].after.look(chain.heard.blocks[which].after, 0);
    blocks[which] = {};
  }
  void look(Chain &chain, double passed) {
    guitar.see(chain.heard.guitar.take(), passed, kCardFull);
    out.see(chain.heard.out.take(), passed, 1);
    for (size_t k = 0; k < blocks.size(); k++) {
      blocks[k].in.look(chain.heard.blocks[k].in, passed);
      blocks[k].after.look(chain.heard.blocks[k].after, passed);
    }
  }
};

}  // namespace player
