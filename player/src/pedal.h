#pragma once
#include <juce_core/juce_core.h>
#include <juce_dsp/juce_dsp.h>
#include <solum_engine.h>

#include <array>
#include <atomic>
#include <memory>
#include <vector>

#include "block.h"
#include "pedal_file.h"

namespace player {

// The guitar in front of the pedal.
struct Plugged {
  size_t guitar = 0;  // of the file's `guitars`
  size_t pot = 0;     // of its `guitarPots`, for a guitar with a pickup
  double volume = 1;  // that pot's place, 0 to 1
};

// solum-engine's two modes: light costs about 0.6 times as much, and lets in more false tones.
enum class Mode { normal, light };

// A drawn circuit played by solum-engine: the guitar's volts in, the amp's volts out. Its own
// thread designs the warp filter again when a knob has moved.
class Pedal : public Block, private juce::Thread {
 public:
  // Takes tens of milliseconds. Throws std::runtime_error with a message to show.
  Pedal(PedalFile file, Plugged plugged, Mode mode);
  ~Pedal() override;

  void process(double *x, int n) override;

  const PedalFile &file() const { return file_; }
  void turn(size_t knob, double rotation) { wanted_[knob] = rotation; }  // any thread
  void turnGuitar(double rotation) { if (pickup()) wanted_.back() = rotation; }  // any thread
  bool pickup() const { return !plugged_.taps.empty(); }
  bool muted() const { return muted_; }                                  // any thread
  // The file was written for this version of solum-engine, or one it still does for.
  bool rightEngine() const { return file_.major == SOLUM_ENGINE_MAJOR && file_.minor <= SOLUM_ENGINE_MINOR; }

 private:
  struct Free {
    void operator()(solum_engine *e) const { solum_engine_destroy(e); }
    void operator()(solum_engine_warp *w) const { solum_engine_warp_destroy(w); }
  };
  using Taps = std::array<double, SOLUM_ENGINE_WARP_TAPS>;

  void run() override;
  bool design(const std::vector<double> &ohms, Taps &taps);
  static std::vector<Knob> turned(const PedalFile &file, const Plugged &plugged);
  std::vector<double> wanted() const;
  void glide(int samples);
  void takeNewTaps();
  // Each knob resistor's ohms with the knobs at `turns`, in the engine's order.
  void ohmsAt(const std::vector<double> &turns, std::vector<double> &ohms) const;

  const PedalFile file_;
  const Guitar &plugged_;          // one of the file's
  const std::vector<Knob> knobs_;  // the file's, then the guitar's volume when it has a pickup
  std::unique_ptr<solum_engine, Free> engine_;
  std::unique_ptr<solum_engine_warp, Free> designer_;  // only its thread's, once playing
  std::vector<std::atomic<double>> wanted_;            // each knob, 0 to 1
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
