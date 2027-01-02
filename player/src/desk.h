#pragma once
#include <juce_gui_basics/juce_gui_basics.h>

#include <functional>

#include "rig.h"

namespace player {

inline constexpr int kNothing = 0, kGuitar = -1;  // what can be open, beside a block's id

// What the parts of the window ask of the whole. A part shows the rig as it is when it's told to
// (`refresh`), and changes it only through here.
class Desk {
 public:
  virtual ~Desk() = default;
  virtual const Rig &rig() const = 0;
  // A knob or a switch: heard at once.
  virtual void turn(int id, size_t control, double place) = 0;
  // Anything else: `how`, then every part shows what became of it; or why it couldn't be.
  virtual void change(const std::function<void(Rig &)> &how) = 0;
  // its footswitch: bypassed, or on again; nothing for what can't be played
  virtual void switchOver(int id) = 0;
  // The same as `change`, but what's wrong is thrown.
  virtual void attempt(const std::function<void(Rig &)> &how) = 0;
  // the block chosen last, which the views follow: its id, kGuitar or kNothing
  virtual int open() const = 0;
  virtual int marked() const = 0;  // the same, or kNothing when it was let go
  virtual void open(int id) = 0;
  virtual bool bare() const = 0;  // a box is photographed without its ground
  // whether it's the one chosen, 0 to 1 on the way from one to another
  virtual float inUse(int id) const = 0;
  // A card's block or the guitar, clicked beside its chain: shown there for a moment, unless it's
  // the one chosen. It isn't chosen by it, unless nothing is.
  virtual void pointOut(int id) = 0;
  // A new block where its kind nearly always belongs, or, when the chain has its one amp or cab,
  // another in its place. Asks which; for a built-in one, whichever it is, all of those.
  virtual void add(Kind kind) = 0;
  virtual void replace(int id) = 0;
  virtual void menu(int id, juce::Component &at) = 0;  // what else can be done with a block
  virtual bool expanded() const = 0;  // the EQ on the large card has the views' room too
  virtual void expand(bool on) = 0;
  virtual void toggleAdd() = 0;  // the window to add a block
  virtual bool adding() const = 0;

  // The share of a buffer's time a preset would take here at its busiest; 0 when that isn't known.
  virtual double wouldTake(const Package &preset) = 0;

  virtual void setGlobal(bool on) = 0;  // the global amp and cab, or the preset's own
  virtual void setMute(bool on) = 0;
  virtual bool muted() const = 0;

  // A menu by `at`, and a file asked for: `folder`, the key its folder is remembered by.
  virtual void pop(juce::PopupMenu menu, juce::Component &at) = 0;
  struct Wanted {
    juce::String title, pattern, folder;
    juce::File first;  // the folder, or to save the file, to begin with; none: the last one's
    bool save = false, many = false;
  };
  // one or more
  virtual void chooseFiles(const Wanted &wanted,
                           std::function<void(const juce::Array<juce::File> &)> chosen) = 0;
  void choose(const Wanted &wanted, std::function<void(const juce::File &)> chosen) {
    chooseFiles(wanted, [chosen = std::move(chosen)](const juce::Array<juce::File> &files) {
      chosen(files[0]);
    });
  }
};

// What's always the same for a block, and another's is not: by its name, and how many of that name
// come before it.
inline juce::uint64 ownMark(const Rig &rig, const Entry &block) {
  juce::uint64 before = 0;
  for (const Entry &each : rig.blocks()) {
    if (each.id == block.id) break;
    if (each.name == block.name) before++;
  }
  return static_cast<juce::uint64>(block.name.hashCode64()) + before * 0x9e3779b97f4a7c15u;
}

}  // namespace player
