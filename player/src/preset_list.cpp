#include "preset_list.h"

#include <algorithm>

namespace player {
namespace {
constexpr int kRow = 32, kHeading = 33;
constexpr int kListX = 263, kListY = 49, kListWide = 380;
constexpr int kLibraryWide = 900, kLibraryHigh = 590, kHead = 58, kTabs = 46, kGroupsWide = 210, kFoot = 60;

bool found(const Library::Item &its, const juce::String &words) {
  return its.name.containsIgnoreCase(words) || its.group.containsIgnoreCase(words);
}

juce::String nothing(const Library &library, const juce::String &sought) {
  if (library.gone())
    return "The presets' folder isn't there: " + library.presets().getFullPathName() +
           ". Is it on a disk that isn't plugged in? Saving a preset makes it again.";
  return sought.isEmpty() ? "No presets yet. Save puts what's playing here." : "Nothing called that.";
}

void quiet(juce::TextButton &button) { button.getProperties().set("quiet", true); }
}  // namespace

// ---- a row ----

PresetRow::Star::Star(PresetRow &row) : Button("Star " + row.its.name), of(row) {
  setTooltip(row.its.star ? "Not a favourite any more" : "Make it a favourite");
  onClick = [this] { of.desk_.star(of.its.file, !of.its.star); };
}
void PresetRow::Star::paintButton(juce::Graphics &g, bool over, bool) {
  const Theme &theme = themeOf(*this);
  const auto at = juce::Rectangle<float>(14, 14).withCentre(getLocalBounds().toFloat().getCentre());
  theme.star(g, over ? at.expanded(1) : at, of.its.star);
  if (hasKeyboardFocus(true)) theme.focus(g, at.expanded(4));
}

PresetRow::PresetRow(PresetDesk &desk, const Library::Item &item, const juce::String &right, bool chosen)
    : Button(item.name), its(item), desk_(desk), right_(right), chosen_(chosen),
      changed_(item.file == desk.session().file() && desk.session().mark() == Session::Mark::changed), star_(*this) {
  setTooltip(its.name.length() > 30 ? its.name : juce::String());
  addAndMakeVisible(star_);
}

void PresetRow::mouseDown(const juce::MouseEvent &e) {
  if (e.mods.isPopupMenu()) desk_.presetMenu(its.file, *this);
  else Button::mouseDown(e);
}

void PresetRow::paintButton(juce::Graphics &g, bool over, bool) {
  const Theme &theme = themeOf(*this);
  const float wide = static_cast<float>(getWidth()), y = static_cast<float>(getHeight()) / 2 + 5;
  if (chosen_ || over) {
    g.setColour(juce::Colour(chosen_ ? Theme::kChosen : Theme::kPanel));
    g.fillRect(getLocalBounds());
  }
  const float room = wide - 42 - (right_.isEmpty() ? 34.0f : 124.0f);
  theme.write(g, its.name, theme.text(13), Theme::kText, 42, y, room);
  if (changed_) {
    const float end = 42 + std::min(room, juce::GlyphArrangement::getStringWidth(theme.text(13), its.name));
    g.setColour(juce::Colour(Theme::kWarning));
    g.fillEllipse(end + 10, static_cast<float>(getHeight()) / 2 - 4, 8, 8);
  }
  if (right_.isNotEmpty()) theme.write(g, right_, theme.text(12), Theme::kText2, wide - 100, y, 90);
  if (hasKeyboardFocus(true)) theme.focus(g, getLocalBounds().toFloat().reduced(1));
}

// ---- rows ----

struct Rows::Heading : juce::Component {
  explicit Heading(const juce::String &its) : words(its) { setTitle(its); }
  void paint(juce::Graphics &g) override {
    const Theme &theme = themeOf(*this);
    theme.write(g, words.toUpperCase(), theme.title(12, false).withExtraKerningFactor(.14f), Theme::kText3, 18, 25,
                static_cast<float>(getWidth()) - 24);
  }
  const juce::String words;
};

Rows::Rows() {
  setViewedComponent(&all_, false);
  setScrollBarsShown(true, false);
  setScrollBarThickness(10);
}

// What was in it isn't freed at once: it may be what's asking.
void Rows::clear() {
  for (auto &each : rows_) {
    all_.removeChildComponent(each.get());
    gone_.push_back(std::move(each));
  }
  rows_.clear();
  y_ = 0;
  juce::MessageManager::callAsync([safe = SafePointer<Rows>(this)] { if (safe != nullptr) safe->gone_.clear(); });
}

void Rows::add(std::unique_ptr<juce::Component> row, int high) {
  row->setBounds(0, y_, getWidth(), high);
  y_ += high;
  all_.addAndMakeVisible(*row);
  rows_.push_back(std::move(row));
  resized();
}

void Rows::heading(const juce::String &words) { add(std::make_unique<Heading>(words), kHeading); }

void Rows::resized() {
  Viewport::resized();
  all_.setSize(getWidth(), y_);
  for (const auto &each : rows_) each->setSize(getWidth(), each->getHeight());
}

std::vector<juce::Button *> Rows::buttons() const {
  std::vector<juce::Button *> out;
  for (const auto &each : rows_)
    if (auto *button = dynamic_cast<juce::Button *>(each.get())) out.push_back(button);
  return out;
}

bool Rows::keyPressed(const juce::KeyPress &key) {
  const bool up = key.isKeyCode(juce::KeyPress::upKey);
  if (!up && !key.isKeyCode(juce::KeyPress::downKey)) return false;
  const std::vector<juce::Button *> all = buttons();
  const auto now = std::find_if(all.begin(), all.end(), [](const juce::Button *each) { return each->hasKeyboardFocus(true); });
  juce::Button *to = nullptr;
  if (now == all.end()) to = all.empty() ? nullptr : all.front();
  else if (up ? now != all.begin() : now + 1 != all.end()) to = up ? *(now - 1) : *(now + 1);
  if (to == nullptr) return true;
  to->grabKeyboardFocus();
  if (to->getY() < getViewPositionY()) setViewPosition(0, to->getY());
  if (to->getBottom() > getViewPositionY() + getHeight()) setViewPosition(0, to->getBottom() - getHeight());
  return true;
}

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
  const Library &library = desk_.library();
  const juce::String sought = find_.getText().trim();
  const int from = rows_.getViewPositionY();
  rows_.clear();
  const auto list = [&](const juce::String &heading, const std::function<bool(const Library::Item &)> &in) {
    bool any = false;
    for (const Library::Item &each : library.items()) {
      if (!in(each) || !found(each, sought)) continue;
      if (!any && heading.isNotEmpty()) rows_.heading(heading);
      any = true;
      auto row = std::make_unique<PresetRow>(desk_, each, juce::String(), each.file == desk_.session().file());
      row->onClick = [this, file = each.file] {
        open(false);
        desk_.openPreset(file);
      };
      rows_.add(std::move(row), kRow);
    }
  };
  list("Favourites", [](const Library::Item &its) { return its.star; });
  list(rows_.high() > 0 ? "No group" : "", [](const Library::Item &its) { return its.group.isEmpty(); });
  for (const juce::String &group : library.groups()) list(group, [&](const Library::Item &its) { return its.group == group; });
  if (rows_.high() == 0) {
    struct Said : Words {
      using Words::Words;
      void paint(juce::Graphics &g) override {
        const juce::Graphics::ScopedSaveState kept(g);
        g.setOrigin(18, 12);
        Words::paint(g);
      }
    };
    rows_.add(std::make_unique<Said>(nothing(library, sought)), library.gone() ? 110 : 60);
  }
  resized();
  rows_.setViewPosition(0, from);
  repaint();
}

