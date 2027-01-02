#include "widgets.h"

#include <algorithm>
#include <cmath>

#include "calm.h"

namespace player {
namespace {

using Point = juce::Point<float>;
using Area = juce::Rectangle<float>;

bool isPercent(const Control &control) { return control.unit.isEmpty(); }

// "V1 (pre-95)" where only "V1" fits.
juce::String fitted(const juce::String &words, const juce::Font &font, float width) {
  return juce::GlyphArrangement::getStringWidth(font, words) <= width
             ? words
             : words.upToFirstOccurrenceOf(" (", false, false);
}

// ---- the switches ----

// A lever in a slot; pressed there it goes a position on, and at an end back again, as a real one
// does. With every position's name beside it, a name pressed is where it goes.
class Lever : public Thrown {
 public:
  Lever(const Control &control, Names names, std::function<void(double)> put)
      : Thrown(control, std::move(put)), names_(names), press_(*this) {
    press_.setTooltip(control.name + ": " + control.positions.joinIntoString(", "));
    addAndMakeVisible(press_);
    setInterceptsMouseClicks(false, true);
    Lever::show(control.at);
  }
  void show(double at) override {
    Thrown::show(at);
    way_.to(static_cast<float>(this->at()));
    // said to a screen reader
    press_.setToggleState(names_ == Names::across && at > 0, juce::dontSendNotification);
  }
  void resized() override { press_.setBounds(getLocalBounds()); }

 private:
  struct Press : juce::Button {
    explicit Press(Lever &its) : Button(its.control_.name), of(its) {}
    void paintButton(juce::Graphics &g, bool over, bool) override { of.draw(g, over); }
    bool hitTest(int x, int y) override {
      const Point at(static_cast<float>(x), static_cast<float>(y));
      return of.slot().expanded(4).contains(at) || of.word().contains(at) || of.nameAt(at) >= 0;
    }
    void mouseUp(const juce::MouseEvent &e) override {
      name = of.nameAt(e.position);
      Button::mouseUp(e);
      name = -1;
    }
    using Button::clicked;
    void clicked() override { of.press(name); }
    int name = -1;  // the one the mouse is let go on
    Lever &of;
  };

  int count() const { return control_.positions.size(); }
  bool small() const { return names_ == Names::across && getHeight() < 22; }
  float row() const { return names_ == Names::beside ? 21.0f : 17.0f; }
  Area slot() const {
    const float height = row() * static_cast<float>(count()) + 6,
                wide = static_cast<float>(getWidth());
    if (names_ == Names::across)
      return Area(0, static_cast<float>(getHeight()) / 2 - (small() ? 8 : 8.5f),
                  small() ? 30.0f : 36.0f, small() ? 16.0f : 17.0f);
    if (names_ == Names::only) return {wide / 2 - 8.5f, 4, 17, 36};
    if (names_ == Names::beside)
      return {0, (static_cast<float>(getHeight()) - 20 - height) / 2, 24, height};
    return {wide / 2 - 10, static_cast<float>(getHeight()) - 40 - height, 20, height};
  }
  Area word() const {  // lying down, its name beside it is pressed as it is
    if (names_ != Names::across) return {};
    return slot()
        .withX(slot().getRight())
        .withWidth((small() ? 6.0f : 9.0f) +
                   juce::GlyphArrangement::getStringWidth(
                       themeOf(*this).text(small() ? 12.0f : 13.0f), control_.name))
        .expanded(0, 3);
  }
  int nameAt(Point mouse) const {  // the words themselves; -1: none
    if (names_ != Names::beside) return -1;
    for (int k = 0; k < count(); k++) {
      const float wide = juce::GlyphArrangement::getStringWidth(themeOf(*this).text(12, k == at()),
                                                                control_.positions[k]);
      if (Area(27, slot().getY() + 3 + row() * static_cast<float>(k), wide + 8, row())
              .contains(mouse))
        return k;
    }
    return -1;
  }
  void press(int name) {
    if (name >= 0) return put(name);
    if (at() == 0) back_ = false;
    if (at() == count() - 1) back_ = true;
    put(at() + (back_ ? -1 : 1));
  }
  void draw(juce::Graphics &g, bool over) {
    const Theme &theme = themeOf(*this);
    const Area in = slot();
    const float wide = static_cast<float>(getWidth());
    const bool across = names_ == Names::across;
    theme.lever(g, in, count(), way_.at(), across ? at() > 0 : names_ != Names::only || at() == 0);
    if (over || press_.hasKeyboardFocus(true)) theme.focus(g, in, theme.manner.slotCorner);
    if (across) {
      const float gap = small() ? 6 : 9;
      theme.write(g, control_.name, theme.text(small() ? 12.0f : 13.0f),
                  at() > 0 ? Theme::kText : Theme::kText2, in.getRight() + gap,
                  in.getCentreY() + 4.5f, wide - in.getRight() - gap);
    } else if (names_ == Names::only) {
      theme.centred(g, position(), theme.text(11), at() == 0 ? Theme::kText : Theme::kText2,
                    wide / 2, in.getBottom() + 29, wide);
    } else if (names_ == Names::beside) {
      for (int k = 0; k < count(); k++)
        theme.write(g, control_.positions[k], theme.text(12, k == at()),
                    k == at() ? Theme::kText : Theme::kText2, 31,
                    in.getY() + 18 + row() * static_cast<float>(k), wide - 31);
      theme.write(g, control_.name, theme.text(12.5f), Theme::kText, 0, in.getBottom() + 16, wide);
    } else {
      theme.centred(g, control_.name, theme.text(12.5f), Theme::kText, wide / 2,
                    in.getBottom() + 18, wide);
      theme.centred(g, fitted(position(), theme.text(12), wide), theme.text(12), Theme::kText2,
                    wide / 2, in.getBottom() + 34, wide);
    }
  }

