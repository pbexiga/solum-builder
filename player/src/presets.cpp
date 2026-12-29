#include "presets.h"

#include "lost_files.h"

namespace player {
namespace {

const char *const kLast = "preset", *const kGlobal = "global amp and cab", *const kSeamless = "seamless",
                  *const kMade = "library made", *const kFolder = "preset folder";

juce::String print(const Package &pair) {
  juce::String out = juce::JSON::toString(pair.state, true);
  for (const Source &each : pair.files) out << "/" << each.called << " " << each.checksum;
  return out;
}

juce::String quoted(const juce::String &name) { return name.isEmpty() ? juce::String("the new preset") : name; }

// The names of the amp and cab files in it.
juce::String namesIn(const Package &holds) {
  juce::StringArray out;
  for (size_t k = 0; k < holds.files.size(); k++)
    if (kindOf(holds, k) != "pedal" && holds.files[k].data != nullptr) out.add(holds.files[k].name());
  return out.joinIntoString(" and ");
}

}  // namespace

Presets::Presets(Desk &desk, Rig &rig, juce::PropertiesFile &settings, const juce::File &folder, const juce::File &own)
    : desk_(desk), rig_(rig), settings_(settings), own_(own),
      library_(folder, settings.getValue(kMade) != folder.getFullPathName()), session_(rig, library_) {
  if (!library_.gone()) settings.setValue(kMade, folder.getFullPathName());
}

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

void Presets::attempt(const std::function<void()> &how) {
  try {
    how();
  } catch (const std::runtime_error &why) {
    sheets.tell("That didn't work", why.what());
  }
  refresh();
}

void Presets::refresh() {
  settings_.setValue(kLast, session_.file().getFullPathName());
  list.refresh();
  if (window_ != nullptr) window_->refresh();
  desk_.change([](Rig &) {});  // which shows it all again
}

void Presets::lookAgain() {
  library_.refresh();
  session_.follow();
  refresh();
}

void Presets::remember() {
  const Package pair = rig_.pair();
  const juce::String now = print(pair);
  if (now == pair_) return;
  pair_ = now;
  try {
    if (pair.files.empty()) pairFile().deleteFile();
    else writePreset(pairFile(), "Global", pair);
  } catch (const std::runtime_error &why) {
    sheets.tell("The global amp and cab weren't kept", why.what());
  }
}

// ---- opening ----

void Presets::leave(std::function<void()> then) {
  if (!session_.wouldLose()) return then();
  if (asking_ != nullptr && asking_->getParentComponent() != nullptr) return;  // the window's closed twice
  auto sheet = std::make_unique<Sheet>("Save the changes?", 420);
  asking_ = sheet.get();
  sheet->say("Something in " + quoted(session_.name()) + " isn't saved.");
  sheet->answer("Save", true, [this, then] {
    sheets.closeLast();
    if (!session_.saveable()) return saveThen(then);
    try {
      session_.save();
    } catch (const std::runtime_error &why) {
      return sheets.tell("It isn't saved", why.what());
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
    sheets.tell("It can't be opened", why.what());
    return refresh();
  }
  if (lost.empty()) return play(preset, file, false);
  auto sheet = std::make_unique<LostFiles>(desk_, preset, std::move(lost), [this, file](const Preset &answered) { play(answered, file, true); });
  sheet->cancelled = [this] { sheets.closeLast(); };
  sheets.show(std::move(sheet));
}

void Presets::play(const Preset &preset, const juce::File &from, bool answered) {
  try {
    session_.open(preset, from, answered, how());
  } catch (const std::runtime_error &why) {
    sheets.tell("It can't be opened", why.what());
    return refresh();
  }
  while (sheets.any()) sheets.closeLast();
  desk_.open(kNothing);  // its first block
  refresh();
}

void Presets::newPreset() {
  leave([this] {
    session_.clear(how());
    desk_.open(kNothing);
    refresh();
  });
}

void Presets::openFile() {
  desk_.choose({"Open a preset", juce::String("*") + kPresetEnding, kFolder, {}, false}, [this](const juce::File &file) { openPreset(file); });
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
  auto &group = its.row(std::make_unique<juce::TextButton>(session_.group().isEmpty() ? "No group" : session_.group()), 32);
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
    there.say(other ? "There's a preset called " + old->name + " here already. Saving replaces it." : juce::String());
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
    const auto pick = [safe, put](const juce::String &to) { return [safe, put, to] { if (safe != nullptr) put(to); }; };
    menu.addItem("No group", true, chosen->isEmpty(), pick({}));
    for (const juce::String &each : library_.groups()) menu.addItem(each, true, each == *chosen, pick(each));
    menu.addSeparator();
    menu.addItem("New group...", [this, safe, put] { newGroup([safe, put](const juce::String &made) { if (safe != nullptr) put(made); }); });
    desk_.pop(menu, group);
  };

  if (rig_.global() && !rig_.blocks().empty() && !rig_.hasOwn(Kind::amp) && !rig_.hasOwn(Kind::cab) &&
      (rig_.first(Kind::amp) != nullptr || rig_.first(Kind::cab) != nullptr)) {
    juce::TextButton &use =
        its.row(std::make_unique<Note>("You're hearing your global amp and cab. They aren't in this preset.", "Use in this preset"), 78).button;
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

void Presets::exportPreset(const juce::File &file) {
  attempt([&] {
    const Preset preset = readPreset(file);
    auto sheet = std::make_unique<Sheet>("Export preset", 420);
    const juce::String names = namesIn(preset.holds);
    Tick *with = nullptr;
    if (names.isEmpty()) {
      sheet->say("A copy of " + preset.name + ", with its pedals in it.");
    } else {
      with = &sheet->tick("Include the amp and cab files", names + ". I'm responsible for their terms if I share them.");
    }
    sheet->answer("Export...", true, [this, preset, with] {
      const bool files = with != nullptr && with->getToggleState();
      sheets.closeLast();
      const juce::String name = juce::File::createLegalFileName(preset.name) + kPresetEnding;
      desk_.choose({"Export " + preset.name, juce::String("*") + kPresetEnding, "export folder", juce::File::getCurrentWorkingDirectory().getChildFile(name), true},
                   [this, preset, files](const juce::File &to) {
                     attempt([&] {
                       Package holds = preset.holds;
                       if (!files) leaveFilesOut(holds);
                       writePreset(to.withFileExtension(kPresetEnding), preset.name, holds);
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
  library_.star(file, on);
  refresh();
}

void Presets::rename(const juce::File &file) {
  const Library::Item *its = library_.find(file);
  if (its == nullptr) return;
  sheets.name("Rename preset", "Name", its->name, "Rename", [this, file](const juce::String &name) {
    session_.moved(file, library_.rename(file, name));
    refresh();
  });
}

void Presets::doMove(const juce::File &file, const juce::String &group) {
  attempt([&] { session_.moved(file, library_.moveTo(file, group)); });
}

void Presets::moveTo(const juce::File &file, juce::Component &at) {
  const Library::Item *its = library_.find(file);
  if (its == nullptr) return;
  juce::PopupMenu menu;
  menu.addItem("No group", true, its->group.isEmpty(), [this, file] { doMove(file, {}); });
  for (const juce::String &each : library_.groups()) menu.addItem(each, true, each == its->group, [this, file, each] { doMove(file, each); });
  menu.addSeparator();
  menu.addItem("New group...", [this, file] { newGroup([this, file](const juce::String &made) { doMove(file, made); }); });
  desk_.pop(menu, at);
}

void Presets::remove(const juce::File &file) {
  const Library::Item *its = library_.find(file);
  if (its == nullptr) return;
  const bool playing = file == session_.file();
  sheets.ask("Delete " + its->name + "?", juce::String("It goes to the trash.") + (playing ? " It plays on until you open another." : ""), "Delete",
             [this, file] {
               attempt([&] {
                 library_.remove(file);
                 session_.follow();
               });
             });
}

void Presets::import(const juce::String &group) {
  desk_.choose({"Import a preset", juce::String("*") + kPresetEnding, kFolder, {}, false}, [this, group](const juce::File &file) {
    attempt([&] { library_.import(file, group); });
  });
}

void Presets::newGroup(std::function<void(const juce::String &)> made) {
  sheets.name("New group", "Name", {}, "Make it", [this, made = std::move(made)](const juce::String &name) {
    const juce::StringArray before = library_.groups();
    library_.addGroup(name);
    for (const juce::String &each : library_.groups())
      if (!before.contains(each)) made(each);
    refresh();
  });
}

void Presets::groupMenu(const juce::String &group, juce::Component &at) {
  juce::PopupMenu menu;
  // the one that's playing may be in it
  menu.addItem("Rename group...", [this, group] {
    sheets.name("Rename group", "Name", group.fromLastOccurrenceOf("/", false, false), "Rename", [this, group](const juce::String &name) {
      library_.renameGroup(group, name);
      session_.follow();
      refresh();
    });
  });
  menu.addItem("Delete group", [this, group] {
    sheets.ask("Delete the group " + group + "?", "Its presets stay, out of any group.", "Delete", [this, group] {
      attempt([&] { library_.removeGroup(group); });
      session_.follow();  // even when it failed: some may have moved
      refresh();
    });
  });
  desk_.pop(menu, at);
}

void Presets::presetMenu(const juce::File &file, juce::Component &at) {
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

void Presets::advanced() {
  auto sheet = std::make_unique<Sheet>("Advanced", 460);
  Tick &tick = sheet->tick("Seamless preset changes",
                           "Two presets, or your own amp and cab and the global ones, cross over with no gap. For that moment "
                           "both are worked out, which takes up to double the CPU: with a chain that's near the limit you may "
                           "hear a crackle. Off, there's a dip of about 20 ms.");
  tick.setToggleState(how() == Chain::How::seamless, juce::dontSendNotification);
  tick.onClick = [this, &tick] { settings_.setValue(kSeamless, tick.getToggleState()); };
  sheet->answer("Close", true, [this] { sheets.closeLast(); });
  sheet->cancelled = [this] { sheets.closeLast(); };
  sheets.show(std::move(sheet));
}

}  // namespace player
