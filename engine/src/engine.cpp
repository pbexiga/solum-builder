// The C interface, and what it holds: the core at the engine's rate between the way up to it, the
// warp filter and the way back down.
#include <algorithm>
#include <cmath>
#include <memory>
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

int checked_oversampling(double rate, int asked) {
  if (!(rate >= kSlowest) || !std::isfinite(rate))
    throw std::invalid_argument("the rate must be 44100 samples a second or more");
  if (asked < 0 || asked > 2) throw std::invalid_argument("the oversampling must be 0, 1 or 2");
  return asked ? asked : rate < kFastEnough ? 2 : 1;
}

Circuit read(const char *elements, const char *probes, const char *knobs) {
  return read_circuit(elements ? elements : "", probes ? probes : "", knobs ? knobs : "");
}

class Engine {
 public:
  Engine(Circuit circuit, double rate, int oversampling)
      : oversampling_(oversampling),
        own_rate_(rate * oversampling),
        core_(std::move(circuit), own_rate_),
        half_band_(rate),
        up_(half_band_),
        warps_(core_.probes(), WarpFilter(own_rate_)),
        mute_(rate),
        down_(core_.probes(), Downsampler(half_band_)),
        in_(2 * kBlock),
        out_((std::size_t)2 * kBlock * core_.probes()) {}

  const Core &core() const { return core_; }
  bool set_knobs(const double *ohms) { return core_.set_knobs(ohms); }
  bool muted() const { return mute_.muted(); }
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
    for (int p = 0; p < core_.probes(); p++) {
      const double volts = core_.probe_volts(p);
      warps_[p].fill(volts);
      down_[p].fill(volts * warps_[p].rest_gain());
    }
    return found;
  }

  void set_warp(const double *taps) {
    for (WarpFilter &w : warps_) {
      w.set(taps);
      taps += kWarpTaps;
    }
  }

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

  std::complex<double> transfer(int probe, double hertz) const {
    return core_.transfer(probe, hertz) * warps_[probe].transfer(hertz, own_rate_);
  }

 private:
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
      down_[p].process(in_.data(), out + p, n, probes);
    }
  }

  void warp(double *volts, int n) {
    const int probes = core_.probes();
    for (int p = 0; p < probes; p++) warps_[p].process(volts + p, core_.strain().data(), n, probes);
  }

  int oversampling_;
  double own_rate_;
  Core core_;
  HalfBand half_band_;
  Upsampler up_;
  std::vector<WarpFilter> warps_;
  Mute mute_;
  std::vector<Downsampler> down_;
  std::vector<double> in_, out_;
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
    const int times = solum::checked_oversampling(rate, oversampling);
    e->engine = std::make_unique<solum::Engine>(solum::read(elements, probes, knobs), rate, times);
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

void solum_engine_process(solum_engine *e, const double *in, double *out, int n) {
  e->engine->process(in, out, n);
}

void solum_engine_read_counts(const solum_engine *e, solum_engine_counts *counts) {
  *counts = e->engine->counts();
}

int solum_engine_muted(const solum_engine *e) { return e->engine->muted(); }

int solum_engine_transfer(const solum_engine *e, int probe, double hertz, double *re, double *im) {
  if (probe < 0 || probe >= e->engine->core().probes()) return 1;
  const std::complex<double> heard = e->engine->transfer(probe, hertz);
  *re = heard.real();
  *im = heard.imag();
  return 0;
}

solum_engine_warp *solum_engine_warp_create(const char *elements, const char *probes,
                                            const char *knobs, double rate, int oversampling) {
  auto *w = new (std::nothrow) solum_engine_warp;
  if (!w) return nullptr;
  solum::guarded(w->error, [&] {
    const int times = solum::checked_oversampling(rate, oversampling);
    w->designer = std::make_unique<solum::WarpDesigner>(solum::read(elements, probes, knobs),
                                                        rate * times);
  });
  return w;
}

const char *solum_engine_warp_error(const solum_engine_warp *w) { return w->error.c_str(); }
void solum_engine_warp_destroy(solum_engine_warp *w) { delete w; }

int solum_engine_warp_design(solum_engine_warp *w, const double *ohms, double *taps) {
  return w->designer->design(ohms, taps) ? 0 : 1;
}

void solum_engine_set_warp(solum_engine *e, const double *taps) { e->engine->set_warp(taps); }

}  // extern "C"
