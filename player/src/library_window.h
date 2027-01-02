// The Library window: the presets, the pedals, the amps, the cabs and the built-in blocks, and
// everything that can be done to them and to their groups (D-1031, D-1033).
#pragma once
#include <memory>
#include <vector>

#include "built_in.h"
#include "preset_list.h"

namespace player {

class LibraryWindow : public Sheet {
 public:
  explicit LibraryWindow(PresetDesk &desk);
  void refresh();
  void choose(const juce::File &file);
  void reveal() { list_.reveal(); }
  void fit() override {}
  void begin() override { find_.grabKeyboardFocus(); }
  void resized() override;
  void paint(juce::Graphics &g) override;
  bool keyPressed(const juce::KeyPress &key) override {
    return (own_ ? builtIns_.keyPressed(key) : list_.keyPressed(key)) || Sheet::keyPressed(key);
  }

 private:
  void show(Shelf shelf);
  void showBuiltIns();
  void showing(bool builtIns);
  void enable();

  PresetDesk &desk_;
  ShelfList list_{desk_, true};
  BuiltInList builtIns_;
  bool own_ = false;  // those are shown, not a shelf
  Slide tab_{*this};  // the line under the open one
  Line find_{"Find", "Find"};
  // the shelves', and the last the built-in ones'
  std::vector<std::unique_ptr<juce::TextButton>> tabs_;
  juce::TextButton import_{"Import..."}, close_{"Close"}, folder_{"Show folder"},
      rename_{"Rename..."}, move_{"Move to group..."}, export_{"Export..."}, delete_{"Delete"},
      open_{"Open"};
};

}  // namespace player
