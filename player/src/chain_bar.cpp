#include "chain_bar.h"

#include <algorithm>
#include <cmath>

#include "art.h"
#include "built_in.h"
#include "calm.h"
#include "echo.h"
#include "widgets.h"

namespace player {
namespace {
constexpr float kWire = 45, kTile = 52, kPitch = 132, kRound = 9;
constexpr float kNamed = 112;  // narrower than this only the open block has its name
constexpr float kRoom = 5;  // between a wire that goes round a block and the block's space
constexpr float kInside = 5;  // between that wire and the box in it, at the top and the sides
constexpr float kOver = 4;  // how high the wire goes
constexpr double kArrives = .8;  // of the time the cards take, the mark's
constexpr juce::Range<int> kStrip(20, 70);  // where the wires move, over and under kWire
constexpr double kSlides = .2;  // seconds a tile takes to give way
constexpr float kAfter = 114;  // for + and the way out
}  // namespace

// Dragged or by the wheel it turns; clicked it opens the guitar, as the circle does.
class ChainBar::Volume : public Turner {
 public:
  explicit Volume(ChainBar &bar) : Turner(RotaryHorizontalVerticalDrag, NoTextBox), bar_(bar) {
    setTitle("Guitar volume in the chain");
    setRange(0, 1, .001);
    setRotaryParameters(1.25f * juce::MathConstants<float>::pi,
                        2.75f * juce::MathConstants<float>::pi, true);
    setWantsKeyboardFocus(true);
    setTooltip("Your guitar's volume: drag up or down, or turn the wheel. Click for its pickup");
    onValueChange = [this] {
      Guitar guitar = bar_.desk_.rig().guitar();
      guitar.volume = getValue();
      bar_.desk_.change([&guitar](Rig &rig) { rig.setGuitar(guitar); });
    };
  }
  void refresh() {
    const Guitar &guitar = bar_.desk_.rig().guitar();
    setVisible(!guitar.buffered());
    if (!isMouseButtonDown()) setValue(guitar.volume, juce::dontSendNotification);
  }
  juce::String figure() const { return "Volume " + juce::String(10 * getValue(), 1); }
  void mouseUp(const juce::MouseEvent &e) override {
    Slider::mouseUp(e);
    if (!e.mouseWasDraggedSinceMouseDown() && !e.mods.isPopupMenu()) bar_.desk_.open(kGuitar);
  }
  void mouseEnter(const juce::MouseEvent &e) override {
    Slider::mouseEnter(e);
    bar_.repaint();
  }
  void mouseExit(const juce::MouseEvent &e) override {
    Slider::mouseExit(e);
    bar_.repaint();
  }

 private:
  ChainBar &bar_;
};

class ChainBar::Tile : public juce::Button {
 public:
  Tile(ChainBar &bar, int its, const juce::String &title) : Button(title), id(its), bar_(bar) {}

  using Button::clicked;
  void clicked() override {
    if (id == kNothing)
      bar_.desk_.toggleAdd();
    else
      bar_.desk_.open(id);
  }
  void mouseDown(const juce::MouseEvent &e) override {
    moved_ = false;
    grabbed_ = e.position.x - x();
    if (id > 0 && e.mods.isPopupMenu()) return bar_.desk_.menu(id, *this);
    Button::mouseDown(e);
  }
  // Its footswitch. The first of the two clicks has opened it. A third one in a row is a click
  // again.
  void mouseDoubleClick(const juce::MouseEvent &e) override {
    if (moved_ || e.mods.isPopupMenu() || e.getNumberOfClicks() % 2 != 0) return;
    bar_.desk_.switchOver(id);
  }
  void look() {
    const Entry *its = bar_.desk_.rig().find(id);
    const juce::String now =
        its != nullptr && builtIn(its->kind)
            ? settingOf(*its) +
                  (its->kind == Kind::delay
                       ? ", " + its->controls.at(Echo::note)
                                    .positions[juce::roundToInt(its->controls.at(Echo::note).at)]
                       : juce::String())
            : juce::String();
    if (now == getDescription()) return;
    setDescription(now);
    repaint();
  }
  // the double click does something
  static bool switches(const Entry &its) { return its.problem.isEmpty(); }

