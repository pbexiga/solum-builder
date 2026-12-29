#include "window.h"

#include <algorithm>
#include <optional>
#include <stdexcept>

namespace player {
namespace {

using Area = juce::Rectangle<float>;
constexpr float kGap = 14, kEdge = 28;
constexpr float kTop = 54, kBar = 114, kBoxes = 172, kStatus = 38, kAmpWide = 580, kCabWide = 374;
const char *const kCard = "sound card", *const kInterface = "interface dBu";

const char *patternOf(Kind kind) {
  return kind == Kind::pedal ? "*.solum" : kind == Kind::amp ? "*.nam" : "*.wav";
}
const char *wordOf(Kind kind) { return kind == Kind::pedal ? "pedal" : kind == Kind::amp ? "amp" : "cab"; }

// So the ring that shows where the keyboard is comes with Tab, not with a click.
void leaveFocus(juce::Component &in) {
  for (juce::Component *each : in.getChildren()) {
    if (dynamic_cast<juce::Button *>(each) != nullptr) each->setMouseClickGrabsKeyboardFocus(false);
    leaveFocus(*each);
  }
}

// What a file dragged in is; none of them: null.
std::optional<Kind> kindOf(const juce::File &file) {
  for (const Kind kind : {Kind::pedal, Kind::amp, Kind::cab})
    if (file.hasFileExtension(patternOf(kind) + 1)) return kind;
  return {};
}

}  // namespace

// ---- the line along the bottom ----

void Status::show(CardSays card, double delay) {
  card_ = std::move(card);
  delay_ = delay;
  repaint();
}

juce::String Status::getTooltip() {
  return "Load: how much of the time a buffer lasts the player needs to work it out. Near 100 % at worst, the "
         "sound breaks up. Delay: from the guitar to the speakers, as the sound card tells it. Break-ups: buffers "
         "that came too late. Click to count again.";
}

void Status::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  g.setColour(juce::Colour(Theme::kLine));
  g.fillRect(0, 0, getWidth(), 1);
  const float y = 20;
  const auto dim = [&](const juce::String &words, float x) {
    theme.write(g, words, theme.text(12), Theme::kText2, x, y, 200);
  };
  const auto figure = [&](const juce::String &words, float x) {
    theme.write(g, words, theme.figures(13), Theme::kText, x, y, 80);
  };
  const auto percent = [](double share) { return juce::String(juce::roundToInt(100 * share)) + " %"; };
  const double now = card_.plays ? sound_.load.now() : 0, worst = card_.plays ? sound_.load.worst() : 0;
  dim("Player load", 24);
  figure(percent(now), 98);
  dim(percent(worst) + " at worst", 146);
  const Area bar(240, y - 9, 110, 8);
  g.setColour(juce::Colour(Theme::kWell));
  g.fillRoundedRectangle(bar, 4);
  g.setColour(juce::Colour(Theme::kAccent));
  g.fillRoundedRectangle(bar.withWidth(bar.getWidth() * static_cast<float>(std::min(1.0, now))), 4);
  g.setColour(juce::Colour(Theme::kText));
  g.fillRect(bar.withWidth(2).translated(bar.getWidth() * static_cast<float>(std::min(1.0, worst)) - 1, 0));
  dim("Delay", 380);
  figure(delay_ < 0 ? "-" : juce::String(1000 * delay_, 1) + " ms", 420);
  dim("Break-ups", 496);
  figure(juce::String(card_.plays ? sound_.load.late() : 0), 562);
  const float wide = static_cast<float>(getWidth());
  theme.write(g, card_.words, theme.text(12), card_.plays ? Theme::kText2 : Theme::kWarning, 640, y, wide - 664,
              juce::Justification::right);
}

// ---- the window ----

