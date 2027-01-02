#pragma once
#include <array>
#include <memory>
#include <vector>

#include "adds.h"
#include "filters.h"
#include "tank.h"

namespace player {

// The built-in reverb (D-1051): one of six kinds, each with a Decay, Tone and Pre-delay of its own.
// Tone is where the treble dies in half of Decay; the wash's instead lifts or lowers its upper
// mids.
class Reverb : public Adds {
 public:
  // `wash` comes up slowly behind the note, and drifts: Swell and Motion are its own. `springs` and
  // `dwell`, how many there are and how hard they're driven, are the spring's.
  enum Type { room, hall, church, plate, spring, wash, kTypes };
  // What a new one has, in this order; then for each type in turn its Decay, Tone and Pre-delay.
  enum { type, mix, tails, swell, motion, springs, dwell, kShared };
  enum Own { decay, tone, preDelay, kOwn };
  static constexpr size_t kControls = size_t{kShared} + size_t{kTypes} * size_t{kOwn};
  static constexpr size_t own(size_t type, Own which) {
    return size_t{kShared} + type * size_t{kOwn} + size_t{which};
  }
  static std::vector<Control> controls();

  explicit Reverb(const std::vector<Control> &controls);

  void process(double *x, int n) override;
  void set(size_t control, double place) override;
  void clear() override;

 private:
  struct Each {
    std::unique_ptr<Tank> tank;
    int share = 0;  // of kOver samples, how much of it is heard
  };
  // A tank for each type, and two more for the other numbers of springs: one fades into another
  // alike.
  static constexpr size_t kTanks = kTypes + 2;
  size_t type_ = plate, springs_ = 0;  // for whoever sets them
  std::atomic<size_t> wanted_{plate};
  // the audio thread's
  std::array<Each, kTanks> each_;
  Filters low_, lift_;  // `lift_`: the wash's Tone, past where it goes round, so that it can't grow
  bool started_ = false;
};

}  // namespace player