  const Names names_;
  bool back_ = false;  // which way it goes from the middle
  Slide way_{*this};
  Press press_;
};

// DIP switches side by side, numbered: the position is which of them are on, the first being 1,
// the second 2, the third 4.
class Dip : public Thrown {
 public:
  Dip(const Control &control, std::function<void(double)> put) : Thrown(control, std::move(put)) {
    for (int k = 0; k < dipLevers(control); k++) {
      levers_.push_back(std::make_unique<One>(*this, k));
      addAndMakeVisible(*levers_.back());
    }
    Dip::show(control.at);
  }
  void show(double at) override {
    Thrown::show(at);
    for (const auto &each : levers_) each->way.to(each->on() ? 0.0f : 1.0f);
  }
  void resized() override {
    const int all = 20 * static_cast<int>(levers_.size()) - 5;
    for (size_t k = 0; k < levers_.size(); k++)
      levers_[k]->setBounds((getWidth() - all) / 2 + 20 * static_cast<int>(k), getHeight() - 87, 15,
                            47);
  }
  void paint(juce::Graphics &g) override {
    const Theme &theme = themeOf(*this);
    const float wide = static_cast<float>(getWidth()), foot = static_cast<float>(getHeight());
    theme.centred(g, control_.name, theme.text(12.5f), Theme::kText, wide / 2, foot - 22, wide);
    theme.centred(g, fitted(position(), theme.text(12), wide), theme.text(12), Theme::kText2,
                  wide / 2, foot - 6, wide);
  }

 private:
  struct One : juce::Button {
    One(Dip &its, int which)
        : Button(its.control_.name + " " + juce::String(which + 1)), of(its), bit(which) {
      setTooltip(its.control_.name + ", switch " + juce::String(which + 1));
    }
    bool on() const { return (of.at() >> bit) & 1; }
    using Button::clicked;
    void clicked() override { of.put(of.at() ^ (1 << bit)); }
    void paintButton(juce::Graphics &g, bool over, bool) override {
      const Theme &theme = themeOf(*this);
      const Area in(0, 0, 15, 34);
      theme.lever(g, in, 2, way.at(), on());
      if (over || hasKeyboardFocus(true)) theme.focus(g, in, theme.manner.slotCorner);
      theme.centred(g, juce::String(bit + 1), theme.figures(10), Theme::kText, 7.5f, 45, 15);
    }
    Dip &of;
    const int bit;
    Slide way{*this};
  };
  std::vector<std::unique_ptr<One>> levers_;
};

// Every position to choose from, under `from`.
void listPositions(const Control &control, juce::Component &from, std::function<void(int)> chosen) {
  juce::PopupMenu menu;
  for (int k = 0; k < control.positions.size(); k++)
    menu.addItem(k + 1, control.positions[k], true, k == static_cast<int>(control.at));
  menu.showMenuAsync(juce::PopupMenu::Options().withTargetComponent(from),
                     [safe = juce::Component::SafePointer<juce::Component>(&from),
                      chosen = std::move(chosen)](int which) {
                       if (safe != nullptr && which > 0) chosen(which - 1);
                     });
}

// A list, its name over it.
class Pick : public Thrown {
 public:
  Pick(const Control &control, std::function<void(double)> put) : Thrown(control, std::move(put)) {
    open_.setName(control.name);
    open_.getProperties().set("list", true);
    open_.onClick = [this] { listPositions(control_, open_, [this](int k) { this->put(k); }); };
    addAndMakeVisible(open_);
    Pick::show(control.at);
  }
  void show(double at) override {
    Thrown::show(at);
    open_.setButtonText(position());
  }
  void resized() override { open_.setBounds(0, getHeight() - 28, getWidth(), 28); }
  void paint(juce::Graphics &g) override {
    themeOf(*this).write(g, control_.name, themeOf(*this).text(13), Theme::kText, 0, 13,
                         static_cast<float>(getWidth()));
  }

