#include "amp.h"

#include <NAM/dsp.h>
#include <NAM/get_dsp.h>
#include <NAM/slimmable.h>

#include <algorithm>
#include <stdexcept>

namespace player {
namespace {

// A Mesa/Boogie's five sliders: their hertz and 12 dB either way are its manuals'. How wide each is
// isn't published: here a bell has half its decibels left halfway to the next slider (D-1032).
struct Slider {
  const char *ref, *name;
  double hertz;
};
constexpr Slider kSliders[] = {{"eq 80", "80 Hz", 80},
                               {"eq 240", "240 Hz", 240},
                               {"eq 750", "750 Hz", 750},
                               {"eq 2200", "2.2 kHz", 2200},
                               {"eq 6600", "6.6 kHz", 6600}};
constexpr double kSliderDb = 12, kSliderWidth = 0.87;

std::vector<Band> bands() {
  std::vector<Band> out;
  for (const Slider &each : kSliders) out.push_back({Band::bell, each.hertz, 0, kSliderWidth});
  return out;
}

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

Control level(const char *ref, const char *name, double low, double high) {
  Control out;
  out.ref = ref;
  out.name = name;
  out.low = low;
  out.high = high;
  out.unit = "dB";
  return out;
}

}  // namespace

std::vector<Control> Amp::controls() {
  Control on;
  on.ref = "eq";
  on.name = "5-band EQ";
  on.kind = "toggle";
  on.positions = {"On", "Off"};
  // -40 to 20: the builder's own (TRIM_DB)
  std::vector<Control> out = {level("input", "Input", -40, 20), level("output", "Output", -40, 20),
                              on};
  for (const Slider &each : kSliders)
    out.push_back(level(each.ref, each.name, -kSliderDb, kSliderDb));
  return out;
}

Amp::Amp(const juce::MemoryBlock &capture, const std::vector<Control> &controls)
    : model_(load(capture)), eq_(bands()) {
  // a capture in several sizes plays its largest, as in Solum Builder (D-084)
  if (auto *sizes = dynamic_cast<nam::SlimmableModel *>(model_.get())) sizes->SetSlimmableSize(1);
  if (model_->HasInputLevel()) dbu_ = model_->GetInputLevel();
  model_->Reset(kRate, kBlock);  // plays silence through it, so it starts settled
  for (size_t k = 0; k < controls.size(); k++) set(k, controls[k].at);
}

Amp::~Amp() = default;

void Amp::set(size_t control, double place) {
  if (control == input)
    in_.set(fromDb(place) / fullScaleVolts(dbu_));
  else if (control == output)
    out_.set(fromDb(place) * fullScaleVolts(kDefaultDbu));
  else if (control == eqSwitch)
    eq_.setFlat(place > 0.5);
  else
    eq_.setDb(control - firstBand, place);
}

void Amp::process(double *x, int n) {
  in_.process(x, n);
  NAM_SAMPLE in[kBlock], out[kBlock];
  NAM_SAMPLE *ins[] = {in}, *outs[] = {out};
  std::copy_n(x, n, in);
  model_->process(ins, outs, n);
  std::copy_n(out, n, x);
  eq_.process(x, n);
  out_.process(x, n);
}

}  // namespace player
