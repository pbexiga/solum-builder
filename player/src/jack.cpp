#include "jack.h"

#include <dlfcn.h>
#include <jack/jack.h>

#include <algorithm>
#include <cstdlib>

#include "card_choices.h"

namespace player {
namespace {

template <class Function>
Function *call(const char *name) {
  void *const library = dlopen("libjack.so.0", RTLD_LAZY);
  return library == nullptr ? nullptr : reinterpret_cast<Function *>(dlsym(library, name));
}

// JACK's buffer is the whole system's, and PipeWire's JACK is the one that lets a program ask for
// its own.
bool isPipeWire() {
  const auto version = call<decltype(jack_get_version_string)>("jack_get_version_string");
  return version != nullptr && juce::String(version()).contains("PipeWire");
}

// The names of what has ports of a sound card: not other programs, what a card plays, nor MIDI.
juce::StringArray cardsWith(unsigned long way) {
  const auto open = call<decltype(jack_client_open)>("jack_client_open");
  const auto close = call<decltype(jack_client_close)>("jack_client_close");
  const auto ports = call<decltype(jack_get_ports)>("jack_get_ports");
  const auto free = call<decltype(jack_free)>("jack_free");
  juce::StringArray out;
  if (open == nullptr || close == nullptr || ports == nullptr || free == nullptr) return out;
  jack_client_t *const client = open("solum-player-look", JackNoStartServer, nullptr);
  if (client == nullptr) return out;
  if (const char **const all =
          ports(client, nullptr, JACK_DEFAULT_AUDIO_TYPE, way | JackPortIsPhysical)) {
    for (int k = 0; all[k] != nullptr; k++)
      out.addIfNotAlreadyThere(
          juce::String::fromUTF8(all[k]).upToFirstOccurrenceOf(":", false, false));
    free(all);
  }
  close(client);
  return out;
}

// JUCE's device, made again for another buffer: PipeWire is told of it as a program joins.
class Jack : public juce::AudioIODevice {
 public:
  Jack(juce::AudioIODeviceType &type, const juce::String &out, const juce::String &in)
      : AudioIODevice(out.isNotEmpty() ? out : in, "JACK"),
        type_(type),
        outName_(out),
        inName_(in),
        asks_(isPipeWire()) {
    its_.reset(type_.createDevice(outName_, inName_));
  }

  juce::String open(const juce::BigInteger &ins, const juce::BigInteger &outs, double rate,
                    int buffer) override {
    if (asks_ && buffer != asked_) {
      its_.reset();
      setenv("PIPEWIRE_QUANTUM", (juce::String(buffer) + "/48000").toRawUTF8(), 1);
      its_.reset(type_.createDevice(outName_, inName_));
      asked_ = buffer;
    }
    return its_ == nullptr ? juce::String("JACK doesn't have it any more")
                           : its_->open(ins, outs, rate, buffer);
  }
  juce::Array<int> getAvailableBufferSizes() override {
    if (asks_) return {32, 64, 128, 256, 512, 1024};
    return its_ == nullptr ? juce::Array<int>() : its_->getAvailableBufferSizes();
  }
  int getDefaultBufferSize() override { return asks_ ? 128 : getCurrentBufferSizeSamples(); }

