#include "eq_screen.h"

#include <algorithm>
#include <cmath>

#include "calm.h"

namespace player {
namespace {

using Point = juce::Point<float>;
using Area = juce::Rectangle<float>;
constexpr float kNear = 14;      // so far from a point it's still taken
constexpr float kSideways = 3;   // a drag up or down by hand keeps its hertz until it's gone so far
constexpr float kInside = 7;     // a point that would be past the picture's side stands so far in it

const Eq::Handle &handle(int band) { return Eq::kBands[static_cast<size_t>(band)]; }
bool isOff(const Control &cut) { return juce::exactlyEqual(cut.at, cut.usual); }

juce::String sayHertz(double hertz) {  // in little room: "750", "3.2k"
  if (hertz < 1000) return juce::String(juce::roundToInt(hertz));
  juce::String words(hertz / 1000, hertz < 10000 ? 2 : 1);
  return words.trimCharactersAtEnd("0").trimCharactersAtEnd(".") + "k";
}

class Arrows : public juce::Button {  // outwards, or inwards while it's large
 public:
  explicit Arrows(std::function<void()> pressed) : Button("Expand") { onClick = std::move(pressed); }
  void show(bool large) {
    large_ = large;
    setTitle(large ? "Shrink" : "Expand");
    setTooltip(large ? "Back beside the scope and the spectrum" : "As wide as the window, over the scope and the spectrum");
    repaint();
  }
  void paintButton(juce::Graphics &g, bool over, bool down) override {
    themeOf(*this).drawButtonBackground(g, *this, {}, over, down);
    juce::Path arrows;
    const Point middle = getLocalBounds().toFloat().getCentre();
    for (const float side : {1.0f, -1.0f}) {
      const auto at = [&](float x, float y) { return middle + Point(x, y) * side; };
      const float near = 1.5f, far = 6;
      arrows.startNewSubPath(large_ ? at(far, -near) : at(near, -far));
      arrows.lineTo(large_ ? at(near, -near) : at(far, -far));
      arrows.lineTo(large_ ? at(near, -far) : at(far, -near));
      arrows.startNewSubPath(at(far, -far));
      arrows.lineTo(at(near, -near));
    }
    g.setColour(juce::Colour(Theme::kText));
    g.strokePath(arrows, {1.5f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded});
  }

