// What there is to choose of a sound card, and choosing it: one input for the guitar, two outputs
// or one, the buffer and the rate (D-1058). Knows nothing of the window.
#pragma once
#include <functional>
#include <vector>

#include "cards.h"

namespace player {

class CardChoices {
 public:
  explicit CardChoices(Cards &cards) : cards_(cards) {}

  // One of a list, and how to have it.
  struct Choice {
    juce::String name;
    bool chosen;
    std::function<void()> take;
  };
  using Choices = std::vector<Choice>;

  Choices drivers();  // one or none: there's nothing to choose
  Choices cards(bool input);  // those there are now
  Choices channels(bool input);  // an input each; two outputs each, then one
  Choices buffers();
  Choices rates();

  // As it's chosen now, there or not.
  juce::String card(bool input) const;
  juce::String channel(bool input) const;
  juce::String buffer() const;
  juce::String rate() const;
  juce::String driver() const;
  const juce::String &wrong() const { return wrong_; }  // with the last choice; empty: nothing

  // an input's, in plain words
  static juce::String nameOf(const juce::StringArray &channels, int which);
  static juce::String nameOf(const juce::BigInteger &outputs);
  // the same card's other half, or nothing
  static juce::String alike(const juce::StringArray &cards, const juce::String &card);

 private:
  void use(const juce::AudioDeviceManager::AudioDeviceSetup &setup);
  void heed(const juce::String &error, const juce::String &tried);
  void useCard(bool input, const juce::String &name);
  juce::AudioIODeviceType *type() const;
  Cards &cards_;
  juce::String wrong_;
};

}  // namespace player