 private:
  juce::TextButton open_;
};

// A rotary switch: a knob that goes from position to position, a dot at each. The one it's in is
// said under its name, and pressed gives them all.
class Stepped : public Thrown {
 public:
  Stepped(const Control &control, std::function<void(double)> put)
      : Thrown(control, std::move(put)), turn_(*this), all_(*this) {
    turn_.setName(control.name);
    turn_.setTitle(control.name);
    turn_.setSliderStyle(juce::Slider::RotaryHorizontalVerticalDrag);
    turn_.setTextBoxStyle(juce::Slider::NoTextBox, true, 0, 0);
    turn_.setRange(0, last(), 1);
    turn_.setMouseDragSensitivity(24 * last());
    turn_.setWantsKeyboardFocus(true);
    turn_.setTooltip("Drag up or down, or turn the wheel");
    turn_.setValue(control.at, juce::dontSendNotification);
    turn_.onValueChange = [this] { this->put(juce::roundToInt(turn_.getValue())); };
    all_.onClick = [this] { listPositions(control_, all_, [this](int k) { turn_.setValue(k); }); };
    setInterceptsMouseClicks(false, true);
    addAndMakeVisible(turn_);
    addAndMakeVisible(all_);
    way_.to(angle(at()));
  }
  void show(double at) override {
    Thrown::show(at);
    way_.to(angle(this->at()));
    turn_.setValue(at, juce::dontSendNotification);
  }
  void resized() override {
    turn_.setBounds((getWidth() - kAcross) / 2, getHeight() - 40 - kAcross, kAcross, kAcross);
    all_.setBounds(0, getHeight() - 18, getWidth(), 17);
  }
  void paint(juce::Graphics &g) override {
    const float wide = static_cast<float>(getWidth());
    themeOf(*this).centred(g, control_.name, themeOf(*this).text(12.5f), Theme::kText, wide / 2,
                           static_cast<float>(getHeight()) - 22, wide);
  }