 private:
  bool large_ = false;
};

}  // namespace

// ---- the curve ----

EqCurve::EqCurve(EqOwner &owner, std::function<void(size_t, double)> turn, std::function<void(int)> choose)
    : owner_(owner), turn_(std::move(turn)), choose_(std::move(choose)) {
  setTitle("Curve");
  setWantsKeyboardFocus(true);
  setMouseClickGrabsKeyboardFocus(false);
  addAndMakeVisible(plot_);
}

void EqCurve::refresh(int chosen, bool atOnce) {
  chosen_ = chosen;
  const EqView now = owner_.view();
  if (now.wide != view_.wide) repaint();
  if (!now.spectrum) spectrum_.clear();
  view_ = now;
  const std::vector<Control> &set = owner_.controls();
  const bool flat = set.at(Eq::flat).at > .5;
  controls_ = flat ? Eq::flattened(set) : set;
  plot_.setBounds(area().toNearestInt());
  if (dragged_ < 0) to_ = need();  // not under the mouse
  if (atOnce || !started_ || calm() || getPeer() == nullptr) range_ = to_;
  started_ = started_ || !plot_.getBounds().isEmpty();
  fit();
}

void EqCurve::fit() {
  const std::vector<Control> &set = owner_.controls();
  curve_ = heights(controls_);
  kept_ = set.at(Eq::flat).at > .5 ? heights(set) : std::vector<float>();
  repaint();
}

// As the line goes up the bottom goes, and as it goes down the top: a dB stays as high as it was. The graph
// has more of them only when the line has. The cuts aren't counted: they go down for ever.
EqCurve::Range EqCurve::need() const {
  constexpr double kOver = 1, kZero = 3;  // round the line, and round 0 dB, which is always in it
  const std::vector<Band> all = Eq::bands(controls_), bells(all.begin() + 1, all.end() - 1);
  double low = 1e3, high = -1e3;
  for (int k = 0; k <= 100; k++) {
    const double db = controls_.at(Eq::level).at + Filters::response(bells, across().hertz(static_cast<float>(k) / 100));
    low = std::min(low, db - kOver);
    high = std::max(high, db + kOver);
  }
  const Range usual;
  if (high > usual.high) return {std::min({high - usual.span(), low, -kZero}), high};
  if (low < usual.low) return {low, std::max({low + usual.span(), high, kZero})};
  return usual;
}

std::vector<float> EqCurve::heights(const std::vector<Control> &controls) const {
  const Area in = plot_.getBounds().toFloat();
  const std::vector<Band> bands = Eq::bands(controls);
  const double level = controls.at(Eq::level).at;  // the whole line goes up or down with it
  std::vector<float> out;
  const int steps = juce::roundToInt(in.getWidth());
  for (int k = 0; k <= steps && steps > 0; k++) {
    const double db = level + Filters::response(bands, across().hertz(static_cast<float>(k) / static_cast<float>(steps)));
    out.push_back(in.getY() + levelOf(std::max(db, range_.low - range_.span())));
  }
  return out;
}

Point EqCurve::pointOf(int band) const {
  const Area in = plot_.getBounds().toFloat();
  const float x = in.getX() + in.getWidth() * across().at(controls_.at(handle(band).hertz).at);
  const float seen = std::clamp(x, in.getX() + kInside, in.getRight() - kInside);
  const auto at = static_cast<size_t>(std::clamp(seen - in.getX(), 0.0f, static_cast<float>(curve_.size()) - 1));
  return {seen, std::clamp(curve_[at], in.getY() + kInside, in.getBottom() - kInside)};
}

int EqCurve::near(Point at) const {
  if (curve_.empty()) return -1;
  int out = -1;
  float least = kNear;
  for (int k = 0; k < static_cast<int>(Eq::kBands.size()); k++) {
    const float far = pointOf(k).getDistanceFrom(at) - (k == chosen_ ? .5f : 0.0f);  // of two in one place the chosen one
    if (far >= least) continue;
    least = far;
    out = k;
  }
  return out;
}

void EqCurve::mouseMove(const juce::MouseEvent &e) {
  const int band = near(e.position);
  setMouseCursor(band < 0 ? juce::MouseCursor::NormalCursor : handle(band).cuts() ? juce::MouseCursor::LeftRightResizeCursor : juce::MouseCursor::UpDownLeftRightResizeCursor);
  setTooltip(band < 0 ? "" : handle(band).cuts() ? "Drag it sideways. Off is at its end" : "Drag it: sideways for its hertz, up or down for its dB. Double click: back to 0 dB");
}

void EqCurve::mouseDown(const juce::MouseEvent &e) {
  dragged_ = e.mods.isPopupMenu() ? -1 : near(e.position);
  across_ = false;
  if (dragged_ < 0) return;
  choose_(dragged_);
  from_ = pointOf(dragged_);
  fromDb_ = handle(dragged_).cuts() ? 0 : controls_.at(handle(dragged_).db).at;
}

void EqCurve::mouseDrag(const juce::MouseEvent &e) {
  if (dragged_ < 0) return;
  const Point gone = e.position - e.mouseDownPosition;
  across_ = across_ || std::abs(gone.x) >= kSideways;
  const int band = dragged_;
  if (across_) toHertz(band, from_.x + gone.x);
  if (!handle(band).cuts()) turn_(handle(band).db, fromDb_ - gone.y * range_.span() / plot_.getHeight());
}

// To where it's `x` across; a cut at its side of the picture is off, whatever the picture's range.
void EqCurve::toHertz(int band, float x) {
  const Area in = plot_.getBounds().toFloat();
  const Control &its = controls_.at(handle(band).hertz);
  const bool atEnd = its.usual <= its.low ? x <= in.getX() + kInside : x >= in.getRight() - kInside;
  turn_(handle(band).hertz, handle(band).cuts() && atEnd ? its.usual : across().hertz((x - in.getX()) / in.getWidth()));
}

void EqCurve::mouseUp(const juce::MouseEvent &) {
  dragged_ = -1;
  refresh(chosen_);
}

void EqCurve::mouseDoubleClick(const juce::MouseEvent &e) {
  const int band = near(e.position);
  if (band < 0) return;
  dragged_ = -1;
  const size_t which = handle(band).cuts() ? handle(band).hertz : handle(band).db;
  turn_(which, controls_.at(which).usual);
}

bool EqCurve::keyPressed(const juce::KeyPress &key) {
  const Eq::Handle &its = handle(chosen_);
  const auto hertz = [&](double octaves) { turn_(its.hertz, controls_.at(its.hertz).at * std::exp2(octaves)); return true; };
  const auto db = [&](double more) { if (!its.cuts()) turn_(its.db, controls_.at(its.db).at + more); return !its.cuts(); };
  if (key.isKeyCode(juce::KeyPress::leftKey)) return hertz(-1.0 / 12);
  if (key.isKeyCode(juce::KeyPress::rightKey)) return hertz(1.0 / 12);
  if (key.isKeyCode(juce::KeyPress::upKey)) return db(.5);
  if (key.isKeyCode(juce::KeyPress::downKey)) return db(-.5);
  return false;
}

// Drawn 15 times a second, as the scope and the spectrum are (D-1053).
void EqCurve::look(double passed) {
  if (const double low = to_.low - range_.low, high = to_.high - range_.high; std::abs(low) + std::abs(high) > 0) {
    const double share = 1 - std::exp(-passed / .06);
    range_ = std::abs(low) + std::abs(high) < .05 ? to_ : Range{range_.low + share * low, range_.high + share * high};
    fit();
  }
  waits_ += passed;
  turnToDraw_ = !turnToDraw_;
  const juce::ComponentPeer *peer = getPeer();
  if (!turnToDraw_ || !view_.spectrum || (peer != nullptr && peer->isMinimised())) return;
  const Seen seen = owner_.seen();
  const double since = std::exchange(waits_, 0);
  const bool still = spectrum_.empty();
  if (seen.after != nullptr && playing_.look(seen.after->count(), since)) spectrum_.look(*seen.after, seen.after->count(), since, seen.full);
  else spectrum_.quiet(since);
  if (!still || !spectrum_.empty()) plot_.repaint();
}

void EqCurve::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const Area in = plot_.getBounds().toFloat();
  for (int db = juce::roundToInt(std::ceil((range_.low + .7) / step())) * step(); db <= range_.high - .7; db += step())
    theme.write(g, db > 0 ? "+" + juce::String(db) : juce::String(db), theme.figures(10), Theme::kText3, 0, in.getY() + levelOf(db) + 3.5f, kBefore - 6, juce::Justification::right);
  across().marks([&](float at, const char *word) { theme.centred(g, word, theme.figures(11), Theme::kText3, in.getX() + in.getWidth() * at, in.getBottom() + 14, 40); });
  if (hasKeyboardFocus(true)) theme.focus(g, in.expanded(2));
}

