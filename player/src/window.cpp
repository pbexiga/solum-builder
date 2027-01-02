#include "window.h"

#include <algorithm>
#include <optional>
#include <stdexcept>

#include "about.h"
#include "calm.h"
#include "pedal_file.h"
#include "quality.h"

namespace player {
namespace {

using Area = juce::Rectangle<float>;
constexpr float kGap = 14, kEdge = 28, kHoleRound = Theme::kHoleRound;
constexpr float kTop = 54, kBar = 114, kBoxes = 172, kStatus = 38, kAmpWide = 587, kCabWide = 377;
constexpr int kComputer = 350;  // the end of the line along the bottom
const char *const kCard = "sound card", *const kInterface = "interface dBu",
                  *const kExact = "interface dBu, exact", *const kCores = "cores",
                  *const kLowLatency = "low latency", *const kExpanded = "eq expanded",
                  *const kTheme = "theme", *const kLive = "live waves",
                  *const kPlays = "plays anyway";

// So the ring that shows where the keyboard is comes with Tab, not with a click.
void leaveFocus(juce::Component &in) {
  for (juce::Component *each : in.getChildren()) {
    if (dynamic_cast<juce::Button *>(each) != nullptr) each->setMouseClickGrabsKeyboardFocus(false);
    leaveFocus(*each);
  }
}

// What a file dragged in is; none of them: null.
std::optional<Kind> kindOf(const juce::File &file) {
  const std::optional<Shelf> shelf = shelfOf(file);
  if (!shelf || *shelf == Shelf::presets) return {};
  return kindOn(*shelf);
}

}  // namespace

// ---- the line along the bottom ----

Status::Status(Sound &sound) : sound_(sound) {
  delayed_.setTooltip(
      "From the guitar to the speakers, as the sound card tells it. Click to see where it comes "
      "from");
  delayed_.onClick = [this] {
    if (askedDelay) askedDelay();
  };
  addAndMakeVisible(delayed_);
}

void Status::resized() { delayed_.setBounds(466, 5, 112, getHeight() - 8); }

void Status::Delay::paintButton(juce::Graphics &g, bool over, bool) {
  const Theme &theme = themeOf(*this);
  const float y = 15;  // the line's own
  theme.write(g, "Delay", theme.text(12), over ? Theme::kText : Theme::kText2, 6, y, 40);
  theme.write(g, seconds < 0 ? juce::String("-") : juce::String(1000 * seconds, 1) + " ms",
              theme.figures(13), Theme::kText, 46, y, 66);
  if (hasKeyboardFocus(true)) theme.focus(g, getLocalBounds().toFloat());
}

void Status::show(CardSays card, double delay, int breakUps, Computer::Use computer) {
  card_ = std::move(card);
  delayed_.seconds = delay;
  cards_ = breakUps;
  before_ = std::min(before_, cards_);  // another card counts from nothing
  computer_ = computer;
  repaint();
}

int Status::breakUps() const { return std::max(sound_.load.late(), cards_ - before_); }

juce::String Status::warning() const {
  const Load &load = sound_.load;
  return load.tooMuch()                 ? "Too much"
         : load.breaking() > 0          ? "Breaking up"
         : load.recent() >= Load::kNear ? "Nearly full"
                                        : "";
}

juce::String Status::cores() const {
  const int now = sound_.cores.now();
  return card_.plays ? juce::String(now) + (now == 1 ? " core" : " cores") : juce::String();
}

bool Status::refused() const {
  return card_.plays && sound_.team.refused() && sound_.cores.choice != 1;
}

void Status::mouseUp(const juce::MouseEvent &) {
  if (sound_.load.tooMuch()) return;  // it'd play again
  sound_.load.startAgain();
  before_ = cards_;
}

juce::String Status::getTooltip() {
  if (computer_.known && card_.plays && getMouseXYRelative().x > getWidth() - kComputer)
    return "This computer: all its cores together, and every program on it. It can be nearly idle "
           "while the player has no time left.";
  return juce::String(
             "Player load: how much of the time a buffer lasts the player needs to work it out. At "
             "100 % the sound breaks "
             "up, even if the rest of the computer is idle. ") +
         juce::String(refused()
                          ? "Cores: the system didn't give the player all it asked for, with the "
                            "priority that sound needs. "
                          : "Cores: those working the sound out now; Advanced has the choice. ") +
         "Break-ups: buffers that came too late. Click to count again.";
}

void Status::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  theme.foot(g, getLocalBounds().toFloat());
  const float y = 20, wide = static_cast<float>(getWidth());
  const auto dim = [&](const juce::String &words, float x) {
    theme.write(g, words, theme.text(12), Theme::kText2, x, y, 200);
  };
  const auto figure = [&](const juce::String &words, float x, Theme::Tone colour = Theme::kText) {
    theme.write(g, words, theme.figures(13), colour, x, y, 80);
  };
  const auto percent = [](double share) {
    return juce::String(juce::roundToInt(100 * share)) + " %";
  };
  const Load &load = sound_.load;
  const double now = card_.plays ? load.now() : 0, worst = card_.plays ? load.worst() : 0;
  const juce::String warns = card_.plays ? warning() : juce::String();
  const bool red = load.tooMuch() || load.breaking() > 0;
  const Theme::Tone colour = warns.isEmpty() ? Theme::kText : red ? Theme::kError : Theme::kWarning;
  dim("Player load", 24);
  figure(percent(now), 98, colour);
  dim(percent(worst) + " at worst", 146);
  theme.load(g, {248, y - 9, 60, 8}, static_cast<float>(std::min(1.0, now)),
             static_cast<float>(std::min(1.0, worst)), warns.isEmpty() ? Theme::kAccent : colour);
  const juce::String mark = juce::String::charToString(0x25b2) + " ";
  theme.write(g, (refused() ? mark : juce::String()) + cores(), theme.text(12),
              refused() ? Theme::kWarning : Theme::kText2, 318, y, 56);
  if (warns.isNotEmpty()) theme.write(g, mark + warns, theme.text(12), colour, 376, y, 92);
  dim("Break-ups", 588);
  figure(juce::String(card_.plays ? breakUps() : 0), 654,
         warns.isNotEmpty() && red ? Theme::kError : Theme::kText);
  const bool room = computer_.known && card_.plays;  // what's wrong with the card needs the space
  const float right = room ? wide - kComputer : wide - 24;
  theme.write(g, card_.words, theme.text(12), card_.plays ? Theme::kText2 : Theme::kWarning, 706, y,
              right - 730, room ? juce::Justification::left : juce::Justification::right);
  if (!room) return;
  dim("This computer", right);
  figure(percent(computer_.cpu), right + 94);
  dim("CPU", right + 134);
  figure(juce::String(computer_.used, 1), right + 172);
  dim("of " + juce::String(juce::roundToInt(computer_.all)) + " GB memory", right + 210);
}

// ---- the window ----

