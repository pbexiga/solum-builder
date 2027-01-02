#pragma once
#include <juce_audio_utils/juce_audio_utils.h>

#include <array>
#include <map>
#include <memory>

#include "add_block.h"
#include "advanced.h"
#include "boxes.h"
#include "cards.h"
#include "computer.h"
#include "chain_bar.h"
#include "delay.h"
#include "desk.h"
#include "glass.h"
#include "howls.h"
#include "keys.h"
#include "global_eq.h"
#include "panel.h"
#include "passing.h"
#include "presets.h"
#include "sound.h"
#include "sound_card.h"
#include "theme.h"
#include "tuner.h"
#include "views.h"

namespace player {

inline constexpr int kWide = 1280, kHigh = 780, kLeastWide = 1100, kLeastHigh = 670;

// The line along the bottom: what the chain costs, how long it takes, the sound card, and how busy
// the whole computer is.
class Status : public juce::SettableTooltipClient, public juce::Component {
 public:
  explicit Status(Sound &sound);
  // `delay`: seconds; under 0: not known. `breakUps`: those the sound card has counted itself.
  void show(CardSays card, double delay, int breakUps, Computer::Use computer);
  juce::String warning() const;  // that the load is near or past what there is, or nothing
  int breakUps() const;
  const juce::String &card() const { return card_.words; }
  // How many cores work the sound out, "2 cores"; nothing while no sound card plays.
  juce::String cores() const;
  bool refused() const;  // it may not have the others it's allowed
  void paint(juce::Graphics &g) override;
  void mouseUp(const juce::MouseEvent &) override;
  juce::String getTooltip() override;
  void resized() override;
  std::function<void()> askedDelay;  // where it comes from

 private:
  // "Delay" and its figure: a button.
  class Delay : public juce::Button {
   public:
    Delay() : Button("Delay") {}
    void paintButton(juce::Graphics &g, bool over, bool down) override;
    double seconds = -1;  // under 0: not known
  };