void PresetList::resized() {
  const int most = getHeight() - kListY - 24, others = 14 + kRow + 4 + 12 + 46;
  sheet_ = {kListX, kListY, kListWide, std::min(most, rows_.high() + others)};
  find_.setBounds(kListX + 16, kListY + 14, kListWide - 32, kRow);
  rows_.setBounds(kListX + 1, find_.getBottom() + 4, kListWide - 2, sheet_.getHeight() - others);
  const int y = sheet_.getBottom() - 38;
  new_.setBounds(kListX + 8, y, 46, 30);
  saveAs_.setBounds(kListX + 58, y, 78, 30);
  file_.setBounds(kListX + 142, y, 84, 30);
  library_.setBounds(sheet_.getRight() - 84, y, 74, 30);
}

void PresetList::paint(juce::Graphics &g) {
  themeOf(*this).window(g, sheet_.toFloat());
  g.setColour(juce::Colour(Theme::kLine));
  g.fillRect(sheet_.getX(), sheet_.getBottom() - 46, sheet_.getWidth(), 1);
}

bool PresetList::keyPressed(const juce::KeyPress &key) {
  if (key.isKeyCode(juce::KeyPress::escapeKey)) open(false);
  else if (key.isKeyCode(juce::KeyPress::returnKey)) {  // the first one found
    if (const auto all = rows_.buttons(); !all.empty()) all.front()->triggerClick();
  }
  else return rows_.keyPressed(key);
  return true;
}