 private:
  static constexpr int kAcross = 52;
  int last() const { return control_.positions.size() - 1; }
  float angle(int k) const {  // 30 degrees apart, as most are
    const float apart = std::min(30.0f, 300.0f / static_cast<float>(last()));
    return juce::degreesToRadians(apart * (static_cast<float>(k) - static_cast<float>(last()) / 2));
  }
  struct Turn : Turner, Stands {
    explicit Turn(Stepped &its) : of(its) {}
    void shadow(juce::Graphics &g, const Theme &theme) const override {
      theme.shadow(g, getLocalBounds().toFloat().getCentre(), 23, true);
    }
    void paint(juce::Graphics &g) override {
      std::vector<float> places;
      for (int k = 0; k <= of.last(); k++) places.push_back(of.angle(k));
      themeOf(*this).stepped(g, getLocalBounds().toFloat().getCentre(), places,
                             static_cast<size_t>(of.at()), of.way_.at(),
                             isMouseOverOrDragging() || hasKeyboardFocus(true));
    }
    Stepped &of;
  };
  struct All : juce::Button {
    explicit All(Stepped &its) : Button(its.control_.name + ", all positions"), of(its) {
      setTooltip("All its positions");
    }
    void paintButton(juce::Graphics &g, bool over, bool) override {
      const Theme &theme = themeOf(*this);
      const juce::Font font = theme.text(12);
      const float wide = static_cast<float>(getWidth()), most = wide - 13;
      const juce::String words = fitted(of.position(), font, most);
      const float said = std::min(most, juce::GlyphArrangement::getStringWidth(font, words)),
                  left = (wide - said - 13) / 2;
      const Theme::Tone colour = over || hasKeyboardFocus(true) ? Theme::kText : Theme::kText2;
      theme.write(g, words, font, colour, left, 12, said + 1);
      theme.opens(g, {left + said + 9, 6}, colour);
    }
    Stepped &of;
  };
  Turn turn_;
  All all_;
  Slide way_{*this};
};

}  // namespace

int dipLevers(const Control &control) {
  if (control.kind != "dip") return 0;
  int levers = 0;
  while ((1 << levers) < control.positions.size()) levers++;
  return (1 << levers) == control.positions.size() ? levers : 0;
}

std::unique_ptr<Thrown> makeSwitch(const Control &control, Names names,
                                   std::function<void(double)> put) {
  if (dipLevers(control) > 0) return std::make_unique<Dip>(control, std::move(put));
  if (names == Names::over) return std::make_unique<Pick>(control, std::move(put));
  if (control.positions.size() > 3) return std::make_unique<Stepped>(control, std::move(put));
  return std::make_unique<Lever>(control, names, std::move(put));
}

std::unique_ptr<Thrown> onOff(const juce::String &name, const juce::String &tip, bool on,
                              std::function<void(bool)> put) {
  Control control;
  control.name = name;
  control.positions = {"Off", "On"};
  control.at = on ? 1 : 0;
  std::unique_ptr<Thrown> its =
      makeSwitch(control, Names::across, [put = std::move(put)](double at) { put(at > 0); });
  its->setName(name);
  for (juce::Component *each : its->getChildren())
    if (auto *button = dynamic_cast<juce::Button *>(each)) button->setTooltip(tip);
  return its;
}

void lineUp(const std::vector<juce::Component *> &switches, float right, float middle) {
  constexpr float kLever = 36, kApart = 14;
  for (size_t k = switches.size(); k-- > 0;) {
    juce::Component &its = *switches[k];
    const float wide =
        kLever + 1 + juce::GlyphArrangement::getStringWidth(themeOf(its).text(12), its.getName());
    its.setBounds(Area(right - wide, middle - 10, wide + 1, 20).toNearestInt());
    right -= wide + kApart;
  }
}

void Slide::to(float place) {
  if (begun_ && juce::exactlyEqual(place, to_)) return;
  from_ = at_;
  to_ = place;
  if (std::exchange(begun_, true) && !calm()) {
    since_ = juce::Time::getMillisecondCounterHiRes();
    return startTimerHz(60);
  }
  at_ = place;
  of_.repaint();
}

void Slide::timerCallback() {
  const double t = std::min(1.0, (juce::Time::getMillisecondCounterHiRes() - since_) / 1000 /
                                     themeOf(of_).manner.switches);
  at_ = from_ + (to_ - from_) * static_cast<float>(1 - std::pow(1 - t, 3));
  if (t >= 1) {
    at_ = to_;
    stopTimer();
  }
  of_.repaint();
}

// ---- a knob ----

// typed in seconds, not ms
static bool isLong(const Control &control) { return control.unit == "s" && control.high > 5; }

juce::String sayPlace(const Control &control) {
  if (isPercent(control)) return juce::String(10 * control.at, 1);
  if (control.unit == "x") return juce::String(juce::roundToInt(control.at));  // a count
  if (control.unit == "dB" || control.unit == "dBu")
    return juce::String(control.at, 1) + " " + control.unit;
  if (control.unit == "s")
    return control.at < 1 ? juce::String(juce::roundToInt(1000 * control.at)) + " ms"
                          : juce::String(control.at, 2) + " s";
  if ((control.ref == "low cut" && control.at <= control.low) ||
      (control.ref == "high cut" && control.at >= control.high))
    return "Off";
  if (control.at >= 1000)
    return juce::String(control.at / 1000, control.at >= 10000 ? 1 : 2) + " k" + control.unit;
  return juce::String(juce::roundToInt(control.at)) + " " + control.unit;
}

juce::String sayDb(double db) {
  const juce::String words(db, 1);
  return db >= .05 ? "+" + words : db > -.05 ? juce::String("0.0") : words;
}

double readPlace(const Control &control, const juce::String &typed) {
  const juce::String number = typed.trim().replaceCharacter(',', '.');
  if (number.equalsIgnoreCase("off")) return control.ref == "high cut" ? control.high : control.low;
  if (!number.containsAnyOf("0123456789")) return control.at;
  double value = number.getDoubleValue();
  if (isPercent(control)) value /= 10;
  // "120 bpm"
  else if (control.unit == "s" && number.containsIgnoreCase("b"))
    value = value > 0 ? 60 / value : control.at;
  else if (control.unit == "s" &&
           (number.containsIgnoreCase("m") || !(number.containsIgnoreCase("s") || isLong(control))))
    value /= 1000;
  else if (control.unit == "Hz" && number.containsIgnoreCase("k"))
    value *= 1000;
  return control.held(value);
}

void Figure::tint(Theme::Tone tone) {
  tone_ = tone;
  lookAndFeelChanged();
}

void Figure::lookAndFeelChanged() {  // not in a window yet, it has no theme: then it's told again
  if (const auto *theme = dynamic_cast<const Theme *>(&getLookAndFeel()))
    setColour(textColourId, theme->colour(tone_));
}

Turned::Turned(const Control &control, std::function<void(double)> turned) : control_(control) {
  slider_.setName(control.name);
  slider_.setTitle(control.name);
  slider_.setTextBoxStyle(juce::Slider::NoTextBox, true, 0, 0);
  slider_.setRange(control.low, control.high,
                   isPercent(control) || control.unit == "s"       ? .001
                   : control.unit == "dB" || control.unit == "dBu" ? .1
                                                                   : 1);
  if (control.unit == "Hz")
    slider_.setSkewFactorFromMidPoint(std::sqrt(control.low * control.high));
  // a long one's middle is between its ends; a short one's must be under its top
  if (control.unit == "s")
    slider_.setSkewFactorFromMidPoint(isLong(control) ? std::sqrt(control.low * control.high)
                                                      : std::min(.3, control.high / 4));
  if (control.centred) slider_.getProperties().set("centred", true);
  slider_.setDoubleClickReturnValue(true, control.usual);
  slider_.setWantsKeyboardFocus(true);
  slider_.setTooltip("Drag up or down, or turn the wheel. Double click: back to " + [&] {
    Control usual = control;
    usual.at = control.usual;
    return sayPlace(usual);
  }());
  slider_.setValue(control.at, juce::dontSendNotification);
  slider_.onValueChange = [this, turned] {
    control_.at = slider_.getValue();
    say();
    turned(control_.at);
  };
  figure_.setJustificationType(juce::Justification::centred);
  figure_.setBorderSize({});
  figure_.setMinimumHorizontalScale(1);
  figure_.setEditable(true);
  figure_.setTooltip("Click to type");
  figure_.onTextChange = [this] {
    slider_.setValue(readPlace(control_, figure_.getText()), juce::sendNotificationSync);
    say();
  };
  addAndMakeVisible(slider_);
  addAndMakeVisible(figure_);
}

void Turned::show(double at) {
  if (slider_.isMouseButtonDown()) return;
  control_.at = at;
  slider_.setValue(at, juce::dontSendNotification);
  if (!figure_.isBeingEdited()) say();
}

Knob::Knob(const Control &control, float radius, Words words, std::function<void(double)> turned)
    : Turned(control, std::move(turned)), radius_(radius), words_(words) {
  slider_.setSliderStyle(juce::Slider::RotaryHorizontalVerticalDrag);
  slider_.setRotaryParameters(1.25f * juce::MathConstants<float>::pi,
                              2.75f * juce::MathConstants<float>::pi, true);
  if (words == Words::beside) figure_.setJustificationType(juce::Justification::centredLeft);
  say();
}

void Knob::shadow(juce::Graphics &g, const Theme &theme) const {
  const Area dial = slider_.getBounds().toFloat();
  theme.shadow(g, dial.getCentre(), std::min(dial.getWidth(), dial.getHeight()) / 2, true);
}

void shadows(juce::Graphics &g, const juce::Component &box) {
  if (themeOf(box).plain()) return;
  for (const juce::Component *each : box.getChildren()) {
    if (!each->isVisible()) continue;
    const juce::Graphics::ScopedSaveState whole(g);
    if (const auto *its = dynamic_cast<const Stands *>(each)) {
      g.setOrigin(each->getPosition());
      its->shadow(g, themeOf(box));
    } else if (each->getNumChildComponents() > 0 && g.reduceClipRegion(each->getBounds())) {
      g.setOrigin(each->getPosition());
      shadows(g, *each);
    }
  }
}

void Knob::centre(Point at, float width, float words) {
  const float high = radius_ + 5, low = radius_ + (words > 0                 ? words
                                                   : words_ == Words::figure ? 26
                                                   : words_ == Words::small  ? 36
                                                                             : 46);
  if (words_ == Words::beside)
    setBounds(Area(at.x - high, at.y - high, 2 * high + 9 + width, 2 * high).toNearestInt());
  else
    setBounds(Area(at.x - width / 2, at.y - high, width, high + low).toNearestInt());
}

void Knob::resized() {
  const float r = radius_ + 5;
  figure_.setFont(
      themeOf(*this).figures(words_ == Words::under || words_ == Words::figure ? 13.0f : 12.0f));
  if (words_ == Words::beside) {
    slider_.setBounds(Area(0, 0, 2 * r, 2 * r).toNearestInt());
    figure_.setBounds(getLocalBounds()
                          .withTrimmedLeft(juce::roundToInt(2 * r + 9))
                          .withY(juce::roundToInt(r + 2))
                          .withHeight(18));
    return;
  }
  const float x = static_cast<float>(getWidth()) / 2;
  // a theme's knob keeps clear of it
  if (words_ != Words::figure)
    slider_.getProperties().set("name from", getHeight() - (words_ == Words::small ? 30 : 34));
  slider_.setBounds(Area(x - r, 0, 2 * r, 2 * r).toNearestInt());
  figure_.setBounds(
      getLocalBounds().removeFromBottom(18).withSizeKeepingCentre(std::min(getWidth(), 64), 18));
}

void Knob::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const float width = static_cast<float>(getWidth()), r = radius_ + 5;
  if (words_ == Words::beside)
    return theme.write(g, control_.name, theme.text(13), Theme::kText, 2 * r + 9, r - 1,
                       width - 2 * r - 9);
  if (words_ == Words::figure) return;
  const bool small = words_ == Words::small;
  theme.centred(g, control_.name, theme.text(small ? 12.5f : 14.0f), Theme::kText, width / 2,
                static_cast<float>(getHeight()) - (small ? 19.0f : 22.0f), width);
}

