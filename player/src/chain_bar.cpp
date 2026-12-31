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
constexpr float kRoom = 5;      // between a wire that goes round a block and the block's space
constexpr float kInside = 5;    // between that wire and the box in it, at the top and the sides
constexpr float kOver = 4;      // how high the wire goes
constexpr float kAfter = 114;  // for + and the way out
}  // namespace

// Dragged or by the wheel it turns; clicked it opens the guitar, as the circle does.
class ChainBar::Volume : public juce::Slider {
 public:
  explicit Volume(ChainBar &bar) : Slider(RotaryHorizontalVerticalDrag, NoTextBox), bar_(bar) {
    setTitle("Guitar volume in the chain");
    setRange(0, 1, .001);
    setRotaryParameters(1.25f * juce::MathConstants<float>::pi, 2.75f * juce::MathConstants<float>::pi, true);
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
  void mouseEnter(const juce::MouseEvent &e) override { Slider::mouseEnter(e); bar_.repaint(); }
  void mouseExit(const juce::MouseEvent &e) override { Slider::mouseExit(e); bar_.repaint(); }

 private:
  ChainBar &bar_;
};

class ChainBar::Tile : public juce::Button {
 public:
  Tile(ChainBar &bar, int its, const juce::String &title) : Button(title), id(its), bar_(bar) {}

  using Button::clicked;
  void clicked() override {
    if (id == kNothing) bar_.desk_.toggleAdd();
    else bar_.desk_.open(id);
  }
  void mouseDown(const juce::MouseEvent &e) override {
    moved_ = false;
    if (id > 0 && e.mods.isPopupMenu()) return bar_.desk_.menu(id, *this);
    Button::mouseDown(e);
  }
  // Its footswitch. The first of the two clicks has opened it. A third one in a row is a click again.
  void mouseDoubleClick(const juce::MouseEvent &e) override {
    if (moved_ || e.mods.isPopupMenu() || e.getNumberOfClicks() % 2 != 0) return;
    const Entry *its = bar_.desk_.rig().find(id);
    if (its == nullptr || !switches(*its)) return;
    bar_.desk_.change([id = id, on = !its->on](Rig &rig) { rig.switchOn(id, on); });
  }
  void look() {
    const Entry *its = bar_.desk_.rig().find(id);
    const juce::String now = its != nullptr && builtIn(its->kind) ? settingOf(*its) + (its->kind == Kind::delay ? ", " + its->controls.at(Echo::note).positions[juce::roundToInt(its->controls.at(Echo::note).at)] : juce::String()) : juce::String();
    if (now == getDescription()) return;
    setDescription(now);
    repaint();
  }
  static bool switches(const Entry &its) { return !its.out && its.problem.isEmpty(); }  // the double click does something

  void mouseDrag(const juce::MouseEvent &e) override {
    if (id <= 0 || e.mods.isPopupMenu()) return;
    moved_ = moved_ || std::abs(e.getDistanceFromDragStartX()) > 6;
    if (moved_) bar_.drag(*this, e.getEventRelativeTo(&bar_).position.x);
  }
  void mouseUp(const juce::MouseEvent &e) override {
    if (!moved_) return Button::mouseUp(e);
    setState(buttonNormal);
    bar_.drop(*this);
  }

  juce::String getTooltip() override {
    if (id == kGuitar && bar_.clips_) return "Your guitar is too loud for the sound card's input, which cuts its peaks off: turn the input's gain down";
    const int share = juce::roundToInt(100 * bar_.desk_.rig().share(id));
    return Button::getTooltip() + (share > 0 ? ". It takes " + juce::String(share) + " % of the time there is" : juce::String());
  }
  void paintButton(juce::Graphics &g, bool over, bool) override {
    if (id == kNothing) paintAdd(g, over);
    else if (id == kGuitar) paintGuitar(g, over);
    else if (const Entry *its = bar_.desk_.rig().find(id)) paintBlock(g, *its, over);
  }

  const int id;

 private:
  float x() const { return static_cast<float>(getWidth()) / 2; }
  bool open() const { return bar_.desk_.open() == id; }

