// The person's presets, in a folder they can see (D-1031): what's in it, in groups, with stars.
// Knows nothing of windows, nor of what plays.
#pragma once
#include <juce_core/juce_core.h>

#include <map>
#include <vector>

namespace player {

class Library {
 public:
  struct Item {
    juce::File file;
    juce::String name, group;  // `group`: the folder it's in; none: at the top
    juce::String checksum;     // of what's in it: it's known by that when it's moved or renamed
    bool star = false;
  };

  // `root` holds Presets, and later the pedals, amps and cabs. It's made when `first`; otherwise,
  // when it isn't there, it's gone (a disk that isn't plugged in, say) and nothing is tidied.
  Library(const juce::File &root, bool first);

  const juce::File &root() const { return root_; }
  juce::File presets() const { return root_.getChildFile("Presets"); }
  bool gone() const { return !presets().isDirectory(); }

  // Reads the folder again. A star follows its preset by its contents, and is kept for 30 days
  // when that's nowhere to be found.
  void refresh();
  const std::vector<Item> &items() const { return items_; }    // by name
  const juce::StringArray &groups() const { return groups_; }  // by name, empty ones too
  const Item *find(const juce::File &file) const;
  const Item *called(const juce::String &name, const juce::String &group) const;
  bool holds(const juce::File &file) const { return file.isAChildOf(presets()); }

  // Where a preset of this name in this group is, or would go.
  juce::File placeFor(const juce::String &name, const juce::String &group) const;
  void star(const juce::File &file, bool on);

  // All that follows throws std::runtime_error with a message to show, and reads the folder again.
  // Where it is afterwards, the first three.
  juce::File rename(const juce::File &file, const juce::String &name);
  juce::File moveTo(const juce::File &file, const juce::String &group);
  juce::File import(const juce::File &file, const juce::String &group);  // a copy, with a name not taken
  void remove(const juce::File &file);                                   // to the trash
  void addGroup(const juce::String &name);
  void renameGroup(const juce::String &old, const juce::String &name);
  void removeGroup(const juce::String &name);  // what's in it goes to the top

 private:
  struct Star {
    juce::String place, checksum;  // from the presets' folder
    juce::int64 gone = 0;          // since when it hasn't been found, in milliseconds
  };
  struct Read {
    juce::Time changed;
    juce::int64 size = 0;
    juce::String name, checksum;  // empty: not a preset
  };
  juce::File starsFile() const { return root_.getChildFile("stars.json"); }
  juce::String placeOf(const juce::File &file) const { return file.getRelativePathFrom(presets()).replaceCharacter('\\', '/'); }
  juce::File folder(const juce::String &group) const { return group.isEmpty() ? presets() : presets().getChildFile(group); }
  juce::File fresh(const juce::String &name, const juce::String &group) const;
  void readStars();
  void writeStars();
  void moved(const juce::File &from, const juce::File &to);

  const juce::File root_;
  std::vector<Item> items_;
  juce::StringArray groups_;
  std::vector<Star> stars_;
  juce::String written_;  // stars.json as it is
  std::map<juce::String, Read> read_;  // by path, so a file is only opened once
};

}  // namespace player
