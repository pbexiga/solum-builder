// The way up to twice the player's rate and back, where pedals in high fidelity play (D-1046).
#pragma once
#include <solum_engine.h>

#include <array>
#include <memory>

#include "levels.h"

namespace player {

// Its two directions, each with its own past, in both of solum-engine's filters: `prompt`, a tenth
// of the delay with the highest treble a touch late, or every frequency in step.
class Doubler {
 public:
  Doubler() {
    for (const bool prompt : {false, true})
      of_[prompt].reset(
          solum_engine_resampler_create(kRate, prompt ? SOLUM_ENGINE_LOW_LATENCY : 0));
  }
  // For the audio thread. `n`: samples at the player's rate.
  void up(bool prompt, const double *in, double *out, int n) {
    solum_engine_resampler_up(of_[prompt].get(), in, out, n);
  }
  void down(bool prompt, const double *in, double *out, int n) {
    solum_engine_resampler_down(of_[prompt].get(), in, out, n);
  }
  void clear() {
    for (const auto &each : of_) solum_engine_resampler_rest(each.get());
  }
  // up and back, samples
  int latency(bool prompt) const { return solum_engine_resampler_latency(of_[prompt].get()); }

 private:
  struct Free {
    void operator()(solum_engine_resampler *r) const { solum_engine_resampler_destroy(r); }
  };
  std::array<std::unique_ptr<solum_engine_resampler, Free>, 2> of_;
};

}  // namespace player
