#include "amp.h"

#include <NAM/dsp.h>
#include <NAM/get_dsp.h>
#include <NAM/slimmable.h>

#include <algorithm>
#include <stdexcept>

namespace player {
namespace {

std::unique_ptr<nam::DSP> load(const juce::MemoryBlock &capture) {
  std::unique_ptr<nam::DSP> model;
  try {
    const char *text = capture.begin();
    model = nam::get_dsp(nlohmann::json::parse(text, text + capture.getSize()));
  } catch (const std::exception &) {  // its messages are for programmers
  }
  if (model == nullptr)
    throw std::runtime_error("This isn't a NAM capture (.nam file) the player can read.");
  if (model->NumInputChannels() != 1 || model->NumOutputChannels() != 1)
    throw std::runtime_error("This capture isn't mono. Try another capture of this amp.");
  const double rate = model->GetExpectedSampleRate();
  if (rate > 0 && !juce::approximatelyEqual(rate, kRate))
    throw std::runtime_error("This capture was made at " + juce::String(rate / 1000).toStdString() +
                             " kHz; the player only plays 48 kHz ones.");
  return model;
}

Control level(const char *ref, const char *name) {
  Control out;
  out.ref = ref;
  out.name = name;
  out.low = -40;  // the builder's own (TRIM_DB)
  out.high = 20;
  out.unit = "dB";
  return out;
}

}  // namespace

std::vector<Control> Amp::controls() { return {level("input", "Input"), level("output", "Output")}; }

Amp::Amp(const juce::MemoryBlock &capture, const std::vector<Control> &controls)
    : model_(load(capture)) {
  // a capture in several sizes plays its largest, as in Solum Builder (D-084)
  if (auto *sizes = dynamic_cast<nam::SlimmableModel *>(model_.get())) sizes->SetSlimmableSize(1);
  if (model_->HasInputLevel()) dbu_ = model_->GetInputLevel();
  model_->Reset(kRate, kBlock);  // plays silence through it, so it starts settled
  for (size_t k = 0; k < controls.size(); k++) set(k, controls[k].at);
}

Amp::~Amp() = default;

void Amp::set(size_t control, double place) {
  if (control == 0) in_.set(fromDb(place) / fullScaleVolts(dbu_));
  if (control == 1) out_.set(fromDb(place) * fullScaleVolts(kDefaultDbu));
}

void Amp::process(double *x, int n) {
  in_.process(x, n);
  NAM_SAMPLE in[kBlock], out[kBlock];
  NAM_SAMPLE *ins[] = {in}, *outs[] = {out};
  std::copy_n(x, n, in);
  model_->process(ins, outs, n);
  std::copy_n(out, n, x);
  out_.process(x, n);
}

}  // namespace player
