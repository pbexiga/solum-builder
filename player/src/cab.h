#pragma once
#include <juce_core/juce_core.h>
#include <juce_dsp/juce_dsp.h>

#include <atomic>

#include "block.h"

namespace player {

// A cab's impulse response, scaled to unit energy as in Solum Builder (solum/audio/ir.py).
class Cab : public Block {
 public:
  // Throws std::runtime_error with a message to show.
  explicit Cab(const juce::File &wav);

  void process(double *x, int n) override;
  void switchOn(bool on) { on_ = on; }  // any thread

 private:
  juce::dsp::Convolution response_;
  std::atomic<bool> on_{true};
};

}  // namespace player
