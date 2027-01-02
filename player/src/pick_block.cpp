#include "pick_block.h"

#include "art.h"
#include "newer.h"
#include "wav.h"

namespace player {
namespace {
constexpr int kPickWide = 900, kPickHigh = 590, kHead = 58, kGroupsWide = 180, kSideWide = 240,
              kFoot = 60;
constexpr int kSettles = 150;  // ms on a row the arrows have come to, before it's heard

juce::String hertz(double rate) { return juce::String(rate / 1000) + " kHz"; }
}  // namespace

PickBlock::PickBlock(Desk &desk, LibraryDesk &library, Kind kind, int id, size_t place,
                     std::function<void(int)> kept)
    : Sheet(builtIn(kind) ? "built-in block" : about(shelfOf(kind)).one, kPickWide, kPickHigh),
      desk_(desk),
      kind_(kind),
      old_(id),
      place_(place),
      kept_(std::move(kept)),
      id_(id),
      list_(library, false),
      find_(juce::String("Find ") + about(shelfOf(kind)).a,
            juce::String("Find ") + about(shelfOf(kind)).a) {
  const ShelfIs &shelf = about(shelfOf(kind));
  const Entry *old = desk.rig().find(id);
  const juce::String global = desk.rig().global() && paired(kind) ? "global " : "";
  if (builtIn(kind))
    title_ = "Add a built-in block";
  else if (old == nullptr)
    title_ = global.isEmpty() ? juce::String("Add ") + shelf.a
                              : "Add a global " + juce::String(shelf.one);
  else
    title_ = kind == Kind::pedal ? "Replace " + desk.rig().nameOf(*old)
                                 : "Change the " + global + shelf.one;
  if (paired(kind))
    foot_ =
        "Captures and IRs may have terms of their own. You're responsible for them if you share "
        "this one in a preset.";
  else if (old != nullptr)
    foot_ =
        "Another version of the same circuit keeps its knobs and switches where they are. Any "
        "other pedal starts as its file has it.";
  else
    foot_ = "Goes in where it does best. Drag it along the chain afterwards.";
  setTitle(title_);
  opensLatest(latest_);
  addChildComponent(latest_);

  find_.onTextChange = [this] { list_.find(find_.getText()); };
  list_.empty = "No " + shelf.many() +
                " in your library yet. From a file... plays one from anywhere. To keep it here, "
                "choose Add to library in its three dots afterwards.";
  list_.picked = [this](const juce::File &file) { hear(file); };
  list_.walked = [this](const juce::File &file) {
    walked_ = file;
    startTimer(kSettles);
  };
  list_.twice = [this](const juce::File &file) {
    if (file != list_.chosen() || isTimerRunning()) hear(file);
    if (add_->isEnabled()) keep();
  };
  file_.onClick = [this, &shelf] {
    desk_.choose({"Open " + juce::String(shelf.a), shelf.pattern(), shelf.lastFolder(), {}, false},
                 [safe = SafePointer<PickBlock>(this)](const juce::File &file) {
                   if (safe != nullptr) safe->hear(file);
                 });
  };
  builtIns_.picked = [this](Kind which) { hear(which); };
  builtIns_.twice = [this](Kind) {
    if (add_->isEnabled()) keep();
  };
  builtIns_.refresh(desk.rig().first(Kind::reverb) != nullptr);
  if (builtIn(kind))
    addAndMakeVisible(builtIns_);
  else
    for (juce::Component *each : std::initializer_list<juce::Component *>{&find_, &file_, &list_})
      addAndMakeVisible(each);
  add_ = &answer(old == nullptr ? "Add" : "Replace", true, [this] { keep(); });
  cancel_ = &answer("Cancel", false, [this] { cancel(); });

  if (!builtIn(kind)) list_.show(shelfOf(kind));
  if (old != nullptr && old->source.data != nullptr) {
    if (old->problem.isEmpty()) was_ = old->source.checksum;
    if (const Library::Item *its = library.library(shelf.shelf).holding(old->source))
      list_.choose(its->file);
  }
  show();
  resized();
  list_.reveal();
}

void PickBlock::begin() {
  if (builtIn(kind_))
    builtIns_.buttons()[0]->grabKeyboardFocus();
  else
    find_.grabKeyboardFocus();
}

void PickBlock::back() {
  desk_.attempt([](Rig &rig) { rig.giveUp(); });
  id_ = old_;
}

void PickBlock::hear(const juce::File &file) {
  stopTimer();
  wrong_ = {};
  bool newer = false;
  try {
    Source source = readSource(file);
    if (was_.isNotEmpty() && source.checksum == was_)
      back();
    else
      desk_.attempt([&](Rig &rig) {
        id_ = rig.tryOut(kind_, old_, std::move(source), place_);
        if (old_ == 0 && !paired(kind_)) rig.settle(id_);  // by its type
      });
  } catch (const std::runtime_error &why) {
    wrong_ = why.what();
    newer = dynamic_cast<const Newer *>(&why) != nullptr;
    name_ = file.getFileNameWithoutExtension();
    back();
  }
  latest_.setVisible(newer);
  list_.choose(file);
  show();
}

void PickBlock::hear(Kind builtIn) {
  // it's heard already
  if (const Entry *its = desk_.rig().find(id_); its != nullptr && its->kind == builtIn) return;
  wrong_ = {};
  try {
    desk_.attempt([&](Rig &rig) {  // each where it belongs, whichever was tried before it
      id_ = rig.tryOut(builtIn, old_, {}, rig.usualPlace(builtIn));
      rig.settle(id_);
    });
  } catch (const std::runtime_error &why) {
    wrong_ = why.what();
    name_ = aboutBuiltIn(builtIn).name;
    back();
  }
  show();
}

void PickBlock::keep() {
  stopTimer();
  desk_.attempt([](Rig &rig) { rig.keepTried(); });
  kept_(id_);
}

void PickBlock::cancel() {
  stopTimer();
  back();
  Sheet::cancel();
}

std::vector<PickBlock::Fact> PickBlock::factsOf(const Entry &its) {
  std::vector<Fact> out;
  const auto say = [&](const char *what, const juce::String &is) {
    if (is.trim().isNotEmpty()) out.push_back({what, is.trim()});
  };
  if (its.kind == Kind::pedal) {
    juce::StringArray types, controls;
    for (const juce::String &each : its.types) types.add(art::wordOf(juce::StringArray(each)));
    for (const Control &each : its.controls) controls.add(each.name);
    say("Type", types.joinIntoString(", "));
    say("Circuit", variant(its.name));
    say("Controls", controls.joinIntoString(", "));
    return out;
  }
  if (builtIn(its.kind)) {
    const BuiltIn &about = aboutBuiltIn(its.kind);
    for (const BuiltIn::Fact &each : about.facts)
      if (each.what != nullptr) say(each.what, each.is);
    say("Goes best", about.goes);
    return out;
  }
  say("File", its.source.called);
  if (its.source.data == nullptr) return out;
  if (its.kind == Kind::amp) {
    const juce::var capture = juce::JSON::parse(its.source.data->toString()),
                    about = capture["metadata"];
    say("Amp", about["gear_make"].toString() + " " + about["gear_model"].toString());
    const juce::String tone = about["tone_type"].toString().replaceCharacter('_', ' ');
    say("Tone", tone.substring(0, 1).toUpperCase() + tone.substring(1));
    say("Made by", about["modeled_by"].toString());
    if (const double rate = capture["sample_rate"]; rate > 0) say("Made at", hertz(rate));
  } else {
    try {
      const Audio audio = readWav(*its.source.data, 60);
      say("Made at", hertz(audio.rate));
      say("Length", juce::String(juce::roundToInt(
                        1000.0 * static_cast<double>(audio.samples.size()) / audio.rate)) +
                        " ms");
    } catch (const std::runtime_error &) {  // said by its block
    }
  }
  return out;
}

void PickBlock::show() {
  facts_.clear();
  if (wrong_.isEmpty()) {
    name_ = {};
    if (const Entry *its = desk_.rig().find(id_)) {
      name_ = shortName(its->name);
      facts_ = factsOf(*its);
      if (kind_ != Kind::pedal) name_ = its->name;
    }
  }
  add_->setEnabled(desk_.rig().trying());
  repaint();
}

void PickBlock::resized() {
  if (cancel_ == nullptr) return;
  const int wide = getWidth(), high = getHeight(), side = wide - kSideWide;
  file_.setBounds(wide - 122, 14, 110, 30);
  find_.setBounds(wide - 362, 13, 230, 32);
  const int foot = high - kFoot, right = wide - 18, adds = old_ == 0 ? 58 : 82;
  add_->setBounds(right - adds, foot + 15, adds, 30);
  cancel_->setBounds(right - adds - 8 - 74, foot + 15, 74, 30);
  latest_.setBounds(side + 20, foot - 46, kSideWide - 40, 30);
  builtIns_.setBounds(1, kHead + 10, side - 1, foot - kHead - 10);
  list_.setBounds(0, kHead + 10, side, foot - kHead - 10);
  list_.place({1, 0, kGroupsWide - 1, list_.getHeight()},
              {kGroupsWide + 1, 0, side - kGroupsWide - 1, list_.getHeight()});
}

void PickBlock::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const float wide = static_cast<float>(getWidth()), foot = static_cast<float>(getHeight() - kFoot),
              side = wide - kSideWide;
  theme.window(g, getLocalBounds().toFloat());
  theme.write(g, title_, theme.title(21, false), Theme::kText, 22, 37, wide - 400);
  theme.rule(g, {0, kHead, wide, 1});
  theme.rule(g, {0, foot, wide, 1});
  if (!builtIn(kind_)) theme.rule(g, {kGroupsWide, kHead, 1, foot - kHead});
  theme.rule(g, {side, kHead, 1, foot - kHead});

