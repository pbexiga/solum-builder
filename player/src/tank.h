#pragma once
#include <array>
#include <atomic>
#include <vector>

#include "levels.h"

namespace player {

// Samples kept, to be read again later. Cleared at once, however long it is.
class Past {
 public:
  void size(int samples);  // the longest it's read back
  void clear() { filled_ = 0; }
  void write(const float *x, int n);
  // The n samples from `samples` before the next to be written; at least n.
  void read(float *out, int samples, int n) const;
  // The same added, `gain` times as loud.
  void add(float *out, int samples, float gain, int n) const;
  // Between samples, `from` before the next to be written, and `by` more at each: by Lagrange's
  // cubic, which is never louder than what it reads.
  void slide(float *out, int apart, float from, float by, int n) const;

 private:
  float at(int k) const { return at_[static_cast<size_t>((now_ + k) & mask_)]; }
  std::vector<float> at_;
  int mask_ = 0, now_ = 0, filled_ = 0;  // `filled_`: samples since it was cleared, as far as they matter
};

// What makes one kind of reverb (D-1051): how it sounds is all in here.
struct TankIs {
  struct Tap {
    double ms, gain;
  };
  std::vector<Tap> early;    // the first echoes, one by one
  std::vector<double> blur;  // ms, all-passes one after another: every echo becomes many
  double blurred = 0;        // their gain, under 1
  double shortest = 0, longest = 0;  // ms, the lines the sound goes round in
  double moves = 0, hertz = 0;       // samples each way they move, and how fast: against a metallic ring
  double through = 0;  // how much of the blurred sound is heard before it has been round
  bool swells = false;
  double trim = 0;     // dB, by ear and measure: all are equally loud
};

// Where the sound goes round and dies away. `run` is for the audio thread; the rest is for any.
class Tank {
 public:
  virtual ~Tank() = default;
  void setDecay(double seconds) { decay_ = seconds; }  // to fall 60 dB
  // Where the treble dies in half that time; kNoTone and up: as slowly as the rest.
  void setTone(double hertz) { tone_ = hertz; }
  void setPreDelay(double seconds) { pre_ = seconds; }
  void setSwell(double seconds) { swell_ = seconds; }  // until it's loudest, for one that swells
  void setAmount(double share) { amount_ = share; }    // Motion for that one, Dwell for the springs: 0 to 1

  void run(const float *x, float *out, int n);
  void clear();
  bool silent() const { return still_ > reach_; }  // nothing it holds can be heard

  static constexpr double kNoTone = 20000;                  // Hz
  static constexpr double kMostPre = .2, kMostSwell = 2;    // seconds

 protected:
  static constexpr int kStep = 16;  // samples between two looks at the controls: always the same ones,
                                    // so that it sounds the same in however many pieces it's worked out
  explicit Tank(const TankIs &is);
  // Going round something this long: how much is left, and the share of what's new in the filter that
  // takes off the treble.
  struct Loss {
    float left, opens;
  };
  Loss lossOver(double samples) const;

  virtual void plan(bool moved) = 0;  // before each kStep; `moved`: Decay or Tone did
  virtual void step(const float *late, float *out, int n) = 0;
  virtual void forget() = 0;
  void heard(const float *x, int n);  // what goes round again: still loud enough to hear?

  const TankIs is_;
  std::atomic<double> amount_{0};
  double reach_ = 0;     // samples: the longest anything can be on its way and unheard
  double seconds_ = 1;   // Decay and Tone, gliding
  double octave_ = 12;   // log2 of Tone's hertz
  bool started_ = false;

 private:
  // Where the sound is read back from: Pre-delay, the first echoes, and a swell's.
  static constexpr int kSwells = 64;
  struct Feed {
    double pre = -1, swell = -1;
    std::array<int, kSwells> late{};
    std::array<float, kSwells> gain{};
    int lates = 0;
    std::array<int, 8> early{};
  };
  void aim(Feed &feed, double pre, double swell) const;
  void feed(const Feed &feed, float *late, float *early, int n) const;

  std::atomic<double> decay_{1}, tone_{kNoTone}, pre_{0}, swell_{0};
  Past line_;
  std::array<Feed, 2> feeds_;
  size_t fed_ = 0;
  int goes_ = 0;       // samples until it's gone over from the other one
  int at_ = 0;         // in this kStep
  int still_ = 0;
};

// Lines that feed one another through a matrix that keeps the energy, each losing as much as its
// length asks for: so all die together and it can't grow.
class Net : public Tank {
 public:
  explicit Net(const TankIs &is);

 private:
  static constexpr int kLines = 16;
  using Each = std::array<float, kLines>;
  struct Blur {
    Past line;
    int samples;
    double ms;
    float gain = 0;
  };
  void plan(bool moved) override;
  void step(const float *late, float *out, int n) override;
  void forget() override;
  double depth() const;

  std::vector<Blur> blurs_;
  std::array<Past, kLines> lines_;
  std::array<double, kLines> length_{}, phase_{}, turns_{};
  Each left_{}, opens_{}, leftBy_{}, opensBy_{}, leftTo_{}, opensTo_{};  // now, for each sample, and at the step's end
  Each from_{}, fromBy_{}, fromTo_{};  // how long ago each is read
  Each dark_{};
  float loud_ = 0, loudBy_ = 0, loudTo_ = 0;
  double depth_ = 0;
};

}  // namespace player
