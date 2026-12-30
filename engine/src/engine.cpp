// The C interface, and what it holds: the core at the engine's rate between the way up to it, the
// warp filter and the way back down.
#include <algorithm>
#include <cmath>
#include <memory>
#include <numeric>
#include <stdexcept>
#include <string>

#include "../solum_engine.h"
#include "core.h"
#include "mute.h"
#include "resample.h"
#include "warp.h"

namespace solum {
namespace {

constexpr int kBlock = 64;  // samples taken at once, at the caller's rate
constexpr double kSlowest = 44100;  // below it 20 kHz doesn't fit
constexpr double kFastEnough = 88200;

// Light mode's. Below kFastEnough a sample lasts twice as long as normal mode's, so it may take
// twice the steps; and there the filter would have to lift the last octave by up to 40 dB, false
// tones and all.
constexpr Care kLight{4, 1, 21000}, kLightAndSlow{4, 2, 12000};

struct Pace {
  int oversampling;
  bool prompt;  // its filters let each frequency through as soon as they can
  Care care;
};

Pace checked_pace(double rate, int asked) {
  if (!(rate >= kSlowest) || !std::isfinite(rate))
    throw std::invalid_argument("the rate must be 44100 samples a second or more");
  const bool slow = rate < kFastEnough;
  if (asked == SOLUM_ENGINE_LIGHT) return {1, false, slow ? kLightAndSlow : kLight};
  if (asked == SOLUM_ENGINE_LOW_LATENCY) return {slow ? 2 : 1, true, {}};
  if (asked < 0 || asked > 2)
    throw std::invalid_argument("the oversampling must be 0, 1, 2, light mode's -1 or low latency's -2");
  return {asked ? asked : slow ? 2 : 1, false, {}};
}

Circuit read(const char *elements, const char *probes, const char *knobs) {
  return read_circuit(elements ? elements : "", probes ? probes : "", knobs ? knobs : "");
}

class Engine {
 public:
  Engine(Circuit circuit, double rate, const Pace &pace)
      : oversampling_(pace.oversampling),
        own_rate_(rate * oversampling_),
        core_(std::move(circuit), own_rate_, pace.care),
        half_band_(rate, pace.prompt),
        up_(half_band_),
        warps_(core_.probes(), WarpFilter(own_rate_)),
        mute_(rate),
        down_(core_.probes(), Downsampler(half_band_)),
        in_(2 * kBlock),
        out_((std::size_t)2 * kBlock * core_.probes()),
        heard_(core_.probes()),
        was_heard_(core_.probes(), true) {
    std::iota(heard_.begin(), heard_.end(), 0);
  }

  const Core &core() const { return core_; }
  bool set_knobs(const double *ohms) { return core_.set_knobs(ohms); }
  bool muted() const { return mute_.muted(); }
  const char *trouble() const { return core_.trouble(); }
  solum_engine_counts counts() const {
    solum_engine_counts counts = core_.counts();
    counts.mutes = mute_.times();
    return counts;
  }
  int latency() const { return oversampling_ == 2 ? half_band_.latency() : 0; }

  bool rest() {
    const bool found = core_.rest();
    up_.fill(0);
    mute_.clear();
    for (int p = 0; p < core_.probes(); p++) start_hearing(p);
    return found;
  }

  bool named(int probe) const { return probe >= 0 && probe < (int)warps_.size(); }
  // Where a named probe comes out, or -1.
  int place_of(int probe) const {
    const auto at = std::find(heard_.begin(), heard_.end(), probe);
    return at == heard_.end() ? -1 : (int)(at - heard_.begin());
  }

  bool set_probes(const int *which, int count) {
    if (count < 1 || count > (int)warps_.size()) return false;
    for (int p = 0; p < count; p++)
      if (!named(which[p]) || std::find(which, which + p, which[p]) != which + p) return false;
    std::fill(was_heard_.begin(), was_heard_.end(), false);
    for (int probe : heard_) was_heard_[probe] = true;
    heard_.assign(which, which + count);  // never more than at first: asks for no memory
    core_.set_probes(which, count);
    for (int p = 0; p < count; p++)
      if (!was_heard_[which[p]]) start_hearing(p);
    return true;
  }

  void set_warp(int probe, const double *taps) { warps_[probe].set(taps); }

