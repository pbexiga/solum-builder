#pragma once
#include <juce_core/juce_core.h>
#include <juce_dsp/juce_dsp.h>

#include "block.h"
#include "levels.h"

namespace player {

// A cab's impulse response, scaled to unit energy as in Solum Builder (solum/audio/ir.py).
class Cab : public Block {
 public:
  // What a new one has: Level, in dB.
  static std::vector<Control> controls();

  // Throws std::runtime_error with a message to show.
  Cab(const juce::MemoryBlock &wav, const std::vector<Control> &controls);

  void process(double *x, int n) override;
  void set(size_t control, double place) override;
  double tail() const override { return seconds_; }

 private:
  juce::dsp::Convolution response_;
  double seconds_ = 0;
  Gain level_;
};

}  // namespace player
