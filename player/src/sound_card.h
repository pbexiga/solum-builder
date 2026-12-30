#pragma once
#include <juce_audio_utils/juce_audio_utils.h>

#include "sound.h"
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

// The rate and the buffer it runs at, or what's wrong with it.
struct CardSays {
  bool plays;
  juce::String words;
};
CardSays saysOf(juce::AudioDeviceManager &cards, const Sound &sound);

}  // namespace player
