#include "card_choices.h"

#include <algorithm>

namespace player {

using Setup = juce::AudioDeviceManager::AudioDeviceSetup;

namespace {

juce::BigInteger bits(std::initializer_list<int> which) {
  juce::BigInteger out;
  for (const int each : which) out.setBit(each);
  return out;
}

juce::String sayBuffer(int samples) { return juce::String(samples) + " samples"; }

juce::String sayRate(double rate) { return juce::String(rate / 1000) + " kHz"; }

}  // namespace

juce::String CardChoices::nameOf(const juce::StringArray &channels, int which) {
  const juce::String numbered = "Input " + juce::String(which + 1);
  const juce::String its = channels[which].trim();
  const juce::String place = its.fromLastOccurrenceOf("capture_", false, false);  // JACK's
  if (place == "FL") return "Left";
  if (place == "FR") return "Right";
  if (place == "MONO") return "Mono";
  // a driver that only counts them
  if (its.isEmpty() || its.startsWith("capture_") ||
      its.trimCharactersAtEnd("0123456789").trim().equalsIgnoreCase("channel") ||
      its.containsOnly("0123456789"))
    return numbered;
  return its;
}

juce::String CardChoices::nameOf(const juce::BigInteger &outputs) {
  const int first = outputs.findNextSetBit(0),
            second = first < 0 ? -1 : outputs.findNextSetBit(first + 1);
  if (first < 0) return "None";
  if (second < 0) return juce::String(first + 1) + " only";
  return juce::String(first + 1) + " left, " + juce::String(second + 1) + " right";
}

juce::String CardChoices::alike(const juce::StringArray &cards, const juce::String &card) {
  if (cards.contains(card)) return card;
  juce::String best;
  int most = 0;
  for (const juce::String &each : cards) {  // JACK's two halves have names that begin the same
    int same = 0;
    while (same < std::min(each.length(), card.length()) && each[same] == card[same]) same++;
    if (same <= most || 2 * same < std::min(each.length(), card.length())) continue;
    most = same;
    best = each;
  }
  return best;
}

juce::AudioIODeviceType *CardChoices::type() const {
  const juce::String its = cards_.setup().type;
  for (juce::AudioIODeviceType *each : cards_.manager().getAvailableDeviceTypes())
    if (each->getTypeName() == its) return each;
  return cards_.manager().getCurrentDeviceTypeObject();
}

void CardChoices::use(const Setup &setup) {
  const juce::String &in = setup.inputDeviceName, &out = setup.outputDeviceName;
  heed(cards_.use(setup), in == out ? in.quoted() : in.quoted() + " with " + out.quoted());
}

void CardChoices::heed(const juce::String &error, const juce::String &tried) {
  wrong_ = error.isEmpty() ? juce::String()
                           : "Can't open " + tried + " that way. Another program may be using it.";
}

void CardChoices::useCard(bool input, const juce::String &name) {
  juce::AudioIODeviceType *its = type();
  if (its == nullptr) return;
  Setup setup = cards_.setup().its;
  juce::String &chosen = input ? setup.inputDeviceName : setup.outputDeviceName,
               &other = input ? setup.outputDeviceName : setup.inputDeviceName;
  if (chosen != name)
    (input ? setup.inputChannels : setup.outputChannels) = input ? bits({0}) : bits({0, 1});
  chosen = name;
  // the guitar's card has the speakers too, unless they're chosen after it
  const juce::StringArray others = its->getDeviceNames(!input);
  const juce::String half = alike(others, name), before = other;
  if (input && half.isNotEmpty()) other = half;
  if (!others.contains(other)) other = half.isNotEmpty() ? half : others[0];
  if (other != before)
    (input ? setup.outputChannels : setup.inputChannels) = input ? bits({0, 1}) : bits({0});
  use(setup);
}

CardChoices::Choices CardChoices::drivers() {
  Choices out;
  const juce::String now = cards_.setup().type;
  for (juce::AudioIODeviceType *each : cards_.manager().getAvailableDeviceTypes()) {
    const juce::String name = each->getTypeName();
    if (name != now && each->getDeviceNames(true).isEmpty()) continue;  // no JACK here, say
    out.push_back({name, name == now, [this, name] { heed(cards_.useDriver(name), name); }});
  }
  return out;
}

CardChoices::Choices CardChoices::cards(bool input) {
  Choices out;
  juce::AudioIODeviceType *its = type();
  if (its == nullptr) return out;
  // which doesn't list a card in use: `Cards::renew`
  if (its->getTypeName() != "ALSA") its->scanForDevices();
  for (const juce::String &name : its->getDeviceNames(input))
    out.push_back({name, name == card(input), [this, input, name] { useCard(input, name); }});
  return out;
}

CardChoices::Choices CardChoices::channels(bool input) {
  Choices out;
  juce::AudioIODevice *device = cards_.device();
  if (device == nullptr) return out;
  const juce::BigInteger now =
      input ? device->getActiveInputChannels() : device->getActiveOutputChannels();
  const auto add = [&](const juce::String &name, const juce::BigInteger &which) {
    out.push_back({name, which == now, [this, input, which] {
                     Setup setup = cards_.setup().its;
                     (input ? setup.inputChannels : setup.outputChannels) = which;
                     use(setup);
                   }});
  };
  const juce::StringArray names =
      input ? device->getInputChannelNames() : device->getOutputChannelNames();
  if (!input)
    for (int k = 0; k + 1 < names.size(); k += 2) add(nameOf(bits({k, k + 1})), bits({k, k + 1}));
  for (int k = 0; k < names.size(); k++)
    add(input ? nameOf(names, k) : nameOf(bits({k})), bits({k}));
  return out;
}

CardChoices::Choices CardChoices::buffers() {
  Choices out;
  juce::AudioIODevice *device = cards_.device();
  if (device == nullptr) return out;
  const juce::Array<int> all = device->getAvailableBufferSizes();
  const int now = device->getCurrentBufferSizeSamples();
  const auto usual = [](int samples) {
    return samples >= 32 && samples <= 1024 && juce::isPowerOfTwo(samples);
  };
  // else what there is: a driver may have its own
  const bool any = std::any_of(all.begin(), all.end(), usual);
  for (const int samples : all)
    if (!any || usual(samples) || samples == now)
      out.push_back({sayBuffer(samples), samples == now, [this, samples] {
                       Setup setup = cards_.setup().its;
                       setup.bufferSize = samples;
                       use(setup);
                     }});
  return out;
}

CardChoices::Choices CardChoices::rates() {
  Choices out;
  juce::AudioIODevice *device = cards_.device();
  if (device == nullptr) return out;
  for (const double rate : device->getAvailableSampleRates()) {
    if (!Edge::takes(rate)) continue;
    out.push_back({sayRate(rate), juce::approximatelyEqual(rate, device->getCurrentSampleRate()),
                   [this, rate] {
                     Setup setup = cards_.setup().its;
                     setup.sampleRate = rate;
                     use(setup);
                   }});
  }
  return out;
}

juce::String CardChoices::card(bool input) const {
  const Setup setup = cards_.setup().its;
  const juce::String name = input ? setup.inputDeviceName : setup.outputDeviceName;
  return name.isEmpty() ? juce::String("None") : name;
}

juce::String CardChoices::channel(bool input) const {
  juce::AudioIODevice *device = cards_.device();
  const Setup setup = cards_.setup().its;
  if (!input)
    return nameOf(device == nullptr ? setup.outputChannels : device->getActiveOutputChannels());
  const int which = (device == nullptr ? setup.inputChannels : device->getActiveInputChannels())
                        .findNextSetBit(0);
  return which < 0
             ? juce::String("None")
             : nameOf(device == nullptr ? juce::StringArray() : device->getInputChannelNames(),
                      which);
}

juce::String CardChoices::buffer() const {
  juce::AudioIODevice *device = cards_.device();
  return sayBuffer(device == nullptr ? cards_.setup().its.bufferSize
                                     : device->getCurrentBufferSizeSamples());
}

juce::String CardChoices::rate() const {
  juce::AudioIODevice *device = cards_.device();
  return sayRate(device == nullptr ? cards_.setup().its.sampleRate
                                   : device->getCurrentSampleRate());
}

juce::String CardChoices::driver() const { return cards_.setup().type; }

}  // namespace player
