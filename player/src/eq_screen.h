// An equaliser as it's seen and dragged (D-1054): its curve over what comes out of it, its bands'
// figures, Flat, the Level. The EQ block's on the large card and the global EQ's are both this one.
#pragma once
#include <array>
#include <functional>
#include <memory>
#include <vector>

#include "eq.h"
#include "spectrum.h"
#include "views.h"
#include "widgets.h"

namespace player {

// The EQ it shows: one in the chain, or the global one.
class EqOwner {
 public:
  virtual ~EqOwner() = default;
  virtual const std::vector<Control> &controls() const = 0;
  virtual void turn(size_t control, double place) = 0;
  virtual EqView view() const = 0;
  virtual void setView(const EqView &view) = 0;
  virtual Seen seen() const = 0;  // what comes out of it, and its colour
};

// The curve, with a point for each band. A point goes sideways for its hertz and up and down for
// its dB; at its end a cut is off. A double click puts it back in the middle. The arrows move it
// too.
class EqCurve : public juce::Component, public juce::SettableTooltipClient {
 public:
  // for the dB at its left and the hertz under it
  static constexpr float kBefore = 28, kUnder = 16;

  EqCurve(EqOwner &owner, std::function<void(size_t, double)> turn,
          std::function<void(int)> choose);
  // `atOnce`: the graph isn't to glide to the dB it needs
  void refresh(int chosen, bool atOnce = false);
  void look(double passed);  // seconds since the last time
  juce::Point<float> pointOf(int band) const;

  void resized() override { refresh(chosen_); }
  void paint(juce::Graphics &g) override;
  void mouseMove(const juce::MouseEvent &e) override;
  void mouseDown(const juce::MouseEvent &e) override;
  void mouseDrag(const juce::MouseEvent &e) override;
  void mouseUp(const juce::MouseEvent &e) override;
  void mouseDoubleClick(const juce::MouseEvent &e) override;
  bool keyPressed(const juce::KeyPress &key) override;
  void focusGained(FocusChangeType) override { repaint(); }
  void focusLost(FocusChangeType) override { repaint(); }

 private:
  juce::Rectangle<float> area() const {
    return getLocalBounds().toFloat().withTrimmedLeft(kBefore).withTrimmedBottom(kUnder);
  }
  Across across() const { return {view_.wide}; }
  int near(juce::Point<float> at) const;  // the band whose point is there, or -1
  std::vector<float> heights(const std::vector<Control> &controls) const;
  struct Range {  // dB, at its bottom and its top
    double low = -15, high = 15;
    double span() const { return high - low; }
  };
  Range need() const;  // for the line to be in it
  int step() const { return range_.span() <= 44 ? 6 : 12; }  // dB, between its lines
  void fit();  // the lines, to the picture as it is
  // down the picture
  float levelOf(double db) const {
    return static_cast<float>(plot_.getHeight() * (range_.high - db) / range_.span());
  }
  void draw(juce::Graphics &g, juce::Rectangle<float> area);
  void toHertz(int band, float x);

  EqOwner &owner_;
  const std::function<void(size_t, double)> turn_;
  const std::function<void(int)> choose_;
  EqView view_;
  int chosen_ = 1;
  // it goes up or down with the line rather than let it leave; and where it glides to
  Range range_, to_;
  bool started_ = false;
  std::vector<Control> controls_;  // as they're heard
  std::vector<float> curve_, kept_;  // `kept_`: what Flat brings back
  Spectrum spectrum_;
  Playing playing_;
  double waits_ = 0;  // seconds since the spectrum was drawn
  bool turnToDraw_ = false;
  juce::Point<float> from_;  // the point dragged, as it was, and its dB
  double fromDb_ = 0;
  int dragged_ = -1;
  bool across_ = false;  // it has gone sideways too
  Moving plot_{[this](juce::Graphics &g, juce::Rectangle<float> where) { draw(g, where); }};
};

class EqScreen : public juce::Component {
 public:
  enum class Where { card, window };
  // `expand`: pressed; null where it can't be.
  EqScreen(EqOwner &owner, Where where, std::function<void()> expand);
  ~EqScreen() override;
  void refresh(bool expanded = false);
  void look(double passed) { curve_.look(passed); }
  void resized() override;
  void paint(juce::Graphics &g) override;

 private:
  class Box;
  class Bands;
  void turn(size_t control, double place);
  void choose(int band);
  void show(const std::function<void(EqView &)> &how);
  juce::Rectangle<float> plot() const;
  float faderAt() const;
  float gone(float from, float to) const;  // 0 to 1, as a band has that much room
  float up() const;

  EqOwner &owner_;
  const Where where_;
  bool expanded_ = false;
  int chosen_ = 2;
  EqCurve curve_;
  std::unique_ptr<Bands> bands_;
  std::array<std::unique_ptr<Thrown>, 3> levers_;
  HoldButton flat_;
  Fader level_;
  std::unique_ptr<juce::Button> expand_;
};

}  // namespace player
