#include "team.h"

#include <juce_audio_basics/juce_audio_basics.h>

#include <algorithm>
#include <optional>

#if JUCE_MAC
#include <dispatch/dispatch.h>
#else
#include <semaphore.h>
#endif

namespace player {
namespace {

// Woken without a lock, from the audio thread.
class Bell {
 public:
#if JUCE_MAC
  Bell() : its_(dispatch_semaphore_create(0)) {}
  ~Bell() { dispatch_release(its_); }
  void ring() { dispatch_semaphore_signal(its_); }
  void wait() { dispatch_semaphore_wait(its_, DISPATCH_TIME_FOREVER); }

 private:
  dispatch_semaphore_t its_;
#else
  Bell() { sem_init(&its_, 0, 0); }
  ~Bell() { sem_destroy(&its_); }
  void ring() { sem_post(&its_); }
  void wait() {
    while (sem_wait(&its_) != 0) {
    }
  }

 private:
  sem_t its_;
#endif
};

// Between two looks at what another core is about to change.
inline void rest() {
#if JUCE_INTEL
  __builtin_ia32_pause();
#else
  __asm__ __volatile__("yield");
#endif
}

}  // namespace

class Team::Helper : public juce::Thread {
 public:
  explicit Helper(Team &team) : Thread("chain"), team_(team) {}

  void run() override {
    std::optional<Realtime> priority;
    if (!team_.anyPriority && !priority.emplace(team_.pace_).given()) {
      team_.refused_ = true;
      return;
    }
    const juce::ScopedNoDenormals fast;
    up = true;
    team_.ready_++;
    for (;;) {
      bell.wait();
      if (threadShouldExit()) return;
      team_.inside_++;
      if (team_.open_) team_.work();
      team_.inside_--;
    }
  }

  Bell bell;
  std::atomic<bool> up{false};  // and it can be rung

 private:
  Team &team_;
};

Team::Team() {
  for (auto &each : helpers_) each = std::make_unique<Helper>(*this);
}

Team::~Team() { stop(); }

int Team::most() { return std::clamp(realCores() - 1, 0, kHelpers); }

void Team::start(const Pace &pace) {
  stop();
  pace_ = pace;
  for (int k = 0; k < most(); k++) helpers_[static_cast<size_t>(k)]->startThread();
}

void Team::stop() {
  ready_ = 0;  // a buffer that's being worked out ends without them
  for (auto &each : helpers_) {
    each->up = false;
    each->signalThreadShouldExit();
    each->bell.ring();
    each->stopThread(-1);
  }
  ready_ = 0;
  refused_ = false;
}

bool Team::hasNext(int stage) const {
  const int next = stage_[static_cast<size_t>(stage)].done.load(std::memory_order_acquire);
  return next < pieces_ && (stage == 0 || stage_[static_cast<size_t>(stage) - 1].done.load(
                                              std::memory_order_acquire) > next);
}

// Stays with a stage while the one before it is ahead.
bool Team::workOn(int stage) {
  Stage &its = stage_[static_cast<size_t>(stage)];
  if (!hasNext(stage) || its.taken.load(std::memory_order_relaxed) ||
      its.taken.exchange(true, std::memory_order_acquire))
    return false;
  bool did = false;
  while (hasNext(stage)) {
    const int next = its.done.load(std::memory_order_relaxed), at = next * piece_;
    does_(of_, stage, x_ + at, std::min(piece_, n_ - at));
    its.done.store(next + 1, std::memory_order_release);
    did = true;
  }
  its.taken.store(false, std::memory_order_release);
  return did;
}

void Team::work() {
  while (!over_.load(std::memory_order_acquire)) {
    bool did = false;
    for (int stage = 0; stage < stages_ && !did; stage++) did = workOn(stage);
    if (stage_[static_cast<size_t>(stages_) - 1].done.load(std::memory_order_acquire) == pieces_)
      over_ = true;
    if (!did) rest();
  }
}

void Team::run(Does does, const void *of, int stages, double *x, int n, int piece, int threads) {
  does_ = does;
  of_ = of;
  x_ = x;
  stages_ = stages;
  n_ = n;
  piece_ = piece;
  pieces_ = (n + piece - 1) / piece;
  for (int k = 0; k < stages; k++)
    stage_[static_cast<size_t>(k)].done.store(0, std::memory_order_relaxed);
  over_ = false;
  open_ = true;
  int wanted = threads - 1;
  for (const auto &each : helpers_)
    if (wanted > 0 && each->up) {
      each->bell.ring();
      wanted--;
    }
  work();
  open_ = false;
  while (inside_ > 0) rest();
}

}  // namespace player