  void mouseDrag(const juce::MouseEvent &e) override {
    if (id <= 0 || e.mods.isPopupMenu()) return;
    moved_ = moved_ || std::abs(e.getDistanceFromDragStartX()) > 6;
    if (moved_) bar_.drag(*this, e.getEventRelativeTo(&bar_).position.x - grabbed_);
  }
  void mouseUp(const juce::MouseEvent &e) override {
    if (!moved_) return Button::mouseUp(e);
    setState(buttonNormal);
    bar_.drop(*this);
  }

  juce::String getTooltip() override {
    if (id == kGuitar && bar_.clips_)
      return "Your guitar is too loud for the sound card's input, which cuts its peaks off: turn "
             "the input's gain down";
    const int share = juce::roundToInt(100 * bar_.desk_.rig().share(id));
    return Button::getTooltip() +
           (share > 0 ? ". It takes " + juce::String(share) + " % of the time there is"
                      : juce::String());
  }
  // When only the waves have moved on it's as it was. All else that changes a tile draws more of it
  // again.
  void paintButton(juce::Graphics &g, bool over, bool) override {
    if (!bar_.moves() || !kStrip.expanded(1).contains(g.getClipBounds().getVerticalRange())) {
      changed_ = true;
      return paintAll(g, over);
    }
    still_.draw(g, *this, std::exchange(changed_, false), false,
                [&](juce::Graphics &to) { paintAll(to, over); });
  }
  void paintAll(juce::Graphics &g, bool over) {
    if (id == kNothing)
      paintAdd(g, over);
    else if (id == kGuitar)
      paintGuitar(g, over);
    else if (const Entry *its = bar_.desk_.rig().find(id))
      paintBlock(g, *its, over);
  }

  const int id;
  // Its middle in the bar: where it is, where it goes, and where and when it set out. `goes` under
  // 0: it's new.
  float at = -1, goes = -1, from = -1;
  double since = 0;

  // Behind it when it's the one chosen.
  Mark mark() const {
    const Theme &theme = themeOf(*this);
    const auto area = getLocalBounds().toFloat();
    const Entry *its = bar_.desk_.rig().find(id);
    if (its == nullptr) return {area.withTrimmedTop(9).withTrimmedBottom(3), {}};
    const bool on = its->on && its->problem.isEmpty() && !bar_.desk_.rig().muted(id);
    return {area.withTrimmedTop(kOver + kInside).withTrimmedBottom(3).reduced(inside(*its), 0),
            theme.colour(art::lookOf(*its), on)};
  }

 private:
  // One the wire goes round stands inside it.
  static float inside(const Entry &its) { return its.problem.isNotEmpty() ? kRoom + kInside : 0; }
  void paintMark(juce::Graphics &g) {
    if (!open() || bar_.gone_ < 1 || themeOf(*this).manner.flows > 0) return;
    const Mark its = mark();
    themeOf(*this).chosen(g, its.area, its.colour);
  }
  float x() const { return static_cast<float>(getWidth()) / 2; }
  bool open() const { return bar_.desk_.marked() == id; }

  void paintAdd(juce::Graphics &g, bool over) {
    const Theme &theme = themeOf(*this);
    const auto box = juce::Rectangle<float>(44, 44).withCentre({x(), kWire});
    const bool adding = bar_.desk_.adding();
    if (adding)
      theme.chosen(g, box);
    else
      theme.dashed(g, box, over || hasKeyboardFocus(true) ? Theme::kHigh : Theme::kText3);
    theme.centred(g, "+", theme.text(20), adding ? Theme::kText : Theme::kText2, x(), kWire + 7,
                  44);
  }

