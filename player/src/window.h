#pragma once
#include <juce_audio_utils/juce_audio_utils.h>

#include <memory>

#include "add_block.h"
#include "boxes.h"
#include "chain_bar.h"
#include "desk.h"
#include "panel.h"
#include "presets.h"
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
class Main : public juce::Component, public juce::FileDragAndDropTarget, private Desk, private juce::Timer {
 public:
  // `library`: the folder of the person's presets.
  Main(juce::PropertiesFile &settings, Sound &sound, juce::AudioDeviceManager *cards, const juce::File &library);
  ~Main() override;

  void leave(std::function<void()> then) { presets_.leave(std::move(then)); }  // asks first, when something isn't saved
  void lookAgain() { presets_.lookAgain(); }  // the window is in front again

  void resized() override;
  void paint(juce::Graphics &g) override;
  bool keyPressed(const juce::KeyPress &key) override;
  void refresh();  // every part shows the rig as it is

  bool isInterestedInFileDrag(const juce::StringArray &files) override;
  void fileDragEnter(const juce::StringArray &files, int x, int y) override { fileDragMove(files, x, y); }
  void fileDragMove(const juce::StringArray &files, int x, int y) override;
  void fileDragExit(const juce::StringArray &) override { aim({}, {}); }
  void filesDropped(const juce::StringArray &files, int x, int y) override;

  // How a menu is shown and a file asked for: the system's way, but for the tests.
  std::function<void(juce::PopupMenu, juce::Component &)> popped;
  std::function<void(const Wanted &, std::function<void(const juce::File &)>)> chosen;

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
  void showMark();
  size_t usualPlace(Kind kind) const;
  void put(Kind kind, const juce::File &file, size_t place);
  ChainBar::Aim aimAt(const juce::File &file, juce::Point<int> at) const;
  void aim(const ChainBar::Aim &at, const juce::File &file);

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
  void setGlobal(bool on) override { presets_.setGlobal(on); }
  void setMute(bool on) override;
  bool muted() const override { return mute_; }
  void pop(juce::PopupMenu menu, juce::Component &at) override;
  void choose(const Wanted &wanted, std::function<void(const juce::File &)> chosen) override;

  juce::PropertiesFile &settings_;
  Sound &sound_;
  juce::AudioDeviceManager *const cards_;
  Theme theme_;
  int open_ = kNothing;
  int shown_ = kNothing;  // in the panel: the last pedal, EQ or guitar opened
  juce::String muted_, mark_;
  bool mute_ = false, dirty_ = false;  // `dirty_`: the mark says something may be lost
  int ticks_ = 0;
  Presets presets_;

  Drawn all_{*this};
  juce::TextButton name_, save_{"Save"}, card_{"Sound card"}, advanced_{"Advanced"};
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
