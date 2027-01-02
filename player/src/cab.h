#pragma once
#include <juce_core/juce_core.h>
#include <juce_dsp/juce_dsp.h>

#include "block.h"
#include "filters.h"
#include "levels.h"

namespace player {

// A cab's impulse response, scaled to unit energy as in Solum Builder (solum/audio/ir.py), and a
// low and a high cut.
class Cab : public Block {
 public:
  // What a new one has, in this order: Level, in dB, and the cuts, off.
  enum { level, lowCut, highCut };
  static std::vector<Control> controls();

  // Throws std::runtime_error with a message to show.
  Cab(const juce::MemoryBlock &wav, const std::vector<Control> &controls);

  void process(double *x, int n) override;
  void set(size_t control, double place) override;
  double tail() const override { return seconds_; }

 private:
  juce::dsp::Convolution response_;
  double seconds_ = 0;
  Filters cuts_;
  Gain level_;
};

}  // namespace player