Main::Main(juce::PropertiesFile &settings, Sound &sound, juce::AudioDeviceManager *cards, const juce::File &library)
    : settings_(settings), sound_(sound), cards_(cards),
      presets_(*this, sound.rig, settings, library, settings.getFile().getParentDirectory()), status_(sound) {
  setLookAndFeel(&theme_);
  juce::LookAndFeel::setDefaultLookAndFeel(&theme_);  // for the menus and what's asked
  for (juce::TextButton *each : {&card_, &advanced_}) each->getProperties().set("quiet", true);
  name_.getProperties().set("list", true);
  name_.setTooltip("Your presets");
  name_.onClick = [this] { presets_.toggleList(); };
  save_.onClick = [this] { presets_.save(); };
  advanced_.onClick = [this] { presets_.advanced(); };
  card_.onClick = [this] { openSoundCard(); };
  addAndMakeVisible(all_);
  for (juce::Component *part : std::initializer_list<juce::Component *>{&name_, &save_, &card_, &advanced_, &chain_, &panel_, &amp_, &cab_, &volume_, &status_})
    all_.addAndMakeVisible(part);
  for (juce::Component *over : std::initializer_list<juce::Component *>{&adding_, &presets_.list, &presets_.sheets}) all_.addChildComponent(over);

  Rig &rig = sound_.rig;
  rig.chain.setInterfaceLevel(settings_.getDoubleValue(kInterface, kDefaultDbu));
  setSize(kWide, kHigh);
  presets_.begin();

  if (cards_ != nullptr) {
    const std::unique_ptr<juce::XmlElement> card = settings_.getXmlValue(kCard);
    cards_->initialise(1, 2, card.get(), true);
    cards_->addAudioCallback(&sound_);
  }
  refresh();
  startTimerHz(10);
}

Main::~Main() {
  stopTimer();
  if (cards_ != nullptr) cards_->removeAudioCallback(&sound_);
  remember();
  juce::LookAndFeel::setDefaultLookAndFeel(nullptr);
  setLookAndFeel(nullptr);
}

void Main::resized() {
  const float scale = std::min(static_cast<float>(getWidth()) / kWide, static_cast<float>(getHeight()) / kHigh);
  if (scale <= 0) return;
  all_.setTransform(juce::AffineTransform::scale(scale));
  all_.setBounds(0, 0, juce::roundToInt(std::ceil(static_cast<float>(getWidth()) / scale)),
                 juce::roundToInt(std::ceil(static_cast<float>(getHeight()) / scale)));
}

void Main::place() {
  const float wide = static_cast<float>(all_.getWidth()), high = static_cast<float>(all_.getHeight());
  const auto put = [](juce::Component &part, Area area) { part.setBounds(area.toNearestInt()); };
  put(card_, {wide - 190, 12, 90, 30});
  put(advanced_, {wide - 98, 12, 82, 30});
  const float named = std::min(260.0f, juce::GlyphArrangement::getStringWidth(theme_.text(13), name_.getButtonText()) + 44);
  put(name_, {263, 13, named, 28});
  const float marked = mark_.isEmpty() ? 0 : juce::GlyphArrangement::getStringWidth(theme_.text(12), mark_) + 26;
  put(save_, {263 + named + 10 + marked, 13, 56, 28});
  for (juce::Component *over : std::initializer_list<juce::Component *>{&presets_.list, &presets_.sheets}) put(*over, {0, 0, wide, high});
  put(chain_, {0, kTop, wide, kBar});
  const float top = kTop + kBar + kGap, boxes = high - kStatus - kGap - kBoxes;
  put(adding_, {0, 0, wide, high});
  adding_.hang(chain_.plus().x, {0, kTop + kBar, wide, high - kStatus - kTop - kBar});
  for (juce::Component *part : std::initializer_list<juce::Component *>{&amp_, &cab_, &volume_}) part->setVisible(!empty());
  if (empty()) put(panel_, {kEdge, top, wide - 2 * kEdge, high - kStatus - kGap - top});
  else put(panel_, {kEdge, top, kPanelWide, boxes - kGap - top});
  const float right = kEdge + kPanelWide + kGap, each = (boxes - 2 * kGap - top) / 2;
  scope_ = {right, top, wide - kEdge - right, each};
  spectrum_ = scope_.translated(0, each + kGap);
  put(amp_, {kEdge, boxes, kAmpWide, kBoxes});
  put(cab_, {kEdge + kAmpWide + kGap, boxes, kCabWide, kBoxes});
  const float last = kEdge + kAmpWide + kCabWide + 2 * kGap;
  put(volume_, {last, boxes, wide - kEdge - last, kBoxes});
  put(status_, {0, high - kStatus, wide, kStatus});
}

void Main::paint(juce::Graphics &g) { g.fillAll(juce::Colour(Theme::kBack)); }

