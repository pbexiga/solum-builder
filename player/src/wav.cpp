#include "wav.h"

#include <juce_audio_formats/juce_audio_formats.h>

#include <algorithm>
#include <cmath>
#include <numeric>
#include <stdexcept>

namespace player {
namespace {

// solum/audio/resample.py's figures: a test holds the two together
constexpr int kZeros = 32;
constexpr double kCutoff = 0.94, kBeta = 9.0;
constexpr double kPi = juce::MathConstants<double>::pi;

double bessel(double x) {  // I0, by its series
  double sum = 1, term = 1;
  for (int k = 1; term > 1e-17 * sum; k++) {
    term *= x * x / (4.0 * k * k);
    sum += term;
  }
  return sum;
}

double kernel(double distance, double cut, int half) {
  const double t = std::clamp(distance / (half + 1), -1.0, 1.0), angle = kPi * cut * distance;
  const double sinc = std::abs(angle) < 1e-9 ? 1 : std::sin(angle) / angle;
  return cut * sinc * bessel(kBeta * std::sqrt(1 - t * t)) / bessel(kBeta);
}

}  // namespace

Audio readWav(const juce::MemoryBlock &wav, double mostSeconds) {
  juce::WavAudioFormat format;
  const std::unique_ptr<juce::AudioFormatReader> reader(
      format.createReaderFor(new juce::MemoryInputStream(wav, false), true));
  if (reader == nullptr || reader->sampleRate < 1 || reader->numChannels < 1)
    throw std::runtime_error("This isn't a WAV file the player can read.");
  const double seconds = static_cast<double>(reader->lengthInSamples) / reader->sampleRate;
  if (seconds > mostSeconds)
    throw std::runtime_error("This WAV is " + juce::String(seconds, 1).toStdString() +
                             " s long; the most is " + juce::String(mostSeconds).toStdString() +
                             " s.");
  const int length = static_cast<int>(reader->lengthInSamples);
  const int channels = static_cast<int>(reader->numChannels);
  juce::AudioBuffer<float> buffer(channels, length);
  reader->read(buffer.getArrayOfWritePointers(), channels, 0, length);
  Audio out{juce::roundToInt(reader->sampleRate), std::vector<double>(static_cast<size_t>(length))};
  for (int c = 0; c < channels; c++)
    for (int j = 0; j < length; j++)
      out.samples[static_cast<size_t>(j)] += double{buffer.getSample(c, j)} / channels;
  return out;
}

std::vector<double> resample(const std::vector<double> &x, int rateIn, int rateOut) {
  if (rateIn == rateOut) return x;
  const int divisor = std::gcd(rateIn, rateOut);
  const long long up = rateOut / divisor, down = rateIn / divisor;
  const double ratio = static_cast<double>(up) / static_cast<double>(down);
  const double cut = kCutoff * std::min(1.0, ratio);
  const int half = static_cast<int>(std::ceil(kZeros / cut));
  const long long length = static_cast<long long>(x.size());
  std::vector<double> out(static_cast<size_t>(std::llround(static_cast<double>(length) * ratio)));
  for (size_t j = 0; j < out.size(); j++) {
    const long long place = static_cast<long long>(j) * down, base = place / up;
    const double past = static_cast<double>(place % up) / static_cast<double>(up);
    for (int k = -half; k <= half; k++)
      if (base + k >= 0 && base + k < length)
        out[j] += kernel(past - k, cut, half) * x[static_cast<size_t>(base + k)];
  }
  return out;
}

}  // namespace player
