#include "pedal.h"

#include <algorithm>
#include <cmath>
#include <stdexcept>
#include <string>

#include "levels.h"

namespace player {
namespace {

constexpr int kTurnEvery = 16;       // samples between a gliding knob's steps
constexpr double kGlide = 0.01;      // seconds a knob takes to follow
constexpr double kThere = 1e-5;      // of a turn: close enough to stop gliding
constexpr int kLookEvery = 10;       // milliseconds between the designer's looks at the knobs

std::string resistorNames(const std::vector<Control> &controls) {
  std::string names;
  for (const Control &control : controls)
    for (const Resistor &resistor : control.resistors) names += resistor.name + " ";
  return names;
}

[[noreturn]] void cantPlay(const PedalFile &file, const std::string &why) {
  throw std::runtime_error("This player can't play " + file.name.toStdString() + ": " + why +
                           ". Write the pedal file again from Solum Builder.");
}

}  // namespace

Pedal::Pedal(PedalFile file, Guitar guitar, Mode mode)
    : Thread("warp filter"),
      file_(std::move(file)),
      guitar_(guitar),
      doubled_(mode == Mode::high),
      rate_(doubled_ ? 2 * kRate : kRate),
      controls_([this] {
        std::vector<Control> all = file_.controls;
        if (!pickup()) return all;
        all.push_back(guitarParts().pots.at(guitar_.pot));
        all.back().at = guitar_.volume;
        return all;
      }()),
      wanted_(controls_.size()) {
  const std::string elements =
      file_.elements + (file_.input.empty() ? std::string() : guitar_.elements(file_.input));
  const std::string names = resistorNames(controls_);
  const int oversampling = doubled_ ? 0 : SOLUM_ENGINE_LIGHT;  // none at that rate: the chain has it
  engine_.reset(solum_engine_create(elements.c_str(), file_.output.c_str(), names.c_str(), rate_,
                                    oversampling));
  if (const std::string why = solum_engine_error(engine_.get()); !why.empty()) cantPlay(file_, why);
  designer_.reset(solum_engine_warp_create(elements.c_str(), file_.output.c_str(), names.c_str(),
                                           rate_, oversampling));
  if (const std::string why = solum_engine_warp_error(designer_.get()); !why.empty())
    cantPlay(file_, why);

  for (size_t k = 0; k < controls_.size(); k++) wanted_[k] = controls_[k].held(controls_[k].at);
  at_ = wanted();
  ohmsAt(at_, ohms_);
  if (solum_engine_set_knobs(engine_.get(), ohms_.data()) != 0) cantPlay(file_, "a knob has no ohms");
  if (solum_engine_rest(engine_.get()) != 0) cantPlay(file_, "its resting voltages weren't found");
  if (design(ohms_, taps_)) {
    solum_engine_set_warp(engine_.get(), 0, taps_.data());
    solum_engine_rest(engine_.get());  // past the fade to the new filter
  }

  // the volts it rests at, once the engine's own filters are full of them
  std::vector<double> silence(static_cast<size_t>(kBlock)), out(silence.size());
  for (int j = 0; j < 4; j++) solum_engine_process(engine_.get(), silence.data(), out.data(), kBlock);
  resting_ = out.back();
  solum_engine_rest(engine_.get());

  if (pickup()) {
    const std::vector<double> &taps = guitar_.its().taps.at(guitar_.pot);
    unpickup_.coefficients = new juce::dsp::FIR::Coefficients<double>(taps.data(), taps.size());
    unpickup_.prepare({kRate, static_cast<juce::uint32>(kBlock), 1});
  }
  startThread();
}

Pedal::~Pedal() { stopThread(-1); }

std::vector<double> Pedal::wanted() const { return {wanted_.begin(), wanted_.end()}; }

void Pedal::ohmsAt(const std::vector<double> &places, std::vector<double> &ohms) const {
  ohms.clear();  // keeps its memory: the audio thread calls this too
  for (size_t k = 0; k < places.size(); k++) controls_[k].ohmsAt(places[k], ohms);
}

bool Pedal::design(const std::vector<double> &ohms, Taps &taps) {
  return solum_engine_warp_set_knobs(designer_.get(), ohms.data()) == 0 &&
         solum_engine_warp_design(designer_.get(), 0, taps.data()) == 0;
}

void Pedal::run() {
  std::vector<double> designed = wanted(), ohms;
  while (!threadShouldExit()) {
    wait(kLookEvery);
    const std::vector<double> now = wanted();
    if (now == designed) continue;
    designed = now;
    ohmsAt(now, ohms);
    Taps taps;
    if (!design(ohms, taps)) continue;
    const juce::SpinLock::ScopedLockType guard(handover_);
    taps_ = taps;
    fresh_ = true;
  }
}

void Pedal::takeNewTaps() {
  const juce::SpinLock::ScopedTryLockType guard(handover_);
  if (!guard.isLocked() || !fresh_) return;
  solum_engine_set_warp(engine_.get(), 0, taps_.data());
  fresh_ = false;
}

void Pedal::glide(int samples) {
  bool moved = false;
  const double share = 1 - std::exp(-samples / (rate_ * kGlide));
  for (size_t k = 0; k < at_.size(); k++) {
    const double to = wanted_[k];
    if (juce::exactlyEqual(at_[k], to)) continue;
    at_[k] += (to - at_[k]) * share;
    // a switch is thrown, a knob glides
    if (controls_[k].isSwitch() || std::abs(at_[k] - to) < kThere) at_[k] = to;
    moved = true;
  }
  if (!moved) return;
  ohmsAt(at_, ohms_);
  solum_engine_set_knobs(engine_.get(), ohms_.data());
}

void Pedal::hear(double *x, int n) {
  for (int j = 0; j < n; j++) x[j] = unpickup_.processSample(x[j]);
}

void Pedal::process(double *x, int n) {
  takeNewTaps();
  double out[2 * kBlock];
  const int every = doubled_ ? 2 * kTurnEvery : kTurnEvery;
  for (int done = 0; done < n; done += every) {
    const int part = std::min(every, n - done);
    glide(part);
    solum_engine_process(engine_.get(), x + done, out + done, part);
  }
  for (int j = 0; j < n; j++) x[j] = out[j] - resting_;
  muted_ = solum_engine_muted(engine_.get()) != 0;
}

}  // namespace player
