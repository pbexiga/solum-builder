#include "cards.h"

#if JUCE_LINUX
#include "jack.h"
#endif

namespace player {
namespace {

#if JUCE_LINUX
// JUCE's own ALSA type is made again for every scan.
class Alsa : public juce::AudioIODeviceType {
 public:
  explicit Alsa(std::unique_ptr<AudioIODeviceType> its)
      : AudioIODeviceType(its->getTypeName()), its_(std::move(its)) {}
  void scanForDevices() override {
    if (scanned_) {
      its_.reset();  // first: as it goes it undoes what a new one sets up
      its_.reset(createAudioIODeviceType_ALSA());
    }
    scanned_ = true;
    its_->scanForDevices();
  }
  juce::StringArray getDeviceNames(bool inputs) const override {
    return its_->getDeviceNames(inputs);
  }
  int getDefaultDeviceIndex(bool input) const override {
    return its_->getDefaultDeviceIndex(input);
  }
  int getIndexOfDevice(juce::AudioIODevice *device, bool input) const override {
    return its_->getIndexOfDevice(device, input);
  }
  bool hasSeparateInputsAndOutputs() const override { return its_->hasSeparateInputsAndOutputs(); }
  juce::AudioIODevice *createDevice(const juce::String &out, const juce::String &in) override {
    return its_->createDevice(out, in);
  }