  // several lines when it needs them; how far down they reach
  const auto lines = [&](const juce::String &words, const juce::Font &font, Theme::Tone colour,
                         float x, float y, float room) {
    juce::AttributedString all(words);
    all.setFont(font);
    all.setColour(theme.colour(colour));
    all.setLineSpacing(3);
    juce::TextLayout layout;
    layout.createLayout(all, room);
    layout.draw(g, {x, y, room, std::min(layout.getHeight() + 1, foot - y - 8)});
    return y + layout.getHeight();
  };
  lines(foot_, theme.text(12), Theme::kText2, 18,
        foot + (juce::GlyphArrangement::getStringWidth(theme.text(12), foot_) > wide - 230 ? 14.0f
                                                                                           : 23.0f),
        wide - 230);

  const float x = side + 20, room = kSideWide - 40;
  if (name_.isEmpty()) {
    lines("Click one to hear it in the chain.", theme.text(13), Theme::kText2, x, kHead + 22, room);
    return;
  }
  float y = lines(name_, theme.title(19, false), Theme::kText, x, kHead + 18, room) + 12;
  if (wrong_.isNotEmpty()) {
    theme.write(g, juce::String::charToString(0x25b2) + " Can't be played", theme.text(13),
                Theme::kWarning, x, y + 11, room);
    lines(wrong_, theme.text(12), Theme::kText2, x, y + 24, room);
    return;
  }
  if (const Entry *its = desk_.rig().find(id_)) {
    const bool heard = its->heard() && its->on;
    theme.lamp(g, {x + 5, y + 7}, heard);
    theme.write(g,
                its->problem.isNotEmpty() ? "Not playing"
                : heard                   ? "Playing now"
                                          : "Bypassed: not heard",
                theme.text(12), heard ? Theme::kOk : Theme::kText2, x + 17, y + 11, room - 17);
    y += 28;
  }
  for (const Fact &each : facts_) {
    if (y > foot - 24) break;
    theme.write(g, each.what, theme.text(12), Theme::kText3, x, y + 11, 70);
    y = lines(each.is, theme.text(12), Theme::kText, x + 74, y, room - 74) + 9;
  }
}

}  // namespace player