Main::Main(juce::PropertiesFile &settings, Sound &sound, juce::AudioDeviceManager *cards,
           const juce::File &library)
    : settings_(settings),
      sound_(sound),
      cards_(cards != nullptr ? std::make_unique<Cards>(*cards, sound) : nullptr),
      presets_(*this, sound.rig, settings, library, settings.getFile().getParentDirectory()),
      views_(*this, sound.rig.chain, settings),
      status_(sound),
      globalEq_(sound.rig.chain, settings, [this] { refresh(); }),
      tuner_(sound.rig.chain, settings, [this] {
        hush();
        refresh();
      }) {
  theme_ = themeCalled(settings_.getValue(kTheme)).make();
  setLookAndFeel(theme_.get());
  juce::LookAndFeel::setDefaultLookAndFeel(theme_.get());  // for the menus and what's asked
  name_.getProperties().set("list", true);
  name_.setTooltip("Your presets");
  name_.onClick = [this] { presets_.toggleList(); };
  save_.onClick = [this] { presets_.save(); };
  advanced_.onClick = [this] { openAdvanced(); };
  card_.onClick = [this] { openSoundCard(); };
  global_.setTooltip(
      "An EQ for the room and your speakers, after every preset. Its lamp says it's on");
  global_.onClick = [this] { globalEq_.open(true); };
  tune_.setTooltip("Tune your guitar. It's heard before every pedal, whatever they do to it");
  tune_.onClick = [this] { tuner_.open(true); };
  status_.askedDelay = [this] { delay_.open(true); };
  addAndMakeVisible(all_);
  for (juce::Component *part : std::initializer_list<juce::Component *>{
           &name_, &save_, &tune_, &global_, &card_, &advanced_, &parts_})
    all_.addAndMakeVisible(part);
  for (juce::Component *part : std::initializer_list<juce::Component *>{
           &chain_, &views_, &under_, &panel_, &amp_, &cab_, &volume_, &status_})
    parts_.addAndMakeVisible(part);
  parts_.addMouseListener(this, true);
  under_.setVisible(false);
  showLive();
  all_.addChildComponent(glass_);
  all_.addChildComponent(drop_);
  addChildComponent(fade_);
  for (juce::Component *over : overs()) {
    all_.addChildComponent(over);
    over->addComponentListener(this);
  }
  presets_.sheets.changed = [this] { cover(); };
  chain_.fills = [this](int id) -> std::optional<float> {
    const Draining::Each *its = draining_.of(id);
    if (its == nullptr) return {};
    Draining::Each alone = *its;
    if (!its->open) alone.box = nullptr;  // by itself, as its box is
    return lineOf(alone) - static_cast<float>(chain_.getY());
  };
  chain_.adds = [this] {
    return ChainBar::Adds{adding_.sheet() - chain_.getPosition().toFloat(), adding_.way()};
  };
  drop_.moved = [this] {
    if (theme_->manner.flows > 0) all_.repaint(0, 0, all_.getWidth(), juce::roundToInt(kTop) + 32);
  };
  chain_.rests = [this] {
    settled();
    if (theme_->manner.flows > 0) parts_.repaint();
  };
  chain_.marks = [this] {
    if (theme_->manner.flows > 0) parts_.repaint();
  };
  views_.placed = [this] {
    if (theme_->manner.rises > 0 || theme_->manner.flows > 0)
      parts_.repaint(views_.getBounds().expanded(juce::roundToInt(kGap)));
  };

  Rig &rig = sound_.rig;
  rig.chain.setInterfaceLevel(settings_.getDoubleValue(kInterface, kInterfaceDbu));
  sound_.cores.choice = std::clamp(settings_.getIntValue(kCores), 0, 1 + Team::kHelpers);
  rig.setLowLatency(settings_.getBoolValue(kLowLatency, true));
  expanded_ = settings_.getBoolValue(kExpanded, false);
  setSize(kWide, kHigh);
  presets_.begin();

  if (cards_ != nullptr) {
    const std::unique_ptr<juce::XmlElement> card = settings_.getXmlValue(kCard);
    starting_ = card == nullptr;
    hush();
    cards_->begin(card.get());
  }
  refresh();
  looked_ = juce::Time::getMillisecondCounterHiRes();
  startTimerHz(30);
}

Main::~Main() {
  stopTimer();
  grown();
  for (juce::Component *over : overs()) over->removeComponentListener(this);
  presets_.sheets.changed = nullptr;
  remember();
  cards_.reset();
  juce::LookAndFeel::setDefaultLookAndFeel(nullptr);
  setLookAndFeel(nullptr);
}

void Main::wear(std::unique_ptr<Theme> theme) {
  grown();
  passing_.stop();  // its pictures are in the one before
  flowing_.stop();
  draining_.stop();
  drop_.stop();
  std::swap(theme_, theme);  // the one before goes once nothing has it
  juce::LookAndFeel::setDefaultLookAndFeel(theme_.get());
  setLookAndFeel(theme_.get());
  refresh();
}

void Main::resized() {
  const float scale =
      std::min(static_cast<float>(getWidth()) / kWide, static_cast<float>(getHeight()) / kHigh);
  if (scale <= 0) return;
  draining_.stop();
  all_.setTransform(juce::AffineTransform::scale(scale));
  all_.setBounds(0, 0, juce::roundToInt(std::ceil(static_cast<float>(getWidth()) / scale)),
                 juce::roundToInt(std::ceil(static_cast<float>(getHeight()) / scale)));
  fade_.setTransform(all_.getTransform());
  fade_.setBounds(all_.getBounds());
}

void Main::place() {
  const float wide = static_cast<float>(all_.getWidth()),
              high = static_cast<float>(all_.getHeight());
  const auto put = [](juce::Component &part, Area area) { part.setBounds(area.toNearestInt()); };
  put(tune_, {wide - 384, 12, 68, 30});
  put(global_, {wide - 308, 12, 104, 30});
  put(card_, {wide - 196, 12, 90, 30});
  put(advanced_, {wide - 98, 12, 82, 30});
  const float named = std::min(
      260.0f, juce::GlyphArrangement::getStringWidth(theme_->text(13), name_.getButtonText()) + 44);
  put(name_, {263, 13, named, 28});
  const float marked =
      mark_.isEmpty() ? 0 : juce::GlyphArrangement::getStringWidth(theme_->text(12), mark_) + 26;
  put(save_, {263 + named + 10 + marked, 13, 56, 28});
  put(parts_, {0, 0, wide, high});
  put(drop_, {0, kTop, wide, high - kTop});
  for (juce::Component *over : overs()) put(*over, {0, 0, wide, high});
  put(chain_, {0, kTop, wide, kBar});
  const float top = kTop + kBar + kGap, boxes = high - kStatus - kGap - kBoxes;
  adding_.hang(chain_.plusBox() + chain_.getPosition().toFloat(), juce::roundToInt(kTop + kBar));
  for (juce::Component *part : std::initializer_list<juce::Component *>{&amp_, &cab_, &volume_})
    part->setVisible(!empty());
  views_.setVisible(!empty() && (!expanded() || grows_));
  if (empty())
    put(panel_, {kEdge, top, wide - 2 * kEdge, high - kStatus - kGap - top});
  else
    put(panel_, {kEdge, top, expanded() ? wide - 2 * kEdge : kPanelWide, boxes - kGap - top});
  panelAt_ = panel_.getBounds();
  wide_ = expanded();
  const float right = kEdge + kPanelWide + kGap;
  put(views_, {right, top, wide - kEdge - right, boxes - kGap - top});
  ampAt_ = Area(kEdge, boxes, kAmpWide, kBoxes).toNearestInt();
  cabAt_ = Area(kEdge + kAmpWide + kGap, boxes, kCabWide, kBoxes).toNearestInt();
  stand();
  const float last = kEdge + kAmpWide + kCabWide + 2 * kGap;
  put(volume_, {last, boxes, wide - kEdge - last, kBoxes});
  put(status_, {0, high - kStatus, wide, kStatus});
  delay_.hang({466, status_.getY() - 6});
  tuner_.hang(tune_.getBounds().getCentreX(), juce::roundToInt(kTop));
  globalEq_.hang({all_.getWidth() - juce::roundToInt(kEdge), juce::roundToInt(kTop)});
  cover();
}

// From the top left corner of the boxes, as the knobs' shadows have it. Its beams go through the
// middle of the card, of the views and of Volume, whether they're there or not.
Light Main::light() const {
  const Area views = views_.getBounds().toFloat(), volume = volume_.getBounds().toFloat();
  const juce::Point<float> lamp(kEdge, views.getY());
  Light its{lamp, lamp.getDistanceFrom(volume.getBottomRight()), {}};
  for (const auto &through :
       {views.getCentre().withX(kEdge + kPanelWide / 2), views.getCentre(), volume.getCentre()})
    its.beams.push_back(through.getDotProduct(Light::kAlong));
  return its;
}

// Where a box is seen, swollen or not.
static Area seenAt(const juce::Component &box) {
  return box.getBounds().toFloat().transformedBy(box.getTransform());
}

void Main::stand() {
  const auto put = [this](juce::Component &box, juce::Rectangle<int> at, int id) {
    const int up =
        id == kNothing ? 0 : juce::roundToInt(static_cast<float>(theme_->manner.rises) * inUse(id));
    box.setBounds(at.translated(-up, -up));
    box.setTransform(theme_->swollen(box.getBounds().toFloat(), id == kNothing ? 0 : inUse(id)));
  };
  const auto only = [this](Kind kind) {
    const Entry *its = rig().first(kind);
    return its == nullptr ? kNothing : its->id;
  };
  if (!grows_) put(panel_, panelAt_, empty() ? kNothing : shown_);
  put(amp_, ampAt_, only(Kind::amp));
  put(cab_, cabAt_, only(Kind::cab));
}

