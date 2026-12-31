// Which note a string plays, for the tuner (D-1055): from the sound itself, so any tuning will do.
#pragma once
#include <juce_dsp/juce_dsp.h>

#include <array>
#include <vector>

#include "levels.h"
#include "tape.h"

namespace player {

// Hears one string in the last moment of a tape. It looks for how long the sound takes to repeat
// itself, then measures its lowest partial, which is what a strobe tuner shows: a stiff string's
// others are a little sharp.
class Ear {
 public:
  static constexpr double kLowest = 25, kHighest = 1600;  // hertz: from under a bass's low B to past the last fret

  Ear();
  struct Heard {
    double hertz = 0;  // 0: nothing that repeats itself
    double volts = 0;  // RMS
  };
  Heard hear(const Tape &tape, std::uint64_t end);  // `end`: a count of the tape's, in volts at the player's rate

 private:
  static constexpr int kTimes = 4;                    // it works at a quarter of the rate
  static constexpr double kSlow = kRate / kTimes;
  static constexpr int kLong = 2048;                  // samples of that: 0.17 s
  static constexpr int kPart = 1536, kApart = kLong - kPart;  // the two stretches a partial's turning is measured between
  static constexpr int kTaps = 63;                    // of the filter on the way down
  static constexpr double kClear = .85;               // how well it has to repeat itself, 1 at best
  static constexpr double kFirst = .92;               // of the best repeat, the first that's as good as it

  double repeats();                      // hertz, by that; 0: it doesn't
  double measured(double about) const;   // by the lowest partial

  std::array<float, kTaps> filter_;
  std::array<float, kPart> window_;
  std::vector<float> read_, x_;
  juce::dsp::FFT fft_{12};  // twice kLong, so its end doesn't meet its beginning
  std::vector<float> turned_;
};

// What the tuner shows: the nearest note, steady enough to read.
class Tuning {
 public:
  static constexpr double kBegins = .006, kEnds = .0015;  // volts, RMS: another string is heard, and still is. Hum is under the first
  static constexpr double kHolds = 1.2;                   // seconds the last note stays once the string is quiet

  void clear() { *this = {}; }
  void hear(const Ear::Heard &heard, double a, double passed);  // `passed`: seconds since the last time
  bool any() const { return hertz_ > 0; }
  bool sounding() const { return any() && quiet_ <= 0; }
  int note() const { return note_; }        // semitones, as MIDI counts them: 69 is A4
  double cents() const { return cents_; }   // over that note, or under it
  double hertz() const { return hertz_; }
  bool inTune() const { return in_; }
  juce::String name() const;  // "F" and a sharp, without its octave
  int octave() const { return note_ / 12 - 1; }
  juce::String says() const;  // "8 cents flat"

 private:
  static constexpr double kIn = 2, kOut = 3;  // cents: in tune within the first, and until past the second
  static constexpr double kRises = 1.25;      // times as loud as at the last look: it's only just been picked
  static constexpr size_t kMiddle = 5;        // looks, whose middle one it goes by
  std::vector<double> last_;  // hertz
  double another_ = 0;        // heard once, too far to be the same string
  double hertz_ = 0, cents_ = 0, quiet_ = 0, volts_ = 0;
  int note_ = 0;
  bool in_ = false;
};

}  // namespace player
