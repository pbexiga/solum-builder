// A sound card there isn't, for the tests: it asks for sound as one does, a buffer at a time, and
// plays hard-picked notes to whoever listens.
#pragma once
#include <juce_audio_devices/juce_audio_devices.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <mutex>
#include <thread>
#include <vector>

#include "levels.h"

namespace player {

class MadeUpCard : public juce::AudioIODevice, private juce::Thread {
 public:
  // of what it was given, at its first output and its second, since they were last put to 0
  static inline std::atomic<float> peak{0}, rightPeak{0};

  static constexpr int kRefused = 1024;  // a buffer it lists but won't open with

  static inline std::atomic<float> loud{1};  // how much harder it plays; its input takes 1 at most

  // what it plays, round and round, instead of its own notes
  static inline std::vector<float> take;

  static inline std::mutex lock;  // of `gone`
  static inline juce::StringArray gone;  // pulled out: they ask for no more sound, and say nothing
  static bool isGone(const juce::String &name) {
    const std::scoped_lock held(lock);
    return gone.contains(name);
  }

  MadeUpCard(const juce::String &out, const juce::String &in)
      : AudioIODevice(out.isNotEmpty() ? out : in, "Made up"),
        Thread("made-up card"),
        in_(in),
        out_(out) {}
  ~MadeUpCard() override { close(); }

  juce::StringArray getOutputChannelNames() override {
    return out_ == "One card" ? juce::StringArray{"Left", "Right"}
                              : juce::StringArray{"1", "2", "3", "4"};
  }
  juce::StringArray getInputChannelNames() override {
    if (in_ == "Jack card") return {"capture_FL", "capture_FR", "capture_AUX2"};
    return in_ == "One card" ? juce::StringArray{"Guitar"}
                             : juce::StringArray{"Input 1", "Input 2", "Input 3", "Input 4",
                                                 "Input 5", "Input 6", "Input 7", "Input 8"};
  }
  juce::Array<double> getAvailableSampleRates() override {
    return {16000, 44100, kRate, 88200, 96000};
  }
  juce::Array<int> getAvailableBufferSizes() override { return {32, 64, 128, 256, kRefused}; }
  int getDefaultBufferSize() override { return 64; }
  juce::String open(const juce::BigInteger &ins, const juce::BigInteger &outs, double rate,
                    int buffer) override {
    close();
    if (buffer == kRefused) return "No";
    ins_ = ins;
    outs_ = outs;
    rate_ = rate;
    buffer_ = buffer;
    open_ = true;
    return {};
  }
  void close() override {
    stop();
    open_ = false;
  }
  bool isOpen() override { return open_; }
  void start(juce::AudioIODeviceCallback *callback) override {
    stop();
    callback_ = callback;
    if (callback == nullptr) return;
    callback->audioDeviceAboutToStart(this);
    startThread();
  }
  void stop() override {
    stopThread(-1);
    if (callback_ != nullptr) callback_->audioDeviceStopped();
    callback_ = nullptr;
  }
  bool isPlaying() override { return isThreadRunning(); }
  juce::String getLastError() override { return {}; }
  int getCurrentBufferSizeSamples() override { return buffer_; }
  double getCurrentSampleRate() override { return rate_; }
  int getCurrentBitDepth() override { return 32; }
  juce::BigInteger getActiveOutputChannels() const override { return outs_; }
  juce::BigInteger getActiveInputChannels() const override { return ins_; }
  int getOutputLatencyInSamples() override { return buffer_; }
  int getInputLatencyInSamples() override { return buffer_; }

 private:
  void run() override {
    std::vector<float> in(static_cast<size_t>(buffer_)), left(in.size()), right(in.size());
    const float *ins[] = {in.data()};
    float *outs[] = {left.data(), right.data()};
    const auto lasts = std::chrono::nanoseconds(static_cast<juce::int64>(1e9 * buffer_ / rate_));
    auto due = std::chrono::steady_clock::now();
    for (juce::int64 at = 0; !threadShouldExit() && !isGone(in_) && !isGone(out_);) {
      for (float &x : in) {
        if (!take.empty()) {
          x = take[static_cast<size_t>(at++) % take.size()];
          continue;
        }
        const double t = static_cast<double>(at++ % static_cast<int>(rate_ / 4)) / rate_;
        x = std::clamp(
            static_cast<float>(
                loud * .3 * std::exp(-4 * t) *
                std::copysign(1.0, std::sin(2 * juce::MathConstants<double>::pi * 82.4 * t))),
            -1.0f, 1.0f);
      }
      const int sides = outs_.countNumberOfSetBits();
      std::fill(right.begin(), right.end(), 0.0f);
      callback_->audioDeviceIOCallbackWithContext(ins, 1, outs, sides, buffer_, {});
      for (const float x : left) peak = std::max(peak.load(), std::abs(x));
      for (const float x : right) rightPeak = std::max(rightPeak.load(), std::abs(x));
      due = std::max(due + lasts, std::chrono::steady_clock::now() - lasts);
      std::this_thread::sleep_until(due);
    }
  }

  const juce::String in_, out_;
  juce::AudioIODeviceCallback *callback_ = nullptr;
  juce::BigInteger ins_, outs_;
  double rate_ = kRate;
  int buffer_ = 64;
  bool open_ = false;
};

// Some of them, to go from one to another.
class MadeUpCards : public juce::AudioIODeviceType {
 public:
  MadeUpCards() : AudioIODeviceType("Made up") {}
  void scanForDevices() override {
    names_.clear();
    for (const char *each : {"One card", "Another card", "Jack card"})
      if (!MadeUpCard::isGone(each)) names_.add(each);
  }
  juce::StringArray getDeviceNames(bool) const override { return names_; }
  void tell() {  // as a Mac does when a card comes or goes
    scanForDevices();
    callDeviceChangeListeners();
  }
  int getDefaultDeviceIndex(bool) const override { return 0; }
  int getIndexOfDevice(juce::AudioIODevice *device, bool) const override {
    return device == nullptr ? -1 : getDeviceNames(false).indexOf(device->getName());
  }
  bool hasSeparateInputsAndOutputs() const override { return true; }
  juce::AudioIODevice *createDevice(const juce::String &out, const juce::String &in) override {
    return names_.contains(out.isNotEmpty() ? out : in) ? new MadeUpCard(out, in) : nullptr;
  }

 private:
  juce::StringArray names_;
};

}  // namespace player