void Main::draw(juce::Graphics &g) {
  theme_.logo(g, {18, 11, 32, 32});
  const auto spaced = [&](const char *word, bool light, juce::uint32 colour, float x) {
    theme_.write(g, word, theme_.title(15, light).withExtraKerningFactor(.25f), colour, x, 33, 140);
  };
  spaced("SOLUM", false, Theme::kText, 60);
  spaced("PLAYER", true, Theme::kText2, 156);
  g.setColour(juce::Colour(Theme::kLine));
  g.fillRect(250, 12, 1, 30);
  if (mark_.isNotEmpty()) {
    const float x = static_cast<float>(name_.getRight()) + 11;
    const juce::uint32 colour = dirty_ ? Theme::kWarning : Theme::kText2;
    g.setColour(juce::Colour(colour));
    if (dirty_) g.fillEllipse(x, 23, 9, 9);
    else g.drawEllipse(x + .5f, 23.5f, 8, 8, 1.2f);
    theme_.write(g, mark_, theme_.text(12), colour, x + 14, 31, 160);
  }
  if (mute_) {
    const Area out(static_cast<float>(all_.getWidth()) - 394, 10, 198, 34);
    g.setColour(juce::Colour(Theme::kError));
    g.drawRoundedRectangle(out.reduced(.5f), 4, 1);
    theme_.centred(g, "Muted", theme_.text(13, true), Theme::kError, out.getCentreX(), 32, 190);
  }
  if (empty()) return;
  for (const auto &[name, area] : {std::pair{"SCOPE", scope_}, {"SPECTRUM", spectrum_}}) {
    theme_.panel(g, area);
    theme_.write(g, name, theme_.title(13, false).withExtraKerningFactor(.08f), Theme::kText2, area.getX() + 20,
                 area.getY() + 26, 200);
    theme_.centred(g, "Not built yet", theme_.text(12), Theme::kText3, area.getCentreX(), area.getCentreY() + 4, 200);
  }
}

void Main::refresh() {
  if (open_ > 0 && rig().find(open_) == nullptr) open_ = kNothing;
  if (shown_ > 0 && rig().find(shown_) == nullptr) shown_ = kNothing;
  if (shown_ == kNothing)  // the first there is, if any
    for (const Entry &each : rig().blocks())
      if (shown_ == kNothing && (each.kind == Kind::pedal || each.kind == Kind::eq)) shown_ = each.id;
  if (open_ == kNothing) open_ = shown_;
  showMark();
  chain_.refresh();
  panel_.show(shown_);
  amp_.refresh();
  cab_.refresh();
  volume_.refresh();
  adding_.refresh();
  if (all_.getWidth() > 0) place();
  all_.repaint();
  leaveFocus(all_);
}

void Main::showStatus() {
  if (cards_ == nullptr) return status_.show({false, "No sound card"}, -1);
  const CardSays says = saysOf(*cards_, sound_);
  double delay = -1;
  if (juce::AudioIODevice *device = cards_->getCurrentAudioDevice(); device != nullptr && says.plays)
    delay = (device->getInputLatencyInSamples() + device->getOutputLatencyInSamples() + rig().delay()) / kRate;
  status_.show(says, delay);
}

void Main::timerCallback() {
  sound_.rig.tidy();
  showStatus();
  showMark();
  juce::String muted;
  for (const Entry &each : rig().blocks())
    if (rig().muted(each.id)) muted << each.id << " ";
  if (muted != muted_) {
    muted_ = muted;
    refresh();
  }
  if (++ticks_ % 20 == 0) remember();
}

// The preset's name, and what there is to say of it.
void Main::showMark() {
  using Mark = Session::Mark;
  const Session &session = presets_.session();
  const Mark mark = session.mark();
  const juce::String name = session.name().isEmpty() ? juce::String("New preset") : session.name();
  const juce::String said = mark == Mark::changed      ? "changed"
                            : mark == Mark::neverSaved ? "never saved"
                            : mark == Mark::elsewhere  ? "not in your library"
                                                       : "";
  if (name == name_.getButtonText() && said == mark_) return;
  name_.setButtonText(name);
  mark_ = said;
  dirty_ = mark == Mark::changed || mark == Mark::neverSaved;
  save_.setEnabled(mark != Mark::none);
  presets_.list.refresh();
  if (all_.getWidth() > 0) place();
  all_.repaint();
}

void Main::remember() {
  presets_.remember();
  if (cards_ != nullptr)
    if (const auto card = cards_->createStateXml()) settings_.setValue(kCard, card.get());
}

void Main::openSoundCard() {
  if (cards_ == nullptr) return;
  juce::DialogWindow::LaunchOptions window;
  window.content.setOwned(new SoundCard(*cards_, settings_.getDoubleValue(kInterface, kDefaultDbu), [this](double dbu) {
    sound_.rig.chain.setInterfaceLevel(dbu);
    settings_.setValue(kInterface, dbu);
  }));
  window.dialogTitle = "Sound card";
  window.dialogBackgroundColour = juce::Colour(Theme::kBack);
  window.useNativeTitleBar = true;
  window.resizable = false;
  window.launchAsync();
}