 private:
  std::unique_ptr<AudioIODeviceType> its_;
  bool scanned_ = false;
};
#endif

// Something that's another when a card has come or gone; empty where JUCE hears of it by itself.
juce::String cardsNow() {
#if JUCE_LINUX
  return juce::File("/proc/asound/cards").loadFileAsString();
#else
  return {};
#endif
}

}  // namespace

void CardManager::createAudioDeviceTypes(juce::OwnedArray<juce::AudioIODeviceType> &list) {
#if JUCE_LINUX
  findJack();
  juce::OwnedArray<juce::AudioIODeviceType> all;
  AudioDeviceManager::createAudioDeviceTypes(all);
  while (!all.isEmpty()) {
    std::unique_ptr<juce::AudioIODeviceType> its(all.removeAndReturn(0));
    if (its->getTypeName() == "ALSA") list.add(new Alsa(std::move(its)));
    // the shortest delay, so the first start's
    else if (its->getTypeName() == "JACK")
      list.insert(0, betterJack(std::move(its)).release());
    else
      list.add(its.release());
  }
#else
  AudioDeviceManager::createAudioDeviceTypes(list);
#endif
}

Cards::Cards(juce::AudioDeviceManager &manager, Sound &sound) : manager_(manager), sound_(sound) {}

Cards::~Cards() { manager_.removeAudioCallback(&sound_); }

void Cards::begin(const juce::XmlElement *chosen) {
  juce::AudioDeviceManager::AudioDeviceSetup usual;
  usual.sampleRate = kRate;
  usual.bufferSize = 128;  // a Mac's own would be 512
  listed_ = cardsNow();
  manager_.initialise(1, 2, chosen, false, {}, chosen == nullptr ? &usual : nullptr);
  manager_.addAudioCallback(&sound_);
  if (device() == nullptr)
    isThere();
  else if (chosen == nullptr)
    keepFirst();
}

// As JUCE writes what a person chose.
void Cards::keepFirst() {
  const juce::AudioDeviceManager::AudioDeviceSetup now = manager_.getAudioDeviceSetup();
  first_ = std::make_unique<juce::XmlElement>("DEVICESETUP");
  first_->setAttribute("deviceType", manager_.getCurrentAudioDeviceType());
  first_->setAttribute("audioOutputDeviceName", now.outputDeviceName);
  first_->setAttribute("audioInputDeviceName", now.inputDeviceName);
  first_->setAttribute("audioDeviceRate", now.sampleRate);
  first_->setAttribute("audioDeviceBufferSize", now.bufferSize);
}

std::unique_ptr<juce::XmlElement> Cards::chosen() const {
  if (auto its = manager_.createStateXml()) return its;
  return first_ == nullptr ? nullptr : std::make_unique<juce::XmlElement>(*first_);
}

Cards::Chosen Cards::setup() const {
  if (device() != nullptr) {
    Chosen now{manager_.getCurrentAudioDeviceType(), manager_.getAudioDeviceSetup()};
    // another choice leaves these as they are
    now.its.useDefaultInputChannels = now.its.useDefaultOutputChannels = false;
    return now;
  }
  Chosen out{manager_.getCurrentAudioDeviceType(), {}};
  out.its.useDefaultInputChannels = out.its.useDefaultOutputChannels = false;
  out.its.inputChannels.setBit(0);
  out.its.outputChannels.setRange(0, 2, true);
  const std::unique_ptr<juce::XmlElement> its = chosen();
  const std::unique_ptr<Names> names = wanted();
  if (its == nullptr || names == nullptr) return out;
  out.type = names->type;
  out.its.inputDeviceName = names->in;
  out.its.outputDeviceName = names->out;
  out.its.sampleRate = its->getDoubleAttribute("audioDeviceRate", kRate);
  out.its.bufferSize = its->getIntAttribute("audioDeviceBufferSize");
  if (names->hears)
    out.its.inputChannels.parseString(its->getStringAttribute("audioDeviceInChans", "1"), 2);
  if (names->plays)
    out.its.outputChannels.parseString(its->getStringAttribute("audioDeviceOutChans", "11"), 2);
  return out;
}

juce::String Cards::use(const juce::AudioDeviceManager::AudioDeviceSetup &setup) {
  still_ = 0;
  if (const Chosen now = Cards::setup(); manager_.getCurrentAudioDeviceType() != now.type)
    manager_.setCurrentAudioDeviceType(now.type, false);
  return manager_.setAudioDeviceSetup(setup, true);
}

juce::String Cards::useDriver(const juce::String &type) {
  const int buffer = setup().its.bufferSize;
  manager_.setCurrentAudioDeviceType(type, true);
  juce::AudioDeviceManager::AudioDeviceSetup its = setup().its;
  its.sampleRate = kRate;
  its.bufferSize = buffer;
  return use(its);
}

std::unique_ptr<Cards::Names> Cards::wanted() const {
  const std::unique_ptr<juce::XmlElement> its = chosen();
  if (its == nullptr) return nullptr;
  const juce::String both = its->getStringAttribute("audioDeviceName");
  const juce::String in = its->getStringAttribute("audioInputDeviceName", both);
  const juce::String out = its->getStringAttribute("audioOutputDeviceName", both);
  const auto any = [&](const juce::String &name, const char *channels) {
    return name.isNotEmpty() && its->getStringAttribute(channels, "1").containsChar('1');
  };
  return std::make_unique<Names>(Names{its->getStringAttribute("deviceType"), in, out,
                                       any(in, "audioDeviceInChans"),
                                       any(out, "audioDeviceOutChans")});
}

bool Cards::isWanted() const {
  const std::unique_ptr<Names> names = wanted();
  if (names == nullptr) return true;
  const juce::AudioDeviceManager::AudioDeviceSetup now = manager_.getAudioDeviceSetup();
  return now.inputDeviceName == names->in && now.outputDeviceName == names->out &&
         manager_.getCurrentAudioDeviceType() == names->type;
}

bool Cards::isThere() {
  const std::unique_ptr<Names> names = wanted();
  missing_ = {};
  bool any = false;
  listed_ = cardsNow();
  for (juce::AudioIODeviceType *type : manager_.getAvailableDeviceTypes()) {
    if (names != nullptr && type->getTypeName() != names->type) continue;
    type->scanForDevices();
    const juce::StringArray ins = type->getDeviceNames(true), outs = type->getDeviceNames(false);
    any = any || !ins.isEmpty() || !outs.isEmpty();
    if (names == nullptr) continue;
    if (names->in.isNotEmpty() && !ins.contains(names->in))
      missing_ = names->in;
    else if (names->out.isNotEmpty() && !outs.contains(names->out))
      missing_ = names->out;
    return missing_.isEmpty();
  }
  if (names != nullptr) missing_ = names->in.isNotEmpty() ? names->in : names->out;
  return names == nullptr && any;
}

void Cards::open() {
  still_ = 0;
  if (const std::unique_ptr<juce::XmlElement> its = chosen())
    manager_.initialise(1, 2, its.get(), false);
  else
    begin(nullptr);
}

void Cards::close() {
  manager_.closeAudioDevice();
  waited_ = kEvery;
}

void Cards::look() {
  const std::unique_ptr<Names> names = wanted();
  if (names != nullptr && !names->hears && !names->plays) return;  // none was chosen
  juce::AudioIODevice *its = device();
  if (its == nullptr) {
    if (++waited_ < kEvery) return;
    waited_ = 0;
    const juce::String had = listed_;
    if (isThere()) open();
    if (listed_ != had) manager_.sendChangeMessage();  // for a window that lists them
    return;
  }
  // a card that goes on a Mac: JUCE takes the system's own instead
  if (!isWanted()) return close();
  // JACK's, which another program can change: told again
  if (its->getCurrentBufferSizeSamples() != sound_.cardBuffer()) {
    manager_.removeAudioCallback(&sound_);
    manager_.addAudioCallback(&sound_);
  }
  sound_.allowed = true;
  if (const int asked = sound_.asked(); asked != asked_) {
    asked_ = asked;
    still_ = 0;
  } else if (++still_ >= kStill) {
    return close();
  }
  // JACK plays on without the card the guitar is in
  if (names == nullptr || !names->hears || !its->getActiveInputChannels().isZero()) return;
  if (++waited_ < kInputEvery) return;
  waited_ = 0;
  if (its->getTypeName() == "JACK" && !isThere()) close();
}

void Cards::renew() {
  if (cardsNow() == listed_) return;
  // a card that's in use can't be asked what it does, and wouldn't be listed
  manager_.closeAudioDevice();
  for (juce::AudioIODeviceType *type : manager_.getAvailableDeviceTypes()) type->scanForDevices();
  if (isThere()) open();
}

CardSays Cards::says() const {
  const std::unique_ptr<Names> names = wanted();
  juce::AudioIODevice *its = device();
  const double rate = sound_.cardRate;
  if (names != nullptr && !names->hears && !names->plays)
    return {false, "No sound card chosen. Choose one in Sound card."};
  // ALSA's names go on for long after the card's, and it doesn't list one that another program has
  const bool alsa = names != nullptr && names->type == "ALSA";
  const auto shortly = [&](const juce::String &name) {
    return alsa ? name.upToFirstOccurrenceOf(",", false, false) : name;
  };
  const bool taken = missing_.isNotEmpty() && alsa && listed_.contains(shortly(missing_));
  if (its == nullptr && missing_.isNotEmpty() && !taken)
    return {false, "Sound card not found: " + shortly(missing_).quoted() +
                       ". Plug it in, or choose another."};
  if (its == nullptr && names != nullptr)
    return {false, "Can't open the sound card " +
                       shortly(names->in.isNotEmpty() ? names->in : names->out).quoted() +
                       ". Another program may be using it."};
  if (its == nullptr || rate <= 0)
    return {false, "No sound card chosen. Choose one in Sound card."};
  if (!Edge::takes(rate))
    return {false, "Silent: the card is at " + juce::String(rate / 1000) +
                       " kHz, and the player needs 44.1 or more"};
  if (its->getActiveInputChannels().isZero()) return {false, "No input chosen: see Sound card"};
  return {true, juce::String(rate / 1000) + " kHz, " +
                    juce::String(its->getCurrentBufferSizeSamples()) + " samples"};
}

}  // namespace player