  void paintGuitar(juce::Graphics &g, bool over) {
    const Theme &theme = themeOf(*this);
    const Guitar &guitar = bar_.desk_.rig().guitar();
    paintMark(g);
    const Volume &volume = *bar_.volume_;
    if (!volume.isVisible()) theme.guitar(g, {x(), kWire}, bar_.swelling(id), bar_.clips_, over);
    if (bar_.pointed_ == id && calm() && !open())
      theme.focus(g, juce::Rectangle<float>(52, 52).withCentre({x(), kWire}));
    if (bar_.clips_)
      return names(g, "Guitar", juce::String::charToString(0x25b2) + " Input clips", Theme::kText,
                   Theme::kError);
    names(g, "Guitar",
          guitar.buffered()                ? "Buffered"
          : volume.isMouseOverOrDragging() ? volume.figure()
                                           : guitar.its().name,
          Theme::kText, Theme::kText2);
  }

  void paintBlock(juce::Graphics &g, const Entry &its, bool over) {
    const Theme &theme = themeOf(*this);
    const bool passed = its.problem.isNotEmpty();
    const float in = inside(its);
    const float size = std::min(kTile, bar_.pitch_ - (passed ? 2 * in + 6 : 12));
    const bool pointed = bar_.pointed_ == id;
    const auto box = juce::Rectangle<float>(size, size)
                         .withCentre({x(), kWire})
                         .expanded(size * bar_.swelling(id) / 2);
    const art::Look look = art::lookOf(its);
    const bool muted = bar_.desk_.rig().muted(id), on = its.on && its.problem.isEmpty() && !muted;
    const Theme::Tone wrong = its.problem.isNotEmpty() ? Theme::kWarning : Theme::kError;
    const auto round = mark().area;
    paintMark(g);
    const auto dashes = passed && !open() ? round : round.reduced(2);
    if (its.problem.isNotEmpty() || muted) theme.dashed(g, dashes, wrong);
    const auto tile = [&](bool full) {
      theme.tile(g, box, theme.colour(look), full, builtIn(its.kind));
      art::icon(g, box.reduced(size / 13), look, theme.colour(full ? Theme::kBack : Theme::kText3));
    };
    if (const std::optional<float> line = bar_.fills ? bar_.fills(id) : std::nullopt) {
      const juce::Path above = Theme::filled(box.expanded(3), *line - static_cast<float>(getY()));
      juce::Path below = above;
      below.addRectangle(box.expanded(3));
      below.setUsingNonZeroWinding(false);
      for (const bool full : {true, false}) {
        const juce::Graphics::ScopedSaveState part(g);
        if (g.reduceClipRegion(full ? above : below)) tile(full);
      }
    } else
      tile(on);
    // the open one is marked already
    if ((over || hasKeyboardFocus(true) || (pointed && calm())) && !open())
      theme.focus(g, box.expanded(2));
    const juce::String mark = juce::String::charToString(0x25b2) + " ";
    const juce::String state = its.missing                ? mark + "Not found"
                               : its.problem.isNotEmpty() ? mark + "Can't be played"
                               : muted                    ? mark + "Muted"
                               : !its.on                  ? juce::String("Bypassed")
                               : its.global               ? juce::String("Global")
                               : builtIn(its.kind)        ? settingOf(its)
                                                          : art::wordOf(its);
    const juce::String note = its.kind == Kind::delay && state == settingOf(its)
                                  ? its.controls.at(Echo::note)
                                        .positions[juce::roundToInt(its.controls.at(Echo::note).at)]
                                  : juce::String();
    names(g, bar_.desk_.rig().nameOf(its), state, on || muted ? Theme::kText : Theme::kText3,
          its.problem.isNotEmpty() || muted ? wrong
          : open()                          ? Theme::kText
                                            : Theme::kText2,
          2 * in, note);
  }

