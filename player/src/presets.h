// Everything the window does with the library and the presets, and with the global amp and cab
// (D-1030, D-1031, D-1033): opening, saving, choosing a block, asking first, and what's remembered
// on the computer.
#pragma once
#include <array>
#include <memory>

#include "desk.h"
#include "pick_block.h"
#include "preset_list.h"
#include "library_window.h"
#include "session.h"
#include "sheets.h"

namespace player {

class Presets : public PresetDesk {
 public:
  // `folder`: the library's; `own`: where the player keeps what's only its own.
  Presets(Desk &desk, Rig &rig, juce::PropertiesFile &settings, const juce::File &folder,
          const juce::File &own);

  Sheets sheets;
  PresetList list{*this};

  void begin();  // the last preset, or an empty chain
  void lookAgain();  // at the folder: something may have changed it
  void remember();  // the pair, when it has changed; call it now and then
  void leave(std::function<void()> then);  // asks first when something would be lost
  void toggleList();
  void step(int way);  // to the preset before (-1) or after (1) in the list, round from end to end
  void save();
  void setGlobal(bool on);
  void useMenu(juce::PopupMenu &menu);  // what of the global pair to put in the preset
  // which to put in block `id`'s place, or 0: in a new one. Any of the built-in ones when it's one
  void pick(Kind kind, int id);
  // to put it in the library
  void keepMenu(juce::PopupMenu &menu, Kind kind, const Source &source);
  Chain::How how() const;
  void setSeamless(bool on);

  const Library &library(Shelf shelf) const override {
    return shelves_[static_cast<size_t>(shelf)];
  }
  const Session &session() const override { return session_; }
  void openPreset(const juce::File &file) override;
  void use(const juce::File &file) override;
  void use(Kind builtIn) override;
  bool hasReverb() const override { return rig_.first(Kind::reverb) != nullptr; }
  void star(const juce::File &file, bool on) override;
  void itemMenu(const juce::File &file, juce::Component &at) override;
  void rename(const juce::File &file) override;
  void moveTo(const juce::File &file, juce::Component &at) override;
  void exportFile(const juce::File &file) override;
  // the same of a block's own copy
  void exportSource(const Source &source, const juce::String &name, const ShelfIs &is);
  void remove(const juce::File &file) override;
  void import(Shelf shelf, const juce::String &group) override;
  void newGroup(Shelf shelf, std::function<void(const juce::String &)> made) override;
  void groupMenu(Shelf shelf, const juce::String &group, juce::Component &at) override;
  void showFolder(Shelf shelf) override { library(shelf).folder().revealToUser(); }
  void newPreset() override;
  void saveAs() override { saveThen({}); }
  void openFile() override;
  void openLibrary() override;

 private:
  void read(const juce::File &file);
  // asks first when it's too much
  void play(const Preset &preset, const juce::File &from, bool answered);
  void start(const Preset &preset, const juce::File &from, bool answered);
  void saveThen(std::function<void()> then);
  void refresh();  // the lists and the window
  void attempt(const std::function<void()> &how);  // or say why not
  void sendPreset(const juce::File &file);
  Library &shelf(Shelf shelf) { return shelves_[static_cast<size_t>(shelf)]; }
  Library &shelf(const juce::File &file) { return shelf(shelfOf(file).value_or(Shelf::presets)); }
  void doMove(const juce::File &file, const juce::String &group);
  juce::File pairFile() const { return own_.getChildFile("global.solumpreset"); }

  Desk &desk_;
  Rig &rig_;
  juce::PropertiesFile &settings_;
  const juce::File own_;
  std::array<Library, 4> shelves_;
  Library &library_ = shelves_[0];  // the presets
  Session session_;
  juce::Component::SafePointer<LibraryWindow> window_;
  juce::Component::SafePointer<PickBlock> picking_;
  juce::Component::SafePointer<Sheet> asking_;  // whether to save
  juce::String pair_;  // as it was last kept
};

}  // namespace player