// Only what's seen to change is drawn again: the views over the cards take long to draw.
void Main::moved() {
  const bool slides = passing_.slides();
  panel_.setAlpha(slides ? 0.0f : 1.0f);
  const bool views = slides && hides_;
  views_.setAlpha(views ? 0.0f : 1.0f);
  if (all_.getWidth() <= 0 || theme_->manner.rises == 0) return;
  stand();
  amp_.repaint();
  cab_.repaint();
  const int gap = juce::roundToInt(kGap), wide = parts_.getWidth();
  const juce::Rectangle<int> row = panelAt_.expanded(gap).withX(0).withWidth(wide);
  if (!slides || views || !views_.isVisible()) return parts_.repaint(row);
  constexpr int kRoundEnd = 20;  // the views' corners, which the cards are seen in
  parts_.repaint(row.withRight(views_.getX() + kRoundEnd));
  parts_.repaint(row.withLeft(views_.getRight() - kRoundEnd));
  for (const Area &box : views_.boxes())
    parts_.repaint((box + views_.getPosition().toFloat())
                       .getSmallestIntegerContainer()
                       .withTop(juce::roundToInt(box.getBottom()) + views_.getY() - kRoundEnd)
                       .expanded(0, gap));
}

void Main::Parts::childBoundsChanged(juce::Component *its) {  // its sides go past it
  if (of.theme_->manner.rises == 0 && !of.grows_) return;
  if (of.grows_ && its == &of.panel_)
    of.panel_.setTransform(of.theme_->swollen(of.panel_.getBounds().toFloat(), 1));
  const int past = of.grows_ && its == &of.panel_
                       ? Theme::kShade
                       : juce::roundToInt(kGap + of.theme_->manner.swells);
  repaint(its->getBoundsInParent().expanded(past));
  if (its == &of.panel_) repaint(of.panelAt_.expanded(past).withRight(getWidth()));
  if (of.grows_ && its == &of.panel_ && of.theme_->clear()) {
    // wider than the EQ where its tile is further right
    const juce::Rectangle<int> shape = of.shapeInUse().getBounds().getSmallestIntegerContainer();
    of.under_.setBounds(shape.withTop(of.panel_.getY()));
    of.under_.repaint();
    of.under_.setVisible(true);
  }
}

void Main::Under::paint(juce::Graphics &g) {
  g.setOrigin(-getPosition());
  Theme::Scene its = of.scene();
  g.reduceClipRegion(of.shapeInUse());
  its.panes.clear();  // the views are under it
  of.theme_->ground(g, its);
}

Passing::Cards Main::cards(bool views) {
  const juce::ScopedValueSetter<bool> plain(plain_, true);
  Passing::Cards out;
  const auto add = [&](juce::Component &its, juce::Rectangle<int> at, std::vector<Area> boxes,
                       int id) {
    out.push_back({photographed(its, its.getLocalBounds(), parts_), at.toFloat(), std::move(boxes),
                   &themeOf(its), id});
  };
  add(panel_, panelAt_, {panelAt_.toFloat()}, panel_.shown());
  if (!views || !views_.isVisible()) return out;
  std::vector<Area> boxes = views_.boxes();
  for (Area &each : boxes) each += views_.getPosition().toFloat();
  add(views_, views_.getBounds(), std::move(boxes), kNothing);
  return out;
}

// The box in use, with what joins it to its tile where the theme has that.
juce::Path Main::shapeInUse() const {
  juce::Path out;
  const std::vector<juce::Point<float>> points = theme_->outline(scene());
  if (points.empty()) {
    out.addRoundedRectangle(seenAt(panel_), theme_->manner.corner);
    return out;
  }
  out.startNewSubPath(points.front());
  for (const juce::Point<float> &each : points) out.lineTo(each);
  out.closeSubPath();
  return out;
}

void Main::Parts::paintOverChildren(juce::Graphics &g) {
  // the sides of the EQ that grows, over the views
  if (!of.grows_) return;
  const Area face = seenAt(of.panel_);
  juce::Path round = of.shapeInUse();
  round.addRectangle(getLocalBounds().toFloat().expanded(Theme::kShade));
  round.setUsingNonZeroWinding(false);
  const juce::Graphics::ScopedSaveState whole(g);
  g.reduceClipRegion(round);
  const float way = static_cast<float>(of.panel_.getWidth() - of.growth_.getStart()) /
                    static_cast<float>(std::max(1, of.growth_.getLength()));
  // none at either end
  of.theme_->cast(
      g, face, std::sqrt(std::sin(juce::MathConstants<float>::pi * juce::jlimit(0.0f, 1.0f, way))));
  themeOf(of.panel_).sides(g, face, static_cast<float>(of.panelAt_.getX() - of.panel_.getX()));
}

// From one pedal, built-in block or the guitar to another, both of them in the chain.
Passing::Cards Main::leaving(bool &views) {
  const int old = panel_.shown();
  const auto there = [this](int id) {
    return id == kGuitar || (id > 0 && rig().find(id) != nullptr);
  };
  if (theme_->manner.cards <= 0 || calm() || old == shown_ || !there(old) || !there(shown_) ||
      panelAt_.isEmpty())
    return {};
  views = wide_ || expanded();
  return cards(views);
}

// The top bar stays clear, as what hangs there hangs from its buttons, and so does the bottom line;
// the chain too while a block is added, to show where it goes.
void Main::cover() {
  const juce::Component *front = nullptr;
  for (juce::Component *each : all_.getChildren())
    for (const juce::Component *over : overs())
      if (each == over && isOpen(*over)) front = over;
  light(name_, front == &presets_.list);
  light(card_, presets_.sheets.has(soundCardOpen_));
  light(advanced_, presets_.sheets.has(advancedOpen_));
  drop();
  if (front == nullptr) return glass_.uncover();
  glass_.toBehind(const_cast<juce::Component *>(front));
  const int top = juce::roundToInt(front == &adding_ ? kTop + kBar : kTop),
            foot = juce::roundToInt(kStatus);
  glass_.cover(all_.getLocalBounds().withTrimmedTop(top).withTrimmedBottom(foot));
}

void Main::drop() {
  const bool flows = theme_->manner.flows > 0, fades = !flows && theme_->manner.drops <= 0;
  juce::Component *now = globalEq_.isVisible() ? static_cast<juce::Component *>(&globalEq_)
                         : tuner_.isVisible()  ? static_cast<juce::Component *>(&tuner_)
                                               : presets_.sheets.hanging();
  if (now == nullptr && flows && !presets_.sheets.any() && presets_.list.isVisible())
    now = &presets_.list;
  if (now == nullptr && fades)
    now = presets_.sheets.any()       ? presets_.sheets.last()
          : presets_.list.isVisible() ? static_cast<juce::Component *>(&presets_.list)
          : delay_.isVisible()        ? &delay_
                                      : nullptr;
  const auto where = [this, now] {
    return now == &delay_          ? delay_.box()
           : now == &globalEq_     ? globalEq_.box()
           : now == &tuner_        ? tuner_.box()
           : now == &presets_.list ? presets_.list.box()
                                   : now->getBounds();
  };
  if (now != nullptr && now == hangs_) {
    hangsAt_ = where();
    return;
  }
  const juce::Component::SafePointer<juce::Component> before = std::exchange(hangs_, now);
  const juce::Rectangle<int> there =
      std::exchange(hangsAt_, now == nullptr ? juce::Rectangle<int>() : where());
  if (flows) all_.repaint(0, 0, all_.getWidth(), juce::roundToInt(kTop) + 32);
  if (fades) {
    // what's behind them doesn't fade then
    if (calm() || (before != nullptr && now != nullptr) || (now == nullptr && adding_.isOpen()))
      return drop_.stop();
  } else if (calm() || presets_.sheets.any() != (now != nullptr && now != &globalEq_ &&
                                                 now != &tuner_ && now != &presets_.list))
    return drop_.stop();
  if (const juce::Component *its = now == nullptr ? nullptr : button())
    drop_.button = its->getBounds();
  const int top = flows || fades ? 0 : juce::roundToInt(kTop);
  drop_.setBounds(0, top, all_.getWidth(), all_.getHeight() - top);
  if (now != nullptr) return drop_.come(*now, where);
  if (before != nullptr) drop_.go(*before, there);
}

// Where the next one sets out from.
void Main::settled() {
  if (theme_->manner.flows <= 0) return;
  stood_ = scene();
  stood_.way = stood_.oldMuch = 1;
  outline_ = theme_->outline(stood_);
}

void Main::drawBehind(juce::Graphics &g) {
  g.fillAll(theme_->colour(Theme::kBack));
  const auto draw = [&g](juce::Component &its) {
    const juce::Graphics::ScopedSaveState kept(g);
    g.setOrigin(its.getPosition());
    its.paintEntireComponent(g, false);
  };
  draw(parts_);
  juce::Component *last = nullptr;  // the one in front, which isn't behind itself
  for (juce::Component *each : all_.getChildren())
    for (juce::Component *over : overs())
      if (each == over && isOpen(*over)) {
        if (last != nullptr) draw(*last);
        last = over;
      }
  if (last == &presets_.sheets) presets_.sheets.paintCovered(g);
}

