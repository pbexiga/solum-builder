#pragma once
#include <juce_core/juce_core.h>

#include <atomic>
#include <memory>

#include "block.h"
#include "levels.h"

namespace nam {
class DSP;
}

namespace player {

// A NAM capture: the pedal's volts in, a digital level out. Off, or with no capture, the volts
// are only scaled, at the level a capture is taken to have, so a pedal alone can be heard.
class Amp : public Block {
 public:
  Amp();  // no capture
  // Takes a tenth of a second or so. Throws std::runtime_error with a message to show.
  explicit Amp(const juce::File &capture);
  ~Amp() override;

  void process(double *x, int n) override;

  // any thread
  void switchOn(bool on);
  void setInput(double db);  // more or less into the capture

 private:
  bool plays() const { return model_ != nullptr && on_; }
  void setGain();

  std::unique_ptr<nam::DSP> model_;
  double dbu_ = kDefaultDbu;  // the level of a full-scale input, as the capture gives it
  std::atomic<bool> on_{true};
  std::atomic<double> inputDb_{0};
  Gain gain_;
};

}  // namespace player
