#include "cab.h"

#include <cmath>
#include <numeric>
#include <stdexcept>

#include "wav.h"

namespace player {
namespace {

constexpr double kMostSeconds = 2;  // a cab's is a few hundred milliseconds
constexpr double kCutRings = 0.2;   // seconds, the low cut at its lowest

}  // namespace

std::vector<Control> Cab::controls() {
  Control loud;
  loud.ref = "level";
  loud.name = "Level";
  loud.low = -40;
  loud.high = 20;
  loud.unit = "dB";
  return {loud, lowCutControl(), highCutControl()};
}

Cab::Cab(const juce::MemoryBlock &wav, const std::vector<Control> &controls)
    : cuts_({{Band::lowCut, kLowCutOff}, {Band::highCut, kHighCutOff}}) {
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
  seconds_ = static_cast<double>(h.size()) / kRate + kFade + kCutRings;
  for (size_t k = 0; k < controls.size(); k++) set(k, controls[k].at);
}

void Cab::process(double *x, int n) {
  float samples[kBlock];
  for (int j = 0; j < n; j++) samples[j] = static_cast<float>(x[j]);
  float *channels[] = {samples};
  juce::dsp::AudioBlock<float> block(channels, 1, static_cast<size_t>(n));
  response_.process(juce::dsp::ProcessContextReplacing<float>(block));
  for (int j = 0; j < n; j++) x[j] = double{samples[j]};
  cuts_.process(x, n);
  level_.process(x, n);
}

void Cab::set(size_t control, double place) {
  if (control == level) level_.set(fromDb(place));
  if (control == lowCut) cuts_.setHertz(0, place);
  if (control == highCut) cuts_.setHertz(1, place);
}

}  // namespace player