  juce::StringArray getOutputChannelNames() override {
    return its_ == nullptr ? juce::StringArray() : its_->getOutputChannelNames();
  }
  juce::StringArray getInputChannelNames() override {
    return its_ == nullptr ? juce::StringArray() : its_->getInputChannelNames();
  }
  juce::Array<double> getAvailableSampleRates() override {
    return its_ == nullptr ? juce::Array<double>() : its_->getAvailableSampleRates();
  }
  void close() override {
    if (its_ != nullptr) its_->close();
  }
  bool isOpen() override { return its_ != nullptr && its_->isOpen(); }
  void start(juce::AudioIODeviceCallback *callback) override {
    if (its_ != nullptr) its_->start(callback);
  }
  void stop() override {
    if (its_ != nullptr) its_->stop();
  }
  bool isPlaying() override { return its_ != nullptr && its_->isPlaying(); }
  juce::String getLastError() override {
    return its_ == nullptr ? juce::String() : its_->getLastError();
  }
  int getCurrentBufferSizeSamples() override {
    return its_ == nullptr ? 0 : its_->getCurrentBufferSizeSamples();
  }
  double getCurrentSampleRate() override {
    return its_ == nullptr ? 0 : its_->getCurrentSampleRate();
  }
  int getCurrentBitDepth() override { return 32; }
  juce::BigInteger getActiveOutputChannels() const override {
    return its_ == nullptr ? juce::BigInteger() : its_->getActiveOutputChannels();
  }
  juce::BigInteger getActiveInputChannels() const override {
    return its_ == nullptr ? juce::BigInteger() : its_->getActiveInputChannels();
  }
  int getOutputLatencyInSamples() override {
    return its_ == nullptr ? 0 : its_->getOutputLatencyInSamples();
  }
  int getInputLatencyInSamples() override {
    return its_ == nullptr ? 0 : its_->getInputLatencyInSamples();
  }
  int getXRunCount() const noexcept override { return its_ == nullptr ? 0 : its_->getXRunCount(); }

  const juce::String &named(bool input) const { return input ? inName_ : outName_; }

 private:
  juce::AudioIODeviceType &type_;
  const juce::String outName_, inName_;
  const bool asks_;
  int asked_ = 0;
  std::unique_ptr<juce::AudioIODevice> its_;
};

class JackCards : public juce::AudioIODeviceType, private juce::AudioIODeviceType::Listener {
 public:
  explicit JackCards(std::unique_ptr<juce::AudioIODeviceType> its)
      : AudioIODeviceType(its->getTypeName()), its_(std::move(its)) {
    its_->addListener(this);
  }
  ~JackCards() override { its_->removeListener(this); }
  void scanForDevices() override {
    its_->scanForDevices();
    ins_ = cardsWith(JackPortIsOutput);  // what it gives is our input
    outs_ = cardsWith(JackPortIsInput);
  }
  juce::StringArray getDeviceNames(bool inputs) const override { return inputs ? ins_ : outs_; }
  // the speakers of the card the guitar is in, if it has any
  int getDefaultDeviceIndex(bool input) const override {
    return input ? 0 : std::max(0, outs_.indexOf(CardChoices::alike(outs_, ins_[0])));
  }
  int getIndexOfDevice(juce::AudioIODevice *device, bool input) const override {
    const auto *its = dynamic_cast<const Jack *>(device);
    return its == nullptr ? -1 : getDeviceNames(input).indexOf(its->named(input));
  }
  bool hasSeparateInputsAndOutputs() const override { return true; }
  juce::AudioIODevice *createDevice(const juce::String &out, const juce::String &in) override {
    return ins_.contains(in) || outs_.contains(out) ? new Jack(*its_, out, in) : nullptr;
  }

 private:
  void audioDeviceListChanged() override { callDeviceChangeListeners(); }
  std::unique_ptr<juce::AudioIODeviceType> its_;
  juce::StringArray ins_, outs_;
};

}  // namespace

void findJack() {
  // PipeWire's own copy first, by its path, while PipeWire runs: a system may have another that no
  // server answers. Once it's loaded, its name alone finds it.
  const juce::File running =
      juce::File(juce::SystemStats::getEnvironmentVariable("XDG_RUNTIME_DIR", "/nowhere"))
          .getChildFile("pipewire-0");
  if (!running.exists()) return;
  juce::Array<juce::File> folders{juce::File("/usr/lib64"), juce::File("/usr/lib")};
  folders.addArray(
      juce::File("/usr/lib").findChildFiles(juce::File::findDirectories, false, "*-linux-gnu"));
  for (const juce::File &each : folders)
    if (dlopen(each.getChildFile("pipewire-0.3/jack/libjack.so.0").getFullPathName().toRawUTF8(),
               RTLD_LAZY) != nullptr)
      return;
}

std::unique_ptr<juce::AudioIODeviceType> betterJack(std::unique_ptr<juce::AudioIODeviceType> its) {
  return std::make_unique<JackCards>(std::move(its));
}

}  // namespace player
