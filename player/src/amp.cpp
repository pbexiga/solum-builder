#include "amp.h"

#include <NAM/dsp.h>
#include <NAM/get_dsp.h>
#include <NAM/slimmable.h>

#include <algorithm>
#include <stdexcept>

namespace player {
namespace {

std::unique_ptr<nam::DSP> load(const juce::File &capture) {
  std::unique_ptr<nam::DSP> model;
  // NAM's loader takes IRs too; those are the cab's
  if (!capture.hasFileExtension("wav")) try {
      model = nam::get_dsp(std::filesystem::path(capture.getFullPathName().toStdString()));
    } catch (const std::exception &) {  // its messages are for programmers
    }
  if (model == nullptr)
    throw std::runtime_error("This isn't a NAM capture (.nam file) the player can read.");
  if (model->NumInputChannels() != 1 || model->NumOutputChannels() != 1)
    throw std::runtime_error("This capture isn't mono. Try another capture of this amp.");
  const double rate = model->GetExpectedSampleRate();
  if (rate > 0 && rate != kRate)
    throw std::runtime_error("This capture was made at " + juce::String(rate / 1000).toStdString() +
                             " kHz; the player only plays 48 kHz ones.");
  return model;
}

}  // namespace

Amp::Amp() { setGain(); }

Amp::Amp(const juce::File &capture) : model_(load(capture)) {
  // a capture in several sizes plays its largest, as in Solum Builder (D-084)
  if (auto *sizes = dynamic_cast<nam::SlimmableModel *>(model_.get())) sizes->SetSlimmableSize(1);
  if (model_->HasInputLevel()) dbu_ = model_->GetInputLevel();
  model_->Reset(kRate, kBlock);  // plays silence through it, so it starts settled
  setGain();
}

Amp::~Amp() = default;

void Amp::switchOn(bool on) {
  on_ = on;
  setGain();
}

void Amp::setInput(double db) {
  inputDb_ = db;
  setGain();
}

void Amp::setGain() {
  gain_.set(plays() ? fromDb(inputDb_) / fullScaleVolts(dbu_) : 1 / fullScaleVolts(kDefaultDbu));
}

void Amp::process(double *x, int n) {
  gain_.process(x, n);
  if (!plays()) return;
  NAM_SAMPLE in[kBlock], out[kBlock];
  NAM_SAMPLE *ins[] = {in}, *outs[] = {out};
  std::copy_n(x, n, in);
  model_->process(ins, outs, n);
  std::copy_n(out, n, x);
}

}  // namespace player
