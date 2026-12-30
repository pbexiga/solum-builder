#include "library_window.h"

namespace player {
namespace {
constexpr int kLibraryWide = 900, kLibraryHigh = 590, kHead = 58, kTabs = 46, kGroupsWide = 210, kFoot = 60;

void quiet(juce::TextButton &button) { button.getProperties().set("quiet", true); }
}  // namespace

LibraryWindow::LibraryWindow(PresetDesk &desk) : Sheet("Library", kLibraryWide, kLibraryHigh), desk_(desk) {
  find_.onTextChange = [this] {
    list_.find(find_.getText());
    enable();
  };
  list_.picked = list_.walked = [this](const juce::File &file) { choose(file); };
  list_.twice = [this](const juce::File &file) { desk_.use(file); };
  list_.changed = [this](const Library::Item &its) { return desk_.session().changed(its.file); };
  addAndMakeVisible(find_);
  addAndMakeVisible(list_);
  for (const ShelfIs &each : kShelves) {
    tabs_.push_back(std::make_unique<juce::TextButton>(each.folder));
    quiet(*tabs_.back());
    tabs_.back()->onClick = [this, shelf = each.shelf] { show(shelf); };
    addAndMakeVisible(*tabs_.back());
  }
  const auto does = [this](juce::TextButton &button, std::function<void()> what) {
    button.onClick = std::move(what);
    addAndMakeVisible(button);
  };
  does(import_, [this] { desk_.import(list_.shelf(), list_.group()); });
  does(close_, [this] { cancel(); });
  does(folder_, [this] { desk_.showFolder(list_.shelf()); });
  does(rename_, [this] { desk_.rename(list_.chosen()); });
  does(move_, [this] { desk_.moveTo(list_.chosen(), move_); });
  does(export_, [this] { desk_.exportFile(list_.chosen()); });
  does(delete_, [this] { desk_.remove(list_.chosen()); });
  does(open_, [this] { desk_.use(juce::File(list_.chosen())); });
  quiet(close_);
  quiet(folder_);
  open_.setToggleState(true, juce::dontSendNotification);
  show(Shelf::presets);
  resized();
}

void LibraryWindow::show(Shelf shelf) {
  list_.empty = shelf == Shelf::presets ? juce::String(kNoPresets)
                                        : "No " + about(shelf).many() + " yet. Import... puts them here, and so does Add to library in the three dots of one in the chain.";
  open_.setButtonText(shelf == Shelf::presets ? "Open" : shelf == Shelf::pedals ? "Add" : "Use");
  open_.setTooltip(shelf == Shelf::presets  ? juce::String()
                   : shelf == Shelf::pedals ? juce::String("In the chain, before the amp")
                                            : "In the chain, in place of the " + juce::String(about(shelf).one) + " there is");
  list_.show(shelf);
  refresh();
}

void LibraryWindow::choose(const juce::File &file) {
  list_.choose(file);
  enable();
}

void LibraryWindow::refresh() {
  if (list_.shelf() == Shelf::presets && desk_.library(Shelf::presets).find(list_.chosen()) == nullptr) list_.choose(desk_.session().file());
  else list_.refresh();
  enable();
}

void LibraryWindow::enable() {
  for (juce::TextButton *each : {&rename_, &move_, &export_, &delete_, &open_}) each->setEnabled(list_.choosable());
  repaint();
}

void LibraryWindow::resized() {
  if (tabs_.empty()) return;
  const int wide = getWidth(), high = getHeight(), top = kHead + kTabs + 1;
  close_.setBounds(wide - 74, 14, 60, 30);
  import_.setBounds(wide - 158, 14, 84, 30);
  find_.setBounds(wide - 398, 13, 230, 32);
  int x = 6;
  for (const auto &each : tabs_) {
    each->setBounds(x, kHead, 80, kTabs - 2);
    x += 82;
  }
  list_.setBounds(0, top + 10, wide, high - top - 10);
  list_.place({1, 0, kGroupsWide - 1, list_.getHeight() - 48}, {kGroupsWide + 1, 0, wide - kGroupsWide - 2, list_.getHeight() - kFoot});
  folder_.setBounds(10, high - 42, 92, 30);
  x = kGroupsWide + 18;
  for (const auto &[button, width] : {std::pair{&rename_, 84}, {&move_, 124}, {&export_, 74}, {&delete_, 66}}) {
    button->setBounds(x, high - 45, width, 30);
    x += width + 8;
  }
  open_.setBounds(wide - 80, high - 45, 62, 30);
}

void LibraryWindow::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  theme.window(g, getLocalBounds().toFloat());
  theme.write(g, "Library", theme.title(21, false), Theme::kText, 22, 37, 200);
  g.setColour(juce::Colour(Theme::kLine));
  const int top = kHead + kTabs;
  g.fillRect(0, top, getWidth(), 1);
  g.fillRect(kGroupsWide, top, 1, getHeight() - top);
  g.fillRect(kGroupsWide, getHeight() - kFoot, getWidth() - kGroupsWide, 1);
  g.setColour(juce::Colour(Theme::kHigh));
  const juce::Component &tab = *tabs_[static_cast<size_t>(list_.shelf())];
  g.fillRect(tab.getX(), top - 1, tab.getWidth(), 2);
}

}  // namespace player
