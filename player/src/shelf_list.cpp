#include "shelf_list.h"

#include <algorithm>

#include "art.h"
#include "pedal_file.h"

namespace player {
namespace {
constexpr int kGroup = 32, kHeading = 33;
}  // namespace

bool found(const Library::Item &its, const juce::String &words) {
  return its.name.containsIgnoreCase(words) || its.group.containsIgnoreCase(words) ||
         its.types.joinIntoString(" ").containsIgnoreCase(words);
}

juce::String folderGone(const Library &library) {
  return "The " + library.is().many() +
         "' folder isn't there: " + library.folder().getFullPathName() +
         ". Is it on a disk that isn't plugged in? " +
         (library.is().shelf == Shelf::presets ? "Saving a preset"
                                               : juce::String("Importing ") + library.is().a) +
         " makes it again.";
}

// ---- a row ----

ItemRow::Star::Star(ItemRow &row) : Button("Star " + row.its.name), of(row) {
  setTooltip(row.its.star ? "Not a favourite any more" : "Make it a favourite");
  onClick = [this] { of.desk_.star(of.its.file, !of.its.star); };
}
void ItemRow::Star::paintButton(juce::Graphics &g, bool over, bool) {
  const Theme &theme = themeOf(*this);
  const auto at = juce::Rectangle<float>(14, 14).withCentre(getLocalBounds().toFloat().getCentre());
  theme.star(g, over ? at.expanded(1) : at, of.its.star);
  if (hasKeyboardFocus(true)) theme.focus(g, at.expanded(4));
}

ItemRow::ItemRow(LibraryDesk &desk, const Library::Item &item, const juce::String &right,
                 bool chosen, bool changed)
    : Button(item.name),
      its(item),
      desk_(desk),
      right_(right),
      chosen_(chosen),
      changed_(changed),
      pedal_(shelfOf(item.file) == Shelf::pedals),
      star_(*this) {
  setTooltip(its.name.length() > 30 ? its.name : juce::String());
  addAndMakeVisible(star_);
}

void ItemRow::mouseDown(const juce::MouseEvent &e) {
  if (e.mods.isPopupMenu())
    desk_.itemMenu(its.file, *this);
  else
    Button::mouseDown(e);
}

bool ItemRow::keyPressed(const juce::KeyPress &key) {
  if (!twice || !key.isKeyCode(juce::KeyPress::returnKey)) return Button::keyPressed(key);
  juce::MessageManager::callAsync([does = twice] { does(); });  // it may do away with this row
  return true;
}

void ItemRow::paintButton(juce::Graphics &g, bool over, bool) {
  const Theme &theme = themeOf(*this);
  const float wide = static_cast<float>(getWidth()), middle = static_cast<float>(getHeight()) / 2,
              y = middle + 5;
  if (chosen_ || over) theme.row(g, getLocalBounds().toFloat(), chosen_);
  float x = 42;
  if (pedal_) {
    const art::Look look = art::lookOf(its.types);
    const juce::Rectangle<float> box(x + 1, middle - 13, 26, 26);
    theme.tile(g, box, theme.colour(look), true);
    art::icon(g, box.reduced(2), look, theme.colour(Theme::kBack), 2.6f);
    x += 36;
  }
  const float room = wide - x - (right_.isEmpty() ? 34.0f : 124.0f);
  const juce::String name = pedal_ ? shortName(its.name) : its.name,
                     more = pedal_ ? variant(its.name) : juce::String();
  theme.write(g, name, theme.text(13), Theme::kText, x, y, room);
  const float end = std::min(room, juce::GlyphArrangement::getStringWidth(theme.text(13), name));
  if (more.isNotEmpty() && room - end > 40)
    theme.write(g, more, theme.text(12), Theme::kText2, x + end + 9, y, room - end - 9);
  if (changed_) {
    g.setColour(theme.colour(Theme::kWarning));
    g.fillEllipse(x + end + 10, middle - 4, 8, 8);
  }
  if (right_.isNotEmpty()) theme.write(g, right_, theme.text(12), Theme::kText2, wide - 100, y, 90);
  if (hasKeyboardFocus(true)) theme.focus(g, getLocalBounds().toFloat().reduced(1));
}

// ---- rows ----

struct Rows::Heading : juce::Component {
  explicit Heading(const juce::String &its) : words(its) { setTitle(its); }
  void paint(juce::Graphics &g) override {
    const Theme &theme = themeOf(*this);
    theme.write(g, words.toUpperCase(), theme.title(12, false).withExtraKerningFactor(.14f),
                Theme::kText3, 18, 25, static_cast<float>(getWidth()) - 24);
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
  juce::MessageManager::callAsync([safe = SafePointer<Rows>(this)] {
    if (safe != nullptr) safe->gone_.clear();
  });
}

void Rows::add(std::unique_ptr<juce::Component> row, int high) {
  row->setBounds(0, y_, getWidth(), high);
  y_ += high;
  all_.addAndMakeVisible(*row);
  rows_.push_back(std::move(row));
  all_.setSize(getWidth(), y_);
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
  const auto now = std::find_if(all.begin(), all.end(), [](const juce::Button *each) {
    return each->hasKeyboardFocus(true);
  });
  juce::Button *to = nullptr;
  if (now == all.end())
    to = all.empty() ? nullptr : all.front();
  else if (up ? now != all.begin() : now + 1 != all.end())
    to = up ? *(now - 1) : *(now + 1);
  if (to == nullptr) return true;
  to->grabKeyboardFocus();
  if (to->getY() < getViewPositionY()) setViewPosition(0, to->getY());
  if (to->getBottom() > getViewPositionY() + getHeight())
    setViewPosition(0, to->getBottom() - getHeight());
  if (walked) walked(*to);
  return true;
}

// ---- a shelf ----

struct ShelfList::GroupRow : juce::Button {
  GroupRow(ShelfList &list, const juce::String &words, int count, bool chosen, bool group)
      : Button(words), count_(count), chosen_(chosen) {
    if (!chosen || !group || !list.edits_) return;
    dots_.onClick = [this, &list, words] { list.desk_.groupMenu(list.shelf_, words, dots_); };
    dots_.setTooltip("Rename or delete this group");
    dots_.setTitle("The group's menu");
    addAndMakeVisible(dots_);
  }
  void resized() override { dots_.setBounds(getWidth() - 40, 3, 28, getHeight() - 6); }
  void paintButton(juce::Graphics &g, bool over, bool) override {
    const Theme &theme = themeOf(*this);
    const float wide = static_cast<float>(getWidth()), y = static_cast<float>(getHeight()) / 2 + 5;
    if (chosen_ || over) theme.row(g, getLocalBounds().toFloat(), chosen_);
    theme.write(g, getName(), theme.text(13), chosen_ ? Theme::kText : Theme::kText2, 20, y,
                wide - 66);
    if (count_ >= 0 && !dots_.isVisible())
      theme.write(g, juce::String(count_), theme.text(12), Theme::kText3, wide - 60, y, 40,
                  juce::Justification::right);
    if (hasKeyboardFocus(true)) theme.focus(g, getLocalBounds().toFloat().reduced(1));
  }
  const int count_;
  const bool chosen_;
  Dots dots_;
};

ShelfList::ShelfList(LibraryDesk &desk, bool edits) : desk_(desk), edits_(edits) {
  setInterceptsMouseClicks(false, true);
  addAndMakeVisible(groups_);
  addAndMakeVisible(items_);
  items_.walked = [this](juce::Button &row) {
    if (const auto *its = dynamic_cast<ItemRow *>(&row); its != nullptr && walked)
      walked(juce::File(its->its.file));
  };
}

void ShelfList::place(juce::Rectangle<int> groups, juce::Rectangle<int> items) {
  groups_.setBounds(groups);
  items_.setBounds(items);
}

void ShelfList::show(Shelf shelf) {
  shelf_ = shelf;
  chosen_ = juce::File();
  items_.setViewPosition(0, 0);
  show(Show::all, {});
}

void ShelfList::show(Show which, const juce::String &group) {
  which_ = which;
  group_ = group;
  refresh();
}

void ShelfList::find(const juce::String &words) {
  sought_ = words.trim();
  refresh();
}

void ShelfList::choose(const juce::File &file) {
  chosen_ = file;
  refresh();
}

void ShelfList::reveal() {
  for (const juce::Button *row : items_.buttons())
    if (const auto *its = dynamic_cast<const ItemRow *>(row);
        its != nullptr && its->its.file == chosen_ &&
        (row->getY() < items_.getViewPositionY() ||
         row->getBottom() > items_.getViewPositionY() + items_.getHeight()))
      items_.setViewPosition(0, row->getY() - items_.getHeight() / 3);
}

void ShelfList::refresh() {
  const Library &all = library();
  if (which_ == Show::group && !all.groups().contains(group_)) which_ = Show::all;
  const auto count = [&](const std::function<bool(const Library::Item &)> &in) {
    return static_cast<int>(std::count_if(all.items().begin(), all.items().end(), in));
  };
  const int groupsAt = groups_.getViewPositionY(), itemsAt = items_.getViewPositionY();
  const bool keys = items_.hasKeyboardFocus(true);
  groups_.clear();
  const auto group = [&](const juce::String &words, int many, Show which, const juce::String &its) {
    const bool chosen = which_ == which && (which != Show::group || group_ == its);
    auto row = std::make_unique<GroupRow>(*this, words, many, chosen, which == Show::group);
    row->onClick = [this, which, its] { show(which, its); };
    groups_.add(std::move(row), kGroup);
  };
  group("All", count([](const auto &) { return true; }), Show::all, {});
  group("Favourites", count([](const auto &its) { return its.star; }), Show::favourites, {});
  if (edits_ || !all.groups().isEmpty()) groups_.heading("Groups");
  for (const juce::String &each : all.groups())
    group(each, count([&](const auto &its) { return its.group == each; }), Show::group, each);
  if (edits_) {
    auto fresh = std::make_unique<GroupRow>(*this, "+ New group...", -1, false, false);
    fresh->onClick = [this] {
      desk_.newGroup(shelf_, [this](const juce::String &made) { show(Show::group, made); });
    };
    groups_.add(std::move(fresh), kGroup);
  }
  groups_.setViewPosition(0, groupsAt);

  items_.clear();
  there_ = false;
  juce::Component *its = nullptr;
  for (const Library::Item &each : all.items()) {
    if (!found(each, sought_) || (which_ == Show::favourites && !each.star) ||
        (which_ == Show::group && each.group != group_))
      continue;
    const bool chosen = each.file == chosen_;
    there_ = there_ || chosen;
    // a pedal's type; the others' group
    const juce::String right = shelf_ != Shelf::pedals ? each.group
                               : each.types.isEmpty()  ? juce::String()
                                                       : art::wordOf(each.types);
    auto row = std::make_unique<ItemRow>(desk_, each, right.isEmpty() ? " " : right, chosen,
                                         changed && changed(each));
    row->onClick = [this, file = each.file] {
      if (picked) picked(juce::File(file));
    };
    row->twice = [this, file = each.file] {
      if (twice) twice(juce::File(file));
    };
    if (chosen) its = row.get();
    items_.add(std::move(row), ItemRow::high(shelf_));
  }
  items_.setViewPosition(0, itemsAt);
  if (keys && its != nullptr) its->grabKeyboardFocus();
  repaint();
}

void ShelfList::paint(juce::Graphics &g) {
  if (items_.high() > 0) return;
  const bool bare = library().items().empty();
  juce::AttributedString words(library().gone()       ? folderGone(library())
                               : bare                 ? empty
                               : sought_.isNotEmpty() ? juce::String("Nothing called that.")
                                                      : juce::String("Nothing here."));
  words.setFont(themeOf(*this).text(13));
  words.setColour(themeOf(*this).colour(Theme::kText2));
  words.setLineSpacing(3);
  words.draw(g, items_.getBounds().toFloat().reduced(20, 14).withHeight(120));
}

}  // namespace player
