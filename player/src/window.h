#pragma once
#include <juce_audio_utils/juce_audio_utils.h>

#include <memory>

#include "add_block.h"
#include "boxes.h"
#include "chain_bar.h"
#include "desk.h"
#include "panel.h"
#include "sound.h"
#include "sound_card.h"
#include "theme.h"

namespace player {

inline constexpr int kWide = 1280, kHigh = 780, kLeastWide = 1100, kLeastHigh = 670;

// The line along the bottom: what the chain costs, how long it takes, and the sound card.
class Status : public juce::SettableTooltipClient, public juce::Component {
 public:
  explicit Status(Sound &sound) : sound_(sound) {}
  void show(CardSays card, double delay);  // seconds; under 0: not known
  void paint(juce::Graphics &g) override;
  void mouseUp(const juce::MouseEvent &) override { sound_.load.startAgain(); }
  juce::String getTooltip() override;

 private:
  Sound &sound_;
  CardSays card_{false, {}};
  double delay_ = -1;
};

// All the window shows. It's drawn at 1280 by 780: everything grows and shrinks with the window by
// the smaller of the two, and what's left over goes to the chain, the scope and the spectrum, or
// down to the pedal. Without `cards` there's no sound: for pictures of it, and the tests.
class Main : public juce::Component, private Desk, private juce::Timer {
 public:
  Main(juce::PropertiesFile &settings, Sound &sound, juce::AudioDeviceManager *cards);
  ~Main() override;

  void resized() override;
  void paint(juce::Graphics &g) override;
  void refresh();  // every part shows the rig as it is

 private:
  // The part under the scale, in the drawing's own measures.
  struct Drawn : juce::Component {
    explicit Drawn(Main &its) : of(its) {}
    void resized() override { of.place(); }
    void paint(juce::Graphics &g) override { of.draw(g); }
    Main &of;
  };

  bool empty() const { return rig().blocks().empty() && shown_ == kNothing; }  // only what to add
  void place();
  void draw(juce::Graphics &g);
  void timerCallback() override;
  void remember();
  void ask(Kind kind, std::function<void(Rig &, const juce::File &)> how);
  void openSoundCard();
  void showStatus();

  // Desk
  const Rig &rig() const override { return sound_.rig; }
  void turn(int id, size_t control, double place) override;
  void change(const std::function<void(Rig &)> &how) override;
  int open() const override { return open_; }
  void open(int id) override;
  void add(Kind kind) override;
  void replace(int id) override;
  void menu(int id, juce::Component &at) override;
  void toggleAdd() override;
  bool adding() const override { return adding_.isOpen(); }

  juce::PropertiesFile &settings_;
  Sound &sound_;
  juce::AudioDeviceManager *const cards_;
  Theme theme_;
  int open_ = kNothing;
  int shown_ = kNothing;  // in the panel: the last pedal, EQ or guitar opened
  juce::String saved_, muted_;
  int ticks_ = 0;

  Drawn all_{*this};
  juce::TextButton card_{"Sound card"};
  ChainBar chain_{*this};
  Panel panel_{*this};
  Box amp_{*this, Kind::amp}, cab_{*this, Kind::cab};
  VolumeBox volume_{*this};
  Status status_;
  AddWindow adding_{*this, [this] { chain_.repaint(); }};
  juce::Rectangle<float> scope_, spectrum_;
  std::unique_ptr<juce::FileChooser> chooser_;
  juce::TooltipWindow tips_{this, 600};
};

}  // namespace player