// ---- a fader ----

namespace {
constexpr float kThumb = Theme::kFaderThumb / 2;
constexpr float kOver = 24, kUnder = 24;  // the words', from the ends of its way
}  // namespace

Fader::Fader(const Control &control, bool band, std::function<void(double)> turned)
    : Turned(control, std::move(turned)), band_(band) {
  slider_.setSliderStyle(juce::Slider::LinearVertical);
  slider_.setSliderSnapsToMousePosition(false);  // it's dragged from where it is, never leaps
  if (band) figure_.tint(Theme::kText);
  say();
}

juce::String Fader::figure() const {
  if (!band_) return Turned::figure();
  return sayDb(control_.at);
}

void Fader::place(float x, float top, float bottom, float width) {
  slider_.setMouseDragSensitivity(juce::roundToInt(bottom - top));  // it stays under the mouse
  setBounds(Area(x - width / 2, top - kOver, width, bottom - top + kOver + kUnder).toNearestInt());
}

void Fader::resized() {
  const auto all = getLocalBounds();
  const int over = juce::roundToInt(kOver - kThumb), under = juce::roundToInt(kUnder - kThumb);
  slider_.setBounds(all.withTrimmedTop(over).withTrimmedBottom(under).withSizeKeepingCentre(
      28, all.getHeight() - over - under));
  figure_.setFont(themeOf(*this).figures(band_ ? 11.0f : 12.0f));
  figure_.setBounds(band_ ? all.withHeight(18) : all.withTop(all.getBottom() - 18));
}