// ---- the window ----

struct LibraryWindow::GroupRow : juce::Button {
  GroupRow(LibraryWindow &window, const juce::String &words, int count, bool chosen, bool group)
      : Button(words), count_(count), chosen_(chosen) {
    if (!chosen || !group) return;
    dots_.onClick = [this, &window, words] { window.desk_.groupMenu(words, dots_); };
    dots_.setTooltip("Rename or delete this group");
    dots_.setTitle("The group's menu");
    addAndMakeVisible(dots_);
  }
  void resized() override { dots_.setBounds(getWidth() - 40, 3, 28, getHeight() - 6); }
  void paintButton(juce::Graphics &g, bool over, bool) override {
    const Theme &theme = themeOf(*this);
    const float wide = static_cast<float>(getWidth()), y = static_cast<float>(getHeight()) / 2 + 5;
    if (chosen_ || over) {
      g.setColour(juce::Colour(chosen_ ? Theme::kChosen : Theme::kPanel));
      g.fillRect(getLocalBounds());
    }
    theme.write(g, getName(), theme.text(13), chosen_ ? Theme::kText : Theme::kText2, 20, y, wide - 66);
    if (count_ >= 0 && !dots_.isVisible())
      theme.write(g, juce::String(count_), theme.text(12), Theme::kText3, wide - 60, y, 40, juce::Justification::right);
    if (hasKeyboardFocus(true)) theme.focus(g, getLocalBounds().toFloat().reduced(1));
  }
  const int count_;
  const bool chosen_;
  Dots dots_;
};

LibraryWindow::LibraryWindow(PresetDesk &desk) : Sheet("Library", kLibraryWide, kLibraryHigh), desk_(desk), chosen_(desk.session().file()) {
  find_.onTextChange = [this] { build(); };
  addAndMakeVisible(find_);
  addAndMakeVisible(groups_);
  addAndMakeVisible(items_);
  for (const char *each : {"Presets", "Pedals", "Amps", "Cabs"}) {
    tabs_.push_back(std::make_unique<juce::TextButton>(each));
    quiet(*tabs_.back());
    tabs_.back()->setEnabled(tabs_.size() == 1);
    if (tabs_.size() > 1) tabs_.back()->setTooltip("Not built yet");
    addAndMakeVisible(*tabs_.back());
  }
  const auto does = [this](juce::TextButton &button, std::function<void()> what) {
    button.onClick = std::move(what);
    addAndMakeVisible(button);
  };
  does(import_, [this] { desk_.import(which_ == Show::group ? group_ : juce::String()); });
  does(close_, [this] { cancel(); });
  does(folder_, [this] { desk_.showFolder(); });
  does(rename_, [this] { desk_.rename(chosen_); });
  does(move_, [this] { desk_.moveTo(chosen_, move_); });
  does(export_, [this] { desk_.exportPreset(chosen_); });
  does(delete_, [this] { desk_.remove(chosen_); });
  does(open_, [this] { desk_.openPreset(chosen_); });
  quiet(close_);
  quiet(folder_);
  open_.setToggleState(true, juce::dontSendNotification);
  resized();
}

