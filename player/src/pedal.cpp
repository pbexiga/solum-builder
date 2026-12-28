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

std::string knobNames(const PedalFile &file) {
  std::string names;
  for (const Knob &knob : file.knobs)
    for (const KnobResistor &resistor : knob.resistors) names += resistor.name + " ";
  return names;
}

double along(const std::vector<double> &table, double turn) {
  const double place = std::clamp(turn, 0.0, 1.0) * static_cast<double>(table.size() - 1);
  const size_t below = std::min(static_cast<size_t>(place), table.size() - 2);
  return table[below] + (place - static_cast<double>(below)) * (table[below + 1] - table[below]);
}

[[noreturn]] void cantPlay(const PedalFile &file, const std::string &why) {
  throw std::runtime_error("This player can't play " + file.name.toStdString() + ": " + why +
                           ". Write the pedal file again from Solum Builder.");
}

}  // namespace

Pedal::Pedal(PedalFile file, size_t guitar)
    : Thread("warp filter"), file_(std::move(file)), plugged_(file_.guitars.at(guitar)), wanted_(file_.knobs.size()) {
  const std::string knobs = knobNames(file_);
  engine_.reset(solum_engine_create(plugged_.elements.c_str(), plugged_.output.c_str(), knobs.c_str(),
                                    kRate, 0));
  if (const std::string why = solum_engine_error(engine_.get()); !why.empty()) cantPlay(file_, why);
  designer_.reset(solum_engine_warp_create(plugged_.elements.c_str(), plugged_.output.c_str(),
                                           knobs.c_str(), kRate, 0));
  if (const std::string why = solum_engine_warp_error(designer_.get()); !why.empty())
    cantPlay(file_, why);

  for (size_t k = 0; k < file_.knobs.size(); k++) wanted_[k] = file_.knobs[k].at;
  at_ = wanted();
  ohmsAt(at_, ohms_);
  if (solum_engine_set_knobs(engine_.get(), ohms_.data()) != 0) cantPlay(file_, "a knob has no ohms");
  if (solum_engine_rest(engine_.get()) != 0) cantPlay(file_, "its resting voltages weren't found");
  if (solum_engine_warp_design(designer_.get(), ohms_.data(), taps_.data()) == 0) {
    solum_engine_set_warp(engine_.get(), taps_.data());
    solum_engine_rest(engine_.get());  // past the fade to the new filter
  }

  // the volts it rests at, once the engine's own filters are full of them
  std::vector<double> silence(static_cast<size_t>(kBlock)), out(silence.size());
  for (int j = 0; j < 4; j++) solum_engine_process(engine_.get(), silence.data(), out.data(), kBlock);
  resting_ = out.back();
  solum_engine_rest(engine_.get());

  if (!plugged_.taps.empty()) {
    unpickup_.coefficients =
        new juce::dsp::FIR::Coefficients<double>(plugged_.taps.data(), plugged_.taps.size());
    unpickup_.prepare({kRate, static_cast<juce::uint32>(kBlock), 1});
  }
  startThread();
}

Pedal::~Pedal() { stopThread(-1); }

std::vector<double> Pedal::wanted() const { return {wanted_.begin(), wanted_.end()}; }

void Pedal::ohmsAt(const std::vector<double> &turns, std::vector<double> &ohms) const {
  ohms.clear();  // keeps its memory: the audio thread calls this too
  for (size_t k = 0; k < turns.size(); k++)
    for (const KnobResistor &resistor : file_.knobs[k].resistors)
      ohms.push_back(along(resistor.ohms, turns[k]));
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
    if (solum_engine_warp_design(designer_.get(), ohms.data(), taps.data()) != 0) continue;
    const juce::SpinLock::ScopedLockType guard(handover_);
    taps_ = taps;
    fresh_ = true;
  }
}

void Pedal::takeNewTaps() {
  const juce::SpinLock::ScopedTryLockType guard(handover_);
  if (!guard.isLocked() || !fresh_) return;
  solum_engine_set_warp(engine_.get(), taps_.data());
  fresh_ = false;
}

void Pedal::glide(int samples) {
  bool moved = false;
  const double share = 1 - std::exp(-samples / (kRate * kGlide));
  for (size_t k = 0; k < at_.size(); k++) {
    const double to = wanted_[k];
    if (juce::exactlyEqual(at_[k], to)) continue;
    at_[k] += (to - at_[k]) * share;
    if (std::abs(at_[k] - to) < kThere) at_[k] = to;
    moved = true;
  }
  if (!moved) return;
  ohmsAt(at_, ohms_);
  solum_engine_set_knobs(engine_.get(), ohms_.data());
}

void Pedal::process(double *x, int n) {
  takeNewTaps();
  if (!plugged_.taps.empty())
    for (int j = 0; j < n; j++) x[j] = unpickup_.processSample(x[j]);
  double out[kBlock];
  for (int done = 0; done < n; done += kTurnEvery) {
    const int part = std::min(kTurnEvery, n - done);
    glide(part);
    solum_engine_process(engine_.get(), x + done, out + done, part);
  }
  for (int j = 0; j < n; j++) x[j] = out[j] - resting_;
  muted_ = solum_engine_muted(engine_.get()) != 0;
}

}  // namespace player