  void process(const double *in, double *out, int n) {
    const int probes = core_.probes();
    for (int done = 0; done < n; done += kBlock) {
      const int count = std::min(kBlock, n - done);
      double *heard = out + (std::size_t)done * probes;
      const solum_engine_counts before = core_.counts();
      if (oversampling_ == 2) process_twice(in + done, heard, count);
      else process_once(in + done, heard, count);
      const solum_engine_counts &after = core_.counts();
      mute_.watch(count, (double)(after.unsolved - before.unsolved) / own_rate_,
                  after.resets > before.resets);
      mute_.process(heard, count, probes);
    }
  }

  std::complex<double> transfer(int place, double hertz) const {
    return core_.transfer(place, hertz) * warps_[heard_[place]].transfer(hertz, own_rate_);
  }

 private:
  // The filters of the probe that comes out at `place`, as if its volts now had always been there.
  void start_hearing(int place) {
    const double volts = core_.probe_volts(place);
    WarpFilter &warp = warps_[heard_[place]];
    warp.fill(volts);
    down_[heard_[place]].fill(volts * warp.rest_gain());
  }

  void process_once(const double *in, double *out, int n) {
    core_.run(in, out, n);
    warp(out, n);
  }

  void process_twice(const double *in, double *out, int n) {
    up_.process(in, in_.data(), n);
    core_.run(in_.data(), out_.data(), 2 * n);
    warp(out_.data(), 2 * n);
    const int probes = core_.probes();
    for (int p = 0; p < probes; p++) {
      // the downsampler wants a probe's samples side by side
      for (int j = 0; j < 2 * n; j++) in_[j] = out_[(std::size_t)j * probes + p];
      down_[heard_[p]].process(in_.data(), out + p, n, probes);
    }
  }

  void warp(double *volts, int n) {
    const int probes = core_.probes();
    for (int p = 0; p < probes; p++)
      warps_[heard_[p]].process(volts + p, core_.strain().data(), n, probes);
  }

  int oversampling_;
  double own_rate_;
  Core core_;
  HalfBand half_band_;
  Upsampler up_;
  std::vector<WarpFilter> warps_;  // of every probe named, as down_
  Mute mute_;
  std::vector<Downsampler> down_;
  std::vector<double> in_, out_;
  std::vector<int> heard_;  // the probes that come out, by their place among those named
  std::vector<char> was_heard_;
};

// Makes something of ours, or says in `error` why it can't be.
template <class Make>
void guarded(std::string &error, Make make) {
  try {
    make();
  } catch (const std::exception &e) {
    error = e.what();
    if (error.empty()) error = "the engine couldn't be made";
  }
}

}  // namespace
}  // namespace solum

struct solum_engine {
  std::unique_ptr<solum::Engine> engine;
  std::string error;
};
struct solum_engine_resampler {
  explicit solum_engine_resampler(const solum::HalfBand &filter)
      : latency(filter.latency()), up(filter), down(filter) {}
  int latency;
  solum::Upsampler up;
  solum::Downsampler down;
};
struct solum_engine_warp {
  std::unique_ptr<solum::WarpDesigner> designer;
  std::string error;
};

#ifndef SOLUM_ENGINE_BUILD
#define SOLUM_ENGINE_BUILD "unnamed"
#endif
#ifndef SOLUM_ENGINE_SOURCE
#define SOLUM_ENGINE_SOURCE ""
#endif