Theme::Scene Main::scene() const {
  Theme::Scene out;
  out.all = all_.getLocalBounds().toFloat().withTrimmedTop(kTop);
  out.hole = out.all.withTrimmedTop(kBar).withTrimmedBottom(kStatus).reduced(kGap, 0);
  if (views_.isVisible())
    if (const Area free = views_.below(); !free.isEmpty()) {
      out.rest = free + views_.getPosition().toFloat();
      out.restMuch = views_.closed();
    }
  if (const Entry *its = rig().find(open_)) {
    out.look = art::lookOf(*its);
    out.lit = its->on && its->problem.isEmpty() && !rig().muted(open_);
  }
  const Entry *used = rig().find(marked());
  const Draining::Each *drains = draining_.of(open_);
  if (drains != nullptr && !draining_.begun()) out.lit = !drains->on;  // as it was
  flowing_.fill(out);
  for (const auto &[box, area] : standing()) out.panes.push_back({area, 1});
  if (flowing_.has(&views_))  // they come, or go
    for (const Area &each : views_.boxes())
      out.panes.push_back({each + views_.getPosition().toFloat(),
                           views_.isVisible() ? Theme::comes(out.way) : Theme::goes(out.way)});
  if (flowing_.moves())
    for (const Flowing::Box &each : flowing_.boxes())
      if (each.box != &views_)
        out.boxes.push_back({seenAt(*each.box), flowing_.inUse(each), each.to > 0});
  if (empty() || chain_.tab().isEmpty()) return out;
  const juce::Component &box = used == nullptr || !paired(used->kind)
                                   ? static_cast<const juce::Component &>(panel_)
                               : used->kind == Kind::amp ? amp_
                                                         : cab_;
  out.tab = chain_.tab() + chain_.getPosition().toFloat();
  out.box = seenAt(box);
  out.waves = used != nullptr && &box == &panel_ && used->kind != Kind::eq;
  out.reshapes = grows_ || chain_.tabMoves();
  if (grows_ && !growth_.isEmpty()) {
    out.narrow = out.box.withWidth(static_cast<float>(growth_.getStart()));
    out.wide = out.box.withWidth(static_cast<float>(growth_.getEnd()));
  }
  if (drains != nullptr && draining_.begun() && drains->open) {
    out.line = lineOf(*drains);
    out.full = draining_.full(*drains);
  }
  std::erase_if(out.panes, [&](const Theme::Scene::Pane &each) { return each.area == out.box; });
  return out;
}

std::vector<std::pair<const juce::Component *, Area>> Main::standing() const {
  std::vector<std::pair<const juce::Component *, Area>> boxes;
  const bool slides = passing_.slides();
  for (const juce::Component *each :
       std::initializer_list<const juce::Component *>{&panel_, &amp_, &cab_, &volume_})
    if (each->isVisible() && !flowing_.has(each) && !((slides || grows_) && each == &panel_))
      boxes.push_back({each, seenAt(*each)});
  if (views_.isVisible() && !flowing_.has(&views_) && !(slides && hides_))
    for (const Area &each : views_.boxes())
      boxes.push_back({&views_, each + views_.getPosition().toFloat()});
  return boxes;
}

void Main::drawUnder(juce::Graphics &g) {
  const auto boxes = standing();
  const bool slides = passing_.slides();
  const juce::Graphics::ScopedSaveState kept(g);
  // nothing of it is seen in a box: two meters that moved, say, leave nothing to draw
  if (!theme_->clear()) {
    for (const auto &[box, area] : boxes)
      g.excludeClipRegion(area.reduced(8).getLargestIntegerWithin());
    if (g.isClipEmpty()) return;
  }
  const Theme::Scene its = scene();
  const Area hole = its.hole;
  theme_->ground(g, its);
  flowing_.draw(g);
  draining_.draw(g, [this](const Draining::Each &each) { return lineOf(each); });
  const auto raised = [this](const juce::Component *box) {
    const juce::Rectangle<int> at = box == &panel_ ? panelAt_
                                    : box == &amp_ ? ampAt_
                                    : box == &cab_ ? cabAt_
                                                   : box->getBounds();
    return static_cast<float>(at.getX() - box->getX());
  };
  if (slides) {
    juce::Path in;
    in.addRoundedRectangle(hole.reduced(1), kHoleRound - 1);  // within its edge
    const juce::Graphics::ScopedSaveState whole(g);
    g.reduceClipRegion(in);
    // as much as `moved` draws again at the end
    g.reduceClipRegion(
        panelAt_.expanded(0, juce::roundToInt(kGap)).withX(0).withWidth(parts_.getWidth()));
    passing_.draw(g);
    if (!hides_) theme_->under(g, hole.withLeft(static_cast<float>(panelAt_.getRight())));
  }
  for (const auto &[box, area] : boxes)
    if (g.clipRegionIntersects(
            area.expanded(kGap + theme_->manner.swells).getSmallestIntegerContainer()))
      themeOf(*box).sides(g, area, raised(box));
}

void Main::paint(juce::Graphics &g) { g.fillAll(theme_->colour(Theme::kBack)); }

juce::Component *Main::button() const {
  Main &its = const_cast<Main &>(*this);
  if (globalEq_.isVisible()) return &its.global_;
  if (tuner_.isVisible()) return &its.tune_;
  if (presets_.sheets.has(soundCardOpen_)) return &its.card_;
  if (presets_.sheets.has(advancedOpen_)) return &its.advanced_;
  return presets_.list.isVisible() ? &its.name_ : nullptr;
}

void Main::drawTab(juce::Graphics &g) {
  if (drop_.moves())
    return theme_->hangs(g, drop_.button.toFloat(), drop_.area().toFloat(), drop_.out());
  if (const juce::Component *under = button(); under != nullptr && hangs_ != nullptr)
    theme_->hangs(g, under->getBounds().toFloat(), hangsAt_.toFloat());
}

// Where the tab is past either end of the window it goes on beside it, over its round corner.
void Main::Drawn::paintOverChildren(juce::Graphics &g) {
  const juce::Rectangle<int> at = of.drop_.moves() ? of.drop_.area() : of.hangsAt_;
  if (at.isEmpty() || of.theme_->manner.flows <= 0) return;
  const int edge = juce::roundToInt(kEdge);
  juce::RectangleList<int> beside({at.getRight() - 14, at.getY(), 14 + edge, 30});
  beside.add(at.getRight() - 28, at.getY(), 14, 6);  // no lower: what's in the window is under it
  beside.add(at.getX() - edge, at.getY(), edge + 14, 30);
  beside.add(at.getX() + 14, at.getY(), 14, 6);
  if (!g.getClipBounds().intersects(beside.getBounds())) return;
  const juce::Graphics::ScopedSaveState whole(g);
  g.reduceClipRegion(beside);
  of.drawTab(g);
}

void Main::draw(juce::Graphics &g) {
  drawTab(g);
  theme_->logo(g, {18, 11, 32, 32});
  const auto spaced = [&](const char *word, bool light, Theme::Tone colour, float x) {
    theme_->write(g, word, theme_->title(15, light).withExtraKerningFactor(.25f), colour, x, 33,
                  140);
  };
  spaced("SOLUM", false, Theme::kText, 60);
  spaced("PLAYER", true, Theme::kText2, 156);
  theme_->rule(g, {250, 12, 1, 30});
  if (mark_.isNotEmpty()) {
    const float x = static_cast<float>(name_.getRight()) + 11;
    const Theme::Tone colour = dirty_ ? Theme::kWarning : Theme::kText2;
    g.setColour(theme_->colour(colour));
    if (dirty_)
      g.fillEllipse(x, 23, 9, 9);
    else
      g.drawEllipse(x + .5f, 23.5f, 8, 8, 1.2f);
    theme_->write(g, mark_, theme_->text(12), colour, x + 14, 31, 160);
  }
}

// A box that has no ground of its own, so that what flows is seen through it.
Flowing::Picture Main::bared(juce::Component &box) {
  const juce::ScopedValueSetter<bool> bare(bare_, &box != &views_);
  return {photographed(box, box.getLocalBounds(), parts_), box.getBounds().toFloat()};
}

