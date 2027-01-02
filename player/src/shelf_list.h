// What's in the library as lists: a row, rows that scroll, and a shelf with its groups beside it,
// for the Library window and for choosing a block (D-1031, D-1033).
#pragma once
#include <memory>
#include <vector>

#include "library.h"
#include "widgets.h"

namespace player {

// What the lists ask for. A file says which shelf it's on by its ending.
class LibraryDesk {
 public:
  virtual ~LibraryDesk() = default;
  virtual const Library &library(Shelf shelf) const = 0;
  virtual void star(const juce::File &file, bool on) = 0;
  virtual void itemMenu(const juce::File &file, juce::Component &at) = 0;
  virtual void rename(const juce::File &file) = 0;
  virtual void moveTo(const juce::File &file, juce::Component &at) = 0;
  virtual void exportFile(const juce::File &file) = 0;
  virtual void remove(const juce::File &file) = 0;
  virtual void import(Shelf shelf, const juce::String &group) = 0;
  virtual void newGroup(Shelf shelf, std::function<void(const juce::String &)> made) = 0;
  virtual void groupMenu(Shelf shelf, const juce::String &group, juce::Component &at) = 0;
  virtual void showFolder(Shelf shelf) = 0;
};

// One of them: its star, a pedal's icon, its name, a dot when it isn't as it was saved.
class ItemRow : public juce::Button {
 public:
  ItemRow(LibraryDesk &desk, const Library::Item &its, const juce::String &right, bool chosen,
          bool changed = false);
  static int high(Shelf shelf) { return shelf == Shelf::pedals ? 40 : 32; }
  void resized() override { star_.setBounds(12, 0, 28, getHeight()); }
  void paintButton(juce::Graphics &g, bool over, bool down) override;
  void mouseDown(const juce::MouseEvent &e) override;
  void mouseDoubleClick(const juce::MouseEvent &) override {
    if (twice) twice();
  }
  bool keyPressed(const juce::KeyPress &key) override;
  std::function<void()> twice;  // Enter's too
  const Library::Item its;

 private:
  struct Star : juce::Button {
    explicit Star(ItemRow &row);
    void paintButton(juce::Graphics &g, bool over, bool down) override;
    ItemRow &of;
  };
  LibraryDesk &desk_;
  const juce::String right_;
  const bool chosen_, changed_, pedal_;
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
  std::function<void(juce::Button &)> walked;  // one of them was come to by the arrows
  void resized() override;
  bool keyPressed(const juce::KeyPress &key) override;  // up and down

 private:
  struct Heading;
  juce::Component all_;
  std::vector<std::unique_ptr<juce::Component>> rows_, gone_;
  int y_ = 0;
};

bool found(const Library::Item &its, const juce::String &words);
juce::String folderGone(const Library &library);

// A shelf: its groups, and what's in the one chosen.
class ShelfList : public juce::Component {
 public:
  ShelfList(LibraryDesk &desk, bool edits);  // `edits`: groups can be made, renamed and deleted
  // Where the two lists stand, in this.
  void place(juce::Rectangle<int> groups, juce::Rectangle<int> items);
  void show(Shelf shelf);
  void find(const juce::String &words);
  void refresh();  // the library has been read again, or something else about them has changed

  Shelf shelf() const { return shelf_; }
  juce::String group() const { return which_ == Show::group ? group_ : juce::String(); }
  const juce::File &chosen() const { return chosen_; }
  bool choosable() const { return there_; }  // the one chosen is in sight
  void choose(const juce::File &file);
  void reveal();  // scrolls to the one chosen

  std::function<void(const juce::File &)> picked, walked, twice;  // clicked, come to by the arrows
  std::function<bool(const Library::Item &)> changed;  // whether it has a dot
  juce::String empty;  // said when there's nothing on the shelf

  void paint(juce::Graphics &g) override;
  bool keyPressed(const juce::KeyPress &key) override { return items_.keyPressed(key); }

 private:
  struct GroupRow;
  enum class Show { all, favourites, group };
  void show(Show which, const juce::String &group);
  const Library &library() const { return desk_.library(shelf_); }

  LibraryDesk &desk_;
  const bool edits_;
  Shelf shelf_ = Shelf::presets;
  Show which_ = Show::all;
  juce::String group_, sought_;
  juce::File chosen_;
  bool there_ = false;
  Rows groups_, items_;
};

}  // namespace player