void Fader::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const float width = static_cast<float>(getWidth()), foot = static_cast<float>(getHeight());
  if (band_)
    theme.centred(g, control_.name.replace(" kHz", "k").replace(" Hz", ""), theme.text(11),
                  Theme::kText2, width / 2, foot - 4, width);
  else
    theme.centred(g, control_.name, theme.text(12), Theme::kText, width / 2, 12, width);
}

// ---- the rest ----

void Foot::show(bool lit, juce::StringArray words) {
  lit_ = lit;
  words_ = std::move(words);
  repaint();
}

void Foot::shadow(juce::Graphics &g, const Theme &theme) const {
  theme.shadow(g, {static_cast<float>(getWidth()) / 2, radius_ + 24}, radius_, false);
}

void Foot::centre(Point at, float width) {
  setBounds(Area(at.x - width / 2, at.y - radius_ - 24, width, 2 * radius_ + 92).toNearestInt());
}

bool Foot::hitTest(int, int y) { return y < 2 * radius_ + 34; }

void Foot::paintButton(juce::Graphics &g, bool over, bool down) {
  press_.to(down ? 1.0f : 0.0f);
  const Theme &theme = themeOf(*this);
  const float x = static_cast<float>(getWidth()) / 2, y = radius_ + 24;
  theme.stomp(g, {x, y}, radius_, lit_ && isEnabled(),
              (over && isEnabled()) || hasKeyboardFocus(true), press_.at());
  for (int k = 0; k < words_.size(); k++)
    theme.centred(g, words_[k], theme.text(k == 0 ? 14.0f : 11.0f),
                  k == 0 ? Theme::kText : Theme::kText2, x,
                  y + radius_ + (k == 0 ? 23.0f : 25.0f + 14 * static_cast<float>(k)),
                  static_cast<float>(getWidth()));
}

