// The tuner (D-1055): the window under its button in the top bar. It hears the guitar before every
// block, and only while it's open.
#pragma once
#include <juce_data_structures/juce_data_structures.h>

#include "chain.h"
#include "pitch.h"
#include "widgets.h"

namespace player {

class Tuner : public juce::Component {
 public:
  static constexpr int kUsualA = 440, kLeastA = 400, kMostA = 480;  // hertz

  // `changed`: it was opened or closed, or mutes the sound or no longer does.
  Tuner(Chain &chain, juce::PropertiesFile &settings, std::function<void()> changed);
  void open(bool open);
  bool mutes() const { return isVisible() && mute_; }
  void look(double passed);  // seconds since the last time
  juce::Rectangle<int> box() const { return box_; }
  void hang(int middle, int top);
  juce::var state() const;  // what it shows, for the tests

  void resized() override {}
  void paint(juce::Graphics &g) override;
  void mouseDown(const juce::MouseEvent &e) override;
  bool keyPressed(const juce::KeyPress &key) override;

 private:
  // The A's hertz, changed where it stands: dragged up or down, by the wheel, or clicked and typed.
  class Number : public juce::Label {
   public:
    static constexpr int kSide = 6;  // from its box to its figures
    explicit Number(Tuner &its);
    void mouseDown(const juce::MouseEvent &e) override;
    void mouseDrag(const juce::MouseEvent &e) override;
    void mouseEnter(const juce::MouseEvent &) override { repaint(); }
    void mouseExit(const juce::MouseEvent &) override { repaint(); }
    void mouseWheelMove(const juce::MouseEvent &e, const juce::MouseWheelDetails &wheel) override;
    void paintOverChildren(juce::Graphics &g) override;  // the line under it: it can be changed

   protected:
    juce::TextEditor *createEditorComponent() override;

   private:
    Tuner &of_;
    int from_ = kUsualA;  // where it was when the mouse went down
    float wheeled_ = 0;   // of a step
  };
  // What moves, as it was last drawn.
  struct Shown {
    juce::String name, octave, words, hertz;
    float cents = 0;
    double along = 0;  // the strobe's bars
    bool any = false, in = false;
    bool operator==(const Shown &other) const = default;
  };
  Shown now() const;
  double speed() const;  // the strobe's, pixels a second
  void draw(juce::Graphics &g);
  juce::Rectangle<int> bars() const { return {box_.getX() + 42, box_.getY() + 140, box_.getWidth() - 84, 72}; }  // the strobe's
  void setA(int hertz);
  void arrange();

  Chain &chain_;
  juce::PropertiesFile &settings_;
  const std::function<void()> changed_;
  bool mute_, strobe_;
  int a_;
  Ear ear_;
  Tuning tuning_;
  Playing playing_;
  bool plays_ = false;  // a sound card
  double waits_ = 0, at_ = 0;  // seconds since it listened; cents, the needle
  double along_ = 0;           // pixels the strobe's bars have gone
  Shown shown_;
  juce::Rectangle<int> box_;
  Moving screen_{[this](juce::Graphics &g, juce::Rectangle<float>) { draw(g); }};
  std::unique_ptr<Thrown> switch_, bars_;
  juce::TextButton close_{"Close"}, reset_{"Reset"};
  Number number_{*this};
};

}  // namespace player
