#pragma once
#include <array>
#include <atomic>
#include <vector>

#include "block.h"
#include "levels.h"

namespace player {

// The built-in delay (D-1050): a clean digital one, each repeat softer and darker than the one before.
// What it's given is what it repeats; the sound itself goes past it, turned by Mix alone. (`delay.h`
// is about how late the player's sound is.)
class Echo : public Block, public Listener {
 public:
  // What a new one has, in this order.
  enum { time, note, repeats, tone, mix, tails, kControls };
  static std::vector<Control> controls();
  // Seconds between two repeats with these: Time is a beat, and Note how much of it that is.
  static double between(const std::vector<Control> &controls);

  explicit Echo(const std::vector<Control> &controls);

  bool adds() const override { return true; }
  void hear(double *guitar, int n) override;
  void process(double *x, int n) override;
  void apply(double *x, int n, int times) override { dry_.apply(x, n, times); }
  void set(size_t control, double place) override;
  double tail() const override { return 0; }  // it's cleared
  void clear() override;
  bool ringsOn() const override { return tails_; }
  void letIn(bool on) override;
  bool idle() const override { return idle_ && !on_; }

  // Listen: muted strings struck in time, kStrikes of them, and Time is the beat between two. It gives
  // up when none comes for a while.
  static constexpr int kStrikes = 5;
  void learn() override {
    strikes_ = 0;
    listened_ = 0;
  }
  void forget() override { listened_ = -1; }
  double learning() const override { return listened_ < 0 ? -1 : static_cast<double>(strikes_) / kStrikes; }
  int listened() const override { return listened_; }
  std::optional<Found> learned() override;

 private:
  // A gain that's told apart from what it turns: its place at each sample of the last run.
  struct Glide {
    Gain gain;
    std::array<double, kBlock + 1> at{};  // after the one before it
    int last = 0;  // samples it ran for; 0: never
    void run(int n);
    void apply(double *x, int n, int times) const;
  };
  double past(int samples) const { return samples <= filled_ ? line_[static_cast<size_t>(at_ - samples) & (line_.size() - 1)] : 0; }
  void settle();  // the gains and the time, from the controls

  // for whoever sets it
  double time_ = .5, mix_ = 0;
  size_t note_ = 0;
  // for both
  std::atomic<bool> on_{true}, tails_{true};
  std::atomic<int> wanted_{1};     // samples between two repeats
  std::atomic<int> listened_{-1}, strikes_{0};  // samples; under 0: it isn't listening
  std::atomic<double> beat_{0};    // seconds, once it has them all
  std::atomic<double> opens_{1};   // the tone filter's share of what's new; 1: it lets all through
  // the audio thread's, but for their wanted gains
  Glide in_, dry_, wet_, again_;   // `again_`: of a repeat, that's repeated
  std::vector<double> line_;       // volts
  int at_ = 0, filled_ = 0;        // `filled_`: samples since it was cleared, as far as they matter
  int length_ = 0, before_ = 0, goes_ = 0;  // the time it has, the one it leaves, and samples until it has
  double dark_ = 0;
  int still_ = 0;                  // samples since it last took in anything that can be heard
  bool idle_ = false;              // off, and rung out
  double slow_ = 0, peak_ = 0, around_ = 0;  // of the guitar: what's too low to hear, how loud it is now, and was lately
  std::array<int, kStrikes> struck_{};       // when, in samples since it began to listen
};

}  // namespace player