void LibraryWindow::show(Show which, const juce::String &group) {
  which_ = which;
  group_ = group;
  build();
}

void LibraryWindow::choose(const juce::File &file) {
  chosen_ = file;
  build();
}

void LibraryWindow::refresh() {
  if (which_ == Show::group && !desk_.library().groups().contains(group_)) which_ = Show::all;
  if (desk_.library().find(chosen_) == nullptr) chosen_ = desk_.session().file();
  build();
}

void LibraryWindow::build() {
  const Library &library = desk_.library();
  const auto count = [&](const std::function<bool(const Library::Item &)> &in) {
    return static_cast<int>(std::count_if(library.items().begin(), library.items().end(), in));
  };
  groups_.clear();
  const auto group = [&](const juce::String &words, int many, Show which, const juce::String &its) {
    const bool chosen = which_ == which && (which != Show::group || group_ == its);
    auto row = std::make_unique<GroupRow>(*this, words, many, chosen, which == Show::group);
    row->onClick = [this, which, its] { show(which, its); };
    groups_.add(std::move(row), kRow);
  };
  group("All", count([](const auto &) { return true; }), Show::all, {});
  group("Favourites", count([](const auto &its) { return its.star; }), Show::favourites, {});
  groups_.heading("Groups");
  for (const juce::String &each : library.groups())
    group(each, count([&](const auto &its) { return its.group == each; }), Show::group, each);
  auto fresh = std::make_unique<GroupRow>(*this, "+ New group...", -1, false, false);
  fresh->onClick = [this] { desk_.newGroup([this](const juce::String &made) { show(Show::group, made); }); };
  groups_.add(std::move(fresh), kRow);

  items_.clear();
  const juce::String sought = find_.getText().trim();
  bool there = false;
  for (const Library::Item &each : library.items()) {
    if (!found(each, sought) || (which_ == Show::favourites && !each.star) || (which_ == Show::group && each.group != group_)) continue;
    const bool chosen = each.file == chosen_;
    there = there || chosen;
    auto row = std::make_unique<PresetRow>(desk_, each, each.group.isEmpty() ? " " : each.group, chosen);
    row->onClick = [this, file = each.file] { choose(file); };
    row->twice = [this, file = each.file] { desk_.openPreset(file); };
    items_.add(std::move(row), kRow);
  }
  for (juce::TextButton *each : {&rename_, &move_, &export_, &delete_, &open_}) each->setEnabled(there);
  repaint();
}

void LibraryWindow::resized() {
  const int wide = getWidth(), high = getHeight(), top = kHead + kTabs + 1;
  close_.setBounds(wide - 74, 14, 60, 30);
  import_.setBounds(wide - 158, 14, 84, 30);
  find_.setBounds(wide - 398, 13, 230, 32);
  int x = 6;
  for (const auto &each : tabs_) {
    each->setBounds(x, kHead, 80, kTabs - 2);
    x += 82;
  }
  groups_.setBounds(1, top + 10, kGroupsWide - 1, high - top - 10 - 48);
  folder_.setBounds(10, high - 42, 92, 30);
  items_.setBounds(kGroupsWide + 1, top + 10, wide - kGroupsWide - 2, high - top - 10 - kFoot);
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
  g.fillRect(tabs_[0]->getX(), top - 1, tabs_[0]->getWidth(), 2);
  if (items_.high() == 0) {
    juce::AttributedString words(which_ == Show::all || desk_.library().gone() ? nothing(desk_.library(), find_.getText().trim())
                                                                                : juce::String("Nothing here."));
    words.setFont(theme.text(13));
    words.setColour(juce::Colour(Theme::kText2));
    words.draw(g, juce::Rectangle<float>(kGroupsWide + 20, static_cast<float>(top) + 24, static_cast<float>(getWidth() - kGroupsWide) - 40, 80));
  }
}

}  // namespace player
