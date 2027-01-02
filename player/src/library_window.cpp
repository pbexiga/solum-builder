#include "library_window.h"

namespace player {
namespace {
constexpr int kLibraryWide = 900, kLibraryHigh = 590, kHead = 58, kTabs = 46, kGroupsWide = 210,
              kFoot = 60;

void quiet(juce::TextButton &button) { button.getProperties().set("quiet", true); }
}  // namespace

LibraryWindow::LibraryWindow(PresetDesk &desk)
    : Sheet("Library", kLibraryWide, kLibraryHigh), desk_(desk) {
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
  tabs_.push_back(std::make_unique<juce::TextButton>("Built in"));
  quiet(*tabs_.back());
  tabs_.back()->onClick = [this] { showBuiltIns(); };
  addAndMakeVisible(*tabs_.back());
  addChildComponent(builtIns_);
  builtIns_.picked = [this](Kind) { enable(); };
  builtIns_.twice = [this](Kind kind) { desk_.use(kind); };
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
  does(open_, [this] {
    if (own_)
      desk_.use(*builtIns_.chosen());
    else
      desk_.use(juce::File(list_.chosen()));
  });
  quiet(folder_);
  open_.setToggleState(true, juce::dontSendNotification);
  show(Shelf::presets);
  resized();
}

// What's for files isn't there with the built-in ones.
void LibraryWindow::showing(bool builtIns) {
  own_ = builtIns;
  builtIns_.setVisible(own_);
  for (juce::Component *each : std::initializer_list<juce::Component *>{
           &find_, &list_, &import_, &folder_, &rename_, &move_, &export_, &delete_})
    each->setVisible(!own_);
}

void LibraryWindow::showBuiltIns() {
  showing(true);
  open_.setButtonText("Add");
  open_.setTooltip("In the chain, where it does best");
  builtIns_.refresh(desk_.hasReverb());
  enable();
}

void LibraryWindow::show(Shelf shelf) {
  showing(false);
  list_.empty = shelf == Shelf::presets ? juce::String(kNoPresets)
                                        : "No " + about(shelf).many() +
                                              " yet. Import... puts them here, and so does Add to "
                                              "library in the three dots of one in the chain.";
  open_.setButtonText(shelf == Shelf::presets ? "Open" : shelf == Shelf::pedals ? "Add" : "Use");
  open_.setTooltip(shelf == Shelf::presets  ? juce::String()
                   : shelf == Shelf::pedals ? juce::String("In the chain, where it does best")
                                            : "In the chain, in place of the " +
                                                  juce::String(about(shelf).one) + " there is");
  list_.show(shelf);
  refresh();
}

void LibraryWindow::choose(const juce::File &file) {
  list_.choose(file);
  enable();
}

void LibraryWindow::refresh() {
  if (list_.shelf() == Shelf::presets &&
      desk_.library(Shelf::presets).find(list_.chosen()) == nullptr)
    list_.choose(desk_.session().file());
  else
    list_.refresh();
  enable();
}

void LibraryWindow::enable() {
  tab_.to(own_ ? static_cast<float>(tabs_.size() - 1) : static_cast<float>(list_.shelf()));
  for (juce::TextButton *each : {&rename_, &move_, &export_, &delete_, &open_})
    each->setEnabled(list_.choosable());
  if (own_) open_.setEnabled(builtIns_.chosen().has_value());
  repaint();
}

void LibraryWindow::resized() {
  if (tabs_.empty()) return;
  const int wide = getWidth(), high = getHeight(), top = kHead + kTabs + 1;
  close_.setBounds(wide - 84, 15, 68, 28);
  import_.setBounds(wide - 176, 15, 84, 28);
  find_.setBounds(wide - 414, 13, 230, 32);
  int x = 6;
  for (const auto &each : tabs_) {
    each->setBounds(x, kHead, 80, kTabs - 2);
    x += 82;
  }
  builtIns_.setBounds(1, top + 10, wide - 2, high - top - 10 - kFoot);
  list_.setBounds(0, top + 10, wide, high - top - 10);
  list_.place({1, 0, kGroupsWide - 1, list_.getHeight() - 48},
              {kGroupsWide + 1, 0, wide - kGroupsWide - 2, list_.getHeight() - kFoot});
  folder_.setBounds(10, high - 42, 92, 30);
  x = kGroupsWide + 18;
  for (const auto &[button, width] :
       {std::pair{&rename_, 84}, {&move_, 124}, {&export_, 74}, {&delete_, 66}}) {
    button->setBounds(x, high - 45, width, 30);
    x += width + 8;
  }
  open_.setBounds(wide - 80, high - 45, 62, 30);
}

void LibraryWindow::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  theme.window(g, getLocalBounds().toFloat());
  theme.write(g, "Library", theme.title(21, false), Theme::kText, 22, 37, 200);
  const int top = kHead + kTabs;
  const auto rule = [&](int x, int y, int wide, int high) {
    theme.rule(g, juce::Rectangle<int>(x, y, wide, high).toFloat());
  };
  rule(0, top, getWidth(), 1);
  const int from = own_ ? 0 : kGroupsWide;
  if (!own_) rule(kGroupsWide, top, 1, getHeight() - top);
  rule(from, getHeight() - kFoot, getWidth() - from, 1);
  g.setColour(theme.colour(Theme::kHigh));
  const juce::Rectangle<float> first = tabs_[0]->getBounds().toFloat();  // they're all as wide
  g.fillRect(first.getX() + tab_.at() * (static_cast<float>(tabs_[1]->getX()) - first.getX()),
             static_cast<float>(top - 1), first.getWidth(), 2.0f);
}

}  // namespace player
