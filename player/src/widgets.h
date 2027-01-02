// What a hand turns, throws and presses. Each shows where its control is and says where it's put;
// how it looks is the theme's.
#pragma once
#include <juce_gui_basics/juce_gui_basics.h>

#include <functional>
#include <memory>
#include <tuple>
#include <utility>
#include <vector>

#include "control.h"
#include "theme.h"

namespace player {

inline Theme &themeOf(const juce::Component &of) {
  return dynamic_cast<Theme &>(of.getLookAndFeel());
}

// A box in a theme of its own, or in the window's again.
inline void wearIn(juce::Component &box, Theme &theme) {
  if (&box.getLookAndFeel() != &theme) box.setLookAndFeel(&theme);
}

// Where a knob is, as it's written under it: a pedal's from 0 to 10, or in its unit.
juce::String sayPlace(const Control &control);
juce::String sayDb(double db);  // "+3.0", with its sign and no unit
// What was typed there; where it is already when it isn't a number.
double readPlace(const Control &control, const juce::String &typed);

// Figures that can be typed, in one of the theme's colours, whichever theme it is.
class Figure : public juce::Label {
 public:
  explicit Figure(Theme::Tone tone = Theme::kText2) : tone_(tone) {}
  void tint(Theme::Tone tone);
  void lookAndFeelChanged() override;
  void parentHierarchyChanged() override { lookAndFeelChanged(); }

 private:
  Theme::Tone tone_;
};

// What stands on its box and has a shadow there, which the box draws: it reaches past the part's
// own room.
class Stands {
 public:
  virtual ~Stands() = default;
  virtual void shadow(juce::Graphics &g, const Theme &theme) const = 0;
};
// Of all that's in `box`, and in its parts.
void shadows(juce::Graphics &g, const juce::Component &box);

// A box that isn't one plain colour: what moves with the sound draws it again behind itself.
class Ground {
 public:
  virtual ~Ground() = default;
  virtual void drawGround(juce::Graphics &g) = 0;
  // For its own `paint`: whatever changes the ground has the box drawn again, so what has a picture
  // of it takes another.
  void paintGround(juce::Graphics &g) {
    times_++;
    drawGround(g);
  }
  int times() const { return times_; }

 private:
  int times_ = 0;
};
// pixels of the screen it's on for each of the window's
float screenScale(const juce::Component &its);
// What the light comes from: the window. All in it have the one light, each what falls there.
class Lit {
 public:
  virtual ~Lit() = default;
  virtual Light light() const = 0;
};
Light lightOver(const juce::Component &its);  // from where `its` is; none outside a window

// A picture of what takes long to draw and seldom changes, the size of the part `its` and in the
// screen's own pixels, so that it can't be told from the drawing. `paint` draws it again when it
// `changed`, or the part did.
class Still {
 public:
  void draw(juce::Graphics &g, const juce::Component &its, bool changed, bool opaque,
            const std::function<void(juce::Graphics &)> &paint);

 private:
  juce::Image picture_;
  // the part's size, how large it's drawn, and how far between two pixels
  std::tuple<int, int, float, juce::Point<float>> of_;
};

// The way of something drawn from one place to another: a lever, the lit part of a pill. The first
// place is where it starts; where the system asks for no motion it's there at once.
class Slide : private juce::Timer {
 public:
  explicit Slide(juce::Component &of) : of_(of) {}
  void to(float place);
  float at() const { return at_; }

 private:
  void timerCallback() override;
  juce::Component &of_;  // drawn again as it goes
  bool begun_ = false;
  float from_ = 0, to_ = 0, at_ = 0;
  double since_ = 0;
};

// What's turned or slid to a place, with its figure, which can be typed.
// What a knob or a fader is turned by. Reached with Tab, up and down turn it: left and right are
// the chain's wherever the keyboard is (D-1081).
class Turner : public juce::Slider {
 public:
  using Slider::Slider;
  bool keyPressed(const juce::KeyPress &key) override {
    return !key.isKeyCode(juce::KeyPress::leftKey) && !key.isKeyCode(juce::KeyPress::rightKey) &&
           Slider::keyPressed(key);
  }
};

class Turned : public juce::Component {
 public:
  void show(double at);

 protected:
  Turned(const Control &control, std::function<void(double)> turned);
  virtual juce::String figure() const { return sayPlace(control_); }
  void say() { figure_.setText(figure(), juce::dontSendNotification); }
  Control control_;
  Turner slider_;
  Figure figure_{Theme::kText3};
};

// A knob with its name and its figure under it, or beside it.
class Knob : public Turned, public Stands {
 public:
  void shadow(juce::Graphics &g, const Theme &theme) const override;
  // `small`: the names and figures a size down, for two rows.
  // `figure`: that alone under it, as what's around it says what it is.
  enum class Words { under, small, beside, figure };
  Knob(const Control &control, float radius, Words words, std::function<void(double)> turned);
  void resized() override;
  void paint(juce::Graphics &g) override;
  // It, with the centre of the knob there and names at most `width` wide; `words`: how far they
  // reach under it, if not as usual.
  // Beside it, `width` is the words' own.
  void centre(juce::Point<float> at, float width, float words = 0);

 private:
  const float radius_;
  const Words words_;
};

// An upright slider: one of an equaliser's, its dB over it and its hertz under it, or one with its
// name and its figure under it.
class Fader : public Turned {
 public:
  Fader(const Control &control, bool band, std::function<void(double)> turned);
  void resized() override;
  void paint(juce::Graphics &g) override;
  // Its middle, and the ends of its way.
  void place(float x, float top, float bottom, float width);

