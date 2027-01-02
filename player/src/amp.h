#pragma once
#include <juce_core/juce_core.h>

#include <memory>

#include "block.h"
#include "filters.h"
#include "levels.h"

namespace nam {
class DSP;
}

namespace player {

// A NAM capture: volts in at the level it gives, and its digital output as volts again, full scale
// being the level a capture is taken to have when it gives none. Then an equaliser of its own.
class Amp : public Block {
 public:
  // What a new one has, in this order: Input and Output, in dB, then the EQ's switch and its bands,
  // which start flat.
  enum { input, output, eqSwitch, firstBand };
  static std::vector<Control> controls();

  // `capture`: a .nam file. Takes a tenth of a second or so. Throws std::runtime_error with a
  // message to show.
  Amp(const juce::MemoryBlock &capture, const std::vector<Control> &controls);
  ~Amp() override;

  void process(double *x, int n) override;
  void set(size_t control, double place) override;
  // the peak the capture takes as full scale, past Input
  double full() const { return fullScaleVolts(dbu_); }

 private:
  std::unique_ptr<nam::DSP> model_;
  double dbu_ = kDefaultDbu;  // the level of a full-scale input, as the capture gives it
  Filters eq_;
  Gain in_, out_;
};

}  // namespace player
