#include "preset_list.h"

#include <algorithm>

namespace player {
namespace {
constexpr int kRow = 32;
constexpr int kListX = 263, kListY = 49, kListWide = 380;

void quiet(juce::TextButton &button) { button.getProperties().set("quiet", true); }
}  // namespace

// ---- under the preset's name ----

PresetList::PresetList(PresetDesk &desk) : desk_(desk) {
  setTitle("Presets");
  setFocusContainerType(FocusContainerType::keyboardFocusContainer);
  setVisible(false);
  find_.onTextChange = [this] { refresh(); };
  addAndMakeVisible(find_);
  addAndMakeVisible(rows_);
  const auto does = [this](juce::TextButton &button, void (PresetDesk::*what)()) {
    quiet(button);
    button.onClick = [this, what] {
      open(false);
      (desk_.*what)();
    };
    addAndMakeVisible(button);
  };
  does(new_, &PresetDesk::newPreset);
  does(saveAs_, &PresetDesk::saveAs);
  does(file_, &PresetDesk::openFile);
  does(library_, &PresetDesk::openLibrary);
}

void PresetList::open(bool open) {
  if (open == isOpen()) return;
  if (!open) unfocusAllComponents();  // or it'd go to whatever comes first
  setVisible(open);
  if (!open) return;
  find_.setText({}, false);
  toFront(false);
  refresh();
  find_.grabKeyboardFocus();
}

void PresetList::refresh() {
  if (!isOpen()) return;
  const Library &library = desk_.library(Shelf::presets);
  const juce::String sought = find_.getText().trim();
  const int from = rows_.getViewPositionY();
  rows_.clear();
  const auto list = [&](const juce::String &heading,
                        const std::function<bool(const Library::Item &)> &in) {
    bool any = false;
    for (const Library::Item &each : library.items()) {
      if (!in(each) || !found(each, sought)) continue;
      if (!any && heading.isNotEmpty()) rows_.heading(heading);
      any = true;
      auto row = std::make_unique<ItemRow>(desk_, each, juce::String(),
                                           each.file == desk_.session().file(),
                                           desk_.session().changed(each.file));
      row->onClick = [this, file = each.file] {
        open(false);
        desk_.openPreset(file);
      };
      rows_.add(std::move(row), kRow);
    }
  };
  list("Favourites", [](const Library::Item &its) { return its.star; });
  list(rows_.high() > 0 ? "No group" : "",
       [](const Library::Item &its) { return its.group.isEmpty(); });
  for (const juce::String &group : library.groups())
    list(group, [&](const Library::Item &its) { return its.group == group; });
  if (rows_.high() == 0) {
    struct Said : Words {
      using Words::Words;
      void paint(juce::Graphics &g) override {
        const juce::Graphics::ScopedSaveState kept(g);
        g.setOrigin(18, 12);
        Words::paint(g);
      }
    };
    rows_.add(std::make_unique<Said>(library.gone()     ? folderGone(library)
                                     : sought.isEmpty() ? kNoPresets
                                                        : "Nothing called that."),
              library.gone() ? 110 : 60);
  }
  resized();
  rows_.setViewPosition(0, from);
  repaint();
}

void PresetList::resized() {
  const int most = getHeight() - kListY - 24, others = 14 + kRow + 4 + 12 + 46;
  // straight down from what goes round its button
  const int left = kListX - (themeOf(*this).manner.flows > 0 ? Theme::kAside : 0);
  sheet_ = {left, kListY, kListWide, std::min(most, rows_.high() + others)};
  find_.setBounds(left + 16, kListY + 14, kListWide - 32, kRow);
  rows_.setBounds(left + 1, find_.getBottom() + 4, kListWide - 2, sheet_.getHeight() - others);
  const int y = sheet_.getBottom() - 38;
  new_.setBounds(left + 8, y, 46, 30);
  saveAs_.setBounds(left + 58, y, 78, 30);
  file_.setBounds(left + 142, y, 84, 30);
  library_.setBounds(sheet_.getRight() - 84, y, 74, 30);
}

void PresetList::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  theme.window(g, sheet_.toFloat());
  theme.rule(g, sheet_.withTop(sheet_.getBottom() - 46).withHeight(1).toFloat());
}

bool PresetList::keyPressed(const juce::KeyPress &key) {
  if (key.isKeyCode(juce::KeyPress::escapeKey))
    open(false);
  else if (key.isKeyCode(juce::KeyPress::returnKey)) {  // the first one found
    if (const auto all = rows_.buttons(); !all.empty()) all.front()->triggerClick();
  } else
    return rows_.keyPressed(key);
  return true;
}

}  // namespace player
