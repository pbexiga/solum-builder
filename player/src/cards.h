// The sound card the person chose: opened, missed when it goes, and picked up again when it's back
// (D-1056). No other is ever played in its place: from a computer's own microphone to its own
// speakers, an amp only howls.
#pragma once
#include <juce_audio_devices/juce_audio_devices.h>

#include <memory>

#include "sound.h"

namespace player {

// JUCE's, but for ALSA, whose cards it lists once and never again, and for JACK, which comes first
// on Linux (`jack`).
class CardManager : public juce::AudioDeviceManager {
 public:
  void createAudioDeviceTypes(juce::OwnedArray<juce::AudioIODeviceType> &list) override;
};

// The rate and the buffer it runs at, or what's wrong with it.
struct CardSays {
  bool plays;
  juce::String words;
};

class Cards {
 public:
  Cards(juce::AudioDeviceManager &manager, Sound &sound);
  ~Cards();

  void begin(const juce::XmlElement *chosen);  // as `chosen` gave it; null: the system's own
  void look();   // ten times a second: is it still there, or back?
  void renew();  // before the person chooses: the cards there are now
  std::unique_ptr<juce::XmlElement> chosen() const;  // to remember, there or not
  CardSays says() const;
  // As it's chosen, there or not.
  struct Chosen {
    juce::String type;
    juce::AudioDeviceManager::AudioDeviceSetup its;
  };
  Chosen setup() const;
  juce::String use(const juce::AudioDeviceManager::AudioDeviceSetup &setup);  // the person's choice; what's wrong, or nothing
  juce::String useDriver(const juce::String &type);  // at the same buffer, and 48 kHz
  juce::AudioIODevice *device() const { return manager_.getCurrentAudioDevice(); }
  juce::AudioDeviceManager &manager() { return manager_; }

 private:
  static constexpr int kStill = 15;  // looks without being asked for sound: it's gone
  static constexpr int kEvery = 20, kInputEvery = 5;  // looks from one try to the next

  struct Names {
    juce::String type, in, out;
    bool hears, plays;  // an input was chosen, an output
  };
  std::unique_ptr<Names> wanted() const;  // null: there has never been one
  bool isWanted() const;  // the one that's open
  bool isThere();         // as the system says now; or which isn't: `missing_`
  void open();
  void keepFirst();
  void close();

  juce::AudioDeviceManager &manager_;
  Sound &sound_;
  int asked_ = 0, still_ = 0, waited_ = 0;
  std::unique_ptr<juce::XmlElement> first_;  // the system's own, until the person chooses: that's kept to as well
  juce::String missing_;  // the card that isn't there
  juce::String listed_;  // what the system had when its cards were last listed
};

}  // namespace player
