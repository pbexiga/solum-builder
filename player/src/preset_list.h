// The presets as lists: under the preset's name, and in the Library window (D-1031).
#pragma once
#include <memory>
#include <vector>

#include "session.h"
#include "sheets.h"

namespace player {

// What the lists ask for.
class PresetDesk {
 public:
  virtual ~PresetDesk() = default;
  virtual const Library &library() const = 0;
  virtual const Session &session() const = 0;
  virtual void openPreset(const juce::File &file) = 0;
  virtual void star(const juce::File &file, bool on) = 0;
  virtual void presetMenu(const juce::File &file, juce::Component &at) = 0;
  virtual void rename(const juce::File &file) = 0;
  virtual void moveTo(const juce::File &file, juce::Component &at) = 0;
  virtual void exportPreset(const juce::File &file) = 0;
  virtual void remove(const juce::File &file) = 0;
  virtual void import(const juce::String &group) = 0;
  virtual void newGroup(std::function<void(const juce::String &)> made) = 0;
  virtual void groupMenu(const juce::String &group, juce::Component &at) = 0;
  virtual void showFolder() = 0;
  virtual void newPreset() = 0;
  virtual void saveAs() = 0;
  virtual void openFile() = 0;
  virtual void openLibrary() = 0;
};

// A preset in a list: its star, its name, a dot when it isn't as it was saved.
class PresetRow : public juce::Button {
 public:
  PresetRow(PresetDesk &desk, const Library::Item &its, const juce::String &right, bool chosen);
  void resized() override { star_.setBounds(12, 0, 28, getHeight()); }
  void paintButton(juce::Graphics &g, bool over, bool down) override;
  void mouseDown(const juce::MouseEvent &e) override;
  void mouseDoubleClick(const juce::MouseEvent &) override { if (twice) twice(); }
  std::function<void()> twice;
  const Library::Item its;

 private:
  struct Star : juce::Button {
    explicit Star(PresetRow &row);
    void paintButton(juce::Graphics &g, bool over, bool down) override;
    PresetRow &of;
  };
  PresetDesk &desk_;
  const juce::String right_;
  const bool chosen_, changed_;
  Star star_;
};

// Rows that scroll when there are more than there's room for.
class Rows : public juce::Viewport {
 public:
  Rows();
  void clear();
  void add(std::unique_ptr<juce::Component> row, int high);
  void heading(const juce::String &words);
  int high() const { return y_; }
  std::vector<juce::Button *> buttons() const;
  void resized() override;
  bool keyPressed(const juce::KeyPress &key) override;  // up and down

 private:
  struct Heading;
  juce::Component all_;
  std::vector<std::unique_ptr<juce::Component>> rows_, gone_;
  int y_ = 0;
};

// Under the preset's name. It lies over everything, so a click anywhere else closes it; so does Esc.
class PresetList : public juce::Component {
 public:
  explicit PresetList(PresetDesk &desk);
  void open(bool open);
  bool isOpen() const { return isVisible(); }
  void refresh();
  void resized() override;
  void paint(juce::Graphics &g) override;
  void mouseDown(const juce::MouseEvent &) override { open(false); }
  bool keyPressed(const juce::KeyPress &key) override;

 private:
  PresetDesk &desk_;
  Line find_{"Find a preset", "Find a preset"};
  Rows rows_;
  juce::TextButton new_{"New"}, saveAs_{"Save as..."}, file_{"Open file..."}, library_{"Library..."};
  juce::Rectangle<int> sheet_;
};

// Everything that can be done to them, and to their groups.
class LibraryWindow : public Sheet {
 public:
  explicit LibraryWindow(PresetDesk &desk);
  void refresh();
  void fit() override {}
  void begin() override { find_.grabKeyboardFocus(); }
  void resized() override;
  void paint(juce::Graphics &g) override;

 private:
  struct GroupRow;
  enum class Show { all, favourites, group };
  void build();
  void show(Show which, const juce::String &group);
  void choose(const juce::File &file);

  PresetDesk &desk_;
  Show which_ = Show::all;
  juce::String group_;
  juce::File chosen_;
  Line find_{"Find", "Find"};
  std::vector<std::unique_ptr<juce::TextButton>> tabs_;
  Rows groups_, items_;
  juce::TextButton import_{"Import..."}, close_{"Close"}, folder_{"Show folder"}, rename_{"Rename..."},
      move_{"Move to group..."}, export_{"Export..."}, delete_{"Delete"}, open_{"Open"};
};

}  // namespace player