  Sound &sound_;
  Delay delayed_;
  CardSays card_{false, {}};
  int cards_ = 0, before_ = 0;  // the card's count, now and when counting began
  Computer::Use computer_;
};

// All the window shows. It's drawn at 1280 by 780: everything grows and shrinks with the window by
// the smaller of the two, and what's left over goes to the chain, the scope and the spectrum, or
// down to the pedal. Without `cards` there's no sound: for pictures of it, and the tests.
class Main : public juce::Component,
             public Lit,
             public juce::FileDragAndDropTarget,
             private Desk,
             private juce::Timer,
             private juce::ComponentListener,
             private juce::ChangeListener {
 public:
  // `library`: the folder of the person's library.
  Main(juce::PropertiesFile &settings, Sound &sound, juce::AudioDeviceManager *cards,
       const juce::File &library);
  ~Main() override;

  // asks first, when something isn't saved
  void leave(std::function<void()> then) { presets_.leave(std::move(then)); }
  void lookAgain() {
    held_ = {};
    presets_.lookAgain();
  }  // the window is in front again

  void wear(std::unique_ptr<Theme> theme);  // the whole window looks like that from now on

  Light light() const override;
  void resized() override;
  void paint(juce::Graphics &g) override;
  bool keyPressed(const juce::KeyPress &key) override;
  bool keyStateChanged(bool down) override;
  void mouseDown(const juce::MouseEvent &) override;  // on any part under the top bar too
  void refresh();  // every part shows the rig as it is

  bool isInterestedInFileDrag(const juce::StringArray &files) override;
  void fileDragEnter(const juce::StringArray &files, int x, int y) override {
    fileDragMove(files, x, y);
  }
  void fileDragMove(const juce::StringArray &files, int x, int y) override;
  void fileDragExit(const juce::StringArray &) override { aim({}, {}); }
  void filesDropped(const juce::StringArray &files, int x, int y) override;

  const Status &status() const { return status_; }
  const Meters &meters() const { return meters_; }
  const OutMeter &out() const { return volume_.out(); }
  const Views &views() const { return views_; }
  const GlobalEq &globalEq() const { return globalEq_; }
  const Tuner &tuner() const { return tuner_; }
  int pointedOut() const { return chain_.pointedOut(); }

  // How a menu is shown, a file asked for and a preset timed: the system's way, but for the tests.
  std::function<void(juce::PopupMenu, juce::Component &)> popped;
  std::function<void(const Wanted &, std::function<void(const juce::Array<juce::File> &)>)> chosen;
  std::function<double(const Package &)> timed;
  // Whether that input would hear that output, as the system says.
  std::function<bool(const juce::String &, const juce::String &)> howls = player::howls;

 private:
  // The part under the scale, in the drawing's own measures.
  struct Drawn : juce::Component {
    explicit Drawn(Main &its) : of(its) {}
    void resized() override { of.place(); }
    void paint(juce::Graphics &g) override { of.draw(g); }
    void paintOverChildren(juce::Graphics &g) override;
    Main &of;
  };

  bool empty() const { return rig().blocks().empty() && shown_ == kNothing; }  // only what to add
  void place();
  void draw(juce::Graphics &g);
  void drawTab(juce::Graphics &g);  // round the button of what hangs from the top bar
  Theme::Scene scene() const;
  void drawUnder(juce::Graphics &g);  // what the boxes stand in, and their sides
  // the boxes that aren't moving, as they're seen
  std::vector<std::pair<const juce::Component *, juce::Rectangle<float>>> standing() const;
  void lookAtLevels(double passed);
  void showLive();
  juce::Path shapeInUse() const;
  // from how it was to how it is
  void flow(const Theme::Scene &before, std::vector<juce::Point<float>> from,
            std::vector<Flowing::Picture> pictures, std::array<bool, 4> seen);
  void flowed();  // a step further
  void drained();
  std::vector<Draining::Each> switched();  // since the last refresh, each box as it was
  float lineOf(const Draining::Each &its) const;  // where its colour ends, in the window
  void settled();
  Flowing::Picture bared(juce::Component &box);  // photographed without its ground
  juce::Component *button() const;  // what the window that hangs from the top bar hangs from
  void stand();  // the boxes, the one in use higher
  void moved();  // that one, or the cards, a step further
  // what's under the chain as it's now, without what marks the one in use; `views`: as one with the
  // scope and the spectrum
  Passing::Cards cards(bool views);
  Passing::Cards leaving(bool &views);  // those that are to slide out, if they are
  void drop();  // what hangs from the top bar, when it has come or gone
  void timerCallback() override;
  void remember();
  void componentVisibilityChanged(juce::Component &) override { cover(); }
  void cover();  // what's behind the window that's in front, if one is
  void drawBehind(juce::Graphics &g);
  bool isOpen(const juce::Component &over) const {
    return &over == &adding_ ? adding_.isOpen() : over.isVisible();
  }
  // the window that's open
  const juce::Component *over() {
    for (const juce::Component *each : overs())
      if (isOpen(*each)) return each;
    return nullptr;
  }
  std::array<juce::Component *, 6> overs() {
    return {&adding_, &delay_, &globalEq_, &tuner_, &presets_.list, &presets_.sheets};
  }
  void openSoundCard();
  void closeSoundCard();
  void light(juce::TextButton &button, bool open);  // while what hangs from it is open
  void openAdvanced();
  void openAbout();
  void does(const Key &key);
  void walk(int way);  // the block before or after the one chosen
  void lookAtLoad();  // says so when it was too much, and when it no longer is
  void sayTooMuch();
  void guard();  // mutes a microphone that would hear the speakers, until the person says so
  void sayHowls();
  void showStatus();
  void showMark();
  void hush();  // or not: the chain, as it's wanted
  void put(Kind kind, const juce::File &file, size_t place);
  ChainBar::Aim aimAt(const juce::File &file, juce::Point<int> at) const;
  void aim(const ChainBar::Aim &at, const juce::File &file);
  mutable juce::File aimed_;  // the pedal's file held over the window, and its types
  mutable juce::StringArray aimedTypes_;

  // Desk
  const Rig &rig() const override { return sound_.rig; }
  void turn(int id, size_t control, double place) override;
  void change(const std::function<void(Rig &)> &how) override;
  void attempt(const std::function<void(Rig &)> &how) override;
  void switchOver(int id) override;
  int open() const override { return open_; }
  int marked() const override { return letGo_ ? kNothing : open_; }
  void open(int id) override;
  bool bare() const override { return bare_; }
  float inUse(int id) const override { return plain_ ? 0 : passing_.inUse(id); }
  void pointOut(int id) override;
  void add(Kind kind) override;
  void replace(int id) override;
  void menu(int id, juce::Component &at) override;
  bool expanded() const override;
  void expand(bool on) override;
  void changeListenerCallback(juce::ChangeBroadcaster *) override;  // the EQ has its size
  void grown();
  void toggleAdd() override;
  bool adding() const override { return adding_.isOpen(); }
  double wouldTake(const Package &preset) override;
  void setGlobal(bool on) override { presets_.setGlobal(on); }
  void setMute(bool on) override;
  bool muted() const override { return mute_ || tooMuch_ || starting_ || howls_ || tuner_.mutes(); }
  void pop(juce::PopupMenu menu, juce::Component &at) override;
  void chooseFiles(const Wanted &wanted,
                   std::function<void(const juce::Array<juce::File> &)> chosen) override;

  juce::PropertiesFile &settings_;
  Sound &sound_;
  std::unique_ptr<Cards> cards_;  // none: no sound
  std::unique_ptr<Theme> theme_;
  juce::KeyPress held_;  // the key that's down, if it did something
  bool letGo_ = false;  // nothing is chosen
  int open_ = kNothing;
  int shown_ = kNothing;  // in the panel: the last pedal, built-in block or guitar opened
  juce::String muted_, mark_;
  // the very first time: silent until the person has seen to the sound card
  bool starting_ = false;
  bool mute_ = false, dirty_ = false;  // `dirty_`: the mark says something may be lost
  bool expanded_ = false;  // an EQ, whenever it's the block chosen
  bool howls_ = false;  // muted for that
  juce::String pair_;  // the input and the output that were last looked at
  bool tooMuch_ = false;  // the player has stopped the sound itself
  int ticks_ = 0, beats_ = 0;
  // when the timer last was, ms; and how long it is since the meters were looked at, in seconds
  double looked_ = 0, metersWait_ = 0;
  Meters meters_;
  Computer computer_;
  Computer::Use use_;
  std::map<juce::String, double> takes_;  // what presets were found to take
  juce::Component::SafePointer<Sheet> tooMuchSaid_, howlsSaid_;
  juce::Component::SafePointer<Advanced> advancedOpen_;
  juce::Component::SafePointer<SoundCard> soundCardOpen_;
  Presets presets_;

  Drawn all_{*this};
  struct Parts : juce::Component {
    explicit Parts(Main &its) : of(its) { setInterceptsMouseClicks(false, true); }
    void paint(juce::Graphics &g) override { of.drawUnder(g); }
    void paintOverChildren(juce::Graphics &g) override;
    void childBoundsChanged(juce::Component *its) override;
    Main &of;
  } parts_{*this};  // everything under the top bar
  // The ground under the EQ while it grows over the views, where a box is seen through.
  struct Under : juce::Component {
    explicit Under(Main &its) : of(its) {
      setInterceptsMouseClicks(false, false);
      setAccessible(false);
    }
    void paint(juce::Graphics &g) override;
    Main &of;
  } under_{*this};
  Glass glass_{[this](juce::Graphics &g) { drawBehind(g); }};
  juce::TextButton name_, save_{"Save"}, tune_{"Tuner"}, card_{"Sound card"}, advanced_{"Advanced"};
  ChainBar chain_{*this};
  Panel panel_{*this};
  Box amp_{*this, Kind::amp}, cab_{*this, Kind::cab};
  Views views_;
  LampButton global_{"Global EQ"};
  VolumeBox volume_{*this};
  Status status_;
  Passing passing_{[this] { moved(); }};
  Flowing flowing_{[this] { flowed(); }};
  Draining draining_{[this] { drained(); }};
  std::map<int, bool> lit_;  // the blocks that were heard, as all was last drawn
  Theme::Scene stood_;  // how it was when last all was in its place
  std::vector<juce::Point<float>> outline_;
  bool bare_ = false;
  int marks_ = kNothing;  // the one in use, as last seen
  bool hides_ = false;  // the views slide with the cards
  juce::Range<int> growth_;  // from the narrower of its two widths to the wider
  bool grows_ = false;  // the EQ is on its way to larger or smaller, over the views
  bool plain_ = false, wide_ = false;  // a card is photographed; the EQ has the views' room
  juce::Rectangle<int> panelAt_, ampAt_, cabAt_;  // where they stand when they aren't in use
  Drop drop_;
  Fade fade_;
  juce::Component::SafePointer<juce::Component> hangs_;  // from the top bar, and where
  juce::Rectangle<int> hangsAt_;
  DelayWindow delay_{*this};
  GlobalEq globalEq_;
  Tuner tuner_;
  AddWindow adding_{
      *this,
      [this] {
        chain_.repaint();
        cover();
      },
      [this] { chain_.repaint(chain_.plusBox().expanded(24, 200).getSmallestIntegerContainer()); }};
  std::unique_ptr<juce::FileChooser> chooser_;
  juce::TooltipWindow tips_{this, 600};
};

}  // namespace player