 private:
  juce::String figure() const override;
  const bool band_;
};

// A drawn switch.
class Thrown : public juce::Component {
 public:
  Thrown(const Control &control, std::function<void(double)> put)
      : control_(control), put_(std::move(put)) {}
  // told often what it's at already
  virtual void show(double at) {
    if (!juce::exactlyEqual(std::exchange(control_.at, at), at)) repaint();
  }

 protected:
  void put(int place) {
    show(place);
    put_(place);
  }
  int at() const { return static_cast<int>(control_.at); }
  juce::String position() const { return control_.positions[at()]; }
  Control control_;

 private:
  std::function<void(double)> put_;
};

// How much is written by a switch: every position beside it, or only the one it's in, under it;
// `only`: that and not its name; `across`: a switch of two lying down, its name beside it, a size
// down where it's less than 22 high; `over`: a list's, its name over it.
enum class Names { beside, under, only, across, over };
std::unique_ptr<Thrown> makeSwitch(const Control &control, Names names,
                                   std::function<void(double)> put);
int dipLevers(const Control &control);  // 0: it isn't one

// A switch that's off or on, lying down with its name beside it; and several in a line that ends at
// `right`, `middle` down.
std::unique_ptr<Thrown> onOff(const juce::String &name, const juce::String &tip, bool on,
                              std::function<void(bool)> put);
void lineUp(const std::vector<juce::Component *> &switches, float right, float middle);

// A footswitch, its lamp over it and up to three lines under it.
class Foot : public juce::Button, public Stands {
 public:
  void shadow(juce::Graphics &g, const Theme &theme) const override;
  explicit Foot(const juce::String &name, float radius = 26) : Button(name), radius_(radius) {}
  // `lit`: its lamp. `words`: under it; the first is the larger.
  void show(bool lit, juce::StringArray words);
  void centre(juce::Point<float> at, float width);  // of the switch
  void paintButton(juce::Graphics &g, bool over, bool down) override;
  bool hitTest(int x, int y) override;

 private:
  const float radius_;
  bool lit_ = true;
  juce::StringArray words_;
  Slide press_{*this};
};

// Which of two pages: their numbers in a pill, the open one lit. Pressed, it goes to the other.
class Pill : public juce::Button {
 public:
  static constexpr int kEach = 26, kHigh = 22;
  explicit Pill(std::function<void(int)> chosen);
  void show(float at);  // between two pages while they slide
  void paintButton(juce::Graphics &g, bool over, bool down) override;
  using Button::clicked;
  void clicked() override;

 private:
  float at_ = 0;
  std::function<void(int)> chosen_;
};

// A button that does one thing pressed and another held for a moment, while it fills and says
// `held`.
class HoldButton : public juce::TextButton, private juce::Timer {
 public:
  // seconds: until it's done, and until it begins to show
  static constexpr double kHeld = 1, kShows = .25;
  HoldButton(const juce::String &words, juce::String held, std::function<void()> pressed,
             std::function<void()> heldDown)
      : TextButton(words),
        held_(std::move(held)),
        pressed_(std::move(pressed)),
        heldDown_(std::move(heldDown)) {}
  void mouseDown(const juce::MouseEvent &e) override;
  void mouseDrag(const juce::MouseEvent &e) override;
  void mouseUp(const juce::MouseEvent &e) override;
  void paintButton(juce::Graphics &g, bool over, bool down) override;
  using Button::clicked;
  void clicked() override;

 private:
  void timerCallback() override;
  void stop();
  const juce::String held_;
  const std::function<void()> pressed_, heldDown_;
  double since_ = 0;
  float way_ = 0;  // how far it's filled
  bool done_ = false;  // held long enough: letting go isn't a press
};

// A button with a lamp before its words.
class LampButton : public juce::TextButton {
 public:
  using TextButton::TextButton;
  void light(bool on) {
    if (on != std::exchange(lit_, on)) repaint();
  }
  bool lit() const { return lit_; }
  void paintButton(juce::Graphics &g, bool over, bool down) override;

 private:
  bool lit_ = false;
};

// Three dots, for a menu.
class Dots : public juce::Button {
 public:
  Dots() : Button("More") { setTooltip("More"); }
  void paintButton(juce::Graphics &g, bool over, bool down) override;
};

// The part of a panel that moves with the sound. Nothing shows through it, so that drawing it again
// draws nothing round it (D-1053), but where the theme's boxes are seen through. `draw` is given
// where it is in its parent, and draws there.
class Moving : public juce::Component {
 public:
  explicit Moving(std::function<void(juce::Graphics &, juce::Rectangle<float>)> draw);
  void paint(juce::Graphics &g) override;
  void lookAndFeelChanged() override;
  void parentHierarchyChanged() override { lookAndFeelChanged(); }

 private:
  std::function<void(juce::Graphics &, juce::Rectangle<float>)> draw_;
  Still behind_;  // the box's ground
  std::tuple<const Ground *, int, juce::Point<int>> of_;  // whose, its `times`, and where in it
};

// The lit part of a pill on its way from one button to another, `way` from 0 to 1.
juce::Rectangle<float> between(const juce::Component &one, const juce::Component &other, float way);

// Several buttons in a row, one of them chosen.
class OneOf : public juce::Component {
 public:
  OneOf(const juce::StringArray &names, bool down, std::function<void(int)> chosen);
  void show(int which);
  juce::TextButton &button(int which) { return *buttons_[static_cast<size_t>(which)]; }
  void even() { even_ = true; }  // the same width each, too
  void still() { still_ = true; }  // it has nothing to do with the open block
  void paint(juce::Graphics &g) override;
  void resized() override;  // widths by their words, across; the same height each, down

 private:
  const bool down_;
  bool even_ = false, still_ = false, any_ = false;  // `any_`: one is chosen
  Slide lit_{*this};
  std::vector<std::unique_ptr<juce::TextButton>> buttons_;
};

}  // namespace player