void EqCurve::draw(juce::Graphics &g, Area in) {
  const Theme &theme = themeOf(*this);
  theme.well(g, in);
  std::vector<float> upright, level;
  across().marks([&](float at, const char *) { upright.push_back(in.getWidth() * at); });
  for (int db = juce::roundToInt(std::ceil(range_.low / step())) * step(); db < range_.high; db += step()) level.push_back(levelOf(db));
  theme.grid(g, in, upright, level);
  g.setColour(juce::Colour(Theme::kLine));
  g.fillRect(in.withHeight(1).withY(in.getY() + levelOf(0)));
  const juce::Colour colour = owner_.seen().colour;
  if (view_.spectrum && !spectrum_.empty()) {
    const std::vector<float> now = across().heights(spectrum_.now(), in);
    theme.fill(g, in, now, colour);
    theme.trace(g, in, now, colour.withAlpha(.55f), false);
    if (view_.peaks) theme.trace(g, in, across().heights(spectrum_.held(), in), juce::Colour(Theme::kText).withAlpha(.38f), false);
  }
  if (!kept_.empty()) theme.dotted(g, in, kept_, juce::Colour(Theme::kText).withAlpha(.45f));
  theme.trace(g, in, curve_, juce::Colour(Theme::kText), true);
  if (curve_.empty()) return;
  for (int k = 0; k < static_cast<int>(Eq::kBands.size()); k++)
    if (k != chosen_) theme.point(g, pointOf(k), colour, false);
  theme.point(g, pointOf(chosen_), colour, true);
}

// ---- a band's box ----

