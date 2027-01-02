// The window to choose a block by ear: a pedal, an amp or a cab, the library's or a file from
// anywhere, or one of the built-in ones, which come from no file. What's clicked plays at once in
// the chain, and Cancel brings back what was there (D-1034).
#pragma once
#include "built_in.h"
#include "desk.h"
#include "sheets.h"
#include "shelf_list.h"

namespace player {

class PickBlock : public Sheet, private juce::Timer {
 public:
  // For block `id`, or with 0 a new one at `place`. With a built-in `kind`, any of those. `kept`:
  // told its id, once it stays.
  PickBlock(Desk &desk, LibraryDesk &library, Kind kind, int id, size_t place,
            std::function<void(int)> kept);
  void refresh() { list_.refresh(); }

  void cancel() override;
  void fit() override {}
  void begin() override;
  void resized() override;
  void paint(juce::Graphics &g) override;
  bool keyPressed(const juce::KeyPress &key) override {
    return (builtIn(kind_) ? builtIns_.keyPressed(key) : list_.keyPressed(key)) ||
           Sheet::keyPressed(key);
  }

 private:
  void hear(const juce::File &file);
  void hear(Kind builtIn);
  void keep();
  void back();  // to what was there
  void show();  // beside the list, what's heard
  void timerCallback() override { hear(walked_); }

  Desk &desk_;
  const Kind kind_;
  const int old_;
  const size_t place_;
  const std::function<void(int)> kept_;
  juce::String title_, foot_, was_;  // `was_`: the old one's checksum, when it can be played
  int id_;  // the one that's heard: 0, none
  juce::File walked_;
  struct Fact {
    juce::String what, is;
  };
  static std::vector<Fact> factsOf(const Entry &its);
  std::vector<Fact> facts_;
  juce::String name_, wrong_;
  ShelfList list_;
  BuiltInList builtIns_;  // instead of it
  Line find_;
  juce::TextButton file_{"From a file..."};
  juce::TextButton latest_;  // when the file is too new
  juce::TextButton *add_ = nullptr, *cancel_ = nullptr;
};

}  // namespace player