// `seen`: the panel, the amp, the cab and the views, whether `pictures` has each of them as it was.
void Main::flow(const Theme::Scene &before, std::vector<juce::Point<float>> from,
                std::vector<Flowing::Picture> pictures, std::array<bool, 4> seen) {
  const Theme::Scene now = scene();
  const std::array<juce::Component *, 4> all{&panel_, &amp_, &cab_, &views_};
  std::vector<Flowing::Box> boxes;
  for (size_t k = 0; k < all.size(); k++) {
    if (!seen[k]) continue;
    const Area area = all[k]->getBounds().toFloat();
    boxes.push_back({all[k], before.box.getPosition() == area.getPosition() ? 1.0f : 0.0f,
                     now.box.getPosition() == area.getPosition() ? 1.0f : 0.0f});
    if (!all[k]->isVisible()) continue;
    Flowing::Picture its = bared(*all[k]);
    its.stays = (k == 1 || k == 2) || (k == 0 && before.look == now.look &&
                                       before.box.getPosition() != now.box.getPosition());
    pictures.push_back(std::move(its));
  }
  flowing_.go(before, std::move(from), std::move(pictures), std::move(boxes), theme_->manner.flows);
}

void Main::flowed() {
  for (const Flowing::Box &each : flowing_.boxes())
    each.box->setAlpha(flowing_.moves() ? 0.0f : 1.0f);
  // not what's in the views, which take long to draw
  juce::RectangleList<int> changed(parts_.getLocalBounds()
                                       .withTrimmedTop(juce::roundToInt(kTop))
                                       .withTrimmedBottom(juce::roundToInt(kStatus)));
  constexpr int kRoundEnd = 20;
  if (views_.isVisible() && !flowing_.has(&views_) && !theme_->clear())
    for (const Area &box : views_.boxes())
      changed.subtract((box + views_.getPosition().toFloat()).toNearestInt().reduced(kRoundEnd));
  if (!theme_->clear()) changed.subtract(volume_.getBounds().reduced(kRoundEnd));
  for (const juce::Rectangle<int> &each : changed) parts_.repaint(each);
  if (!flowing_.moves()) draining_.begin();  // one that was switched meanwhile
}

// Its tile has its part of the way, and its box the rest.
float Main::lineOf(const Draining::Each &its) const {
  constexpr float kOfTile = .25f;
  const float much = draining_.full(its), bar = static_cast<float>(chain_.getY()),
              over = Theme::kRipple;
  const juce::Range<float> tile = ChainBar::tileHigh() + bar;
  const auto between = [](float from, float to, float way) { return from + (to - from) * way; };
  if (its.box == nullptr) return between(tile.getStart() - over, tile.getEnd() + over, much);
  if (!its.open) return between(its.area.getY() - over, its.area.getBottom() + over, much);
  return much < kOfTile ? between(tile.getStart() - over, tile.getEnd(), much / kOfTile)
                        : between(tile.getEnd(), its.area.getBottom() + over,
                                  (much - kOfTile) / (1 - kOfTile));
}

std::vector<Draining::Each> Main::switched() {
  std::vector<Draining::Each> out;
  std::map<int, bool> now;
  for (const Entry &each : rig().blocks()) {
    const bool lit = each.on && each.problem.isEmpty() && !rig().muted(each.id);
    now[each.id] = lit;
    const auto was = lit_.find(each.id);
    if (was == lit_.end() || was->second == lit || each.on != lit) continue;
    if (theme_->manner.flows <= 0 || calm() || grows_) continue;
    juce::Component *box = panel_.shown() == each.id && shown_ == each.id                ? &panel_
                           : !paired(each.kind) || rig().first(each.kind)->id != each.id ? nullptr
                           : each.kind == Kind::amp ? static_cast<juce::Component *>(&amp_)
                                                    : &cab_;
    if (box != nullptr && !box->isVisible()) box = nullptr;
    Draining::Each its{each.id, lit, box, box != nullptr && marked() == each.id};
    if (box != nullptr) (lit ? its.empty : its.full) = bared(*box).image;
    out.push_back(std::move(its));
  }
  lit_ = std::move(now);
  return out;
}

void Main::drained() {
  bool boxes = draining_.all().empty();
  for (const Draining::Each &each : draining_.all()) {
    if (each.box == nullptr) continue;
    boxes = true;
    each.box->setAlpha(draining_.has(each.box) ? 0.0f : 1.0f);
  }
  if (!boxes) return chain_.repaint();
  parts_.repaint(parts_.getLocalBounds()
                     .withTrimmedTop(juce::roundToInt(kTop))
                     .withTrimmedBottom(juce::roundToInt(kStatus)));
}

void Main::refresh() {
  for (juce::Component *over : overs()) wearIn(*over, theme_->windows());
  if (open_ > 0 && rig().find(open_) == nullptr) open_ = kNothing;
  if (shown_ > 0 && rig().find(shown_) == nullptr) shown_ = kNothing;
  if (shown_ == kNothing)  // the first there is, if any
    for (const Entry &each : rig().blocks())
      if (shown_ == kNothing && !paired(each.kind)) shown_ = each.id;
  if (open_ == kNothing) open_ = shown_;
  const bool flows = theme_->manner.flows > 0;
  Theme::Scene was = stood_;
  std::vector<juce::Point<float>> shape = outline_;
  std::vector<Flowing::Picture> pictures;
  std::array<bool, 4> seen{};
  const bool wasThere = panel_.shown() == kGuitar || rig().find(panel_.shown()) != nullptr;
  const bool wideNow = expanded();
  if (flows && flowing_.moves()) {
    const Theme::Scene now = scene();
    was = now;  // its art may have come only so far
    was.oldMuch = now.look != now.oldLook || now.lit != now.oldLit ? Theme::comes(now.way) : 1;
    shape = theme_->outline(now);
  }
  const bool flowsNow = flows && !calm() && !grows_ && !panelAt_.isEmpty() && !empty() &&
                        panel_.shown() != kNothing &&
                        (marked() != marks_ || panel_.shown() != shown_);
  std::vector<Draining::Each> turned = switched();
  if (flowsNow) {
    turned.clear();
    draining_.stop();
    pictures = flowing_.left();
    const auto usedBy = [&](Kind kind) {
      const Entry *its = rig().first(kind);
      return its != nullptr && (its->id == marks_) != (its->id == marked());
    };
    const auto inPanel = [&](int id) {
      const Entry *its = rig().find(id);
      return id == kGuitar || (its != nullptr && !paired(its->kind));
    };
    seen = {panel_.shown() != shown_ || inPanel(marks_) != inPanel(marked()), usedBy(Kind::amp),
            usedBy(Kind::cab), wide_ != wideNow};
    const std::array<juce::Component *, 4> all{&panel_, &amp_, &cab_, &views_};
    for (size_t k = 0; k < all.size(); k++) {
      if (!seen[k] || flowing_.has(all[k]) || !all[k]->isVisible() || (k == 0 && !wasThere))
        continue;
      Flowing::Picture its = bared(*all[k]);
      its.comes = false;
      its.stays = k == 1 || k == 2 || (k == 0 && panel_.shown() == shown_);
      pictures.push_back(std::move(its));
    }
    for (size_t k = 0; k < all.size(); k++) seen[k] = seen[k] || flowing_.has(all[k]);
    flowing_.stop();
  }
  marks_ = marked();
  bool views = false;
  Passing::Cards before = leaving(views);
  const int from = panel_.shown();
  if (marked() != passing_.chosen() || shown_ != from)
    passing_.choose(marked(),
                    before.empty() ? calm() ? 0 : theme_->manner.rising : theme_->manner.cards);
  const auto only = [this](Kind kind) {
    const Entry *its = rig().first(kind);
    return its == nullptr ? 0 : its->id;
  };
  for (const auto &[which, id] : {std::pair<size_t, int>{Meters::card, shown_},
                                  {Meters::amp, only(Kind::amp)},
                                  {Meters::cab, only(Kind::cab)}}) {
    if (rig().watched(which) == id) continue;
    sound_.rig.watch(which, id);
    meters_.turnTo(sound_.rig.chain, which);
  }
  volume_.showOut(meters_.out, muted());
  showMark();
  chain_.refresh();
  panel_.show(shown_);
  global_.light(globalEq_.isOn());
  global_.setToggleState(globalEq_.isVisible(), juce::dontSendNotification);
  views_.setVisible(!empty() && (!expanded() || grows_));
  tune_.setToggleState(tuner_.isVisible(), juce::dontSendNotification);
  views_.need(panel_.looks(), globalEq_.looks(), tuner_.isVisible());
  views_.refresh(shown_);
  amp_.refresh();
  cab_.refresh();
  volume_.refresh();
  adding_.refresh();
  if (advancedOpen_ != nullptr) advancedOpen_->refresh();
  if (all_.getWidth() > 0) place();
  if (!before.empty()) {
    const auto along = [this](int id) {  // where it is in the chain
      for (size_t k = 0; k < rig().blocks().size(); k++)
        if (rig().blocks()[k].id == id) return static_cast<int>(k);
      return -1;
    };
    hides_ = views;
    const float by = (views ? static_cast<float>(all_.getWidth()) - 2 * kEdge : kPanelWide) + kGap;
    passing_.slide(std::move(before), cards(views), along(shown_) > along(from) ? by : -by,
                   theme_->manner.cards);
    moved();
  }
  if (flowsNow) flow(was, std::move(shape), std::move(pictures), seen);
  for (Draining::Each &each : turned) {
    if (each.box != nullptr) {
      (each.on ? each.full : each.empty) = bared(*each.box).image;
      each.area = each.box->getBounds().toFloat();
    }
    draining_.turn(std::move(each));
  }
  if (!flowing_.moves()) draining_.begin();
  settled();
  all_.repaint();
  leaveFocus(all_);
}

