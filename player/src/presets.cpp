#include "presets.h"

#include "lost_files.h"
#include "newer.h"

namespace player {
namespace {

const char *const kLast = "preset", *const kGlobal = "global amp and cab",
                  *const kSeamless = "seamless", *const kFolder = "preset folder";

juce::String quoted(const juce::String &name) {
  return name.isEmpty() ? juce::String("the new preset") : name;
}

// The names of the amp and cab files in it.
juce::String namesIn(const Package &holds) {
  juce::StringArray out;
  for (size_t k = 0; k < holds.files.size(); k++)
    if (kindOf(holds, k) != "pedal" && holds.files[k].data != nullptr)
      out.add(holds.files[k].name());
  return out.joinIntoString(" and ");
}

// One shelf, whose folder is made the first time only.
Library opened(juce::PropertiesFile &settings, const juce::File &folder, Shelf shelf) {
  const juce::String made =
      shelf == Shelf::presets ? juce::String("library made") : about(shelf).many() + " made";
  Library out(folder, shelf, settings.getValue(made) != folder.getFullPathName());
  if (!out.gone()) settings.setValue(made, folder.getFullPathName());
  return out;
}

}  // namespace

Presets::Presets(Desk &desk, Rig &rig, juce::PropertiesFile &settings, const juce::File &folder,
                 const juce::File &own)
    : desk_(desk),
      rig_(rig),
      settings_(settings),
      own_(own),
      shelves_{opened(settings, folder, Shelf::presets), opened(settings, folder, Shelf::pedals),
               opened(settings, folder, Shelf::amps), opened(settings, folder, Shelf::cabs)},
      session_(rig, library_) {}

void Presets::begin() {
  if (pairFile().existsAsFile()) try {
      rig_.setPair(readPreset(pairFile()).holds);
    } catch (const std::runtime_error &) {  // it can't be read: there's none
    }
  pair_ = print(rig_.pair());
  if (settings_.getBoolValue(kGlobal)) rig_.setGlobal(true, Chain::How::dip);
  const juce::String last = settings_.getValue(kLast);
  if (rig_.state().state["blocks"].size() == 0) session_.clear(Chain::How::dip);
  if (last.isNotEmpty() && juce::File(last).existsAsFile()) read(juce::File(last));
}

Chain::How Presets::how() const {
  return settings_.getBoolValue(kSeamless) ? Chain::How::seamless : Chain::How::dip;
}

void Presets::setSeamless(bool on) { settings_.setValue(kSeamless, on); }

void Presets::attempt(const std::function<void()> &how) {
  try {
    how();
  } catch (const std::runtime_error &why) {
    sheets.refused("That didn't work", why);
  }
  refresh();
}

void Presets::refresh() {
  settings_.setValue(kLast, session_.file().getFullPathName());
  list.refresh();
  if (window_ != nullptr) window_->refresh();
  if (picking_ != nullptr) picking_->refresh();
  desk_.change([](Rig &) {});  // which shows it all again
}

void Presets::lookAgain() {
  for (Library &each : shelves_) each.refresh();
  session_.follow();
  refresh();
}

void Presets::remember() {
  if (rig_.trying()) return;  // it may not stay
  const Package pair = rig_.pair();
  const juce::String now = print(pair);
  if (now == pair_) return;
  pair_ = now;
  try {
    if (pair.files.empty())
      pairFile().deleteFile();
    else
      writePreset(pairFile(), "Global", pair);
  } catch (const std::runtime_error &why) {
    sheets.refused("The global amp and cab weren't kept", why);
  }
}

// ---- opening ----

void Presets::leave(std::function<void()> then) {
  if (picking_ != nullptr) picking_->cancel();
  if (!session_.wouldLose()) return then();
  // the window's closed twice
  if (asking_ != nullptr && asking_->getParentComponent() != nullptr) return;
  auto sheet = std::make_unique<Sheet>("Save the changes?", 420);
  asking_ = sheet.get();
  sheet->say("Something in " + quoted(session_.name()) + " isn't saved.");
  sheet->answer("Save", true, [this, then] {
    sheets.closeLast();
    if (!session_.saveable()) return saveThen(then);
    try {
      session_.save();
    } catch (const std::runtime_error &why) {
      return sheets.refused("It isn't saved", why);
    }
    refresh();
    then();
  });
  sheet->answer("Don't save", false, [this, then] {
    sheets.closeLast();
    then();
  });
  sheet->answer("Cancel", false, [this] { sheets.closeLast(); });
  sheet->cancelled = [this] { sheets.closeLast(); };
  sheets.show(std::move(sheet));
}

void Presets::openPreset(const juce::File &file) {
  if (file == session_.file() && session_.mark() != Session::Mark::changed) {  // it's playing
    if (window_ != nullptr) sheets.close(window_);
    return;
  }
  leave([this, file] { read(file); });
}

void Presets::read(const juce::File &file) {
  Preset preset;
  std::vector<Lost> lost;
  try {
    preset = readPreset(file);
    lost = findFiles(preset.holds, file.getParentDirectory(), library_.root());
  } catch (const std::runtime_error &why) {
    sheets.refused("It can't be opened", why);
    return refresh();
  }
  if (lost.empty()) return play(preset, file, false);
  auto sheet = std::make_unique<LostFiles>(
      desk_, preset, std::move(lost),
      [this, file](const Preset &answered) { play(answered, file, true); });
  sheet->cancelled = [this] { sheets.closeLast(); };
  sheets.show(std::move(sheet));
}

void Presets::play(const Preset &preset, const juce::File &from, bool answered) {
  double takes = 0;
  try {
    takes = desk_.wouldTake(preset.holds);
  } catch (const std::runtime_error &) {  // it can't be opened, which is said when it's tried
  }
  if (takes < 1) return start(preset, from, answered);
  const auto percent = [](double share) {
    return juce::String(juce::roundToInt(100 * share)) + " %";
  };
  const Preset saver{preset.name, Rig::inSaver(preset.holds)};
  const bool helps = print(saver.holds) != print(preset.holds);
  auto sheet = std::make_unique<Sheet>("This preset won't keep up here", 440);
  sheet->mark(Theme::kWarning);
  sheet->say("It would take " + percent(takes) +
             " of the time there is at worst, and the sound would break up." +
             (helps ? " In CPU saver, about " + percent(desk_.wouldTake(saver.holds)) + "."
                    : juce::String()) +
             " The one you were playing is still on.");
  if (helps)
    sheet->answer("Load in CPU saver", true, [this, saver, from] { start(saver, from, true); });
  sheet->answer("Load anyway", false,
                [this, preset, from, answered] { start(preset, from, answered); });
  sheet->answer("Cancel", !helps, [this] { sheets.closeLast(); });
  sheet->cancelled = [this] { sheets.closeLast(); };
  sheets.show(std::move(sheet));
}

void Presets::start(const Preset &preset, const juce::File &from, bool answered) {
  try {
    session_.open(preset, from, answered, how());
  } catch (const std::runtime_error &why) {
    sheets.refused("It can't be opened", why);
    return refresh();
  }
  while (sheets.any()) sheets.closeLast();
  desk_.open(kNothing);  // its first block
  refresh();
}

// As they're listed under the favourites, which are in there too. None of them playing: the first
// or the last.
void Presets::step(int way) {
  std::vector<juce::File> all;
  const auto add = [&](const juce::String &group) {
    for (const Library::Item &each : library_.items())
      if (each.group == group) all.push_back(each.file);
  };
  add({});
  for (const juce::String &group : library_.groups()) add(group);
  if (all.empty()) return;
  const auto at = std::find(all.begin(), all.end(), session_.file());
  const auto many = static_cast<int>(all.size()),
             now = at == all.end() ? (way > 0 ? -1 : 0) : static_cast<int>(at - all.begin());
  if (const juce::File &next = all[static_cast<size_t>((now + way + many) % many)];
      next != session_.file())
    openPreset(next);
}

void Presets::newPreset() {
  leave([this] {
    session_.clear(how());
    desk_.open(kNothing);
    refresh();
  });
}

void Presets::openFile() {
  desk_.choose({"Open a preset", juce::String("*") + kPresetEnding, kFolder, {}, false},
               [this](const juce::File &file) { openPreset(file); });
}

void Presets::toggleList() {
  if (!list.isOpen()) lookAgain();
  list.open(!list.isOpen());
}

void Presets::openLibrary() {
  lookAgain();
  auto window = std::make_unique<LibraryWindow>(*this);
  window->refresh();
  window->cancelled = [this] { sheets.close(window_); };
  window_ = window.get();
  sheets.show(std::move(window));
}

// ---- choosing a block ----

void Presets::pick(Kind kind, int id) {
  if (id == 0) try {
      rig_.needRoom(kind);
    } catch (const std::runtime_error &why) {
      return sheets.refused("There's no room", why);
    }
  for (Library &each : shelves_) each.refresh();
  auto window =
      std::make_unique<PickBlock>(desk_, *this, kind, id, rig_.usualPlace(kind), [this](int kept) {
        sheets.close(picking_);
        desk_.open(kept);
      });
  window->cancelled = [this] { sheets.close(picking_); };
  picking_ = window.get();
  sheets.show(std::move(window));
}

void Presets::use(const juce::File &file) {
  const Shelf from = shelfOf(file).value_or(Shelf::presets);
  if (from == Shelf::presets) return openPreset(file);
  const Kind kind = kindOn(from);
  try {
    const Entry *old = kind == Kind::pedal ? nullptr : rig_.first(kind);
    int id = old == nullptr ? 0 : old->id;
    desk_.attempt([&](Rig &rig) {
      if (id != 0) return rig.replace(id, file);
      id = rig.add(kind, file, rig.usualPlace(kind));
      if (!paired(kind)) rig.settle(id);  // by its type
    });
    sheets.close(window_);
    desk_.open(id);
  } catch (const std::runtime_error &why) {
    sheets.refused("That didn't work", why);
  }
}

void Presets::use(Kind builtIn) {
  try {
    int id = 0;
    desk_.attempt([&](Rig &rig) { id = rig.add(builtIn, Source{}, rig.usualPlace(builtIn)); });
    sheets.close(window_);
    desk_.open(id);
  } catch (const std::runtime_error &why) {
    sheets.refused("That didn't work", why);
  }
}

void Presets::keepMenu(juce::PopupMenu &menu, Kind kind, const Source &source) {
  if (library(shelfOf(kind)).holding(source) != nullptr)
    return menu.addItem("In your library", false, false, nullptr);
  menu.addItem("Add to library",
               [this, kind, source] { attempt([&] { shelf(shelfOf(kind)).keep(source, {}); }); });
}

// ---- saving ----

void Presets::save() {
  if (!session_.saveable()) return saveThen({});
  attempt([this] { session_.save(); });
}

void Presets::saveThen(std::function<void()> then) {
  auto sheet = std::make_unique<Sheet>("Save preset", 420);
  Sheet &its = *sheet;
  its.label("Name");
  Line &name = its.row(std::make_unique<Line>("Name"), 32);
  name.setInputRestrictions(kLongestName);
  name.setText(session_.name(), false);
  its.label("Group");
  auto &group = its.row(std::make_unique<juce::TextButton>(
                            session_.group().isEmpty() ? "No group" : session_.group()),
                        32);
  group.setTitle("Group");
  group.getProperties().set("list", true);
  const auto chosen = std::make_shared<juce::String>(session_.group());

  Words &there = its.row(std::make_unique<Words>(juce::String(), Theme::kWarning, 12));
  juce::TextButton &yes = its.answer("Save", true, [this, &its, &name, chosen, then] {
    its.attempt([&] {
      session_.saveAs(name.getText(), *chosen);
      sheets.close(&its);
      refresh();
      if (then) then();
    });
  });
  // a name that's taken is said before it's replaced
  const auto check = [this, &its, &name, &there, &yes, chosen] {
    const Library::Item *old = library_.called(name.getText(), *chosen);
    const bool other = old != nullptr && old->file != session_.file();
    there.say(other ? "There's a preset called " + old->name + " here already. Saving replaces it."
                    : juce::String());
    yes.setButtonText(other ? "Replace" : "Save");
    yes.setEnabled(nameFrom(name.getText()).isNotEmpty());
    its.fit();
  };
  name.onTextChange = check;
  const auto put = [&group, chosen, check](const juce::String &to) {
    *chosen = to;
    group.setButtonText(to.isEmpty() ? "No group" : to);
    check();
  };
  group.onClick = [this, &its, &group, chosen, put] {
    juce::PopupMenu menu;
    const juce::Component::SafePointer<Sheet> safe(&its);
    const auto pick = [safe, put](const juce::String &to) {
      return [safe, put, to] {
        if (safe != nullptr) put(to);
      };
    };
    menu.addItem("No group", true, chosen->isEmpty(), pick({}));
    for (const juce::String &each : library_.groups())
      menu.addItem(each, true, each == *chosen, pick(each));
    menu.addSeparator();
    menu.addItem("New group...", [this, safe, put] {
      newGroup(Shelf::presets, [safe, put](const juce::String &made) {
        if (safe != nullptr) put(made);
      });
    });
    desk_.pop(menu, group);
  };

  if (rig_.global() && !rig_.blocks().empty() && !rig_.hasOwn(Kind::amp) &&
      !rig_.hasOwn(Kind::cab) &&
      (rig_.first(Kind::amp) != nullptr || rig_.first(Kind::cab) != nullptr)) {
    juce::TextButton &use =
        its.row(std::make_unique<Note>(
                    "You're hearing your global amp and cab. They aren't in this preset.",
                    "Use in this preset"),
                78)
            .button;
    use.onClick = [this, &use] {
      juce::PopupMenu menu;
      useMenu(menu);
      desk_.pop(menu, use);
    };
  }
  its.answer("Cancel", false, [this] { sheets.closeLast(); });
  its.cancelled = [this] { sheets.closeLast(); };
  sheets.show(std::move(sheet));
  check();
}

void Presets::exportFile(const juce::File &file) {
  const Library::Item *its = shelf(file).find(file);
  if (its == nullptr) return;
  const ShelfIs &is = shelf(file).is();
  if (is.shelf == Shelf::presets) return sendPreset(file);
  attempt([&] { exportSource(readSource(file), its->name, is); });
}

void Presets::exportSource(const Source &source, const juce::String &name, const ShelfIs &is) {
  desk_.choose({"Export " + name, is.pattern(), "export folder",
                juce::File::getCurrentWorkingDirectory().getChildFile(source.called), true},
               [this, source, ending = is.ending](const juce::File &to) {
                 attempt([&] {
                   if (!withEnding(to, ending)
                            .replaceWithData(source.data->getData(), source.data->getSize()))
                     throw std::runtime_error("It couldn't be written there.");
                 });
               });
}

void Presets::sendPreset(const juce::File &file) {
  attempt([&] {
    const Preset preset = readPreset(file);
    auto sheet = std::make_unique<Sheet>("Export preset", 420);
    const juce::String names = namesIn(preset.holds);
    Tick *with = nullptr;
    if (names.isEmpty()) {
      sheet->say("A copy of " + preset.name + ", with its pedals in it.");
    } else {
      with = &sheet->tick("Include the amp and cab files",
                          names + ". I'm responsible for their terms if I share them.");
    }
    sheet->answer("Export...", true, [this, preset, with] {
      const bool files = with != nullptr && with->getToggleState();
      sheets.closeLast();
      const juce::String name = legalName(preset.name) + kPresetEnding;
      desk_.choose({"Export " + preset.name, juce::String("*") + kPresetEnding, "export folder",
                    juce::File::getCurrentWorkingDirectory().getChildFile(name), true},
                   [this, preset, files](const juce::File &to) {
                     attempt([&] {
                       Package holds = preset.holds;
                       if (!files) leaveFilesOut(holds);
                       writePreset(withEnding(to, kPresetEnding), preset.name, holds);
                     });
                   });
    });
    sheet->answer("Cancel", false, [this] { sheets.closeLast(); });
    sheet->cancelled = [this] { sheets.closeLast(); };
    sheets.show(std::move(sheet));
  });
}

// ---- the library ----

void Presets::star(const juce::File &file, bool on) {
  shelf(file).star(file, on);
  refresh();
}

void Presets::rename(const juce::File &file) {
  const Library::Item *its = shelf(file).find(file);
  if (its == nullptr) return;
  sheets.name(juce::String("Rename ") + shelf(file).is().one, "Name", its->name, "Rename",
              [this, file](const juce::String &name) {
                session_.moved(file, shelf(file).rename(file, name));
                refresh();
              });
}

void Presets::doMove(const juce::File &file, const juce::String &group) {
  attempt([&] { session_.moved(file, shelf(file).moveTo(file, group)); });
}

void Presets::moveTo(const juce::File &file, juce::Component &at) {
  const Library::Item *its = shelf(file).find(file);
  if (its == nullptr) return;
  juce::PopupMenu menu;
  menu.addItem("No group", true, its->group.isEmpty(), [this, file] { doMove(file, {}); });
  for (const juce::String &each : shelf(file).groups())
    menu.addItem(each, true, each == its->group, [this, file, each] { doMove(file, each); });
  menu.addSeparator();
  menu.addItem("New group...", [this, file] {
    newGroup(shelf(file).is().shelf,
             [this, file](const juce::String &made) { doMove(file, made); });
  });
  desk_.pop(menu, at);
}

void Presets::remove(const juce::File &file) {
  const Library::Item *its = shelf(file).find(file);
  if (its == nullptr) return;
  const bool playing = file == session_.file();
  sheets.ask(
      "Delete " + its->name + "?",
      juce::String("It goes to the trash.") + (playing ? " It plays on until you open another."
                                               : shelf(file).is().shelf == Shelf::presets
                                                   ? ""
                                                   : " Presets saved with it have their own copy."),
      "Delete", [this, file] {
        attempt([&] {
          shelf(file).remove(file);
          session_.follow();
        });
      });
}

void Presets::import(Shelf on, const juce::String &group) {
  const ShelfIs &is = about(on);
  desk_.chooseFiles(
      {juce::String("Import ") + is.a,
       is.pattern(),
       is.shelf == Shelf::presets ? juce::String(kFolder) : is.lastFolder(),
       {},
       false,
       true},
      [this, on, group](const juce::Array<juce::File> &files) {
        juce::StringArray wrong;
        bool newer = false;
        juce::File last;
        for (const juce::File &file : files) try {
            if (on != Shelf::presets) Rig::check(kindOn(on), readSource(file));
            last = shelf(on).import(file, group);
          } catch (const std::runtime_error &why) {
            newer = newer || dynamic_cast<const Newer *>(&why) != nullptr;
            wrong.add((files.size() > 1 ? file.getFileName() + ": " : juce::String()) + why.what());
          }
        refresh();
        if (window_ != nullptr && last != juce::File()) {
          window_->choose(last);
          window_->reveal();
        }
        if (wrong.isEmpty()) return;
        constexpr int kSaid = 8;
        const int more = wrong.size() - kSaid;
        if (more > 0) {
          wrong.removeRange(kSaid, more);
          wrong.add("And " + juce::String(more) + " more.");
        }
        sheets.tell(files.size() == 1 ? "It isn't imported" : "Some weren't imported",
                    wrong.joinIntoString("\n"));
        if (newer) sheets.offerLatest();
      });
}

void Presets::newGroup(Shelf on, std::function<void(const juce::String &)> made) {
  sheets.name("New group", "Name", {}, "Make it",
              [this, on, made = std::move(made)](const juce::String &name) {
                const juce::StringArray before = shelf(on).groups();
                shelf(on).addGroup(name);
                for (const juce::String &each : shelf(on).groups())
                  if (!before.contains(each)) made(each);
                refresh();
              });
}

void Presets::groupMenu(Shelf on, const juce::String &group, juce::Component &at) {
  juce::PopupMenu menu;
  // the one that's playing may be in it
  menu.addItem("Rename group...", [this, on, group] {
    sheets.name("Rename group", "Name", group.fromLastOccurrenceOf("/", false, false), "Rename",
                [this, on, group](const juce::String &name) {
                  shelf(on).renameGroup(group, name);
                  session_.follow();
                  refresh();
                });
  });
  menu.addItem("Delete group", [this, on, group] {
    sheets.ask("Delete the group " + group + "?",
               "Its " + about(on).many() + " stay, out of any group.", "Delete", [this, on, group] {
                 attempt([&] { shelf(on).removeGroup(group); });
                 session_.follow();  // even when it failed: some may have moved
                 refresh();
               });
  });
  desk_.pop(menu, at);
}

void Presets::itemMenu(const juce::File &file, juce::Component &at) {
  juce::PopupMenu menu;
  menu.addItem("Rename...", [this, file] { rename(file); });
  menu.addItem("Delete", [this, file] { remove(file); });
  menu.addItem("Show in folder", [file] { file.revealToUser(); });
  desk_.pop(menu, at);
}

// ---- the global amp and cab, and the settings ----

void Presets::setGlobal(bool on) {
  desk_.change([this, on](Rig &rig) {
    rig.setGlobal(on, how());
    settings_.setValue(kGlobal, on);
  });
  const bool amp = rig_.waiting(Kind::amp) != nullptr, cab = rig_.waiting(Kind::cab) != nullptr;
  if (!amp && !cab) return;
  const bool both = amp && cab;
  sheets.ask(
      juce::String("This preset has no ") + (both  ? "amp or cab"
                                             : amp ? "amp"
                                                   : "cab"),
      juce::String("Your global ") +
          (both  ? "amp and cab play"
           : amp ? "amp plays"
                 : "cab plays") +
          " in the place of the preset's own, so " + (both ? "they aren't" : "it isn't") +
          " heard here. Add " + (both ? "them" : "it") + " to this preset?",
      both ? "Add them" : "Add it",
      [this] {
        desk_.change([](Rig &rig) {
          for (const Kind kind : {Kind::amp, Kind::cab}) rig.makePlace(kind);
        });
      },
      "Not now");
}

void Presets::useMenu(juce::PopupMenu &menu) {
  const bool amp = rig_.first(Kind::amp) != nullptr, cab = rig_.first(Kind::cab) != nullptr;
  const auto use = [this](bool its, bool other) {
    return [this, its, other] {
      desk_.change([its, other](Rig &rig) {
        if (its) rig.useInPreset(Kind::amp);
        if (other) rig.useInPreset(Kind::cab);
      });
    };
  };
  menu.addItem("This amp", amp, false, use(true, false));
  menu.addItem("This cab", cab, false, use(false, true));
  menu.addItem("Both", amp && cab, false, use(true, true));
}

}  // namespace player
