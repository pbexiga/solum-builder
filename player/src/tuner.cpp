#include "tuner.h"

#include <algorithm>
#include <cmath>

namespace player {
namespace {

using Area = juce::Rectangle<float>;
const char *const kMutes = "tuner mutes", *const kA = "tuner a", *const kStrobe = "tuner strobe";
constexpr int kWide = 460, kHigh = 303, kHead = 44, kFoot = 36;
// seconds from one time to the next, at least: every second look
constexpr double kListens = 1 / 16.0;
constexpr double kEases = .05;  // seconds the needle takes for most of its way
// pixels a second the strobe's bars go for each cent near 0, and at most: faster, the finest would
// seem to turn back
constexpr double kEach = 6, kMost = 150;
constexpr double kRound = 44;  // pixels, after which all its bars are where they were
constexpr double kTrails = .1;  // seconds of their way that they leave behind them

}  // namespace

Tuner::Tuner(Chain &chain, juce::PropertiesFile &settings, std::function<void()> changed)
    : chain_(chain),
      settings_(settings),
      changed_(std::move(changed)),
      mute_(settings.getBoolValue(kMutes, true)),
      strobe_(settings.getBoolValue(kStrobe, false)),
      a_(std::clamp(settings.getIntValue(kA, kUsualA), kLeastA, kMostA)) {
  bars_ = onOff("Strobe", "", strobe_, [this](bool on) {
    strobe_ = on;
    settings_.setValue(kStrobe, on);
    screen_.repaint();
  });
  switch_ = onOff("Mute while tuning", "Nothing is heard while the tuner is open", mute_,
                  [this](bool on) {
                    mute_ = on;
                    settings_.setValue(kMutes, on);
                    changed_();
                  });
  close_.onClick = [this] { open(false); };
  reset_.setTooltip("Back to 440 Hz");
  reset_.onClick = [this] { setA(kUsualA); };
  setWantsKeyboardFocus(true);
  for (juce::Component *each : std::initializer_list<juce::Component *>{
           &screen_, switch_.get(), &close_, bars_.get(), &number_})
    addAndMakeVisible(each);
  addChildComponent(reset_);
}

void Tuner::open(bool open) {
  if (open == isVisible()) return;
  number_.hideEditor(false);
  tuning_.clear();
  waits_ = at_ = along_ = 0;
  shown_ = now();
  setVisible(open);
  if (open && isShowing()) grabKeyboardFocus();
  changed_();
}

void Tuner::hang(int middle, int top) {
  box_ = {middle - kWide / 2, top, kWide, kHigh};
  screen_.setBounds(box_.withTrimmedTop(kHead).withTrimmedBottom(kFoot).reduced(1, 0));
  close_.setBounds(box_.getRight() - 84, box_.getY() + 8, 68, 28);
  lineUp({switch_.get()}, static_cast<float>(close_.getX()) - 16,
         static_cast<float>(box_.getY()) + kHead / 2.0f);
  arrange();
}

// The line along its bottom.
void Tuner::arrange() {
  number_.setText(juce::String(a_), juce::dontSendNotification);
  if (box_.isEmpty()) return;
  const int x = box_.getX() + 46, y = box_.getBottom() - kFoot / 2;
  const int figures =
      juce::roundToInt(juce::GlyphArrangement::getStringWidth(themeOf(*this).figures(13), "440"));
  number_.setFont(themeOf(*this).figures(13));
  number_.setBounds(x - Number::kSide, y - 13, figures + 2 * Number::kSide, 26);
  reset_.setBounds(number_.getRight() + 34, y - 11, 54, 22);
  reset_.setVisible(a_ != kUsualA);
  lineUp({bars_.get()}, static_cast<float>(box_.getRight()) - 16, static_cast<float>(y));
  repaint(box_);
}

void Tuner::setA(int hertz) {
  if (hertz > 0) a_ = std::clamp(hertz, kLeastA, kMostA);  // nothing typed: as it was
  settings_.setValue(kA, a_);
  arrange();
}

void Tuner::look(double passed) {
  if (!isVisible()) return;
  waits_ += passed;
  if (waits_ >= kListens) {
    const double since = std::exchange(waits_, 0);
    const Tape &tape = chain_.heard.guitarTape;
    const std::uint64_t end = tape.count();
    plays_ = playing_.look(end, since);
    const int before = tuning_.any() ? tuning_.note() : -1;
    tuning_.hear(plays_ ? ear_.hear(tape, end) : Ear::Heard{}, a_, since);
    // another note: no way from the last one
    if (tuning_.any() && tuning_.note() != before) at_ = tuning_.cents();
  }
  at_ += (tuning_.cents() - at_) * (1 - std::exp(-passed / kEases));
  along_ = std::fmod(along_ + speed() * passed, kRound);
  if (Shown fresh = now(); !(fresh == shown_)) {
    const double along = std::exchange(shown_.along, fresh.along);
    const bool all = !(fresh == shown_) || !strobe_ || juce::exactlyEqual(along, fresh.along);
    shown_ = std::move(fresh);
    if (all)
      screen_.repaint();
    else
      screen_.repaint(bars() - screen_.getPosition());  // nothing else has moved
  }
}

double Tuner::speed() const { return tuning_.any() ? kMost * std::tanh(kEach * at_ / kMost) : 0; }

Tuner::Shown Tuner::now() const {
  Shown out;
  out.any = tuning_.any();
  if (!out.any) {
    out.words = plays_ ? "Play a string" : "No sound comes in from the sound card";
    return out;
  }
  out.name = tuning_.name();
  out.octave = juce::String(tuning_.octave());
  out.in = tuning_.inTune();
  out.words = tuning_.says();
  out.hertz = juce::String(tuning_.hertz(), 1) + " Hz";
  // half a pixel
  out.cents = static_cast<float>(juce::roundToInt(8 * std::clamp(at_, -50.0, 50.0))) / 8;
  if (strobe_) out.along = juce::roundToInt(4 * along_) / 4.0;
  return out;
}

juce::var Tuner::state() const {
  auto *out = new juce::DynamicObject();
  out->setProperty("open", isVisible());
  out->setProperty("mutes", mute_);
  out->setProperty("a", a_);
  out->setProperty("type", strobe_ ? "strobe" : "arc");
  out->setProperty("speed", speed());
  out->setProperty("note", shown_.name + shown_.octave);
  out->setProperty("cents", tuning_.cents());
  out->setProperty("hertz", tuning_.hertz());
  out->setProperty("needle", shown_.cents);
  out->setProperty("says", shown_.words);
  return out;
}

void Tuner::draw(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const Area all = box_.toFloat();
  const float x = all.getCentreX(), y = all.getY();
  theme.tuned(g, screen_.getBounds().toFloat(), shown_.in);
  const Theme::Tone colour = !shown_.any ? Theme::kText2 : shown_.in ? Theme::kOk : Theme::kWarning;
  if (strobe_)
    theme.strobe(g, bars().toFloat(), shown_.along, static_cast<float>(-kTrails * speed()),
                 shown_.any ? colour : Theme::kLine);
  else
    theme.arc(g, {x, y + 230}, 160, shown_.cents, shown_.any, colour);
  const float foot = y + (strobe_ ? 120 : 190);  // the note's
  if (!shown_.any) {
    g.setColour(theme.colour(Theme::kText3));
    g.fillRect(Area(48, 3).withCentre({x, foot - 28}));
    return theme.centred(g, shown_.words, theme.text(13), colour, x, y + 244, 400);
  }
  const juce::Font large = theme.title(strobe_ ? 74 : 96, false),
                   small = theme.title(strobe_ ? 24 : 30);
  const float wide = juce::GlyphArrangement::getStringWidth(large, shown_.name);
  theme.write(g, shown_.name, large, Theme::kText, x - wide / 2, foot, wide + 4);
  theme.write(g, shown_.octave, small, Theme::kText2, x + wide / 2 + 4, foot, 40);
  const juce::String mark = shown_.in ? juce::String::charToString(0x2713) + " " : juce::String();
  theme.write(g, mark + shown_.words, theme.text(13), colour, x - 202, y + 244, 200,
              juce::Justification::right);
  theme.write(g, shown_.hertz, theme.figures(13), Theme::kText2, x + 20, y + 244, 120);
}

Tuner::Number::Number(Tuner &its) : Label("A"), of_(its) {
  setTitle("A in hertz");
  setTooltip(
      "What the A over middle C is tuned to, in hertz. Drag it up or down, or click it and type");
  setEditable(true);
  setBorderSize({0, kSide, 0, 0});  // room to spare at the right, or it would be cut short
  setMinimumHorizontalScale(1);
  for (const int none : {backgroundWhenEditingColourId, outlineWhenEditingColourId})
    setColour(none, juce::Colours::transparentBlack);
  setMouseCursor(juce::MouseCursor::UpDownResizeCursor);
  onTextChange = [this] { of_.setA(getText().getIntValue()); };
}

// Its figures stay where they were.
juce::TextEditor *Tuner::Number::createEditorComponent() {
  auto *typed = Label::createEditorComponent();
  typed->setBorder({0, kSide, 0, 0});
  typed->setIndents(0, 0);
  typed->setJustification(juce::Justification::centredLeft);
  typed->setInputRestrictions(3, "0123456789");
  for (const int none :
       {juce::TextEditor::backgroundColourId, juce::TextEditor::outlineColourId,
        juce::TextEditor::focusedOutlineColourId, juce::TextEditor::shadowColourId})
    typed->setColour(none, juce::Colours::transparentBlack);
  typed->setColour(juce::TextEditor::highlightColourId, themeOf(*this).colour(Theme::kChosen));
  typed->setColour(juce::TextEditor::highlightedTextColourId, themeOf(*this).colour(Theme::kText));
  return typed;
}

void Tuner::Number::mouseDown(const juce::MouseEvent &e) {
  from_ = of_.a_;
  Label::mouseDown(e);
}

void Tuner::Number::mouseDrag(const juce::MouseEvent &e) {
  constexpr int each = 4;  // pixels
  if (!isBeingEdited()) of_.setA(from_ - e.getDistanceFromDragStartY() / each);
}

void Tuner::Number::mouseWheelMove(const juce::MouseEvent &, const juce::MouseWheelDetails &wheel) {
  if (isBeingEdited()) return;
  wheeled_ += (wheel.isReversed ? -1.0f : 1.0f) * wheel.deltaY * 8;
  const int steps = static_cast<int>(wheeled_);
  wheeled_ -= static_cast<float>(steps);
  if (steps != 0) of_.setA(of_.a_ + steps);
}

void Tuner::Number::paintOverChildren(juce::Graphics &g) {
  g.setColour(themeOf(*this).colour(isBeingEdited()           ? Theme::kHigh
                                    : isMouseOverOrDragging() ? Theme::kText2
                                                              : Theme::kEdge));
  g.fillRect(kSide, getHeight() - 3, getWidth() - 2 * kSide, 1);
}

void Tuner::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const Area all = box_.toFloat();
  theme.window(g, all);
  theme.capitals(g, "Tuner", 15, all.getX() + 18, all.getY() + 27, 118);
  for (const int line : {screen_.getY() - 1, screen_.getBottom()})
    theme.rule(g, box_.reduced(1, 0).withY(line).withHeight(1).toFloat());
  const float y = all.getBottom() - kFoot / 2.0f + 4.5f;
  theme.write(g, "A is", theme.text(13), Theme::kText2, all.getX() + 18, y, 30);
  theme.write(g, "Hz", theme.figures(13), Theme::kText2, static_cast<float>(number_.getRight()) + 2,
              y, 24);
}

void Tuner::mouseDown(const juce::MouseEvent &e) {
  if (!box_.contains(e.getPosition())) return open(false);
  number_.hideEditor(false);
}

bool Tuner::keyPressed(const juce::KeyPress &key) {
  if (!key.isKeyCode(juce::KeyPress::escapeKey)) return false;
  open(false);
  return true;
}

}  // namespace player