void Main::showStatus() {
  if (cards_ == nullptr) {
    delay_.show(-1, -1);
    return status_.show({false, "No sound card"}, -1, 0, {});
  }
  guard();  // before it may be heard
  cards_->look();
  const CardSays says = cards_->says();
  if (const juce::String wrong = says.plays ? juce::String() : says.words;
      wrong != card_.getDescription()) {
    card_.setDescription(wrong);
    card_.getProperties().set("wrong", !says.plays);
    card_.repaint();
  }
  double delay = -1, in = -1, out = -1;
  int breakUps = 0;
  if (juce::AudioIODevice *device = cards_->device(); device != nullptr && says.plays) {
    in = device->getInputLatencyInSamples() / sound_.cardRate + sound_.edge.delay();
    out = device->getOutputLatencyInSamples() / sound_.cardRate + sound_.edge.delay();
    delay = in + out + rig().delay() / kRate;
    breakUps = std::max(0, device->getXRunCount());
  }
  delay_.show(in, out);
  if (soundCardOpen_ != nullptr) soundCardOpen_->showDelay(in, out);
  if (ticks_ % 10 == 0) use_ = computer_.look();
  status_.show(says, delay, breakUps, use_);
}

void Main::showLive() { chain_.live(settings_.getBoolValue(kLive, true) && !calm()); }

void Main::timerCallback() {
  const double now = juce::Time::getMillisecondCounterHiRes();
  metersWait_ += (now - looked_) / 1000;
  views_.look((now - looked_) / 1000);
  panel_.look((now - looked_) / 1000);
  globalEq_.look((now - looked_) / 1000);
  tuner_.look((now - looked_) / 1000);
  looked_ = now;
  // 15 times a second, as all that's drawn with the sound (D-1053)
  if (++beats_ % 2 == 0) lookAtLevels(std::exchange(metersWait_, 0));
  if (beats_ % 3 != 0) return;
  sound_.rig.tidy();
  showStatus();
  lookAtLoad();
  if (soundCardOpen_ != nullptr) soundCardOpen_->look();
  // at the start
  else if (beats_ == 3 && cards_ != nullptr && !presets_.sheets.any() &&
           (starting_ || !cards_->says().plays))
    openSoundCard();
  if (advancedOpen_ != nullptr) advancedOpen_->refresh();
  showMark();
  chain_.look();
  juce::String muted;
  for (const Entry &each : rig().blocks())
    if (rig().muted(each.id)) muted << each.id << " ";
  if (muted != muted_) {
    muted_ = muted;
    refresh();
  }
  if (++ticks_ % 20 == 0) remember();
}

void Main::lookAtLevels(double passed) {
  meters_.look(sound_.rig.chain, passed);
  volume_.showOut(meters_.out, muted());
  if (soundCardOpen_ != nullptr) soundCardOpen_->show(meters_.guitar);
  chain_.showClips(meters_.guitar.clips());
  const juce::ComponentPeer *peer = getPeer();
  // else it isn't seen
  if ((!glass_.isVisible() || adding_.isOpen()) && (peer == nullptr || !peer->isMinimised()))
    chain_.hear(meters_.guitar.now(), passed);
  panel_.showLevels(meters_);
  amp_.showLevels(meters_);
  cab_.showLevels(meters_);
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
  if (cards_ != nullptr && !starting_)
    if (const auto card = cards_->chosen()) settings_.setValue(kCard, card.get());
}

void Main::openSoundCard() {
  if (cards_ == nullptr) return;
  cards_->renew();
  SoundCard::Does does;
  does.levelSet = [this](double dbu) {
    sound_.rig.chain.setInterfaceLevel(dbu);
    settings_.setValue(kInterface, dbu);
    if (dbu > 0) settings_.setValue(kExact, dbu);
  };
  does.pop = [this](juce::PopupMenu menu, juce::Component &at) { pop(std::move(menu), at); };
  does.test = [this] { sound_.test(); };
  if (starting_)
    does.start = [this] {
      starting_ = false;
      closeSoundCard();
      remember();
      hush();
      refresh();
    };
  const double dbu = settings_.getDoubleValue(kInterface, kInterfaceDbu);
  auto sheet = std::make_unique<SoundCard>(
      *cards_, dbu, dbu > 0 ? dbu : settings_.getDoubleValue(kExact, kInterfaceDbu),
      std::move(does));
  sheet->hang({juce::roundToInt(kEdge), juce::roundToInt(kTop)});
  if (!starting_)
    sheet->cancelled = [this] {
      closeSoundCard();
      if (tooMuch_)
        sayTooMuch();
      else if (howls_)
        sayHowls();
    };
  soundCardOpen_ = sheet.get();
  presets_.sheets.show(std::move(sheet));
}

void Main::closeSoundCard() { presets_.sheets.close(soundCardOpen_); }

void Main::light(juce::TextButton &button, bool open) {
  if (open != button.getToggleState()) button.setToggleState(open, juce::dontSendNotification);
}

void Main::openAdvanced() {
  auto sheet = std::make_unique<Advanced>(
      static_cast<Desk &>(*this), presets_, sound_,
      [this](int cores) {
        sound_.cores.choice = cores;
        settings_.setValue(kCores, cores);
      },
      [this](bool on) {
        change([on](Rig &rig) { rig.setLowLatency(on); });
        settings_.setValue(kLowLatency, rig().lowLatency());
      },
      themeCalled(settings_.getValue(kTheme)).name,
      [this](const ThemeChoice &its) {
        settings_.setValue(kTheme, its.name);
        const auto picture = [this] { return photographed(all_, all_.getLocalBounds(), parts_); };
        const juce::Image before = calm() ? juce::Image() : picture();
        wear(its.make());
        if (before.isValid()) fade_.go(before, picture, .3);
      },
      settings_.getBoolValue(kLive, true),
      [this](bool on) {
        settings_.setValue(kLive, on);
        showLive();
      });
  sheet->hang({juce::roundToInt(kEdge), juce::roundToInt(kTop)});
  sheet->cancelled = [this] { presets_.sheets.close(advancedOpen_); };
  sheet->askedAbout = [this] { openAbout(); };
  advancedOpen_ = sheet.get();
  presets_.sheets.show(std::move(sheet));
}

void Main::openAbout() {
  auto sheet = std::make_unique<About>();
  sheet->cancelled = [this] { presets_.sheets.closeLast(); };
  presets_.sheets.show(std::move(sheet));
}

// ---- when it's too much ----

void Main::lookAtLoad() {
  const bool now = sound_.load.tooMuch();
  if (now == tooMuch_) return;
  tooMuch_ = now;
  if (now)
    sayTooMuch();
  else if (tooMuchSaid_ != nullptr)
    presets_.sheets.close(tooMuchSaid_);
  refresh();
}

void Main::sayTooMuch() {
  const Entry *heaviest = nullptr;
  bool high = false;  // CPU saver would change something
  for (const Entry &each : rig().blocks()) {
    if (heaviest == nullptr || rig().share(each.id) > rig().share(heaviest->id)) heaviest = &each;
    high = high || (each.kind == Kind::pedal && !each.onlyHigh() && !rig().saver(each));
  }
  auto sheet = std::make_unique<Sheet>("Muted: too much for this computer", 460);
  sheet->mark(Theme::kError);
  sheet->say(
      juce::String("The sound was breaking up, so the player faded it out. Any of these helps: ") +
      (high ? "CPU saver, " : "") + "a larger buffer, or a pedal less." +
      (heaviest != nullptr && rig().share(heaviest->id) > 0
           ? " The heaviest is " + rig().nameOf(*heaviest) + "."
           : juce::String()));
  sheet->answer("Play again", true, [this] { setMute(false); });
  sheet->answer("Sound card...", false, [this] {
    presets_.sheets.close(tooMuchSaid_);  // another buffer would close it, and what's over it
    openSoundCard();
  });
  if (high)
    sheet->answer("CPU saver", false, [this] {
      change([](Rig &rig) { rig.setAll(Quality::saver); });
      setMute(false);
    });
  // it stays muted, as Mute shows
  sheet->cancelled = [this] { presets_.sheets.close(tooMuchSaid_); };
  tooMuchSaid_ = sheet.get();
  presets_.sheets.show(std::move(sheet));
}

