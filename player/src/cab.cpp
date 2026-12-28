#include "cab.h"

#include <cmath>
#include <numeric>
#include <stdexcept>

#include "levels.h"
#include "wav.h"

namespace player {
namespace {

constexpr double kMostSeconds = 2;  // a cab's is a few hundred milliseconds

}  // namespace

Cab::Cab(const juce::File &wav) {
  const Audio audio = readWav(wav, kMostSeconds);
  const std::vector<double> h = resample(audio.samples, audio.rate, static_cast<int>(kRate));
  const double energy = std::inner_product(h.begin(), h.end(), h.begin(), 0.0);
  if (!(energy > 0)) throw std::runtime_error("This IR is silent.");
  juce::AudioBuffer<float> scaled(1, static_cast<int>(h.size()));
  for (size_t j = 0; j < h.size(); j++)
    scaled.setSample(0, static_cast<int>(j), static_cast<float>(h[j] / std::sqrt(energy)));
  using Convolution = juce::dsp::Convolution;
  response_.loadImpulseResponse(std::move(scaled), kRate, Convolution::Stereo::no,
                                Convolution::Trim::no, Convolution::Normalise::no);
  response_.prepare({kRate, static_cast<juce::uint32>(kBlock), 1});  // waits for it to load
}

void Cab::process(double *x, int n) {
  if (!on_) return;
  float samples[kBlock];
  for (int j = 0; j < n; j++) samples[j] = static_cast<float>(x[j]);
  float *channels[] = {samples};
  juce::dsp::AudioBlock<float> block(channels, 1, static_cast<size_t>(n));
  response_.process(juce::dsp::ProcessContextReplacing<float>(block));
  for (int j = 0; j < n; j++) x[j] = double{samples[j]};
}

}  // namespace player
