// The preset that's playing: which it is, and whether something in it isn't saved (D-1031). Knows
// nothing of windows.
#pragma once
#include "library.h"
#include "preset.h"
#include "rig.h"

namespace player {

class Session {
 public:
  enum class Mark { none, changed, neverSaved, elsewhere };  // `elsewhere`: played, but not in the library

  Session(Rig &rig, Library &library) : rig_(rig), library_(library) { settle(); }

  const juce::String &name() const { return name_; }  // empty: a new one
  const juce::File &file() const { return file_; }    // none: never saved
  juce::String group() const;
  bool saveable() const { return file_ != juce::File() && library_.holds(file_); }  // without asking for a name
  Mark mark() const;
  bool changed(const juce::File &file) const { return file == file_ && mark() == Mark::changed; }  // the one that's playing
  bool wouldLose() const;  // something, if another took its place

  // They throw std::runtime_error with a message to show, having changed nothing.
  void clear(Chain::How how);
  // `answered`: some of its files were chosen by hand, which saving would keep.
  void open(const Preset &preset, const juce::File &from, bool answered, Chain::How how);
  void save() { saveTo(file_, name_); }
  void saveAs(const juce::String &name, const juce::String &group);

  void follow();  // after the library was read again: moved, renamed or gone
  void moved(const juce::File &from, const juce::File &to);  // by the player

 private:
  juce::String print() const;  // all that a preset holds, to compare
  void settle() { settled_ = print(); }
  void saveTo(const juce::File &file, const juce::String &name);

  Rig &rig_;
  Library &library_;
  juce::String name_, checksum_, settled_;
  juce::File file_;
};

}  // namespace player
