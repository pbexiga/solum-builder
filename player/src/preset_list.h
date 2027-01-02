// The presets as a list under the name of the one that's playing (D-1031).
#pragma once
#include "session.h"
#include "sheets.h"
#include "shelf_list.h"

namespace player {

inline constexpr const char *kNoPresets = "No presets yet. Save puts what's playing here.";

// What's asked for beside the library's own.
class PresetDesk : public LibraryDesk {
 public:
  virtual const Session &session() const = 0;
  virtual void openPreset(const juce::File &file) = 0;
  // a preset is opened; anything else goes in the chain
  virtual void use(const juce::File &file) = 0;
  virtual void use(Kind builtIn) = 0;  // in the chain
  virtual bool hasReverb() const = 0;  // the chain, already
  virtual void newPreset() = 0;
  virtual void saveAs() = 0;
  virtual void openFile() = 0;
  virtual void openLibrary() = 0;
};

// Under the preset's name. It lies over everything, so a click anywhere else closes it; so does
// Esc.
class PresetList : public juce::Component {
 public:
  explicit PresetList(PresetDesk &desk);
  void open(bool open);
  bool isOpen() const { return isVisible(); }
  void refresh();
  juce::Rectangle<int> box() const { return sheet_; }
  void resized() override;
  void paint(juce::Graphics &g) override;
  void mouseDown(const juce::MouseEvent &) override { open(false); }
  bool keyPressed(const juce::KeyPress &key) override;

 private:
  PresetDesk &desk_;
  Line find_{"Find a preset", "Find a preset"};
  Rows rows_;
  juce::TextButton new_{"New"}, saveAs_{"Save as..."}, file_{"Open file..."},
      library_{"Library..."};
  juce::Rectangle<int> sheet_;
};

}  // namespace player
