#pragma once
#include <juce_core/juce_core.h>
#include <juce_dsp/juce_dsp.h>
#include <solum_engine.h>

#include <array>
#include <atomic>
#include <memory>
#include <vector>

#include "block.h"
#include "guitar.h"
#include "pedal_file.h"

namespace player {

// High fidelity plays at twice the player's rate; `light`, solum-engine's light mode, at the
// player's own, for about 0.6 times the cost and with more false tones.
enum class Mode { high, light };

// A drawn circuit played by solum-engine: the guitar's volts in, the amp's volts out. Its own
// thread designs the warp filter again when a knob or a switch has moved.
class Pedal : public Block, private juce::Thread {
 public:
  // Takes tens of milliseconds. Throws std::runtime_error with a message to show.
  Pedal(PedalFile file, Guitar guitar, Mode mode);
  ~Pedal() override;

  void process(double *x, int n) override;
  bool plugged() const override { return pickup(); }
  void hear(double *x, int n) override;  // the real guitar's own colour taken out

  const PedalFile &file() const { return file_; }
  bool doubled() const override { return doubled_; }
  // Any thread, the next three. `control`: of the file's
  void set(size_t control, double place) override {
    wanted_[control] = controls_[control].held(place);
  }
  void turnGuitar(double volume) {
    if (pickup()) wanted_.back() = controls_.back().held(volume);
  }
  bool muted() const { return muted_; }
  bool pickup() const { return !guitar_.buffered() && !file_.input.empty(); }
  // The file was written for this version of solum-engine, or one it still does for.
  bool rightEngine() const {
    return file_.major == SOLUM_ENGINE_MAJOR && file_.minor <= SOLUM_ENGINE_MINOR;
  }

 private:
  struct Free {
    void operator()(solum_engine *e) const { solum_engine_destroy(e); }
    void operator()(solum_engine_warp *w) const { solum_engine_warp_destroy(w); }
  };
  using Taps = std::array<double, SOLUM_ENGINE_WARP_TAPS>;

  void run() override;
  bool design(const std::vector<double> &ohms, Taps &taps);
  std::vector<double> wanted() const;
  void glide(int samples);
  void takeNewTaps();
  // Each control's resistors' ohms with them at `places`, in the engine's order.
  void ohmsAt(const std::vector<double> &places, std::vector<double> &ohms) const;

  const PedalFile file_;
  const Guitar guitar_;
  const bool doubled_;
  const double rate_;
  // the file's, then the guitar's volume when it has a pickup
  const std::vector<Control> controls_;
  std::unique_ptr<solum_engine, Free> engine_;
  std::unique_ptr<solum_engine_warp, Free> designer_;  // only its thread's, once playing
  std::vector<std::atomic<double>> wanted_;  // each control's place
  std::atomic<bool> muted_{false};

  // the audio thread's
  juce::dsp::FIR::Filter<double> unpickup_;
  std::vector<double> at_, ohms_;
  double resting_ = 0;  // volts at the output with no signal

  juce::SpinLock handover_;  // guards the two below
  Taps taps_{};
  bool fresh_ = false;
};

}  // namespace player
