#include "trial.h"

#include <algorithm>
#include <cmath>

namespace player {
namespace {

constexpr double kNote = .064;  // seconds; the busiest buffer comes about 12 ms into a note
constexpr int kNotes = 2;  // the first finds the pedals at rest
// from here it's timed again, as the computer may have looked elsewhere
constexpr double kNearly = .9;

// A low E picked at 1 V, as solum/realtime/check.py's `pluck`: harmonics, the high ones dying
// first.
std::vector<float> notes() {
  constexpr double turn = 2 * juce::MathConstants<double>::pi * 82.4 / kRate;
  std::vector<double> note(static_cast<size_t>(kNote * kRate));
  double top = 0;
  for (size_t t = 0; t < note.size(); t++) {
    const double at = static_cast<double>(t);
    for (int k = 1; k < 25; k++)
      note[t] += std::sin(turn * k * at) / k * std::exp(-at / kRate * (2 + k));
    top = std::max(top, std::abs(note[t]));
  }
  std::vector<float> out;
  for (int each = 0; each < kNotes; each++)
    for (const double v : note)
      out.push_back(static_cast<float>(v / top / fullScaleVolts(kDefaultDbu)));
  return out;
}

// What it was in a few seconds of notes against what's reckoned here, on a Ryzen 7 5800X3D: some
// buffers come out dearer, and cores wait for one another.
constexpr double kAlone = 1.15, kShared = 1.3;

}  // namespace

double busiest(Chain &chain, const Chain::Slots &slots, int n, int cores) {
  static const std::vector<float> in = notes();
  const int length = static_cast<int>(in.size());
  // one core works in pieces as large as may be
  const int piece = std::min(n, cores < 2 ? kBlock : n <= 32 ? 8 : 16);
  const size_t blocks = slots.size();
  std::vector<double> took;  // seconds: each piece's blocks
  const auto time = [&](bool again) {
    float out[kBlock];
    size_t at = 0;
    for (int j = 0; j + piece <= length; j += piece) {
      chain.process(in.data() + j, out, piece);
      for (const auto &slot : slots) {
        if (again)
          took[at] = std::min(took[at], slot->took());
        else
          took.push_back(slot->took());
        at++;
      }
    }
  };
  // a block waits for the one before it, and for itself: the longest way through is the least it
  // can take
  const auto worst = [&] {
    const size_t pieces = took.size() / std::max<size_t>(1, blocks),
                 each = static_cast<size_t>(std::max(1, n / piece));
    double out = 0;
    for (size_t first = 0; first + each <= pieces; first += each) {
      std::vector<double> done(blocks);
      double all = 0;
      for (size_t p = first; p < first + each; p++)
        for (size_t b = 0; b < blocks; b++) {
          const double its = took[p * blocks + b];
          done[b] = std::max(done[b], b > 0 ? done[b - 1] : 0) + its;
          all += its;
        }
      const double way = blocks > 0 ? done.back() : 0;
      out = std::max(out, cores < 2 ? all : std::max(way, all / cores));
    }
    return (cores < 2 ? kAlone : kShared) * out * kRate / (static_cast<double>(each) * piece);
  };
  chain.setInterfaceLevel(kDefaultDbu);
  time(false);
  if (worst() > kNearly) time(true);
  return worst();
}

}  // namespace player
