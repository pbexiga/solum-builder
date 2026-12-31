#pragma once
#include <juce_audio_utils/juce_audio_utils.h>

#include "theme.h"
#include "widgets.h"

namespace player {

// The card, its input, rate and buffer, and how many volts it takes.
class SoundCard : public juce::Component {
 public:
  SoundCard(juce::AudioDeviceManager &cards, double dbu, std::function<void(double)> levelSet);
  void resized() override;
  void paint(juce::Graphics &g) override;

 private:
  juce::AudioDeviceSelectorComponent choice_;
  juce::Slider level_;
};

}  // namespace player
