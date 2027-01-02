// The sound as it was a moment ago, for the window to look at. The audio thread writes, the window
// reads; nothing's written while no view wants it.
#pragma once
#include <array>
#include <atomic>
#include <cmath>
#include <cstdint>

namespace player {

class Tape {
 public:
  static constexpr int kLong = 1 << 15;  // samples it holds

  // One thread at a time. `times`: samples for each one at the player's rate.
  template <class Sample>
  void write(const Sample *x, int n, int times) {
    const std::uint64_t from = count_.load(std::memory_order_relaxed);
    if (times != times_.load(std::memory_order_relaxed)) {
      times_.store(times, std::memory_order_relaxed);
      since_.store(from, std::memory_order_relaxed);
    }
    for (int j = 0; j < n * times; j++)
      ring_[(from + static_cast<std::uint64_t>(j)) % kLong].store(static_cast<float>(x[j]),
                                                                  std::memory_order_relaxed);
    count_.store(from + static_cast<std::uint64_t>(n * times), std::memory_order_release);
  }

  // The window's. What came before is silence.
  void forget() { since_.store(count_.load(std::memory_order_relaxed), std::memory_order_relaxed); }
  // samples written, ever
  std::uint64_t count() const { return count_.load(std::memory_order_acquire); }
  int times() const { return times_.load(std::memory_order_relaxed); }
  // The `n` samples before `end`, a count; well under kLong, as the writer goes on.
  void read(std::uint64_t end, float *out, int n) const {
    const std::uint64_t since = since_.load(std::memory_order_relaxed);
    for (int j = 0; j < n; j++) {
      const std::uint64_t at = end - static_cast<std::uint64_t>(n - j);
      const float x =
          at >= since && at < end ? ring_[at % kLong].load(std::memory_order_relaxed) : 0;
      out[j] = std::isfinite(x) ? x : 0;
    }
  }

 private:
  std::array<std::atomic<float>, kLong> ring_{};
  std::atomic<std::uint64_t> count_{0}, since_{0};
  std::atomic<int> times_{1};
};

// Whether a tape is still being written, looked at now and then: a large buffer is longer than from
// one look to the next.
class Playing {
 public:
  bool look(std::uint64_t count, double passed) {  // seconds since the last time
    silent_ = count == last_ ? silent_ + passed : 0;
    last_ = count;
    return silent_ < .25;
  }

 private:
  std::uint64_t last_ = 0;
  double silent_ = 0;
};

}  // namespace player