  void names(juce::Graphics &g, const juce::String &name, const juce::String &under,
             Theme::Tone colour, Theme::Tone dim, float less = 0, const juce::String &note = {}) {
    if (!open() && id != kGuitar && bar_.pitch_ < kNamed) return;
    const Theme &theme = themeOf(*this);
    // in its mark
    const float whole = static_cast<float>(getWidth()),
                width = (open() ? std::min(whole, theme.manner.tab) - 12 : whole - 4) - less;
    theme.centred(g, name, theme.text(13, open()), open() ? Theme::kText : colour, x(), kWire + 42,
                  width);
    if (note.isEmpty()) return theme.centred(g, under, theme.text(12), dim, x(), kWire + 60, width);
    const float words = juce::GlyphArrangement::getStringWidth(theme.text(12), under) + 5,
                left = x() - (words + art::note(nullptr, {}, note, {})) / 2;
    theme.write(g, under, theme.text(12), dim, left, kWire + 60, words);
    art::note(&g, {left + words, kWire + 60}, note, theme.colour(dim));
  }

  ChainBar &bar_;
  bool moved_ = false, changed_ = true;
  float grabbed_ = 0;  // how far from its middle the mouse took it
  Still still_;
};

ChainBar::ChainBar(Desk &desk)
    : desk_(desk),
      guitar_(std::make_unique<Tile>(*this, kGuitar, "Guitar")),
      add_(std::make_unique<Tile>(*this, kNothing, "Add a block")),
      volume_(std::make_unique<Volume>(*this)) {
  guitar_->setTooltip("Your guitar: its pickup and its volume");
  add_->setTooltip("Add a pedal, an amp, a cab, or a built-in block");
  addAndMakeVisible(*guitar_);
  addAndMakeVisible(*add_);
  addChildComponent(*volume_);
}
ChainBar::~ChainBar() = default;

void ChainBar::refresh() {
  volume_->refresh();
  std::vector<std::unique_ptr<Tile>> now;
  for (const Entry &each : desk_.rig().blocks()) {
    const auto old = std::find_if(tiles_.begin(), tiles_.end(), [&](const auto &tile) {
      return tile != nullptr && tile->id == each.id;
    });
    now.push_back(old != tiles_.end() ? std::move(*old)
                                      : std::make_unique<Tile>(*this, each.id, each.name));
    now.back()->setTitle(each.name);
    const juce::String goes = builtIn(each.kind) && each.kind != Kind::eq
                                  ? juce::String(". Goes best ") + aboutBuiltIn(each.kind).goes
                                  : juce::String();
    now.back()->setTooltip(each.name + goes +
                           (Tile::switches(each)
                                ? juce::String(". Double click to ") +
                                      (each.on ? "bypass it" : "switch it on") + ", drag to move it"
                                : juce::String(". Drag it to move it")));
    addAndMakeVisible(*now.back());
  }
  if (std::none_of(now.begin(), now.end(),
                   [&](const auto &tile) { return tile.get() == dragged_; }))
    dragged_ = nullptr;
  tiles_ = std::move(now);
  look();
  place();
}

void ChainBar::pointOut(int id) {
  pointed_ = id;
  swells_ = 0;
  since_ = juce::Time::getMillisecondCounterHiRes();
  startTimerHz(60);
  swell();
}

void ChainBar::timerCallback() {
  const double now = juce::Time::getMillisecondCounterHiRes();
  if (gone_ < 1)
    gone_ = std::min(1.0, (now - set_) / 1000 / (kArrives * themeOf(*this).manner.cards));
  if (pointed_ != 0) swells_ = (now - since_) / 1000 / Theme::kSwells;
  if (swells_ >= 1) pointed_ = 0;
  const bool slid = slides_ && !slide() && dragged_ == nullptr;
  if (slid) slides_ = false;
  if (pointed_ == 0 && gone_ >= 1 && !slides_) stopTimer();
  swell();
  if (slid && rests) rests();
}

void ChainBar::follow() {
  const Tile *its = guitar_->id == desk_.marked() ? guitar_.get() : nullptr;
  for (const auto &tile : tiles_)
    if (tile->id == desk_.marked()) its = tile.get();
  const int now = its == nullptr ? kNothing : its->id;
  const bool another = now != marked_;
  const juce::Rectangle<float> was = mark_.area;
  if (another) {
    const bool there = marked_ == kGuitar || desk_.rig().find(marked_) != nullptr;
    left_ = mark();
    gone_ = there && now != kNothing && dragged_ == nullptr && themeOf(*this).manner.cards > 0 &&
                    !calm()
                ? 0
                : 1;
    marked_ = now;
    set_ = juce::Time::getMillisecondCounterHiRes();
    if (gone_ < 1) startTimerHz(60);
  }
  if (its != nullptr) {
    mark_ = its->mark();
    mark_.area += its->getPosition().toFloat();
  }
  if (marks && (another || mark_.area != was)) marks();
}

ChainBar::Mark ChainBar::mark() const {
  const auto way = static_cast<float>(gone_ < .5 ? 4 * gone_ * gone_ * gone_
                                                 : 1 - std::pow(2 - 2 * gone_, 3) / 2);
  const auto between = [way](float a, float b) { return a + (b - a) * way; };
  const juce::Rectangle<float> a = left_.area, b = mark_.area;
  return {{between(a.getX(), b.getX()), between(a.getY(), b.getY()),
           between(a.getWidth(), b.getWidth()), between(a.getHeight(), b.getHeight())},
          left_.colour.isTransparent() || mark_.colour.isTransparent()
              ? (way < .5f ? left_ : mark_).colour
              : left_.colour.interpolatedWith(mark_.colour, way)};
}

float ChainBar::swelling(int id) const {
  return pointed_ == id && !calm()
             ? Theme::kSwell *
                   static_cast<float>(std::sin(juce::MathConstants<double>::pi * swells_))
             : 0;
}

void ChainBar::swell() {
  const float size = 1 + swelling(kGuitar);
  volume_->setTransform(juce::AffineTransform::scale(size, size, 56, kWire));
  repaint();
}

void ChainBar::showClips(bool clips) {
  if (clips == clips_) return;
  clips_ = clips;
  guitar_->setDescription(clips ? "Input clips" : "");
  guitar_->repaint();
}

void ChainBar::live(bool on) {
  if (on == std::exchange(live_, on)) return;
  passes_ = {};
  repaint();
}

bool ChainBar::moves() const { return live_ && themeOf(*this).manner.live; }

// With nothing played they stand still, which takes nothing.
void ChainBar::hear(double guitar, double passed) {
  if (!moves()) return;
  if (!passes_.hear(desk_.rig(), guitar, passed)) return;
  // in one go: gap by gap takes more
  repaint(80, kStrip.getStart(), getWidth() - 160, kStrip.getLength());
}

void ChainBar::look() {
  for (const auto &each : tiles_) each->look();
}

juce::Point<float> ChainBar::plus() const { return {static_cast<float>(getWidth()) - 82, kWire}; }

void ChainBar::resized() { place(); }

void ChainBar::place() {
  const float room = static_cast<float>(getWidth()) - kFirst - kAfter;
  pitch_ = std::min(kPitch, room / static_cast<float>(std::max<size_t>(1, tiles_.size())));
  const auto put = [this](Tile &tile, float x, float width) {
    tile.setBounds(juce::Rectangle<float>(x - width / 2, 0, width, static_cast<float>(getHeight()))
                       .toNearestInt());
  };
  put(*guitar_, 56, 96);
  volume_->setBounds(juce::Rectangle<float>(48, 48).withCentre({56, kWire}).toNearestInt());
  put(*add_, plus().x, 48);
  const double now = juce::Time::getMillisecondCounterHiRes();
  size_t place = 0;
  for (Tile *tile : order()) {
    const float goes = middle(place++);
    if (tile == dragged_) {
      tile->at = tile->goes = x_;
      continue;
    }
    if (juce::exactlyEqual(goes, tile->goes)) continue;
    if (!slides_ || tile->goes < 0) tile->at = goes;
    tile->from = tile->at;
    tile->goes = goes;
    tile->since = now;
  }
  lay();
}

bool ChainBar::slide() {
  const double now = juce::Time::getMillisecondCounterHiRes();
  bool all = true;
  for (const auto &tile : tiles_) {
    if (juce::exactlyEqual(tile->at, tile->goes)) continue;
    const double way = (now - tile->since) / 1000 / kSlides;
    tile->at = way >= 1 ? tile->goes
                        : tile->goes +
                              (tile->from - tile->goes) * static_cast<float>(std::pow(1 - way, 3));
    all = all && way >= 1;
  }
  lay();
  return !all;
}

void ChainBar::lay() {
  for (Tile *tile : order()) {
    // the open one has its name even when there's no room for the others'
    const bool open = tile->id == desk_.marked();
    tile->setToggleState(open, juce::dontSendNotification);
    const float width = open ? std::max(pitch_, kNamed) : pitch_;
    tile->setBounds(
        juce::Rectangle<float>(tile->at - width / 2, 0, width, static_cast<float>(getHeight()))
            .toNearestInt());
    if (open) tile->toFront(false);
  }
  if (dragged_ != nullptr) dragged_->toFront(false);
  follow();
  repaint();
}

std::vector<ChainBar::Tile *> ChainBar::order() const {
  std::vector<Tile *> out;
  for (const auto &tile : tiles_)
    if (tile.get() != dragged_) out.push_back(tile.get());
  if (dragged_ != nullptr)
    out.insert(out.begin() + static_cast<std::ptrdiff_t>(std::min(to_, out.size())), dragged_);
  return out;
}

bool ChainBar::tabMoves() const {
  return std::any_of(tiles_.begin(), tiles_.end(), [this](const auto &tile) {
    return tile->id == marked_ &&
           (tile.get() == dragged_ || !juce::exactlyEqual(tile->at, tile->goes));
  });
}

void ChainBar::drag(Tile &tile, float x) {
  if (dragged_ != &tile && !calm()) {
    slides_ = true;
    startTimerHz(60);
  }
  dragged_ = &tile;
  const float last = kFirst + pitch_ * static_cast<float>(tiles_.size());
  x_ = juce::jlimit(kFirst, last, x);
  to_ = static_cast<size_t>(juce::jlimit(0, static_cast<int>(tiles_.size()) - 1,
                                         static_cast<int>((x_ - kFirst) / pitch_)));
  place();
}

void ChainBar::drop(Tile &tile) {
  if (dragged_ != &tile) return;
  const int id = tile.id;
  const size_t to = to_;
  const std::vector<Tile *> now = order();  // as the rig will have it
  std::sort(tiles_.begin(), tiles_.end(), [&](const auto &a, const auto &b) {
    return std::find(now.begin(), now.end(), a.get()) < std::find(now.begin(), now.end(), b.get());
  });
  dragged_ = nullptr;
  desk_.change([id, to](Rig &rig) { rig.move(id, to); });
  place();
}

juce::Range<float> ChainBar::tileHigh() { return {kWire - kTile / 2, kWire + kTile / 2}; }

ChainBar::Aim ChainBar::aimAt(float x) const {
  const float along = (x - kFirst) / pitch_, count = static_cast<float>(tiles_.size());
  const float at = std::floor(juce::jlimit(0.0f, count, along)), in = along - at;
  if (along >= 0 && at < count && in > .25f && in < .75f)
    return {Aim::over, 0, tiles_[static_cast<size_t>(at)]->id};
  return {Aim::between, static_cast<size_t>(juce::jlimit(0.0f, count, std::round(along))), 0};
}

void ChainBar::show(const Aim &aim) {
  aim_ = aim;
  repaint();
}

void ChainBar::paintOverChildren(juce::Graphics &g) {
  if (aim_.what == Aim::nowhere) return;
  const Theme &theme = themeOf(*this);
  g.setColour(theme.colour(Theme::kHigh));
  if (aim_.what == Aim::whole) g.drawRect(getLocalBounds().toFloat().reduced(1), 2);
  if (aim_.what == Aim::between)
    g.fillRoundedRectangle(kFirst + pitch_ * static_cast<float>(aim_.place) - 1.5f, 12, 3, 66,
                           1.5f);
  for (const auto &tile : tiles_)
    if (aim_.what == Aim::over && tile->id == aim_.id)
      theme.aimed(g, tile->getBounds().toFloat().withTrimmedTop(9).withTrimmedBottom(3));
}

void ChainBar::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  theme.band(g, getLocalBounds().toFloat());

