// The Library window: the presets, the pedals, the amps and the cabs, and everything that can be done
// to them and to their groups (D-1031, D-1033).
#pragma once
#include <memory>
#include <vector>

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
  bool keyPressed(const juce::KeyPress &key) override { return list_.keyPressed(key) || Sheet::keyPressed(key); }

 private:
  void show(Shelf shelf);
  void enable();

  PresetDesk &desk_;
  ShelfList list_{desk_, true};
  Line find_{"Find", "Find"};
  std::vector<std::unique_ptr<juce::TextButton>> tabs_;
  juce::TextButton import_{"Import..."}, close_{"Close"}, folder_{"Show folder"}, rename_{"Rename..."},
      move_{"Move to group..."}, export_{"Export..."}, delete_{"Delete"}, open_{"Open"};
};

}  // namespace player
