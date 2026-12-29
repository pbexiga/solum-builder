#include "library.h"

#include <algorithm>
#include <stdexcept>

#include "preset.h"

namespace player {
namespace {

constexpr juce::int64 kKept = juce::int64{30} * 24 * 3600 * 1000;

[[noreturn]] void refuse(const juce::String &why) { throw std::runtime_error(why.toStdString()); }

// What a file or a folder of this name can be called on any system.
juce::String legal(const juce::String &name) {
  juce::String out = juce::File::createLegalFileName(nameFrom(name)).trim();
  while (out.startsWithChar('.')) out = out.substring(1);  // it would be hidden
  return out.trimCharactersAtEnd(". ").isEmpty() ? juce::String("Preset") : out.trimCharactersAtEnd(". ");
}

}  // namespace

Library::Library(const juce::File &root, bool first) : root_(root) {
  if (first) presets().createDirectory();
  readStars();
  refresh();
}

// ---- what's in it ----

void Library::refresh() {
  if (gone()) {
    items_.clear();
    groups_.clear();
    return;
  }
  std::map<juce::String, Read> read;
  items_.clear();
  groups_.clear();
  for (const juce::File &each : presets().findChildFiles(juce::File::findFilesAndDirectories | juce::File::ignoreHiddenFiles, true)) {
    if (each.isDirectory()) {
      groups_.add(placeOf(each));
      continue;
    }
    if (!each.hasFileExtension(kPresetEnding)) continue;
    const juce::String path = each.getFullPathName();
    Read its{each.getLastModificationTime(), each.getSize(), {}, {}};
    if (const auto old = read_.find(path); old != read_.end() && old->second.changed == its.changed && old->second.size == its.size)
      its = old->second;
    else if (const std::optional<Glance> seen = glance(each)) {
      its.name = seen->name;
      its.checksum = seen->checksum;
    }
    read[path] = its;
    if (its.checksum.isEmpty()) continue;
    const juce::File in = each.getParentDirectory();
    items_.push_back({each, its.name, in == presets() ? juce::String() : placeOf(in), its.checksum, false});
  }
  read_ = std::move(read);
  groups_.sortNatural();
  std::sort(items_.begin(), items_.end(), [](const Item &a, const Item &b) {
    const int by = a.name.compareNatural(b.name);
    return by != 0 ? by < 0 : a.file.getFullPathName() < b.file.getFullPathName();
  });

  const auto starred = [&](const juce::String &place) {
    return std::any_of(stars_.begin(), stars_.end(), [&](const Star &star) { return star.place == place; });
  };
  const juce::int64 now = juce::Time::currentTimeMillis();
  for (Star &star : stars_) {
    auto its = std::find_if(items_.begin(), items_.end(), [&](const Item &each) { return placeOf(each.file) == star.place; });
    if (its == items_.end())
      its = std::find_if(items_.begin(), items_.end(), [&](const Item &each) {
        return each.checksum == star.checksum && !starred(placeOf(each.file));
      });
    if (its == items_.end()) {
      if (star.gone == 0) star.gone = now;
      continue;
    }
    star = {placeOf(its->file), its->checksum, 0};
    its->star = true;
  }
  std::erase_if(stars_, [&](const Star &star) { return star.gone > 0 && now - star.gone > kKept; });
  writeStars();
}

const Library::Item *Library::find(const juce::File &file) const {
  const auto at = std::find_if(items_.begin(), items_.end(), [&](const Item &each) { return each.file == file; });
  return at == items_.end() ? nullptr : &*at;
}

const Library::Item *Library::called(const juce::String &name, const juce::String &group) const {
  const auto at = std::find_if(items_.begin(), items_.end(), [&](const Item &each) {
    return each.group == group && each.name.equalsIgnoreCase(nameFrom(name));
  });
  return at == items_.end() ? nullptr : &*at;
}

juce::File Library::fresh(const juce::String &name, const juce::String &group) const {
  return folder(group).getNonexistentChildFile(legal(name), kPresetEnding, false);
}

juce::File Library::placeFor(const juce::String &name, const juce::String &group) const {
  const Item *there = called(name, group);
  return there != nullptr ? there->file : fresh(name, group);
}

// ---- stars ----

void Library::readStars() {
  written_ = starsFile().loadFileAsString();
  const juce::var all = juce::JSON::parse(written_);
  if (const juce::Array<juce::var> *stars = all.getArray())
    for (const juce::var &each : *stars)
      if (each["file"].toString().isNotEmpty())
        stars_.push_back({each["file"].toString(), each["sha256"].toString(), each["gone"]});
}

void Library::writeStars() {
  juce::Array<juce::var> stars;
  for (const Star &each : stars_) {
    auto *star = new juce::DynamicObject();
    star->setProperty("file", each.place);
    star->setProperty("sha256", each.checksum);
    if (each.gone > 0) star->setProperty("gone", each.gone);
    stars.add(star);
  }
  const juce::String now = juce::JSON::toString(stars);
  if (now == written_ || (stars.isEmpty() && written_.isEmpty())) return;
  if (starsFile().replaceWithText(now)) written_ = now;
}

void Library::star(const juce::File &file, bool on) {
  const juce::String place = placeOf(file);
  std::erase_if(stars_, [&](const Star &star) { return star.place == place; });
  if (const Item *its = find(file); on && its != nullptr) stars_.push_back({place, its->checksum, 0});
  refresh();
}

void Library::moved(const juce::File &from, const juce::File &to) {
  for (Star &star : stars_)
    if (star.place == placeOf(from)) star.place = placeOf(to);
}

// ---- what's done to it ----

juce::File Library::rename(const juce::File &file, const juce::String &name) {
  const Item *its = find(file);
  if (its == nullptr) refuse("That preset is no longer there.");
  if (nameFrom(name).isEmpty()) refuse("A preset needs a name.");
  if (const Item *other = called(name, its->group); other != nullptr && other != its)
    refuse("There's a preset called " + other->name + " there already.");
  const Preset preset = readPreset(file);
  const juce::File to = legal(name) == file.getFileNameWithoutExtension() ? file : fresh(name, its->group);
  writePreset(to, name, preset.holds);
  if (to != file) {
    moved(file, to);
    file.deleteFile();
  }
  refresh();
  return to;
}

juce::File Library::moveTo(const juce::File &file, const juce::String &group) {
  const Item *its = find(file);
  if (its == nullptr) refuse("That preset is no longer there.");
  if (its->group == group) return file;
  if (called(its->name, group) != nullptr) refuse("There's a preset called " + its->name + " there already.");
  const juce::File to = fresh(file.getFileNameWithoutExtension(), group);
  if (!folder(group).createDirectory() || !file.moveFileTo(to)) refuse(its->name + " couldn't be moved.");
  moved(file, to);
  refresh();
  return to;
}

juce::File Library::import(const juce::File &file, const juce::String &group) {
  const Preset preset = readPreset(file);  // refused here when it isn't one
  juce::String name = preset.name;
  for (int k = 2; called(name, group) != nullptr; k++) {
    const juce::String number = " " + juce::String(k);
    name = preset.name.substring(0, kLongestName - number.length()) + number;
  }
  const juce::File to = fresh(name, group);
  if (name != preset.name) writePreset(to, name, preset.holds);
  else if (!folder(group).createDirectory() || !file.copyFileTo(to)) refuse(name + " couldn't be copied into the library.");
  refresh();
  return to;
}

void Library::remove(const juce::File &file) {
  const bool done = file.moveToTrash();
  refresh();
  if (!done) refuse(file.getFileName() + " couldn't be moved to the trash.");
}

void Library::addGroup(const juce::String &name) {
  if (nameFrom(name).isEmpty()) refuse("A group needs a name.");
  const juce::String its = legal(name);
  if (groups_.contains(its, true)) refuse("There's a group called " + its + " already.");
  const bool done = folder(its).createDirectory();
  refresh();
  if (!done) refuse("The group couldn't be made.");
}

void Library::renameGroup(const juce::String &old, const juce::String &name) {
  if (nameFrom(name).isEmpty()) refuse("A group needs a name.");
  const juce::String above = old.contains("/") ? old.upToLastOccurrenceOf("/", true, false) : juce::String();
  const juce::String its = above + legal(name);
  if (its == old) return;
  if (!its.equalsIgnoreCase(old) && groups_.contains(its, true)) refuse("There's a group called " + its + " already.");
  if (!folder(old).moveFileTo(folder(its))) refuse(old + " couldn't be renamed.");
  for (Star &star : stars_)
    if (star.place.startsWith(old + "/")) star.place = its + star.place.substring(old.length());
  refresh();
}

void Library::removeGroup(const juce::String &name) {
  for (const Item &each : std::vector<Item>(items_)) {
    if (each.group != name && !each.group.startsWith(name + "/")) continue;
    const juce::File to = fresh(each.file.getFileNameWithoutExtension(), {});
    if (!each.file.moveFileTo(to)) {
      refresh();
      refuse(each.name + " couldn't be moved out of " + name + ", so the group stays.");
    }
    moved(each.file, to);
  }
  // whatever else the person keeps there isn't ours to throw away
  const bool others = !folder(name).findChildFiles(juce::File::findFiles | juce::File::ignoreHiddenFiles, true).isEmpty();
  const bool done = !others && folder(name).moveToTrash();
  refresh();
  if (others) refuse("The presets of " + name + " were moved out of it. There are other files in its folder, so it stays.");
  if (!done) refuse("The presets of " + name + " were moved out of it, but its folder couldn't be removed.");
}

}  // namespace player