// ---- what the parts ask ----

void Main::turn(int id, size_t control, double place) { sound_.rig.turn(id, control, place); }

void Main::change(const std::function<void(Rig &)> &how) {
  try {
    how(sound_.rig);
  } catch (const std::runtime_error &why) {
    presets_.sheets.tell("That didn't work", why.what());
  }
  // not at once: what's asking may be what the change does away with
  juce::MessageManager::callAsync([safe = SafePointer<Main>(this)] { if (safe != nullptr) safe->refresh(); });
}

void Main::open(int id) {
  const Entry *its = rig().find(id);
  open_ = id;
  if (its == nullptr || its->kind == Kind::pedal || its->kind == Kind::eq) shown_ = id;
  refresh();
}

void Main::ask(Kind kind, std::function<void(Rig &, const juce::File &)> how) {
  choose({"Open " + juce::String(kind == Kind::amp ? "an " : "a ") + wordOf(kind), patternOf(kind), juce::String(wordOf(kind)) + " folder", {}, false},
         [this, how = std::move(how)](const juce::File &file) { change([&](Rig &rig) { how(rig, file); }); });
}

// A pedal goes before the amp when there is one, an amp before the cab: where they nearly always
// belong. They can be dragged.
size_t Main::usualPlace(Kind kind) const {
  const std::vector<Entry> &blocks = rig().blocks();
  const auto at = std::find_if(blocks.begin(), blocks.end(), [&](const Entry &each) {
    return (each.kind == Kind::amp && kind == Kind::pedal) || (each.kind == Kind::cab && (kind == Kind::pedal || kind == Kind::amp));
  });
  return static_cast<size_t>(at - blocks.begin());
}

void Main::put(Kind kind, const juce::File &file, size_t place) {
  change([&](Rig &rig) {
    open_ = rig.add(kind, file, place);
    if (kind == Kind::pedal) shown_ = open_;
  });
}

void Main::add(Kind kind) {
  if (kind == Kind::eq)
    return change([this](Rig &rig) { open_ = shown_ = rig.addEq(rig.blocks().size()); });
  if (const Entry *old = rig().first(kind); old != nullptr && kind != Kind::pedal) return replace(old->id);
  ask(kind, [this, kind](Rig &, const juce::File &file) { put(kind, file, usualPlace(kind)); });
}

void Main::replace(int id) {
  const Entry *its = rig().find(id);
  if (its != nullptr) ask(its->kind, [id](Rig &rig, const juce::File &file) { rig.replace(id, file); });
}

void Main::toggleAdd() {
  if (empty()) return panel_.begin();  // the same boxes are there already
  adding_.open(!adding_.isOpen());
}

void Main::menu(int id, juce::Component &at) {
  const Entry *its = rig().find(id);
  if (its == nullptr) return;
  const auto does = [this](std::function<void(Rig &)> how) { return [this, how = std::move(how)] { change(how); }; };
  juce::PopupMenu menu;
  menu.addItem(its->out ? "Put back" : "Take out", does([id, out = !its->out](Rig &rig) { rig.takeOut(id, out); }));
  if (its->kind == Kind::pedal && its->bypass < 0 && its->problem.isEmpty()) {
    juce::PopupMenu bypass;
    bypass.addItem("True bypass", true, !its->buffered, does([id](Rig &rig) { rig.setBuffered(id, false); }));
    bypass.addItem("Buffered bypass", true, its->buffered, does([id](Rig &rig) { rig.setBuffered(id, true); }));
    menu.addSubMenu(its->buffered ? "Bypass: buffered" : "Bypass: true", bypass);
  }
  if (its->global) {
    juce::PopupMenu use;
    presets_.useMenu(use);
    menu.addSubMenu("Use in this preset", use);
  }
  menu.addSeparator();
  if (its->kind == Kind::pedal && its->source.data != nullptr)
    menu.addItem("Save this pedal as...", [this, source = its->source] {
      choose({"Save " + source.name(), "*.solum", "pedal folder", juce::File::getCurrentWorkingDirectory().getChildFile(source.called), true},
             [this, source](const juce::File &file) {
               if (!file.replaceWithData(source.data->getData(), source.data->getSize()))
                 presets_.sheets.tell("That didn't work", "The pedal couldn't be saved there.");
             });
    });
  if (its->kind != Kind::eq) menu.addItem("Replace...", [this, id] { replace(id); });
  if ((its->kind == Kind::pedal || its->kind == Kind::eq) && its->problem.isEmpty())
    menu.addItem("Duplicate", does([this, id](Rig &rig) { open_ = shown_ = rig.duplicate(id); }));
  menu.addSeparator();
  menu.addItem("Remove", does([id](Rig &rig) { rig.remove(id); }));
  pop(std::move(menu), at);
}