// ---- a microphone that hears the speakers ----

void Main::guard() {
  if (starting_ || cards_->device() == nullptr) return;
  const juce::AudioDeviceManager::AudioDeviceSetup its = cards_->manager().getAudioDeviceSetup();
  const juce::String pair = its.inputDeviceName + " | " + its.outputDeviceName;
#if JUCE_MAC
  // headphones may have come or gone; it takes next to nothing
  const bool again = ticks_ % 10 == 0;
#else
  constexpr bool again = false;  // another program is asked
#endif
  if (pair == pair_ && !again) return;
  pair_ = pair;
  const bool hears = howls(its.inputDeviceName, its.outputDeviceName);
  if (!hears) settings_.removeValue(kPlays);
  const bool now = hears && settings_.getValue(kPlays) != pair;
  if (now == howls_) return;
  howls_ = now;
  hush();
  if (now && soundCardOpen_ == nullptr)
    sayHowls();
  else if (!now && howlsSaid_ != nullptr)
    presets_.sheets.close(howlsSaid_);
  refresh();
}

void Main::sayHowls() {
  if (howlsSaid_ != nullptr) return;
  auto sheet = std::make_unique<Sheet>("Muted: your microphone would hear the speakers", 600);
  sheet->mark(Theme::kWarning);
  sheet->say(
      "The sound would go round and round, louder each time, and howl. Plug in headphones or a "
      "sound card, or press Mute to play anyway.");
  sheet->answer("Sound card...", true, [this] {
    presets_.sheets.close(howlsSaid_);
    openSoundCard();
  });
  sheet->answer("Play anyway", false, [this] { setMute(false); });
  // it stays muted, as Mute shows
  sheet->cancelled = [this] { presets_.sheets.close(howlsSaid_); };
  howlsSaid_ = sheet.get();
  presets_.sheets.show(std::move(sheet));
}

// ---- what the parts ask ----

void Main::turn(int id, size_t control, double place) { sound_.rig.turn(id, control, place); }

void Main::change(const std::function<void(Rig &)> &how) {
  try {
    attempt(how);
  } catch (const std::runtime_error &why) {
    presets_.sheets.tell("That didn't work", why.what());
  }
}

void Main::switchOver(int id) {
  const Entry *its = rig().find(id);
  if (its == nullptr || its->problem.isNotEmpty()) return;
  change([id, on = !its->on](Rig &rig) { rig.switchOn(id, on); });
}

void Main::attempt(const std::function<void(Rig &)> &how) {
  // not at once: what's asking may be what the change does away with
  juce::MessageManager::callAsync([safe = SafePointer<Main>(this)] {
    if (safe != nullptr) safe->refresh();
  });
  how(sound_.rig);
}

void Main::open(int id) {
  grown();
  const Entry *its = rig().find(id);
  open_ = id;
  letGo_ = false;
  if (its == nullptr || !paired(its->kind)) shown_ = id;
  refresh();
}

void Main::pointOut(int id) {
  if (id == kNothing || id == marked()) return;
  if (letGo_)
    open(id);
  else
    chain_.pointOut(id);
}

void Main::put(Kind kind, const juce::File &file, size_t place) {
  change([&](Rig &rig) {
    letGo_ = false;
    open_ = rig.add(kind, file, place);
    if (kind == Kind::pedal) shown_ = open_;
  });
}

void Main::add(Kind kind) {
  if (const Entry *old = rig().first(kind); old != nullptr && paired(kind)) return replace(old->id);
  presets_.pick(kind, 0);
}

void Main::replace(int id) {
  if (const Entry *its = rig().find(id)) presets_.pick(its->kind, id);
}

bool Main::expanded() const {
  const Entry *its = rig().find(shown_);
  return expanded_ && open_ == shown_ && its != nullptr && its->kind == Kind::eq;
}

void Main::expand(bool on) {
  expanded_ = on;
  settings_.setValue(kExpanded, on);
  open_ = shown_;
  letGo_ = false;
  passing_.stop();
  draining_.stop();
  grown();
  const juce::Rectangle<int> before = panel_.getBounds();
  grows_ = !calm();
  refresh();
  if (!grows_) return;
  const juce::Rectangle<int> after = panelAt_;
  growth_ = juce::Range<int>::between(before.getWidth(), after.getWidth());
  panel_.setBounds(before);
  juce::ComponentAnimator &all = juce::Desktop::getInstance().getAnimator();
  all.addChangeListener(this);
  all.animateComponent(&panel_, after, 1, juce::roundToInt(1000 * theme_->manner.grows), false, 1,
                       .2);
}

void Main::changeListenerCallback(juce::ChangeBroadcaster *) {
  if (!juce::Desktop::getInstance().getAnimator().isAnimating(&panel_)) grown();
}

void Main::grown() {
  juce::ComponentAnimator &all = juce::Desktop::getInstance().getAnimator();
  all.removeChangeListener(this);
  if (!std::exchange(grows_, false)) return;
  all.cancelAnimation(&panel_, false);
  views_.setVisible(!empty() && !expanded());
  under_.setVisible(false);
  stand();
  parts_.repaint();
}

void Main::toggleAdd() {
  if (empty()) return panel_.begin();  // the same boxes are there already
  adding_.open(!adding_.isOpen());
}

void Main::menu(int id, juce::Component &at) {
  const Entry *its = rig().find(id);
  if (its == nullptr) return;
  const auto does = [this](std::function<void(Rig &)> how) {
    return [this, how = std::move(how)] { change(how); };
  };
  juce::PopupMenu menu;
  if (its->kind == Kind::pedal && its->bypass < 0 && its->problem.isEmpty()) {
    juce::PopupMenu bypass;
    bypass.addItem("True bypass", true, !its->buffered,
                   does([id](Rig &rig) { rig.setBuffered(id, false); }));
    bypass.addItem("Buffered bypass", true, its->buffered,
                   does([id](Rig &rig) { rig.setBuffered(id, true); }));
    menu.addSubMenu(its->buffered ? "Bypass: buffered" : "Bypass: true", bypass);
  }
  if (its->kind == Kind::pedal && its->problem.isEmpty()) {
    juce::PopupMenu quality;
    const juce::StringArray names = qualityNames();
    const Quality now = shown(*its);
    for (const Quality each : {Quality::usual, Quality::high, Quality::saver})
      quality.addItem(
          names[static_cast<int>(each)] +
              (each == Quality::usual ? " (" + names[static_cast<int>(rig().quality())] + ")"
                                      : juce::String()),
          !its->onlyHigh() || each == now, each == now,
          does([id, each](Rig &rig) { rig.setQuality(id, each); }));
    menu.addSubMenu("Quality: " + names[static_cast<int>(now)], quality);
  }
  if (its->global) {
    juce::PopupMenu use;
    presets_.useMenu(use);
    menu.addSubMenu("Use in this preset", use);
  }
  if (its->kind == Kind::eq)
    menu.addItem("Reset", does([id](Rig &rig) {
                   const std::vector<Control> usual = Eq::controls();
                   for (size_t k = 0; k < usual.size(); k++) rig.turn(id, k, usual[k].usual);
                 }));
  menu.addSeparator();
  if (!builtIn(its->kind) && its->source.data != nullptr)
    presets_.keepMenu(menu, its->kind, its->source);
  if (its->kind == Kind::pedal && its->source.data != nullptr)
    menu.addItem("Export pedal...", [this, source = its->source] {
      choose({"Save " + source.name(), about(Shelf::pedals).pattern(),
              about(Shelf::pedals).lastFolder(),
              juce::File::getCurrentWorkingDirectory().getChildFile(source.called), true},
             [this, source](const juce::File &file) {
               if (!file.replaceWithData(source.data->getData(), source.data->getSize()))
                 presets_.sheets.tell("That didn't work", "The pedal couldn't be saved there.");
             });
    });
  if (!builtIn(its->kind)) menu.addItem("Replace...", [this, id] { replace(id); });
  if (!paired(its->kind) && its->kind != Kind::reverb && its->problem.isEmpty())
    menu.addItem("Duplicate", does([this, id](Rig &rig) {
                   open_ = shown_ = rig.duplicate(id);
                   letGo_ = false;
                 }));
  menu.addSeparator();
  menu.addItem("Remove", does([id](Rig &rig) { rig.remove(id); }));
  pop(std::move(menu), at);
}

