#include "window.h"

#include <algorithm>
#include <stdexcept>

namespace player {
namespace {

using Area = juce::Rectangle<float>;
constexpr float kGap = 14, kEdge = 28;
constexpr float kTop = 54, kBar = 114, kBoxes = 172, kStatus = 38, kBoxWide = 490;
const char *const kCard = "sound card", *const kInterface = "interface dBu", *const kRig = "rig";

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

void sayWhyNot(const std::exception &why) {
  juce::AlertWindow::showMessageBoxAsync(juce::MessageBoxIconType::WarningIcon, "That didn't work", why.what());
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

Main::Main(juce::PropertiesFile &settings, Sound &sound, juce::AudioDeviceManager *cards)
    : settings_(settings), sound_(sound), cards_(cards), status_(sound) {
  setLookAndFeel(&theme_);
  juce::LookAndFeel::setDefaultLookAndFeel(&theme_);  // for the menus and what's asked
  card_.getProperties().set("quiet", true);
  card_.onClick = [this] { openSoundCard(); };
  addAndMakeVisible(all_);
  for (juce::Component *part : std::initializer_list<juce::Component *>{&card_, &chain_, &panel_, &amp_, &cab_, &volume_, &status_})
    all_.addAndMakeVisible(part);
  all_.addChildComponent(adding_);

  Rig &rig = sound_.rig;
  rig.chain.setInterfaceLevel(settings_.getDoubleValue(kInterface, kDefaultDbu));
  rig.setVolume(-12);
  if (const juce::var last = juce::JSON::parse(settings_.getValue(kRig)); last.isObject()) rig.load(last, {});
  for (const Entry &each : rig.blocks())
    if (open_ == kNothing && (each.kind == Kind::pedal || each.kind == Kind::eq)) open_ = shown_ = each.id;
  saved_ = juce::JSON::toString(rig.state().state, true);

  if (cards_ != nullptr) {
    const std::unique_ptr<juce::XmlElement> card = settings_.getXmlValue(kCard);
    cards_->initialise(1, 2, card.get(), true);
    cards_->addAudioCallback(&sound_);
  }
  refresh();
  setSize(kWide, kHigh);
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
  put(card_, {wide - 124, 12, 96, 30});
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
  put(amp_, {kEdge, boxes, kBoxWide, kBoxes});
  put(cab_, {kEdge + kBoxWide + kGap, boxes, kBoxWide, kBoxes});
  const float last = kEdge + 2 * (kBoxWide + kGap);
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
  juce::String muted;
  for (const Entry &each : rig().blocks())
    if (rig().muted(each.id)) muted << each.id << " ";
  if (muted != muted_) {
    muted_ = muted;
    refresh();
  }
  if (++ticks_ % 20 == 0) remember();
}

void Main::remember() {
  const juce::String now = juce::JSON::toString(rig().state().state, true);
  if (now != saved_) settings_.setValue(kRig, now);
  saved_ = now;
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
    sayWhyNot(why);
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
  const juce::String key = juce::String(wordOf(kind)) + " folder";
  chooser_ = std::make_unique<juce::FileChooser>("Open " + juce::String(kind == Kind::amp ? "an " : "a ") + wordOf(kind),
                                                 juce::File(settings_.getValue(key)), patternOf(kind));
  chooser_->launchAsync(juce::FileBrowserComponent::openMode | juce::FileBrowserComponent::canSelectFiles,
                        [this, key, how = std::move(how)](const juce::FileChooser &chosen) {
                          const juce::File file = chosen.getResult();
                          if (file == juce::File()) return;
                          settings_.setValue(key, file.getParentDirectory().getFullPathName());
                          change([&](Rig &rig) { how(rig, file); });
                        });
}

void Main::add(Kind kind) {
  const std::vector<Entry> &blocks = rig().blocks();
  const auto before = [&](std::initializer_list<Kind> kinds) {
    const auto at = std::find_if(blocks.begin(), blocks.end(), [&](const Entry &each) {
      return std::find(kinds.begin(), kinds.end(), each.kind) != kinds.end();
    });
    return static_cast<size_t>(at - blocks.begin());
  };
  if (kind == Kind::eq)
    return change([this, place = blocks.size()](Rig &rig) { open_ = shown_ = rig.addEq(place); });
  if (const Entry *old = rig().first(kind); old != nullptr && kind != Kind::pedal) return replace(old->id);
  // A pedal goes before the amp when there is one, an amp before the cab: where they nearly always
  // belong. They can be dragged.
  const size_t place = kind == Kind::pedal ? before({Kind::amp, Kind::cab}) : kind == Kind::amp ? before({Kind::cab}) : blocks.size();
  ask(kind, [this, kind, place](Rig &rig, const juce::File &file) {
    open_ = rig.add(kind, file, place);
    if (kind == Kind::pedal) shown_ = open_;
  });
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
  menu.addSeparator();
  if (its->kind != Kind::eq) menu.addItem("Replace...", [this, id] { replace(id); });
  if ((its->kind == Kind::pedal || its->kind == Kind::eq) && its->problem.isEmpty())
    menu.addItem("Duplicate", does([this, id](Rig &rig) { open_ = shown_ = rig.duplicate(id); }));
  menu.addSeparator();
  menu.addItem("Remove", does([id](Rig &rig) { rig.remove(id); }));
  menu.showMenuAsync(juce::PopupMenu::Options().withTargetComponent(at));
}

}  // namespace player