// Its name and its figures, which can be typed. Pressed, it's the chosen one.
class EqScreen::Box : public juce::Button {
 public:
  Box(EqScreen &of, int band) : Button(juce::String(handle(band).name) + " band"), of_(of), band_(band) {
    for (juce::Label *each : {&hertz_, &db_}) {
      each->setBorderSize({});
      each->setMinimumHorizontalScale(1);
      each->setEditable(true);
      each->setTooltip("Click to type");
      each->onEditorShow = [this] { of_.choose(band_); };
    }
    hertz_.setName(juce::String(handle(band).name) + " Hz");
    db_.setName(juce::String(handle(band).name) + " dB");
    hertz_.onTextChange = [this] { typed(handle(band_).hertz, hertz_); };
    addAndMakeVisible(hertz_);
    if (handle(band).cuts()) return;
    db_.onTextChange = [this] { typed(handle(band_).db, db_); };
    addAndMakeVisible(db_);
  }
  using Button::clicked;
  void clicked() override { of_.choose(band_); }
  void show(const std::vector<Control> &heard, bool chosen, bool line) {
    line_ = line;
    setToggleState(chosen, juce::dontSendNotification);
    const Control &its = heard.at(handle(band_).hertz);
    const bool cuts = handle(band_).cuts();
    put(hertz_, cuts && isOff(its) ? juce::String("Off") : !cuts ? sayHertz(its.at) : its.at < 1000 ? sayHertz(its.at) + " Hz" : sayHertz(its.at).replace("k", " kHz"));
    if (!cuts) put(db_, sayDb(heard.at(handle(band_).db).at));
    for (juce::Label *each : {&hertz_, &db_}) {
      each->setFont(themeOf(*this).figures(line ? 12.0f : 11.0f));
      each->setColour(juce::Label::textColourId, juce::Colour(chosen ? Theme::kText : Theme::kText2));
    }
    resized();
  }
  void resized() override {
    using Side = juce::Justification;
    const bool cuts = handle(band_).cuts();
    if (line_) {
      auto all = getLocalBounds().reduced(12, 6);
      if (!cuts) db_.setBounds(all.removeFromRight(44));
      hertz_.setBounds(all.removeFromRight(60));
      hertz_.setJustificationType(Side::centredRight);
      db_.setJustificationType(Side::centredRight);
      return;
    }
    auto all = getLocalBounds().withTrimmedTop(20).withHeight(15).reduced(3, 0);
    hertz_.setJustificationType(cuts ? Side::centred : Side::centredRight);
    db_.setJustificationType(Side::centredLeft);
    if (cuts) return hertz_.setBounds(all);
    hertz_.setBounds(all.removeFromLeft(all.getWidth() / 2 - 3));
    db_.setBounds(all.withTrimmedLeft(5));
  }
  void paintButton(juce::Graphics &g, bool over, bool down) override {
    Theme &theme = themeOf(*this);
    theme.drawButtonBackground(g, *this, {}, over, down);
    const float wide = static_cast<float>(getWidth());
    if (line_) theme.write(g, handle(band_).name, theme.text(13), Theme::kText, 12, 19.5f, wide / 2);
    else theme.centred(g, handle(band_).name, theme.text(12), Theme::kText, wide / 2, 16, wide);
  }

 private:
  static void put(juce::Label &label, const juce::String &words) {
    if (!label.isBeingEdited()) label.setText(words, juce::dontSendNotification);
  }
  void typed(size_t control, juce::Label &label) {
    of_.turn(control, readPlace(Eq::controls().at(control), label.getText()));
    of_.refresh(of_.expanded_);  // what couldn't be is written as it is
  }
  EqScreen &of_;
  const int band_;
  bool line_ = false;  // its name and figures side by side
  juce::Label hertz_, db_;
};

// ---- all of it ----

EqScreen::EqScreen(EqOwner &owner, Where where, std::function<void()> expand)
    : owner_(owner), where_(where),
      curve_(owner, [this](size_t control, double place) { turn(control, place); }, [this](int band) { choose(band); }),
      flat_("Flat", "Reset", [this] {
        owner_.turn(Eq::flat, owner_.controls().at(Eq::flat).at > .5 ? 0 : 1);
        refresh(expanded_);
      }, [this] {
        for (size_t k = 0; k < Eq::kControls; k++) owner_.turn(k, owner_.controls().at(k).usual);
        refresh(expanded_);
      }),
      level_(owner.controls().at(Eq::level), false, [this](double place) {
        owner_.turn(Eq::level, place);
        curve_.refresh(chosen_, true);
      }) {
  setInterceptsMouseClicks(false, true);
  const EqView view = owner.view();
  levers_[0] = onOff("Spectrum", "What comes out of the EQ, behind its curve", view.spectrum, [this](bool on) { show([on](EqView &its) { its.spectrum = on; }); });
  levers_[1] = onOff("Peaks", "The highest each frequency has just been: it stands a second, then sinks", view.peaks, [this](bool on) { show([on](EqView &its) { its.peaks = on; }); });
  levers_[2] = onOff("Full range", "20 Hz to 20 kHz, for hum and fizz. Off: 50 Hz to 10 kHz, where a guitar is", view.wide, [this](bool on) { show([on](EqView &its) { its.wide = on; }); });
  flat_.setTooltip("Every band flat, to compare; pressed again, as it was. Hold it to reset the EQ, its Level too");
  addAndMakeVisible(curve_);
  for (int k = 0; k < static_cast<int>(boxes_.size()); k++) addAndMakeVisible(*(boxes_[static_cast<size_t>(k)] = std::make_unique<Box>(*this, k)));
  for (const auto &each : levers_) {
    for (juce::Component *button : each->getChildren()) button->setTitle("EQ: " + each->getName());  // the spectrum at the right has the same
    addAndMakeVisible(*each);
  }
  addAndMakeVisible(flat_);
  addAndMakeVisible(level_);
  if (expand != nullptr) addAndMakeVisible(*(expand_ = std::make_unique<Arrows>(std::move(expand))));
}

