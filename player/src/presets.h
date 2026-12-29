// Everything the window does with presets and with the global amp and cab (D-1030, D-1031): opening,
// saving, asking first, and what's remembered on the computer.
#pragma once
#include <memory>

#include "desk.h"
#include "preset_list.h"
#include "session.h"
#include "sheets.h"

namespace player {

class Presets : public PresetDesk {
 public:
  // `folder`: the library's; `own`: where the player keeps what's only its own.
  Presets(Desk &desk, Rig &rig, juce::PropertiesFile &settings, const juce::File &folder, const juce::File &own);

  Sheets sheets;
  PresetList list{*this};

  void begin();       // the last preset, or an empty chain
  void lookAgain();   // at the folder: something may have changed it
  void remember();    // the pair, when it has changed; call it now and then
  void leave(std::function<void()> then);  // asks first when something would be lost
  void toggleList();
  void save();
  void setGlobal(bool on);
  void useMenu(juce::PopupMenu &menu);  // what of the global pair to put in the preset
  Chain::How how() const;
  void advanced();

  const Library &library() const override { return library_; }
  const Session &session() const override { return session_; }
  void openPreset(const juce::File &file) override;
  void star(const juce::File &file, bool on) override;
  void presetMenu(const juce::File &file, juce::Component &at) override;
  void rename(const juce::File &file) override;
  void moveTo(const juce::File &file, juce::Component &at) override;
  void exportPreset(const juce::File &file) override;
  void remove(const juce::File &file) override;
  void import(const juce::String &group) override;
  void newGroup(std::function<void(const juce::String &)> made) override;
  void groupMenu(const juce::String &group, juce::Component &at) override;
  void showFolder() override { library_.presets().revealToUser(); }
  void newPreset() override;
  void saveAs() override { saveThen({}); }
  void openFile() override;
  void openLibrary() override;

 private:
  void read(const juce::File &file);
  void play(const Preset &preset, const juce::File &from, bool answered);
  void saveThen(std::function<void()> then);
  void refresh();  // the lists and the window
  void attempt(const std::function<void()> &how);  // or say why not
  void doMove(const juce::File &file, const juce::String &group);
  juce::File pairFile() const { return own_.getChildFile("global.solumpreset"); }

  Desk &desk_;
  Rig &rig_;
  juce::PropertiesFile &settings_;
  const juce::File own_;
  Library library_;
  Session session_;
  juce::Component::SafePointer<LibraryWindow> window_;
  juce::Component::SafePointer<Sheet> asking_;  // whether to save
  juce::String pair_;  // as it was last kept
};

}  // namespace player
