// Several cores for one chain, within the buffer (D-1035).
#pragma once
#include <juce_core/juce_core.h>

#include <array>
#include <atomic>
#include <memory>

#include "computer.h"

namespace player {

// Works out a row of stages, each needing the one before it, over one buffer cut in pieces: whoever
// is free takes the next stage whose piece is ready. The thread that asks for it works too, and does
// all of it when no other comes. No delay, and the same sound whoever did what.
class Team {
 public:
  static constexpr int kHelpers = 2;  // a fourth core gains nothing
  static constexpr int kStages = 24;  // more than a chain has

  Team();
  ~Team();

  // Not for the audio thread, both. The helpers come one by one, a little later: `ready`. One that
  // isn't given real-time priority at this card isn't used, as the sound would wait for it.
  void start(const Pace &pace = {});
  void stop();

  // any thread
  int ready() const { return ready_; }
  bool refused() const { return refused_; }
  static int most();  // helpers there are cores for

  bool anyPriority = false;  // for the tests: they're used whatever they're given

  // For the audio thread. `does`(of, stage, x, n): works stage number `stage` over those samples.
  using Does = void (*)(const void *of, int stage, double *x, int n);
  void run(Does does, const void *of, int stages, double *x, int n, int piece, int threads);

 private:
  class Helper;
  struct alignas(128) Stage {
    std::atomic<int> done{0};  // pieces
    std::atomic<bool> taken{false};
  };

  void work();
  bool workOn(int stage);  // whether there was anything to do
  bool hasNext(int stage) const;

  std::array<std::unique_ptr<Helper>, kHelpers> helpers_;
  Pace pace_;  // while no helper runs it may change
  std::atomic<int> ready_{0};
  std::atomic<bool> refused_{false};

  // this buffer's
  Does does_ = nullptr;
  const void *of_ = nullptr;
  double *x_ = nullptr;
  int stages_ = 0, n_ = 0, piece_ = 0, pieces_ = 0;
  std::array<Stage, kStages> stage_;
  alignas(128) std::atomic<bool> open_{false};  // a helper may look at the above
  alignas(128) std::atomic<int> inside_{0};     // helpers that are
  alignas(128) std::atomic<bool> over_{true};
};

}  // namespace player
