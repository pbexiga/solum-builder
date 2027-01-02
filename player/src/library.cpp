#include "library.h"

#include <algorithm>
#include <stdexcept>

#include "pedal_file.h"
#include "preset.h"

namespace player {
namespace {

constexpr juce::int64 kKept = juce::int64{30} * 24 * 3600 * 1000;

[[noreturn]] void refuse(const juce::String &why) { throw std::runtime_error(why.toStdString()); }

// What a file or a folder of this name can be called on any system.
juce::String legal(const juce::String &name) {
  juce::String out = legalName(name).substring(0, 120).trim();
  while (out.startsWithChar('.')) out = out.substring(1);  // it would be hidden
  return out.trimCharactersAtEnd(". ").isEmpty() ? juce::String("Unnamed")
                                                 : out.trimCharactersAtEnd(". ");
}

juce::String numbered(const juce::String &name, int k, Shelf shelf) {
  const juce::String number = " " + juce::String(k);
  if (shelf == Shelf::presets) return name.substring(0, kLongestName - number.length()) + number;
  // a pedal's brackets say which circuit it is, and stay last
  const int bracket = shelf == Shelf::pedals ? name.indexOf(" (") : -1;
  return bracket > 0 ? name.substring(0, bracket) + number + name.substring(bracket)
                     : name + number;
}

}  // namespace

Library::Library(const juce::File &root, Shelf shelf, bool first) : root_(root), is_(about(shelf)) {
  if (first) folder().createDirectory();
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
  for (const juce::File &each : folder().findChildFiles(
           juce::File::findFilesAndDirectories | juce::File::ignoreHiddenFiles, true)) {
    if (each.isDirectory()) {
      groups_.add(placeOf(each));
      continue;
    }
    if (!each.hasFileExtension(is_.ending)) continue;
    const juce::String path = each.getFullPathName();
    const auto old = read_.find(path);
    const bool same = old != read_.end() && old->second.changed == each.getLastModificationTime() &&
                      old->second.size == each.getSize();
    const Read its = read[path] = same ? old->second : look(each);
    if (!its.good) continue;
    const juce::File in = each.getParentDirectory();
    items_.push_back(
        {each, its.name, in == folder() ? juce::String() : placeOf(in), its.types, false});
  }
  read_ = std::move(read);
  groups_.sortNatural();
  std::sort(items_.begin(), items_.end(), [](const Item &a, const Item &b) {
    const int by = a.name.compareNatural(b.name);
    return by != 0 ? by < 0 : a.file.getFullPathName() < b.file.getFullPathName();
  });

  const auto starred = [&](const juce::String &place) {
    return std::any_of(stars_.begin(), stars_.end(),
                       [&](const Star &star) { return star.place == place; });
  };
  const juce::int64 now = juce::Time::currentTimeMillis();
  for (Star &star : stars_) {
    auto its = std::find_if(items_.begin(), items_.end(),
                            [&](const Item &each) { return placeOf(each.file) == star.place; });
    if (its == items_.end())
      its = std::find_if(items_.begin(), items_.end(), [&](const Item &each) {
        return !starred(placeOf(each.file)) &&
               (star.size == 0 || read_[each.file.getFullPathName()].size == star.size) &&
               checksum(each) == star.checksum;
      });
    if (its == items_.end()) {
      if (star.gone == 0) star.gone = now;
      continue;
    }
    star = {placeOf(its->file), checksum(*its), read_[its->file.getFullPathName()].size, 0};
    its->star = true;
  }
  std::erase_if(stars_, [&](const Star &star) { return star.gone > 0 && now - star.gone > kKept; });
  writeStars();
}

// A pedal that can't be read is listed too, by its file's name: choosing it says why.
Library::Read Library::look(const juce::File &file) const {
  Read out;
  out.changed = file.getLastModificationTime();
  out.size = file.getSize();
  out.name = file.getFileNameWithoutExtension();
  if (is_.shelf == Shelf::presets) {
    const std::optional<Glance> seen = glance(file);
    out.good = seen.has_value();
    if (seen) {
      out.name = seen->name;
      out.checksum = seen->checksum;
    }
  } else if (is_.shelf == Shelf::pedals) {
    try {
      const PedalFile pedal = readPedal(file.loadFileAsString());
      if (pedal.name.trim().isNotEmpty()) out.name = pedal.name;
      out.types = pedal.types;
    } catch (const std::runtime_error &) {
    }
  }
  return out;
}

juce::String Library::checksum(const Item &item) const {
  Read &its = read_[item.file.getFullPathName()];
  if (its.checksum.isEmpty()) try {
      its.checksum = readSource(item.file).checksum;
    } catch (const std::runtime_error &) {  // gone meanwhile
    }
  return its.checksum;
}

const Library::Item *Library::holding(const Source &source) const {
  const auto at = std::find_if(items_.begin(), items_.end(), [&](const Item &each) {
    return read_[each.file.getFullPathName()].size == source.size &&
           checksum(each) == source.checksum;
  });
  return at == items_.end() ? nullptr : &*at;
}

const Library::Item *Library::find(const juce::File &file) const {
  const auto at = std::find_if(items_.begin(), items_.end(),
                               [&](const Item &each) { return each.file == file; });
  return at == items_.end() ? nullptr : &*at;
}

const Library::Item *Library::called(const juce::String &name, const juce::String &group) const {
  const juce::String its = is_.shelf == Shelf::presets ? nameFrom(name) : name.trim();
  const auto at = std::find_if(items_.begin(), items_.end(), [&](const Item &each) {
    return each.group == group && each.name.equalsIgnoreCase(its);
  });
  return at == items_.end() ? nullptr : &*at;
}

juce::File Library::fresh(const juce::String &name, const juce::String &group) const {
  return folder(group).getNonexistentChildFile(legal(name), is_.ending, false);
}

juce::File Library::placeFor(const juce::String &name, const juce::String &group) const {
  const Item *there = called(name, group);
  return there != nullptr ? there->file : fresh(name, group);
}

// ---- stars ----

void Library::readStars() {
  const juce::var all = juce::JSON::parse(starsFile());
  if (const juce::Array<juce::var> *stars = all.getArray())
    for (const juce::var &each : *stars)
      if (each["file"].toString().endsWithIgnoreCase(is_.ending))
        stars_.push_back(
            {each["file"].toString(), each["sha256"].toString(), each["size"], each["gone"]});
}

void Library::writeStars() {
  juce::Array<juce::var> stars;
  for (const Star &each : stars_) {
    auto *star = new juce::DynamicObject();
    star->setProperty("file", each.place);
    star->setProperty("sha256", each.checksum);
    if (each.size > 0) star->setProperty("size", each.size);
    if (each.gone > 0) star->setProperty("gone", each.gone);
    stars.add(star);
  }
  const juce::String now = juce::JSON::toString(stars);
  if (now == written_ || (stars.isEmpty() && written_.isEmpty())) return;
  const juce::var before = juce::JSON::parse(starsFile());  // the other shelves' stay
  if (const juce::Array<juce::var> *others = before.getArray())
    for (const juce::var &each : *others)
      if (!each["file"].toString().endsWithIgnoreCase(is_.ending)) stars.add(each);
  if (starsFile().replaceWithText(juce::JSON::toString(stars))) written_ = now;
}

void Library::star(const juce::File &file, bool on) {
  const juce::String place = placeOf(file);
  std::erase_if(stars_, [&](const Star &star) { return star.place == place; });
  if (const Item *its = find(file); on && its != nullptr)
    stars_.push_back({place, checksum(*its), file.getSize(), 0});
  refresh();
}

void Library::moved(const juce::File &from, const juce::File &to) {
  for (Star &star : stars_)
    if (star.place == placeOf(from)) star.place = placeOf(to);
}

// ---- what's done to it ----

void Library::lost() const { refuse(juce::String("That ") + is_.one + " is no longer there."); }
void Library::taken(const Item &by) const {
  refuse(juce::String("There's ") + is_.a + " called " + by.name + " there already.");
}

// An amp's and a cab's name is its file's.
void Library::write(const Source &source, const juce::File &to, const juce::String &name) const {
  if (!to.getParentDirectory().createDirectory()) refuse(name + " couldn't be put in the library.");
  bool done;
  if (is_.shelf == Shelf::pedals && name != readPedal(source.data->toString()).name) {
    const std::string text = renamedPedal(source.data->toString(), name);
    done = to.replaceWithData(text.data(), text.size());
  } else {
    done = to.replaceWithData(source.data->getData(), source.data->getSize());
  }
  if (!done) refuse(name + " couldn't be put in the library.");
}

juce::File Library::rename(const juce::File &file, const juce::String &typed) {
  const Item *its = find(file);
  if (its == nullptr) lost();
  const juce::String name = nameFrom(typed);
  if (name.isEmpty())
    refuse(is_.shelf == Shelf::amps ? "An amp needs a name."
                                    : juce::String("A ") + is_.one + " needs a name.");
  if (const Item *other = called(name, its->group); other != nullptr && other != its) taken(*other);
  const juce::File same = file.getSiblingFile(legal(name) + is_.ending);
  const juce::File to = same == file ? same : fresh(name, its->group);
  if (is_.shelf == Shelf::presets)
    writePreset(to, name, readPreset(file).holds);
  else if (is_.shelf == Shelf::pedals)
    write(readSource(file), to, name);
  else if (!file.moveFileTo(to))
    refuse(its->name + " couldn't be renamed.");
  if (to != file) {
    moved(file, to);
    file.deleteFile();
  }
  refresh();
  return to;
}

juce::File Library::moveTo(const juce::File &file, const juce::String &group) {
  const Item *its = find(file);
  if (its == nullptr) lost();
  if (its->group == group) return file;
  if (const Item *other = called(its->name, group)) taken(*other);
  const juce::File to = fresh(file.getFileNameWithoutExtension(), group);
  if (!folder(group).createDirectory() || !file.moveFileTo(to))
    refuse(its->name + " couldn't be moved.");
  moved(file, to);
  refresh();
  return to;
}

juce::String Library::notTaken(const juce::String &name, const juce::String &group) const {
  juce::String out = name;
  for (int k = 2; called(out, group) != nullptr; k++) out = numbered(name, k, is_.shelf);
  return out;
}

juce::File Library::import(const juce::File &file, const juce::String &group) {
  if (is_.shelf != Shelf::presets) return keep(readSource(file), group);
  const Preset preset = readPreset(file);  // refused here when it isn't one
  const juce::String name = notTaken(preset.name, group);
  const juce::File to = fresh(name, group);
  if (name != preset.name)
    writePreset(to, name, preset.holds);
  else if (!folder(group).createDirectory() || !file.copyFileTo(to))
    refuse(name + " couldn't be copied into the library.");
  refresh();
  return to;
}

juce::File Library::keep(const Source &source, const juce::String &group) {
  if (const Item *there = holding(source)) return there->file;
  const juce::String name = notTaken(
      is_.shelf == Shelf::pedals ? readPedal(source.data->toString()).name : source.name(), group);
  const juce::File to = fresh(name, group);
  write(source, to, name);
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
  const juce::String above =
      old.contains("/") ? old.upToLastOccurrenceOf("/", true, false) : juce::String();
  const juce::String its = above + legal(name);
  if (its == old) return;
  if (!its.equalsIgnoreCase(old) && groups_.contains(its, true))
    refuse("There's a group called " + its + " already.");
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
  const bool others =
      !folder(name)
           .findChildFiles(juce::File::findFiles | juce::File::ignoreHiddenFiles, true)
           .isEmpty();
  const bool done = !others && folder(name).moveToTrash();
  refresh();
  if (others)
    refuse("The " + is_.many() + " of " + name +
           " were moved out of it. There are other files in its folder, so it stays.");
  if (!done)
    refuse("The " + is_.many() + " of " + name +
           " were moved out of it, but its folder couldn't be removed.");
}

}  // namespace player
