#pragma once
#include <array>

#include "filters.h"
#include "tank.h"

namespace player {

// Two, three or five springs side by side (D-1051): along each, high notes come later than low ones, up to where a
// real one stops, so every echo is a chirp; and they go to and fro.
template <size_t kSprings> class Springs : public Tank {
 public:
  Springs();

 private:
  static constexpr int kStages = 100;  // all-passes along one
  static constexpr int kApart = 5;     // samples each of them holds
  static constexpr int kPast = static_cast<int>(kSprings) * kApart;
  using Held = std::array<float, static_cast<size_t>(kPast)>;
  using Each = std::array<float, kSprings>;
  void plan(bool moved) override;
  void step(const float *late, float *out, int n) override;
  void forget() override;

  void drive(double *x, int n);

  Filters soft_, top_;  // before Dwell, and after it: nothing gets along a spring above that
  double level_ = 0;    // volts, the loudest lately: Dwell goes by it, as amps are not as loud as one another
  double dwell_ = -1, much_ = 1, evens_ = 1;  // what it's worked out for, how hard it drives, and what keeps it as loud
  std::array<Past, kSprings> back_;
  std::array<int, kSprings> samples_{};
  std::array<Held, kStages + 1> held_{};  // the last of what went into each stage, the springs in turn
  Each dark_{}, left_{}, opens_{}, leftBy_{}, opensBy_{}, leftTo_{}, opensTo_{};
  float loud_ = 0, loudBy_ = 0, loudTo_ = 0;
};

}  // namespace player