  void paintAdd(juce::Graphics &g, bool over) {
    const Theme &theme = themeOf(*this);
    const auto box = juce::Rectangle<float>(44, 44).withCentre({x(), kWire});
    const bool adding = bar_.desk_.adding();
    if (adding) theme.chosen(g, box);
    else theme.dashed(g, box, over || hasKeyboardFocus(true) ? Theme::kHigh : Theme::kText3);
    theme.centred(g, "+", theme.text(20), adding ? Theme::kText : Theme::kText2, x(), kWire + 7, 44);
  }

  void paintGuitar(juce::Graphics &g, bool over) {
    const Theme &theme = themeOf(*this);
    const Guitar &guitar = bar_.desk_.rig().guitar();
    if (open()) theme.chosen(g, getLocalBounds().toFloat().withTrimmedTop(9).withTrimmedBottom(3));
    const Volume &volume = *bar_.volume_;
    for (const float r : {23.0f, 14.3f, 6.5f}) {
      if (volume.isVisible()) break;
      g.setColour(juce::Colour(bar_.clips_ && r > 20 ? Theme::kError : r > 20 && !over ? Theme::kText2 : r > 7 && r < 20 ? Theme::kLine : Theme::kText));
      g.drawEllipse(juce::Rectangle<float>(2 * r, 2 * r).withCentre({x(), kWire}).expanded(r * bar_.swelling(id)), 1.2f);
    }
    if (bar_.pointed_ == id && calm() && !open()) theme.focus(g, juce::Rectangle<float>(52, 52).withCentre({x(), kWire}));
    if (bar_.clips_) return names(g, "Guitar", juce::String::charToString(0x25b2) + " Input clips", Theme::kText, Theme::kError);
    names(g, "Guitar", guitar.buffered() ? "Buffered" : volume.isMouseOverOrDragging() ? volume.figure() : guitar.its().name, Theme::kText, Theme::kText2);
  }

  void paintBlock(juce::Graphics &g, const Entry &its, bool over) {
    const Theme &theme = themeOf(*this);
    // one the wire goes round stands inside it
    const bool passed = its.out || its.problem.isNotEmpty();
    const float in = passed ? kRoom + kInside : 0;
    const float size = std::min(kTile, bar_.pitch_ - (passed ? 2 * in + 6 : 12));
    const bool pointed = bar_.pointed_ == id;
    const auto box = juce::Rectangle<float>(size, size).withCentre({x(), kWire}).expanded(size * bar_.swelling(id) / 2);
    const art::Look look = art::lookOf(its);
    const bool muted = bar_.desk_.rig().muted(id), on = its.on && !its.out && its.problem.isEmpty() && !muted;
    const juce::uint32 wrong = its.problem.isNotEmpty() ? Theme::kWarning : Theme::kError;
    const auto round = getLocalBounds().toFloat().withTrimmedTop(kOver + kInside).withTrimmedBottom(3).reduced(in, 0);
    if (open()) theme.chosen(g, round);
    const auto dashes = passed && !open() ? round : round.reduced(2);
    if (its.problem.isNotEmpty() || muted) theme.dashed(g, dashes, wrong);
    else if (its.out) theme.dashed(g, dashes, Theme::kText3);
    theme.tile(g, box, art::colourOf(look), on, builtIn(its.kind));
    art::icon(g, box.reduced(size / 13), look, juce::Colour(on ? Theme::kBack : Theme::kText3));
    if ((over || hasKeyboardFocus(true) || (pointed && calm())) && !open()) theme.focus(g, box.expanded(2));  // the open one is marked already
    const juce::String mark = juce::String::charToString(0x25b2) + " ";
    const juce::String state = its.missing                  ? mark + "Not found"
                               : its.problem.isNotEmpty()   ? mark + "Can't be played"
                               : its.out                    ? juce::String("Taken out")
                               : muted                      ? mark + "Muted"
                               : !its.on                    ? juce::String("Bypassed")
                               : its.global                 ? juce::String("Global")
                               : builtIn(its.kind)          ? settingOf(its)
                                                            : art::wordOf(its);
    const juce::String note = its.kind == Kind::delay && state == settingOf(its) ? its.controls.at(Echo::note).positions[juce::roundToInt(its.controls.at(Echo::note).at)] : juce::String();
    names(g, bar_.desk_.rig().nameOf(its), state, on || muted ? Theme::kText : Theme::kText3,
          its.problem.isNotEmpty() || muted ? wrong : open() ? Theme::kText : Theme::kText2, 2 * in, note);
  }

