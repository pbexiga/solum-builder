#pragma once
#include <juce_audio_utils/juce_audio_utils.h>

#include "out_meter.h"
#include "sheets.h"

namespace player {

// The window behind *Sound card*: the card, its input and outputs, its rate and buffer, how many volts it takes, and how much of
// that the guitar uses.
class SoundCard : public Sheet {
 public:
  SoundCard(juce::AudioDeviceManager &cards, double dbu, std::function<void(double)> levelSet);
  void show(const Meter &guitar) { in_->show(guitar, false); }

 private:
  OutMeter *in_;
};

}  // namespace player
