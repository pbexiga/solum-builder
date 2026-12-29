#pragma once
#include <juce_audio_utils/juce_audio_utils.h>

#include <memory>
#include <vector>

#include "amp.h"
#include "cab.h"
#include "chain.h"
#include "load.h"
#include "pedal.h"

namespace player {

// The chain at the sound card.
class Sound : public juce::AudioIODeviceCallback {
 public:
  void audioDeviceIOCallbackWithContext(const float *const *in, int ins, float *const *out,
                                        int outs, int n,
                                        const juce::AudioIODeviceCallbackContext &) override;
  void audioDeviceAboutToStart(juce::AudioIODevice *device) override;
  void audioDeviceStopped() override { cardRate = 0; }

  Chain chain;
  Load load;
  std::atomic<double> cardRate{0};  // 0: no sound card. It plays only at kRate

 private:
  std::vector<float> guitar_;
};

// Everything the player shows: the pedal and its knobs, the amp, the cab, the levels, how it's
// doing. Loads files on the message thread and hands the chain its blocks.
class Main : public juce::Component, private juce::Timer {
 public:
  explicit Main(juce::PropertiesFile &settings);
  ~Main() override;

  void resized() override;

 private:
  // A slider under its name.
  struct Dial {
    juce::Label name;
    juce::Slider slider;
  };
  // A list under its name: a drawn switch.
  struct Choice {
    juce::Label name;
    juce::ComboBox box;
  };

  void timerCallback() override;
  void addDial(Dial &dial, const juce::String &name);
  void addBlock(juce::TextButton &open, juce::Label &name, const char *key, const char *pattern,
                void (Main::*load)(const juce::File &));
  void choose(const char *key, const char *pattern, void (Main::*load)(const juce::File &));
  // Loads and remembers the file, or says why not and keeps what was playing.
  void open(const char *key, const juce::File &file, void (Main::*load)(const juce::File &));
  void openPedal(const juce::File &file);
  void openAmp(const juce::File &file);
  void openCab(const juce::File &file);
  // The guitar this pedal had the last time: buffered when it's new.
  Guitar rememberedGuitar(const PedalFile &file) const;
  void rememberGuitar();
  void changeGuitar(Guitar wanted);  // another pickup or pot
  void changeMode();                  // to what the Light switch says
  void addControls();                 // the pedal's knobs and switches
  // Makes the pedal again, its knobs and switches where they are now, or says why not.
  bool remake(Guitar guitar, Mode mode, const char *failed);
  void showGuitar();
  void playBlocks();
  void openSoundCard();
  juce::String cardText() const;
  int controlRows() const;
  void fit();  // the window's size to the pedal's knobs and switches

  juce::PropertiesFile &settings_;
  Sound sound_;
  juce::AudioDeviceManager cards_;
  PedalFile drawn_;  // the pedal's file, its controls where they are now
  Guitar guitar_;
  Mode mode_ = Mode::normal;
  std::shared_ptr<Pedal> pedal_;
  std::shared_ptr<Amp> amp_ = std::make_shared<Amp>();
  std::shared_ptr<Cab> cab_;
  std::unique_ptr<juce::FileChooser> chooser_;

  juce::TextButton openPedal_{"Pedal..."}, openAmp_{"Amp..."}, openCab_{"Cab..."};
  juce::Label pedalName_, ampName_, cabName_;
  juce::ToggleButton light_{"Light"}, ampOn_{"On"}, cabOn_{"On"};
  juce::TextButton openGuitar_{"Guitar..."};  // shows and hides the row of these five
  Dial guitarVolume_;
  juce::ComboBox pickup_, pot_;
  juce::Label pickupName_, potName_, guitarHelp_;
  std::vector<std::unique_ptr<Dial>> knobs_;
  std::vector<std::unique_ptr<Choice>> switches_;
  Dial input_, volume_, interface_;
  juce::Label interfaceHelp_, card_, load_, muted_;
  juce::TextButton openCard_{"Sound card..."}, loadAgain_{"Measure again"};
};

}  // namespace player