  void names(juce::Graphics &g, const juce::String &name, const juce::String &under, juce::uint32 colour,
             juce::uint32 dim, float less = 0, const juce::String &note = {}) {
    if (!open() && id != kGuitar && bar_.pitch_ < kNamed) return;
    const Theme &theme = themeOf(*this);
    const float width = static_cast<float>(getWidth()) - 4 - less;
    theme.centred(g, name, theme.text(13, open()), open() ? Theme::kText : colour, x(), kWire + 42, width);
    if (note.isEmpty()) return theme.centred(g, under, theme.text(12), dim, x(), kWire + 60, width);
    const float words = juce::GlyphArrangement::getStringWidth(theme.text(12), under) + 5, from = x() - (words + art::note(nullptr, {}, note, {})) / 2;
    theme.write(g, under, theme.text(12), dim, from, kWire + 60, words);
    art::note(&g, {from + words, kWire + 60}, note, juce::Colour(dim));
  }

  ChainBar &bar_;
  bool moved_ = false;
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
    const auto old = std::find_if(tiles_.begin(), tiles_.end(),
                                  [&](const auto &tile) { return tile != nullptr && tile->id == each.id; });
    now.push_back(old != tiles_.end() ? std::move(*old) : std::make_unique<Tile>(*this, each.id, each.name));
    now.back()->setTitle(each.name);
    const juce::String goes = builtIn(each.kind) && each.kind != Kind::eq ? juce::String(". Goes best ") + aboutBuiltIn(each.kind).goes : juce::String();
    now.back()->setTooltip(each.name + goes + (Tile::switches(each) ? juce::String(". Double click to ") + (each.on ? "bypass it" : "switch it on") + ", drag to move it"
                                                             : juce::String(". Drag it to move it")));
    addAndMakeVisible(*now.back());
  }
  if (std::none_of(now.begin(), now.end(), [&](const auto &tile) { return tile.get() == dragged_; }))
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
  swells_ = (juce::Time::getMillisecondCounterHiRes() - since_) / 1000 / Theme::kSwells;
  if (swells_ >= 1) {
    pointed_ = 0;
    stopTimer();
  }
  swell();
}

