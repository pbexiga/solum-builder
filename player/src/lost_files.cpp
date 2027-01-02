#include "lost_files.h"

namespace player {
namespace {

juce::String count(size_t many) {
  const char *const words[] = {"No",  "One",   "Two",   "Three", "Four", "Five",
                               "Six", "Seven", "Eight", "Nine",  "Ten"};
  return many < std::size(words) ? juce::String(words[many]) : juce::String(static_cast<int>(many));
}

const char *wordOf(Kind kind) {
  return kind == Kind::amp ? "Amp" : kind == Kind::cab ? "Cab" : "Pedal";
}

}  // namespace

// One file: what it is, what's known of it, and what can be done.
class LostFiles::Card : public juce::Component {
 public:
  Card(LostFiles &window, size_t which)
      : window_(window),
        which_(which),
        locate_("Find it..."),
        swap_("Replace..."),
        leave_("Leave out"),
        anyway_("Use it anyway") {
    const juce::String name = file().called;
    locate_.setTooltip("Where " + name + " is now");
    swap_.setTooltip("Another in its place, with the knobs as they are");
    leave_.setTooltip("Its block stays, and the sound goes past it");
    locate_.onClick = [this] { window_.locate(which_, true); };
    swap_.onClick = [this] { window_.locate(which_, false); };
    leave_.onClick = [this] { window_.answer(which_, Answer::leftOut, {}); };
    anyway_.onClick = [this] { window_.answer(which_, Answer::anyway, its().lost.other); };
    for (juce::TextButton *each : {&locate_, &swap_, &leave_, &anyway_}) {
      each->setTitle(each->getButtonText() + " " + name);
      addAndMakeVisible(each);
    }
    addAndMakeVisible(said_);
    refresh();
  }
  void refresh() {
    const Answer now = its().answer;
    // the one chosen is lit; until one is, the one that's likeliest
    locate_.setToggleState(now == Answer::none || now == Answer::found, juce::dontSendNotification);
    swap_.setToggleState(now == Answer::swapped, juce::dontSendNotification);
    leave_.setToggleState(now == Answer::leftOut, juce::dontSendNotification);
    anyway_.setToggleState(now == Answer::anyway, juce::dontSendNotification);
    anyway_.setVisible(its().lost.other.data != nullptr);
    said_.say(words());
    repaint();
  }
  void resized() override {
    said_.setBounds(14, 36, getWidth() - 28, 20);
    int x = 14;
    for (const auto &[button, width] :
         {std::pair{&locate_, 84}, {&swap_, 84}, {&leave_, 92}, {&anyway_, 120}}) {
      button->setBounds(x, 61, width, 30);
      x += width + 8;
    }
  }
  void paint(juce::Graphics &g) override {
    const Theme &theme = themeOf(*this);
    const bool done = its().answer != Answer::none;
    theme.panel(g, getLocalBounds().toFloat());
    if (done)
      theme.lamp(g, {19, 21}, true);
    else
      theme.write(g, juce::String::charToString(0x25b2), theme.text(13), Theme::kWarning, 14, 26,
                  20);
    const float room = static_cast<float>(getWidth()) - 100;
    theme.write(g, file().called, theme.text(13), Theme::kText, 34, 26, room);
    const float end =
        std::min(room, juce::GlyphArrangement::getStringWidth(theme.text(13), file().called));
    theme.write(g, wordOf(its().kind), theme.text(12), Theme::kText3, 43 + end, 26, 60);
  }
  static constexpr int kHigh = 105;

 private:
  const File &its() const { return window_.files_[which_]; }
  const Source &file() const { return window_.preset_.holds.files[its().lost.which]; }
  juce::String words() const {
    switch (its().answer) {
      case Answer::found:
        return "Found.";
      case Answer::swapped:
        return "Replaced by " + its().source.called + ".";
      case Answer::anyway:
        return "Using " + its().source.called + ", though it isn't the same one.";
      case Answer::leftOut:
        return "Left out: the sound goes past it.";
      case Answer::kept:
        return "Keeping " + its().source.name() + ", as it's set now.";
      case Answer::none:
        break;
    }
    if (its().said.isNotEmpty()) return its().said;
    if (its().lost.other.data != nullptr)
      return "A file with this name was found, but it isn't the same one.";
    return "It isn't where it was, nor beside the preset.";
  }