EqScreen::~EqScreen() = default;

// A band moved while it's all flat: that's the new setting, the others as flat as they are heard.
void EqScreen::turn(size_t control, double place) {
  if (owner_.controls().at(Eq::flat).at > .5) {
    const std::vector<Control> heard = Eq::flattened(owner_.controls());
    for (size_t k = 0; k < heard.size(); k++) owner_.turn(k, heard[k].at);
  }
  owner_.turn(control, place);
  refresh(expanded_);
}

void EqScreen::choose(int band) {
  chosen_ = band;
  refresh(expanded_);
}

void EqScreen::show(const std::function<void(EqView &)> &how) {
  EqView view = owner_.view();
  how(view);
  owner_.setView(view);
  refresh(expanded_);
}

void EqScreen::refresh(bool expanded) {
  if (std::exchange(expanded_, expanded) != expanded) resized();
  const std::vector<Control> &set = owner_.controls();
  const bool flat = set.at(Eq::flat).at > .5;
  const std::vector<Control> heard = flat ? Eq::flattened(set) : set;
  for (int k = 0; k < static_cast<int>(boxes_.size()); k++) boxes_[static_cast<size_t>(k)]->show(heard, k == chosen_, expanded_);
  const EqView view = owner_.view();
  levers_[0]->show(view.spectrum);
  levers_[1]->show(view.peaks);
  levers_[2]->show(view.wide);
  levers_[1]->setEnabled(view.spectrum);
  levers_[1]->setAlpha(view.spectrum ? 1 : .45f);
  flat_.setToggleState(flat, juce::dontSendNotification);
  level_.show(set.at(Eq::level).at);
  if (auto *arrows = dynamic_cast<Arrows *>(expand_.get())) arrows->show(expanded_);
  curve_.refresh(chosen_);
}

Area EqScreen::plot() const {
  const float wide = static_cast<float>(getWidth()), high = static_cast<float>(getHeight());
  if (where_ == Where::window) return {46, 80, wide - 146, high - 164};
  return {42, 58, wide - 232, high - 58 - (expanded_ ? 64.0f : 72.0f)};
}

float EqScreen::faderAt() const { return static_cast<float>(getWidth()) - (where_ == Where::window ? 58.0f : 146.0f); }

void EqScreen::resized() {
  if (getWidth() <= 0) return;
  const bool card = where_ == Where::card;
  const float wide = static_cast<float>(getWidth());
  const Area in = plot();
  curve_.setBounds(Area(in.getX() - EqCurve::kBefore, in.getY(), in.getWidth() + EqCurve::kBefore, in.getHeight() + EqCurve::kUnder).toNearestInt());
  constexpr float kApart = 6;
  const float each = (in.getWidth() - 4 * kApart) / 5, top = in.getBottom() + (expanded_ ? 22.0f : 24.0f);
  for (size_t k = 0; k < boxes_.size(); k++)
    boxes_[k]->setBounds(Area(in.getX() + static_cast<float>(k) * (each + kApart), top, each, expanded_ ? 30.0f : 38.0f).toNearestInt());
  flat_.setBounds(card ? juce::Rectangle<int>(184, 17, 56, 28) : juce::Rectangle<int>(216, 8, 56, 28));
  lineUp({levers_[0].get(), levers_[1].get(), levers_[2].get()}, wide - (expand_ != nullptr ? 60.0f : card ? 28.0f : 104.0f), card ? 31.0f : 22.0f);
  if (expand_ != nullptr) expand_->setBounds(Area(wide - 46, 17, 28, 28).toNearestInt());
  level_.place(faderAt(), in.getY() + 20, in.getBottom() - 6, 76);
}

void EqScreen::paint(juce::Graphics &g) {  // where its Level changes nothing
  const Area in = plot();
  const float y = (in.getY() + 20 + in.getBottom() - 6) / 2;
  g.setColour(juce::Colour(Theme::kText3));
  for (const float side : {-1.0f, 1.0f}) g.fillRect(Area(5, 1).withCentre({faderAt() + side * 17, y}));
}

}  // namespace player