Pill::Pill(std::function<void(int)> chosen) : Button("Page"), chosen_(std::move(chosen)) {
  setTooltip("More of its knobs and switches");
}

void Pill::show(float at) {
  at_ = at;
  repaint();
}

void Pill::clicked() { chosen_(1 - juce::roundToInt(at_)); }

void Pill::paintButton(juce::Graphics &g, bool over, bool) {
  themeOf(*this).pages(g, getLocalBounds().toFloat().reduced(.5f), at_, over,
                       hasKeyboardFocus(true));
}

void HoldButton::mouseDown(const juce::MouseEvent &e) {
  TextButton::mouseDown(e);
  if (e.mods.isPopupMenu() || !isEnabled()) return;
  done_ = false;
  since_ = juce::Time::getMillisecondCounterHiRes();
  startTimerHz(30);
}

void HoldButton::mouseDrag(const juce::MouseEvent &e) {
  TextButton::mouseDrag(e);
  if (!getLocalBounds().contains(e.getPosition())) stop();
}

void HoldButton::mouseUp(const juce::MouseEvent &e) {
  stop();
  TextButton::mouseUp(e);
  done_ = false;
}

void HoldButton::stop() {
  stopTimer();
  way_ = 0;
  repaint();
}

void HoldButton::timerCallback() {
  const double held = (juce::Time::getMillisecondCounterHiRes() - since_) / 1000;
  way_ = static_cast<float>(std::clamp((held - kShows) / (kHeld - kShows), 0.0, 1.0));
  repaint();
  if (held < kHeld) return;
  stop();
  done_ = true;
  heldDown_();
}

void HoldButton::clicked() {
  if (!done_) pressed_();
}

void HoldButton::paintButton(juce::Graphics &g, bool over, bool down) {
  if (way_ <= 0) return TextButton::paintButton(g, over, down);
  Theme &theme = themeOf(*this);
  const Area all = getLocalBounds().toFloat();
  theme.drawButtonBackground(g, *this, {}, over, down);
  theme.held(g, all, way_);
  theme.buttons().centred(g, held_, theme.text(13), Theme::kText, all.getCentreX(),
                          all.getCentreY() + 4.5f, all.getWidth());
}

void LampButton::paintButton(juce::Graphics &g, bool over, bool down) {
  Theme &theme = themeOf(*this);
  const Area all = getLocalBounds().toFloat();
  theme.drawButtonBackground(g, *this, {}, over, down);
  theme.lamp(g, {17, all.getCentreY()}, lit_);
  theme.buttons().write(g, getButtonText(), theme.text(13), Theme::kText, 29,
                        all.getCentreY() + 4.5f, all.getWidth() - 34);
}

void Dots::paintButton(juce::Graphics &g, bool over, bool) {
  themeOf(*this).dots(g, getLocalBounds().toFloat().getCentre(), over);
  if (hasKeyboardFocus(true)) themeOf(*this).focus(g, getLocalBounds().toFloat());
}

Moving::Moving(std::function<void(juce::Graphics &, juce::Rectangle<float>)> draw)
    : draw_(std::move(draw)) {
  setInterceptsMouseClicks(false, false);
}

float screenScale(const juce::Component &its) {
  const juce::ComponentPeer *peer = its.getPeer();
  return static_cast<float>(peer == nullptr ? 1 : peer->getPlatformScaleFactor());
}

Light lightOver(const juce::Component &its) {
  juce::Point<int> at;
  for (const juce::Component *each = &its; each != nullptr; each = each->getParentComponent()) {
    if (const auto *lit = dynamic_cast<const Lit *>(each)) return lit->light().from(at.toFloat());
    at += each->getPosition();
  }
  return {};
}

void Moving::lookAndFeelChanged() {
  // not ours before it's in the window, and after
  const auto *theme = dynamic_cast<const Theme *>(&getLookAndFeel());
  setOpaque(theme == nullptr || !theme->clear());
}

