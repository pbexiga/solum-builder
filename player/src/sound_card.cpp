#include "sound_card.h"

namespace player {
namespace {
const char *const kHelp =
    "In your interface's manual: the maximum level of its instrument input. It holds with the input's gain at "
    "minimum, so leave it there. It tells the player how many volts your guitar gives.";
}

SoundCard::SoundCard(juce::AudioDeviceManager &cards, double dbu, std::function<void(double)> levelSet)
    : choice_(cards, 1, 1, 1, 2, false, false, false, false) {
  level_.setTitle("Interface input level");
  level_.setSliderStyle(juce::Slider::IncDecButtons);
  level_.setRange(0, 30, 0.1);
  level_.setTextValueSuffix(" dBu");
  level_.setValue(dbu, juce::dontSendNotification);
  level_.onValueChange = [this, levelSet] { levelSet(level_.getValue()); };
  addAndMakeVisible(choice_);
  addAndMakeVisible(level_);
  setSize(560, 500);
}

void SoundCard::resized() {
  choice_.setBounds(0, 0, getWidth(), getHeight() - 110);
  level_.setBounds(196, getHeight() - 100, 190, 28);
}

void SoundCard::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  g.fillAll(juce::Colour(Theme::kBack));
  const float y = static_cast<float>(getHeight());
  theme.write(g, "Interface input level:", theme.text(13), Theme::kText, 24, y - 81, 160, juce::Justification::right);
  juce::AttributedString help(kHelp);
  help.setFont(theme.text(12));
  help.setColour(juce::Colour(Theme::kText2));
  help.draw(g, {24, y - 60, static_cast<float>(getWidth()) - 48, 52});
}

CardSays saysOf(juce::AudioDeviceManager &cards, const Sound &sound) {
  const double rate = sound.cardRate;
  juce::AudioIODevice *device = cards.getCurrentAudioDevice();
  if (rate <= 0 || device == nullptr) return {false, "No sound card: choose one with Sound card"};
  if (!juce::approximatelyEqual(rate, kRate))
    return {false, "Silent: the card is at " + juce::String(rate / 1000) + " kHz, and the player plays at 48"};
  if (device->getActiveInputChannels().isZero()) return {false, "No input chosen: see Sound card"};
  return {true, juce::String(rate / 1000) + " kHz, " + juce::String(device->getCurrentBufferSizeSamples()) + " samples"};
}

}  // namespace player