void Main::setMute(bool on) {
  mute_ = on;
  sound_.rig.chain.setMute(on);
  refresh();
}

void Main::pop(juce::PopupMenu menu, juce::Component &at) {
  if (popped) popped(std::move(menu), at);
  else menu.showMenuAsync(juce::PopupMenu::Options().withTargetComponent(at));
}

void Main::choose(const Wanted &wanted, std::function<void(const juce::File &)> then) {
  if (chosen) return chosen(wanted, std::move(then));
  const juce::File last(settings_.getValue(wanted.folder));
  const juce::File first = wanted.first == juce::File() || last == juce::File() ? (last == juce::File() ? wanted.first : last)
                                                                                : last.getChildFile(wanted.first.getFileName());
  chooser_ = std::make_unique<juce::FileChooser>(wanted.title, first, wanted.pattern);
  using Browser = juce::FileBrowserComponent;
  chooser_->launchAsync((wanted.save ? Browser::saveMode | Browser::warnAboutOverwriting : Browser::openMode) | Browser::canSelectFiles,
                        [this, key = wanted.folder, then = std::move(then)](const juce::FileChooser &its) {
                          const juce::File file = its.getResult();
                          if (file == juce::File()) return;
                          settings_.setValue(key, file.getParentDirectory().getFullPathName());
                          then(file);
                        });
}

bool Main::keyPressed(const juce::KeyPress &key) {
  if (key != juce::KeyPress('s', juce::ModifierKeys::commandModifier, 0) || presets_.sheets.any()) return false;
  if (save_.isEnabled()) presets_.save();
  return true;
}

// ---- files dragged in ----

bool Main::isInterestedInFileDrag(const juce::StringArray &files) {
  const juce::File file(files[0]);
  return !presets_.sheets.any() && (file.hasFileExtension(kPresetEnding) || kindOf(file).has_value());
}

ChainBar::Aim Main::aimAt(const juce::File &file, juce::Point<int> at) const {
  using Aim = ChainBar::Aim;
  const std::optional<Kind> kind = kindOf(file);
  if (!kind) return {Aim::whole, 0, 0};
  if (*kind != Kind::pedal) {
    const Entry *old = rig().first(*kind);
    return old != nullptr ? Aim{Aim::over, 0, old->id} : Aim{Aim::between, usualPlace(*kind), 0};
  }
  const juce::Point<int> in = chain_.getLocalPoint(this, at);
  if (!chain_.getLocalBounds().contains(in)) return {Aim::between, usualPlace(Kind::pedal), 0};
  const Aim aim = chain_.aimAt(static_cast<float>(in.x));
  const Entry *over = rig().find(aim.id);
  if (aim.what != Aim::over || (over != nullptr && over->kind == Kind::pedal)) return aim;
  return {Aim::between, static_cast<size_t>(over - rig().blocks().data()), 0};  // only a pedal gives way to a pedal
}

void Main::aim(const ChainBar::Aim &at, const juce::File &file) {
  const std::optional<Kind> kind = at.what == ChainBar::Aim::nowhere ? std::nullopt : kindOf(file);
  chain_.show(at);
  amp_.aim(kind == Kind::amp);
  cab_.aim(kind == Kind::cab);
}

void Main::fileDragMove(const juce::StringArray &files, int x, int y) { aim(aimAt(juce::File(files[0]), {x, y}), juce::File(files[0])); }

void Main::filesDropped(const juce::StringArray &files, int x, int y) {
  const juce::File file(files[0]);
  const ChainBar::Aim at = aimAt(file, {x, y});
  aim({}, {});
  adding_.open(false);
  presets_.list.open(false);
  const std::optional<Kind> kind = kindOf(file);
  if (!kind) return presets_.openPreset(file);
  if (at.what != ChainBar::Aim::over) return put(*kind, file, at.place);
  presets_.sheets.ask("Replace " + rig().find(at.id)->name + "?", file.getFileNameWithoutExtension() + " takes its place.", "Replace",
                      [this, id = at.id, file] { change([&](Rig &rig) { rig.replace(id, file); }); });
}

}  // namespace player