void Moving::paint(juce::Graphics &g) {
  if (isOpaque()) g.fillAll(themeOf(*this).colour(Theme::kPanel));
  if (!themeOf(*this).plain())
    for (juce::Component *box = getParentComponent(); box != nullptr;
         box = box->getParentComponent())
      if (auto *ground = dynamic_cast<Ground *>(box)) {
        const juce::Point<int> at = box->getLocalPoint(this, juce::Point<int>());
        const std::tuple now{static_cast<const Ground *>(ground), ground->times(), at};
        behind_.draw(g, *this, std::exchange(of_, now) != now, true, [&](juce::Graphics &to) {
          to.setOrigin(-at);
          ground->drawGround(to);
        });
        break;
      }
  g.setOrigin(-getPosition());
  draw_(g, getBounds().toFloat());
}

void Still::draw(juce::Graphics &g, const juce::Component &its, bool changed, bool opaque,
                 const std::function<void(juce::Graphics &)> &paint) {
  const float scale = g.getInternalContext().getPhysicalPixelScaleFactor();
  const juce::Point<float> corner =
      its.getTopLevelComponent()->getLocalPoint(&its, juce::Point<float>()) * screenScale(its);
  const juce::Point<float> off(corner.x - std::floor(corner.x), corner.y - std::floor(corner.y));
  const std::tuple now{its.getWidth(), its.getHeight(), scale, off};
  if (changed || picture_.isNull() || now != of_) {
    of_ = now;
    const auto pixels = [scale](int size) {
      return juce::roundToInt(std::ceil(static_cast<float>(size) * scale)) + 1;
    };
    picture_ = juce::Image(opaque ? juce::Image::RGB : juce::Image::ARGB, pixels(its.getWidth()),
                           pixels(its.getHeight()), true);
    juce::Graphics to(picture_);
    to.addTransform(juce::AffineTransform::scale(scale).translated(off));
    paint(to);
  }
  const juce::Graphics::ScopedSaveState whole(g);
  // of a pixel: or rounding takes it for the pixel before, and blurs it
  constexpr float kJust = .02f;
  g.setOpacity(1);
  g.drawImageTransformed(
      picture_,
      juce::AffineTransform::translation(juce::Point<float>(kJust, kJust) - off).scaled(1 / scale));
}

Area between(const juce::Component &one, const juce::Component &other, float way) {
  const Area a = one.getBounds().toFloat(), b = other.getBounds().toFloat();
  const auto mid = [way](float from, float to) { return from + (to - from) * way; };
  return {mid(a.getX(), b.getX()), mid(a.getY(), b.getY()), mid(a.getWidth(), b.getWidth()),
          mid(a.getHeight(), b.getHeight())};
}

OneOf::OneOf(const juce::StringArray &names, bool down, std::function<void(int)> chosen)
    : down_(down) {
  for (int k = 0; k < names.size(); k++) {
    buttons_.push_back(std::make_unique<juce::TextButton>(names[k]));
    buttons_.back()->getProperties().set("one of several", true);
    buttons_.back()->onClick = [this, k, chosen] {
      show(k);
      chosen(k);
    };
    addAndMakeVisible(*buttons_.back());
  }
}

void OneOf::show(int which) {
  for (size_t k = 0; k < buttons_.size(); k++)
    buttons_[k]->setToggleState(static_cast<int>(k) == which, juce::dontSendNotification);
  any_ = which >= 0 && which < static_cast<int>(buttons_.size());
  if (any_) lit_.to(static_cast<float>(which));
  repaint();
}

void OneOf::paint(juce::Graphics &g) {
  if (buttons_.empty()) return;
  const size_t from = static_cast<size_t>(lit_.at()), to = std::min(from + 1, buttons_.size() - 1);
  const Area lit = between(*buttons_[from], *buttons_[to], lit_.at() - static_cast<float>(from));
  themeOf(*this).several(g, getLocalBounds().toFloat(), lit.getHeight(), any_ ? lit : Area(),
                         still_);
}

void OneOf::resized() {
  const int count = static_cast<int>(buttons_.size());
  if (down_) {
    for (int k = 0; k < count; k++)
      buttons_[static_cast<size_t>(k)]->setBounds(0, k * getHeight() / count, getWidth(),
                                                  getHeight() / count);
    return;
  }
  float all = 0;
  std::vector<float> widths;
  for (const auto &each : buttons_) {
    widths.push_back(even_ ? 1
                           : 24 + juce::GlyphArrangement::getStringWidth(themeOf(*this).text(12),
                                                                         each->getButtonText()));
    all += widths.back();
  }
  float x = 0;
  for (size_t k = 0; k < buttons_.size(); k++) {
    const float w = widths[k] * static_cast<float>(getWidth()) / all;
    const int from = juce::roundToInt(x);
    x += w;
    buttons_[k]->setBounds(from, 0, juce::roundToInt(x) - from, getHeight());  // edge to edge
  }
}

}  // namespace player
