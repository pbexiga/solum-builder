#pragma once
#include <juce_core/juce_core.h>

#include <vector>

namespace player {

struct Audio {
  int rate = 0;
  std::vector<double> samples;  // mono: the channels' average
};

// Throws std::runtime_error with a message to show, also when it's longer than `mostSeconds`.
Audio readWav(const juce::MemoryBlock &wav, double mostSeconds);

// `x` at another rate, as solum/audio/resample.py does it.
std::vector<double> resample(const std::vector<double> &x, int rateIn, int rateOut);

}  // namespace player