  std::vector<Theme::Wire> wires;
  const Entry *heard = nullptr;  // the last one so far
  const auto begin = [&](float x, int after = kGuitar) {
    wires.push_back({{},
                     x,
                     x,
                     kWire,
                     heard != nullptr ? art::lookOf(*heard) : art::Look::other,
                     heard == nullptr,
                     live_ ? std::optional<Theme::Live>(passes_.after(after)) : std::nullopt});
    wires.back().path.startNewSubPath(x, kWire);
  };
  const auto end = [&](float x, bool straight = true) {
    wires.back().path.lineTo(x, kWire);
    if (straight) wires.back().to = x;
  };
  bool bent = false;
  begin(86);
  const std::vector<Tile *> tiles = order();
  const auto passed = [&](size_t at) {
    const Entry *its = at < tiles.size() ? desk_.rig().find(tiles[at]->id) : nullptr;
    return its != nullptr && its->problem.isNotEmpty();
  };
  bool over = false;
  for (size_t k = 0; k < tiles.size(); k++) {
    const float x = tiles[k]->at;
    if (passed(k)) {  // round it, and in one go round several
      juce::Path &path = wires.back().path;
      bent = true;
      const float a = x - pitch_ / 2 + kRoom, b = x + pitch_ / 2 - kRoom, top = kOver,
                  r = std::min(kRound, pitch_ / 6);
      if (!over) {
        path.lineTo(a - r, kWire);
        path.quadraticTo(a, kWire, a, kWire - r);
        path.lineTo(a, top + r);
        path.quadraticTo(a, top, a + r, top);
      }
      over = passed(k + 1);
      if (over) continue;
      path.lineTo(b - r, top);
      path.quadraticTo(b, top, b, top + r);
      path.lineTo(b, kWire - r);
      path.quadraticTo(b, kWire, b + r, kWire);
      continue;
    }
    const float half = std::min(33.0f, pitch_ / 2 - 3);
    end(x - half, !std::exchange(bent, false));
    if (const Entry *its = desk_.rig().find(tiles[k]->id);
        its != nullptr && its->on && !desk_.rig().muted(its->id))
      heard = its;
    begin(x + half, tiles[k]->id);
  }
  const float wide = static_cast<float>(getWidth());
  end(plus().x - 22, !bent);
  begin(plus().x + 22);
  end(wide - 42);
  // one tile is over another
  std::erase_if(wires, [](const Theme::Wire &each) { return each.to < each.from; });
  if (adds) theme.hangs(g, plusBox(), adds().area, adds().way);
  theme.wires(g, wires);
  if (gone_ < 1 && theme.manner.flows <= 0) {
    const Mark its = mark();
    theme.chosen(g, its.area, its.colour);
  }
  juce::Path out;
  out.addTriangle(wide - 43, kWire - 6, wide - 32, kWire, wide - 43, kWire + 6);
  g.setColour(theme.colour(Theme::kText2));
  g.fillPath(out);
}

}  // namespace player
