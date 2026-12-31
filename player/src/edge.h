// The chain at whatever rate a sound card or a DAW runs: the player's own is always kRate (D-1056).
#pragma once
#include <array>
#include <complex>
#include <vector>

#include "chain.h"

namespace player {

// A sound from one rate to another as it comes, however few samples at a time. What a steep analogue
// filter would make of it, worked out at just the moments wanted: so no sample waits for a later one,
// and any two rates will do. Flat to 20 kHz, 96 dB down from 25.5.
class Converter {
 public:
  Converter(int from, int to);
  // For the audio thread, all three.
  // Whether a sample has to be put in before the next one is taken out.
  bool wants() const { return since_ >= in_; }
  void put(double x);
  double take();
  bool exact() const { return since_ == 0; }  // the next one out is of the same moment as the last one in
  static double delay();  // seconds; the very highest treble's is longer

 private:
  static constexpr size_t kPoles = 6;  // the ones that matter: each of the others mirrors one
  using Row = std::array<std::complex<double>, kPoles>;
  int in_, out_;  // from one sample to the next, coming in and going out, in steps that fit both
  int since_;     // steps from the last one in to the next one out
  Row falls_{};   // in the time from one sample in to the next
  std::vector<Row> weights_;  // so many steps after the last one in
  Row state_{};
  double last_ = 0, half_ = 0;
};

// What a sound card or a DAW plays at its own rate, through the chain at the player's. At kRate
// nothing is converted, and it costs nothing.
class Edge {
 public:
  explicit Edge(Chain &chain) : chain_(chain) {}
  // Under 44.1 kHz there's no room for the treble.
  static bool takes(double rate) { return rate >= 44100 && rate <= 384000; }

  // Not while it plays. `most`: samples that will be asked for at a time.
  void prepare(double rate, int most);
  double delay() const { return ins_.empty() ? 0 : Converter::delay(); }  // seconds, on the way in and again on the way out

  // For the audio thread, as Chain's. Returns how many samples that was at the player's rate; no more
  // than `most` can be asked for.
  int process(const float *in, float *out, int n, Team *team = nullptr, int threads = 1);

 private:
  Chain &chain_;
  std::vector<Converter> ins_, outs_;  // one, or none when there's nothing to do
  std::vector<float> guitar_, sound_;
};

}  // namespace player
