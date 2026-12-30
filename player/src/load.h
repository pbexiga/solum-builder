#pragma once
#include <algorithm>
#include <array>
#include <atomic>

#include "levels.h"

namespace player {

// What the chain costs: the share of the time a buffer lasts that working it out took, whatever
// cores did it (1: all of it, and the sound breaks up). And when it's too much (D-1036).
class Load {
 public:
  static constexpr double kNear = .85;  // the busiest buffer, from which it's nearly full

  // For the audio thread: a buffer of `n` samples took `share`.
  void add(double share, int n) {
    if (again_.exchange(false)) {
      now_ = share;
      worst_ = 0;
      late_ = 0;
      over_ = false;
      seconds_ = {};
      samples_ = bad_ = 0;
    }
    const double lasts = n / kRate;
    now_ = now_ + (share - now_) * std::min(1.0, lasts / kSettle);
    worst_ = std::max(worst_.load(), share);
    Second &second = seconds_[0];
    second.worst = std::max(second.worst, share);
    if (share > 1) {
      late_++;
      second.late++;
      second.lateFor += share * lasts;
    }
    recent_ = std::max({second.worst, seconds_[1].worst, seconds_[2].worst});
    breaking_ = second.late + seconds_[1].late + seconds_[2].late;
    // breaking up without a pause, which also holds a core for longer than Linux lets it be held
    if (second.late + seconds_[1].late >= kFew && second.lateFor + seconds_[1].lateFor >= kLost) over_ = true;
    samples_ += n;
    if (samples_ < static_cast<int>(kRate)) return;
    // crackling on: not one hiccup of the computer's, but second after second
    bad_ = second.late >= kCrackles ? bad_ + 1 : 0;
    if (bad_ >= kSeconds) over_ = true;
    samples_ = 0;
    seconds_ = {Second{}, seconds_[0], seconds_[1]};
  }

  // any thread
  double now() const { return now_; }
  double worst() const { return worst_; }    // since startAgain
  int late() const { return late_; }         // buffers that took longer than they last, since then
  double recent() const { return recent_; }  // the busiest of the last two or three seconds
  int breaking() const { return breaking_; }  // how many were late in them
  bool tooMuch() const { return over_ && !again_; }  // the sound is to stop, until startAgain
  void startAgain() { again_ = true; }

 private:
  static constexpr double kSettle = 0.3;  // seconds `now` is an average of
  static constexpr int kFew = 5;          // late buffers, and
  static constexpr double kLost = 0.1;    // seconds they took together, in two seconds at most
  static constexpr int kCrackles = 3, kSeconds = 3;  // late ones a second, for so many in a row

  struct Second {
    double worst = 0, lateFor = 0;
    int late = 0;
  };
  // the audio thread's
  std::array<Second, 3> seconds_{};  // this one and the two before
  int samples_ = 0, bad_ = 0;

  std::atomic<double> now_{0}, worst_{0}, recent_{0};
  std::atomic<int> late_{0}, breaking_{0};
  std::atomic<bool> again_{true}, over_{false};
};

// How many cores work the chain out.
class Cores {
 public:
  std::atomic<int> choice{0};  // the person's; 0: automatic

  // For the audio thread, all but `now`. For the next buffer, with so many helpers ready.
  int next(int helpers) {
    const int wanted = choice > 0 ? choice.load() : automatic_;
    now_ = std::min(wanted, 1 + helpers);
    return now_;
  }
  // The last one took `share`. Another core once one buffer passes half its time; a third only
  // when two aren't enough. One less after kCalm seconds that fewer can do easily.
  void add(double share, int n) {
    if (share > (now_ == 1 ? .5 : .75)) {
      automatic_ = std::min(now_ + 1, 3);
      calm_ = 0;
    } else if (now_ > 1 && share < (now_ == 2 ? .3 : .5)) {
      calm_ += n;
      if (calm_ < static_cast<int>(kCalm * kRate)) return;
      automatic_ = now_ - 1;
      calm_ = 0;
    } else {
      calm_ = 0;
    }
  }
  int now() const { return now_; }

 private:
  static constexpr double kCalm = 5;
  int automatic_ = 1, calm_ = 0;
  std::atomic<int> now_{1};
};

}  // namespace player