float ChainBar::swelling(int id) const {
  return pointed_ == id && !calm() ? Theme::kSwell * static_cast<float>(std::sin(juce::MathConstants<double>::pi * swells_)) : 0;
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

void ChainBar::look() {
  for (const auto &each : tiles_) each->look();
}

juce::Point<float> ChainBar::plus() const {
  return {static_cast<float>(getWidth()) - 82, kWire};
}

void ChainBar::resized() { place(); }

void ChainBar::place() {
  const float room = static_cast<float>(getWidth()) - kFirst - kAfter;
  pitch_ = std::min(kPitch, room / static_cast<float>(std::max<size_t>(1, tiles_.size())));
  const auto put = [this](Tile &tile, float x, float width) {
    tile.setBounds(juce::Rectangle<float>(x - width / 2, 0, width, static_cast<float>(getHeight())).toNearestInt());
  };
  put(*guitar_, 56, 96);
  volume_->setBounds(juce::Rectangle<float>(48, 48).withCentre({56, kWire}).toNearestInt());
  put(*add_, plus().x, 48);
  size_t at = 0;
  for (const auto &tile : tiles_) {
    if (tile.get() == dragged_) continue;
    if (dragged_ != nullptr && at == to_) at++;  // the space it would go in
    // the open one has its name even when there's no room for the others'
    const bool open = tile->id == desk_.open();
    tile->setToggleState(open, juce::dontSendNotification);
    put(*tile, middle(at++), open ? std::max(pitch_, kNamed) : pitch_);
    if (open) tile->toFront(false);
  }
  if (dragged_ != nullptr) {
    put(*dragged_, x_, pitch_);
    dragged_->toFront(false);
  }
  repaint();
}

void ChainBar::drag(Tile &tile, float x) {
  dragged_ = &tile;
  const float last = kFirst + pitch_ * static_cast<float>(tiles_.size());
  x_ = juce::jlimit(kFirst, last, x);
  to_ = static_cast<size_t>(juce::jlimit(0, static_cast<int>(tiles_.size()) - 1,
                                         static_cast<int>((x_ - kFirst) / pitch_)));
  place();
}

void ChainBar::drop(Tile &tile) {
  if (dragged_ != &tile) return;
  dragged_ = nullptr;
  const int id = tile.id;
  const size_t to = to_;
  desk_.change([id, to](Rig &rig) { rig.move(id, to); });
  place();
}

ChainBar::Aim ChainBar::aimAt(float x) const {
  const float along = (x - kFirst) / pitch_, count = static_cast<float>(tiles_.size());
  const float at = std::floor(juce::jlimit(0.0f, count, along)), in = along - at;
  if (along >= 0 && at < count && in > .25f && in < .75f) return {Aim::over, 0, tiles_[static_cast<size_t>(at)]->id};
  return {Aim::between, static_cast<size_t>(juce::jlimit(0.0f, count, std::round(along))), 0};
}

void ChainBar::show(const Aim &aim) {
  aim_ = aim;
  repaint();
}

void ChainBar::paintOverChildren(juce::Graphics &g) {
  if (aim_.what == Aim::nowhere) return;
  g.setColour(juce::Colour(Theme::kHigh));
  if (aim_.what == Aim::whole) g.drawRect(getLocalBounds().toFloat().reduced(1), 2);
  if (aim_.what == Aim::between) g.fillRoundedRectangle(kFirst + pitch_ * static_cast<float>(aim_.place) - 1.5f, 12, 3, 66, 1.5f);
  for (const auto &tile : tiles_)
    if (aim_.what == Aim::over && tile->id == aim_.id)
      g.drawRoundedRectangle(tile->getBounds().toFloat().withTrimmedTop(9).withTrimmedBottom(3).reduced(1), 3, 2);
}

void ChainBar::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  g.fillAll(juce::Colour(Theme::kPanel));
  g.setColour(juce::Colour(Theme::kLine));
  g.fillRect(0, 0, getWidth(), 1);
  g.fillRect(0, getHeight() - 1, getWidth(), 1);

  juce::Path path;
  path.startNewSubPath(86, kWire);
  const auto passed = [&](size_t at) {
    const Entry *its = at < tiles_.size() ? desk_.rig().find(tiles_[at]->id) : nullptr;
    return its != nullptr && (its->out || its->problem.isNotEmpty());
  };
  bool over = false;
  for (size_t k = 0; k < tiles_.size() && dragged_ == nullptr; k++) {
    const float x = tiles_[k]->getBounds().toFloat().getCentreX();
    if (passed(k)) {  // round it, and in one go round several
      const float a = x - pitch_ / 2 + kRoom, b = x + pitch_ / 2 - kRoom, top = kOver, r = std::min(kRound, pitch_ / 6);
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
    path.lineTo(x - half, kWire);
    path.startNewSubPath(x + half, kWire);
  }
  const float end = static_cast<float>(getWidth());
  path.lineTo(plus().x - 22, kWire);
  path.startNewSubPath(plus().x + 22, kWire);
  path.lineTo(end - 42, kWire);
  theme.wire(g, path);
  juce::Path out;
  out.addTriangle(end - 43, kWire - 6, end - 32, kWire, end - 43, kWire + 6);
  g.setColour(juce::Colour(Theme::kText2));
  g.fillPath(out);
}

}  // namespace player
