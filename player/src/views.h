// The scope and the spectrum, at the right of the open block: each shows the chosen block or the main
// out, the scope what goes into a block too, and closes to a bar (D-1053).
#pragma once
#include <juce_data_structures/juce_data_structures.h>
#include <juce_gui_basics/juce_gui_basics.h>

#include <memory>

#include "desk.h"
#include "spectrum.h"
#include "widgets.h"

namespace player {

// What there is to see, and which of it.
struct Seen {
  const Tape *in = nullptr, *after = nullptr;  // `in`: for the scope; null when there's one line only
  double full = 1;                       // of what they hold, for the spectrum
  bool main = false;                     // the main out
  art::Look look = art::Look::other;     // of what comes out, for its colour
  bool lit = true;                       // it's heard
  juce::String says;                     // instead of any line
  bool operator==(const Seen &other) const { return in == other.in && after == other.after && main == other.main && says == other.says && look == other.look && lit == other.lit && juce::exactlyEqual(full, other.full); }
};

class View : public juce::Component, public juce::SettableTooltipClient, public Ground {
 public:
  void drawGround(juce::Graphics &g) override;
  juce::Rectangle<float> light() const override { return getParentComponent() == nullptr ? juce::Rectangle<float>() : (getParentComponent()->getLocalBounds() - getPosition()).toFloat(); }
  static constexpr int kBar = 40;  // how high it is closed

  // `changed`: it was opened, closed or turned to something else.
  View(const juce::String &name, juce::PropertiesFile &settings, std::function<void()> changed);
  bool isOpen() const { return open_; }
  bool showsMain() const { return main_; }
  void call(const juce::String &block);  // the chosen one's name, on its toggle
  void see(const Seen &seen);
  const Seen &seen() const { return seen_; }
  // `passed`: seconds since the last time; `heard`: something has been played meanwhile.
  void look(double passed, bool heard);
  void shape(float open);  // 0 closed, 1 open, between them while it slides

  void resized() override;
  void paint(juce::Graphics &g) override;
  void mouseUp(const juce::MouseEvent &e) override;

 protected:
  virtual void trace(double passed, bool heard) = 0;
  virtual void draw(juce::Graphics &g, juce::Rectangle<float> area) = 0;  // the picture, 15 times a second
  virtual void drawAround(juce::Graphics &g, juce::Rectangle<float> area) = 0;  // what's written beside it, which stands still
  virtual juce::Rectangle<float> picture() const { return area(); }  // where in the area it is
  void redraw() { plot_.repaint(); }
  virtual void forget() = 0;
  virtual void placeMore(float) {}  // what's before the power button, `right` its end
  juce::Rectangle<float> area() const;  // under the title
  juce::PropertiesFile &settings_;
  Seen seen_;
  std::vector<std::unique_ptr<juce::Component>> more_;

 private:
  struct Power : juce::Button {
    explicit Power(const juce::String &name) : Button(name) {}
    void paintButton(juce::Graphics &g, bool over, bool down) override;
  };
  void turn(bool open);
  juce::String key(const char *what) const { return getName().toLowerCase() + " " + what; }
  bool open_, main_;
  float way_ = 1;
  juce::String block_{"Block"};
  std::function<void()> changed_;
  Moving plot_{[this](juce::Graphics &g, juce::Rectangle<float> where) { draw(g, where); }};
  Power power_;
  OneOf which_;
};

class Scope : public View {
 public:
  Scope(juce::PropertiesFile &settings, std::function<void()> changed) : View("Scope", settings, std::move(changed)) {}
  // The sound as it's drawn: the highest and lowest at each step across, in volts or of full scale.
  const std::vector<float> &in() const { return in_; }
  const std::vector<float> &after() const { return after_; }
  double each() const { return each_; }  // volts, or of full scale, from one line of its grid to the next
  static juce::String say(double each, bool main);  // that, as it's written: "0.5 V/div"

 private:
  // As on a real scope: the grid stands still and its scale is written, in steps of 1, 2 and 5.
  static constexpr int kAcross = 14, kTime = 2;  // divisions, of so many ms
  static constexpr int kSamples = kAcross * kTime * static_cast<int>(kRate) / 1000;  // across it, at the player's rate
  static constexpr int kSearch = 700;         // before those, where it looks for a place to begin
  static constexpr double kLeast = .02;       // the picture's top never means less: noise stays small
  static constexpr double kCloser = 3;        // dB a second it moves closer as the sound dies away
  void trace(double passed, bool heard) override;
  void draw(juce::Graphics &g, juce::Rectangle<float> area) override;
  void forget() override;
  void fit();  // the scale to the sound and the height
  void placeMore(float right) override { right_ = right; }
  void drawAround(juce::Graphics &g, juce::Rectangle<float> area) override;
  int down() const;  // divisions, an even number
  double most_ = kLeast, each_ = kLeast / 2;
  float right_ = 0;
  std::vector<float> in_, after_, x_, y_;
};

class SpectrumView : public View {
 public:
  SpectrumView(juce::PropertiesFile &settings, std::function<void()> changed);
  const Spectrum &after() const { return after_; }
  bool peaks() const { return peaks_; }
  bool wide() const { return wide_; }

 private:
  void trace(double passed, bool heard) override;
  void draw(juce::Graphics &g, juce::Rectangle<float> area) override;
  void forget() override;
  void placeMore(float right) override;
  void drawAround(juce::Graphics &g, juce::Rectangle<float> area) override;
  juce::Rectangle<float> picture() const override;
  Across across() const { return {wide_}; }
  Spectrum after_;
  bool peaks_, wide_;
};

// Both, one over the other; with both closed, the open pedal's art under them.
class Views : public juce::Component, private juce::Timer {
 public:
  Views(Desk &desk, Chain &chain, juce::PropertiesFile &settings);
  // The block chosen or how it's set has changed. `shown`: the one on the large card.
  void refresh(int shown);
  // Another picture has to have the sound too: what comes out of the block on the large card, or the
  // main out, or the guitar. From the next `refresh` on.
  void need(bool card, bool out, bool guitar) { cardToo_ = card; outToo_ = out; guitarToo_ = guitar; }
  void look(double passed);
  void resized() override;
  void paint(juce::Graphics &g) override;
  const Scope &scope() const { return scope_; }
  const SpectrumView &spectrum() const { return spectrum_; }
  std::vector<juce::Rectangle<float>> boxes() const;  // each that's drawn here, and where
  juce::Rectangle<float> free() const;                // where there's neither, both closed; empty: no room
  juce::Rectangle<float> below() const { return rest().getHeight() >= 20 ? rest() : juce::Rectangle<float>(); }  // the same on the way there
  float closed() const { return (1 - way_[0]) * (1 - way_[1]); }  // how far both are
  std::function<void()> placed;                       // they've moved

 private:
  Seen seen(bool main);
  void timerCallback() override;
  void changed();
  void place();
  juce::Rectangle<float> rest() const;  // what the two views leave free
  Desk &desk_;
  Chain &chain_;
  int shown_ = kNothing, open_ = kNothing;
  Playing playing_;
  bool cardToo_ = false, outToo_ = false, guitarToo_ = false;
  double scopeWaits_ = 0, spectrumWaits_ = 0;  // seconds since each was drawn
  bool scopesTurn_ = false;
  std::array<float, 2> way_{1, 1}, from_{1, 1};
  double since_ = 0;         // ms, when they began to slide
  Scope scope_;
  SpectrumView spectrum_;
};

}  // namespace player