  LostFiles &window_;
  const size_t which_;
  juce::TextButton locate_, swap_, leave_, anyway_;
  Words said_{{}, Theme::kText2, 12};
};

LostFiles::LostFiles(Desk &desk, Preset preset, std::vector<Lost> lost,
                     std::function<void(const Preset &)> open)
    : Sheet(count(lost.size()) + (lost.size() == 1 ? " file isn't" : " files aren't") +
                " in this preset",
            560),
      desk_(desk),
      preset_(std::move(preset)) {
  bool sent = true;  // exported: only pedals always go with it
  for (Lost &each : lost) {
    File file;
    file.kind = each.kind == "amp" ? Kind::amp : each.kind == "cab" ? Kind::cab : Kind::pedal;
    sent = sent && file.kind != Kind::pedal;
    file.lost = std::move(each);
    files_.push_back(std::move(file));
  }
  juce::String words = preset_.name + (sent ? " was exported" : " was saved") + " without " +
                       (files_.size() == 1 ? "it." : "them.");
  if (!desk.rig().blocks().empty()) words << " Your current preset plays on until you choose.";
  say(words);
  // more than three scroll
  struct Cards : juce::Component {
    std::vector<std::unique_ptr<Card>> own;
  };
  auto all = std::make_unique<Cards>();
  auto view = std::make_unique<juce::Viewport>();
  const int each = Card::kHigh + kBetween, many = static_cast<int>(files_.size());
  all->setSize(many > 3 ? 500 : 512, many * each - kBetween);
  for (size_t k = 0; k < files_.size(); k++) {
    all->own.push_back(std::make_unique<Card>(*this, k));
    cards_.push_back(all->own.back().get());
    cards_.back()->setBounds(0, static_cast<int>(k) * each, all->getWidth(), Card::kHigh);
    all->addAndMakeVisible(*cards_.back());
  }
  view->setViewedComponent(all.release(), true);
  view->setScrollBarsShown(true, false);
  view->setScrollBarThickness(10);
  row(std::move(view), std::min(many, 3) * each - kBetween + (many > 3 ? 40 : 0));

  open_ = &Sheet::answer("Open", true, [this, open = std::move(open)] { open(answered()); });
  Sheet::answer("Cancel", false, [this] { cancel(); });
  bool amp = false, cab = false;
  for (const File &file : files_) {
    amp = amp || (file.kind == Kind::amp && canKeep(file));
    cab = cab || (file.kind == Kind::cab && canKeep(file));
  }
  if (amp || cab)
    aside(juce::String("Keep the ") +
              (amp && cab ? "amp and cab"
               : amp      ? "amp"
                          : "cab") +
              " I have now",
          [this] { keepMine(); });
  refresh();
}

bool LostFiles::canKeep(const File &file) const {
  const Entry *mine = file.kind == Kind::pedal ? nullptr : desk_.rig().first(file.kind);
  return mine != nullptr && mine->problem.isEmpty();
}

void LostFiles::keepMine() {
  for (File &file : files_) {
    if (!canKeep(file)) continue;
    const Entry *mine = desk_.rig().first(file.kind);
    file.answer = Answer::kept;
    file.source = mine->source;
    auto *controls = new juce::DynamicObject();
    for (const Control &control : mine->controls) controls->setProperty(control.ref, control.at);
    file.controls = controls;
  }
  refresh();
}

void LostFiles::answer(size_t which, Answer answer, const Source &source) {
  File &file = files_[which];
  file.said = {};
  if (answer != Answer::leftOut) try {
      Rig::check(file.kind, source);
    } catch (const std::runtime_error &why) {
      file.answer = Answer::none;
      file.said = why.what();
      return refresh();
    }
  file.answer = answer;
  file.source = source;
  refresh();
}

void LostFiles::locate(size_t which, bool same) {
  const Source &wanted = preset_.holds.files[files_[which].lost.which];
  const Kind kind = files_[which].kind;
  Desk::Wanted ask;
  ask.title = same ? "Find " + wanted.called : "Replace " + wanted.called + " with";
  ask.pattern = about(shelfOf(kind)).pattern();
  ask.folder = about(shelfOf(kind)).lastFolder();
  desk_.choose(ask, [safe = SafePointer<LostFiles>(this), which, same](const juce::File &chosen) {
    if (safe == nullptr) return;
    File &file = safe->files_[which];
    Source source;
    try {
      source = readSource(chosen);
    } catch (const std::runtime_error &why) {
      file.said = why.what();
      return safe->refresh();
    }
    const Source &asked = safe->preset_.holds.files[file.lost.which];
    if (!same) return safe->answer(which, Answer::swapped, source);
    if (source.checksum == asked.checksum) {
      source.called = asked.called;
      return safe->answer(which, Answer::found, source);
    }
    file.answer = Answer::none;
    file.lost.other = source;
    file.said = source.called + " isn't the same one.";
    safe->refresh();
  });
}

void LostFiles::refresh() {
  bool all = true;
  for (const File &file : files_) all = all && file.answer != Answer::none;
  open_->setEnabled(all);
  for (Card *card : cards_) card->refresh();
}

Preset LostFiles::answered() const {
  Preset out = preset_;
  out.holds.state = preset_.holds.state.clone();
  for (const File &file : files_) {
    Source &its = out.holds.files[file.lost.which];
    if (file.answer == Answer::leftOut)
      its.leftOut = true;
    else
      its = file.source;
    if (file.answer != Answer::kept) continue;
    if (const juce::Array<juce::var> *blocks = out.holds.state["blocks"].getArray())
      for (const juce::var &block : *blocks)
        if (block.hasProperty("file") &&
            static_cast<int>(block["file"]) == static_cast<int>(file.lost.which))
          block.getDynamicObject()->setProperty("controls", file.controls);
  }
  return out;
}

}  // namespace player