extern "C" {

void solum_engine_version(int *major, int *minor) {
  *major = SOLUM_ENGINE_MAJOR;
  *minor = SOLUM_ENGINE_MINOR;
}

const char *solum_engine_build(void) { return SOLUM_ENGINE_BUILD; }

const char *solum_engine_best_build(void) {
#if defined(__x86_64__)
  __builtin_cpu_init();
  if (__builtin_cpu_supports("avx2") && __builtin_cpu_supports("fma") &&
      __builtin_cpu_supports("bmi") && __builtin_cpu_supports("bmi2"))
    return "x86-64-v3";
#endif
  return SOLUM_ENGINE_BUILD;
}

const char *solum_engine_source(void) { return SOLUM_ENGINE_SOURCE; }

solum_engine *solum_engine_create(const char *elements, const char *probes, const char *knobs,
                                  double rate, int oversampling) {
  auto *e = new (std::nothrow) solum_engine;
  if (!e) return nullptr;
  solum::guarded(e->error, [&] {
    const solum::Pace pace = solum::checked_pace(rate, oversampling);
    e->engine = std::make_unique<solum::Engine>(solum::read(elements, probes, knobs), rate, pace);
  });
  return e;
}

const char *solum_engine_error(const solum_engine *e) { return e->error.c_str(); }
void solum_engine_destroy(solum_engine *e) { delete e; }

void solum_engine_size(const solum_engine *e, int *states, int *ports) {
  *states = e->engine->core().states();
  *ports = e->engine->core().ports();
}

int solum_engine_latency(const solum_engine *e) { return e->engine->latency(); }
int solum_engine_rest(solum_engine *e) { return e->engine->rest() ? 0 : 1; }
int solum_engine_set_knobs(solum_engine *e, const double *ohms) {
  return e->engine->set_knobs(ohms) ? 0 : 1;
}

int solum_engine_set_probes(solum_engine *e, const int *which, int count) {
  return e->engine->set_probes(which, count) ? 0 : 1;
}

void solum_engine_process(solum_engine *e, const double *in, double *out, int n) {
  e->engine->process(in, out, n);
}

void solum_engine_read_counts(const solum_engine *e, solum_engine_counts *counts) {
  *counts = e->engine->counts();
}

int solum_engine_muted(const solum_engine *e) { return e->engine->muted(); }
const char *solum_engine_trouble(const solum_engine *e) { return e->engine->trouble(); }

int solum_engine_transfer(const solum_engine *e, int probe, double hertz, double *re, double *im) {
  const int place = e->engine->place_of(probe);
  if (place < 0) return 1;
  const std::complex<double> heard = e->engine->transfer(place, hertz);
  *re = heard.real();
  *im = heard.imag();
  return 0;
}

solum_engine_warp *solum_engine_warp_create(const char *elements, const char *probes,
                                            const char *knobs, double rate, int oversampling) {
  auto *w = new (std::nothrow) solum_engine_warp;
  if (!w) return nullptr;
  solum::guarded(w->error, [&] {
    const solum::Pace pace = solum::checked_pace(rate, oversampling);
    w->designer = std::make_unique<solum::WarpDesigner>(solum::read(elements, probes, knobs),
                                                        rate * pace.oversampling, pace.care);
  });
  return w;
}

const char *solum_engine_warp_error(const solum_engine_warp *w) { return w->error.c_str(); }
void solum_engine_warp_destroy(solum_engine_warp *w) { delete w; }

int solum_engine_warp_set_knobs(solum_engine_warp *w, const double *ohms) {
  return w->designer->set_knobs(ohms) ? 0 : 1;
}

int solum_engine_warp_design(solum_engine_warp *w, int probe, double *taps) {
  return w->designer->design(probe, taps) ? 0 : 1;
}

int solum_engine_set_warp(solum_engine *e, int probe, const double *taps) {
  if (!e->engine->named(probe)) return 1;
  e->engine->set_warp(probe, taps);
  return 0;
}

solum_engine_resampler *solum_engine_resampler_create(double rate, int oversampling) {
  if (!(rate >= solum::kSlowest) || !std::isfinite(rate) ||
      (oversampling != 0 && oversampling != SOLUM_ENGINE_LOW_LATENCY))
    return nullptr;
  try {
    return new solum_engine_resampler(
        solum::HalfBand(rate, oversampling == SOLUM_ENGINE_LOW_LATENCY));
  } catch (const std::exception &) {
    return nullptr;
  }
}

void solum_engine_resampler_destroy(solum_engine_resampler *r) { delete r; }
void solum_engine_resampler_rest(solum_engine_resampler *r) {
  r->up.fill(0);
  r->down.fill(0);
}
int solum_engine_resampler_latency(const solum_engine_resampler *r) { return r->latency; }
void solum_engine_resampler_up(solum_engine_resampler *r, const double *in, double *out, int n) {
  r->up.process(in, out, n);
}
void solum_engine_resampler_down(solum_engine_resampler *r, const double *in, double *out, int n) {
  r->down.process(in, out, n, 1);
}

}  // extern "C"