double Main::wouldTake(const Package &preset) {
  if (timed) return timed(preset);
  const int buffer = sound_.buffer(),
            cores =
                std::min(sound_.cores.choice > 0 ? sound_.cores.choice.load() : 1 + Team::kHelpers,
                         1 + sound_.team.ready());
  if (buffer == 0) return 0;
  const juce::String key = print(preset) + (rig().global() ? print(rig().pair()) : juce::String()) +
                           " " + juce::String(buffer) + " " + juce::String(cores);
  const auto known = takes_.find(key);
  return known != takes_.end() ? known->second
                               : takes_[key] = rig().wouldTake(preset, buffer, cores);
}

void Main::hush() { sound_.rig.chain.setMute(mute_ || starting_ || howls_ || tuner_.mutes()); }

void Main::setMute(bool on) {
  mute_ = on;
  if (!on && std::exchange(howls_, false)) {
    settings_.setValue(kPlays, pair_);
    if (howlsSaid_ != nullptr) presets_.sheets.close(howlsSaid_);
  }
  if (!on && sound_.load.tooMuch()) {
    sound_.playAgain();
    lookAtLoad();
  }
  hush();
  refresh();
}

void Main::pop(juce::PopupMenu menu, juce::Component &at) {
  if (popped)
    popped(std::move(menu), at);
  else
    menu.showMenuAsync(juce::PopupMenu::Options().withTargetComponent(at));
}

void Main::chooseFiles(const Wanted &wanted,
                       std::function<void(const juce::Array<juce::File> &)> then) {
  if (chosen) return chosen(wanted, std::move(then));
  const juce::File last(settings_.getValue(wanted.folder));
  const juce::File first = wanted.first == juce::File() || last == juce::File()
                               ? (last == juce::File() ? wanted.first : last)
                               : last.getChildFile(wanted.first.getFileName());
  chooser_ = std::make_unique<juce::FileChooser>(wanted.title, first, wanted.pattern);
  using Browser = juce::FileBrowserComponent;
  chooser_->launchAsync(
      (wanted.save ? Browser::saveMode | Browser::warnAboutOverwriting : Browser::openMode) |
          Browser::canSelectFiles | (wanted.many ? Browser::canSelectMultipleItems : 0),
      [this, key = wanted.folder, then = std::move(then)](const juce::FileChooser &its) {
        const juce::Array<juce::File> files = its.getResults();
        if (files.isEmpty()) return;
        settings_.setValue(key, files[0].getParentDirectory().getFullPathName());
        then(files);
      });
}

// What the keyboard was on is let go of by the mouse, so that the keys are the window's again: a
// knob that was dragged isn't turned by them.
void Main::mouseDown(const juce::MouseEvent &) {
  if (dynamic_cast<juce::TextEditor *>(getCurrentlyFocusedComponent()) == nullptr)
    unfocusAllComponents();
}

bool Main::keyStateChanged(bool down) {
  if (!down) held_ = {};
  return false;
}

// With a window open the keys are that window's; one that opens by a key closes by it too.
bool Main::keyPressed(const juce::KeyPress &press) {
  if (press.isKeyCode(juce::KeyPress::escapeKey)) {  // what's open closes first, by itself
    if (over() != nullptr || marked() == kNothing) return false;
    if (expanded()) {
      expand(false);
      return true;
    }
    letGo_ = true;
    grown();
    refresh();
    return true;
  }
  const std::optional<Key> key = keyOf(press);
  const bool typing = dynamic_cast<juce::TextEditor *>(getCurrentlyFocusedComponent()) != nullptr;
  if (!key || (typing && !press.getModifiers().isCommandDown())) return false;
  if (const juce::Component *open = over()) {
    using Does = Key::Does;
    const juce::Component *its = key->does == Does::tuner ? static_cast<juce::Component *>(&tuner_)
                                 : key->does == Does::globalEq ? &globalEq_
                                 : key->does == Does::add ? static_cast<juce::Component *>(&adding_)
                                 : key->does == Does::presets ? &presets_.list
                                                              : nullptr;
    if (open != its) return false;
  }
  if (std::exchange(held_, press) == press && !key->again()) return true;
  does(*key);
  return true;
}

void Main::does(const Key &key) {
  using Does = Key::Does;
  switch (key.does) {
    case Does::before:
      return walk(-1);
    case Does::next:
      return walk(1);
    case Does::block:
      if (key.block == 0)
        open(kGuitar);
      else if (const auto k = static_cast<size_t>(key.block); k <= rig().blocks().size())
        open(rig().blocks()[k - 1].id);
      return;
    case Does::bypass:
      return switchOver(marked());
    case Does::mute:
      return setMute(!muted());
    case Does::tuner:
      return tuner_.open(!tuner_.isVisible());
    case Does::globalEq:
      return globalEq_.open(!globalEq_.isVisible());
    case Does::add:
      return toggleAdd();
    case Does::library:
      return presets_.openLibrary();
    case Does::presets:
      return presets_.toggleList();
    case Does::presetBefore:
      return presets_.step(-1);
    case Does::presetNext:
      return presets_.step(1);
    case Does::newPreset:
      return presets_.newPreset();
    case Does::save:
      if (save_.isEnabled()) presets_.save();
      return;
    case Does::saveAs:
      return presets_.saveAs();
  }
}

// The guitar is the first of them, and where it begins when nothing is chosen.
void Main::walk(int way) {
  std::vector<int> all{kGuitar};
  for (const Entry &each : rig().blocks()) all.push_back(each.id);
  const auto at = std::find(all.begin(), all.end(), marked());
  if (at == all.end()) return open(kGuitar);
  const auto many = static_cast<int>(all.size());
  open(all[static_cast<size_t>((static_cast<int>(at - all.begin()) + way + many) % many)]);
}

// ---- files dragged in ----

bool Main::isInterestedInFileDrag(const juce::StringArray &files) {
  const juce::File file(files[0]);
  return !presets_.sheets.any() &&
         (file.hasFileExtension(kPresetEnding) || kindOf(file).has_value());
}

ChainBar::Aim Main::aimAt(const juce::File &file, juce::Point<int> at) const {
  using Aim = ChainBar::Aim;
  const std::optional<Kind> kind = kindOf(file);
  if (!kind) return {Aim::whole, 0, 0};
  if (*kind != Kind::pedal) {
    const Entry *old = rig().first(*kind);
    return old != nullptr ? Aim{Aim::over, 0, old->id}
                          : Aim{Aim::between, rig().usualPlace(*kind), 0};
  }
  const juce::Point<int> in = chain_.getLocalPoint(this, at);
  if (!chain_.getLocalBounds().contains(in)) {
    if (file != aimed_) {  // it's read once, not at each move of the mouse
      aimed_ = file;
      aimedTypes_ = {};
      try {
        aimedTypes_ = readPedal(readSource(file).data->toString()).types;
      } catch (const std::runtime_error &) {  // said when it's dropped
      }
    }
    return {Aim::between, rig().usualPlace(Kind::pedal, aimedTypes_), 0};
  }
  const Aim aim = chain_.aimAt(static_cast<float>(in.x));
  const Entry *over = rig().find(aim.id);
  if (aim.what != Aim::over || (over != nullptr && over->kind == Kind::pedal)) return aim;
  // only a pedal gives way to a pedal
  return {Aim::between, static_cast<size_t>(over - rig().blocks().data()), 0};
}

void Main::aim(const ChainBar::Aim &at, const juce::File &file) {
  const std::optional<Kind> kind = at.what == ChainBar::Aim::nowhere ? std::nullopt : kindOf(file);
  chain_.show(at);
  amp_.aim(kind == Kind::amp);
  cab_.aim(kind == Kind::cab);
}

void Main::fileDragMove(const juce::StringArray &files, int x, int y) {
  aim(aimAt(juce::File(files[0]), {x, y}), juce::File(files[0]));
}

void Main::filesDropped(const juce::StringArray &files, int x, int y) {
  const juce::File file(files[0]);
  const ChainBar::Aim at = aimAt(file, {x, y});
  aim({}, {});
  adding_.open(false);
  presets_.list.open(false);
  const std::optional<Kind> kind = kindOf(file);
  if (!kind) return presets_.openPreset(file);
  if (at.what != ChainBar::Aim::over) return put(*kind, file, at.place);
  presets_.sheets.ask(
      "Replace " + rig().find(at.id)->name + "?",
      file.getFileNameWithoutExtension() + " takes its place.", "Replace",
      [this, id = at.id, file] { change([&](Rig &rig) { rig.replace(id, file); }); });
}

}  // namespace player
