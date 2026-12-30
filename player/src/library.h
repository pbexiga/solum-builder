// One shelf of the person's library, a folder they can see (D-1031, D-1033): the presets, the pedals,
// the amps or the cabs in it, in groups, with stars. Knows nothing of windows, nor of what plays.
#pragma once
#include <juce_core/juce_core.h>

#include <map>
#include <vector>

#include "shelf.h"
#include "source.h"

namespace player {

class Library {
 public:
  struct Item {
    juce::File file;
    juce::String name, group;  // `group`: the folder it's in; none: at the top
    juce::StringArray types;   // a pedal's
    bool star = false;
  };

  // `root` holds the four of them. This one's folder is made when `first`; otherwise, when it isn't
  // there, it's gone (a disk that isn't plugged in, say) and nothing is tidied.
  Library(const juce::File &root, Shelf shelf, bool first);

  const ShelfIs &is() const { return is_; }
  const juce::File &root() const { return root_; }
  juce::File folder() const { return root_.getChildFile(is_.folder); }
  bool gone() const { return !folder().isDirectory(); }

  // Reads the folder again. A star follows its file by its contents, and is kept for 30 days when
  // that's nowhere to be found.
  void refresh();
  const std::vector<Item> &items() const { return items_; }    // by name
  const juce::StringArray &groups() const { return groups_; }  // by name, empty ones too
  const Item *find(const juce::File &file) const;
  const Item *called(const juce::String &name, const juce::String &group) const;
  bool holds(const juce::File &file) const { return file.isAChildOf(folder()); }
  // Of what's in it: it's known by that when it's moved or renamed. Reads the file the first time,
  // but for a preset's.
  juce::String checksum(const Item &item) const;
  const Item *holding(const Source &source) const;  // the one with the same contents

  // Where a preset of this name in this group is, or would go.
  juce::File placeFor(const juce::String &name, const juce::String &group) const;
  void star(const juce::File &file, bool on);

  // All that follows throws std::runtime_error with a message to show, and reads the folder again.
  // Where it is afterwards, the first three.
  juce::File rename(const juce::File &file, const juce::String &name);
  juce::File moveTo(const juce::File &file, const juce::String &group);
  // A copy, with a name not taken. A pedal, an amp or a cab that's in it already stays the one there is.
  juce::File import(const juce::File &file, const juce::String &group);
  juce::File keep(const Source &source, const juce::String &group);  // not a preset
  void remove(const juce::File &file);                                   // to the trash
  void addGroup(const juce::String &name);
  void renameGroup(const juce::String &old, const juce::String &name);
  void removeGroup(const juce::String &name);  // what's in it goes to the top

 private:
  struct Star {
    juce::String place, checksum;  // from this shelf's folder
    juce::int64 size = 0;          // 0: not known
    juce::int64 gone = 0;          // since when it hasn't been found, in milliseconds
  };
  struct Read {
    juce::Time changed;
    juce::int64 size = 0;
    juce::String name, checksum;  // `checksum` empty: not worked out yet
    juce::StringArray types;
    bool good = true;
  };
  // The four shelves', each star known by its file's ending.
  juce::File starsFile() const { return root_.getChildFile("stars.json"); }
  juce::String placeOf(const juce::File &file) const { return file.getRelativePathFrom(folder()).replaceCharacter('\\', '/'); }
  juce::File folder(const juce::String &group) const { return group.isEmpty() ? folder() : folder().getChildFile(group); }
  Read look(const juce::File &file) const;
  // `file`'s contents at `to`, called `name`.
  void write(const Source &source, const juce::File &to, const juce::String &name) const;
  juce::String notTaken(const juce::String &name, const juce::String &group) const;
  [[noreturn]] void lost() const;
  [[noreturn]] void taken(const Item &by) const;
  juce::File fresh(const juce::String &name, const juce::String &group) const;
  void readStars();
  void writeStars();
  void moved(const juce::File &from, const juce::File &to);

  const juce::File root_;
  const ShelfIs &is_;
  std::vector<Item> items_;
  juce::StringArray groups_;
  std::vector<Star> stars_;
  juce::String written_;  // this shelf's, as stars.json has them
  mutable std::map<juce::String, Read> read_;  // by path, so a file is only opened once
};

}  // namespace player
