// The global EQ (D-1054): one for the room and the speakers, after every preset. It's the computer's, and
// no preset has it. The window under its button in the top bar.
#pragma once
#include "eq_screen.h"

namespace player {

class GlobalEq : public juce::Component, private EqOwner {
 public:
  // `changed`: it was opened or closed, switched, or its picture needs other sound.
  GlobalEq(Chain &chain, juce::PropertiesFile &settings, std::function<void()> changed);
  void open(bool open);
  bool isOn() const { return on_; }
  bool looks() const { return isVisible() && view_.spectrum; }  // at the main out
  void look(double passed) { if (isVisible()) screen_.look(passed); }
  juce::Rectangle<int> box() const { return box_; }
  void hang(juce::Point<int> corner);  // its upper right one
  juce::var state() const;             // as it's remembered

  void resized() override {}
  void paint(juce::Graphics &g) override;
  void mouseDown(const juce::MouseEvent &e) override;
  bool keyPressed(const juce::KeyPress &key) override;

 private:
  // EqOwner
  const std::vector<Control> &controls() const override { return controls_; }
  void turn(size_t control, double place) override;
  EqView view() const override { return view_; }
  void setView(const EqView &view) override;
  Seen seen() const override;

  void play();  // to the chain: off, it's flat
  void remember();

  Chain &chain_;
  juce::PropertiesFile &settings_;
  const std::function<void()> changed_;
  bool on_ = false;
  EqView view_{true, true, true};
  std::vector<Control> controls_ = Eq::controls();
  juce::Rectangle<int> box_;
  EqScreen screen_;
  std::unique_ptr<Thrown> switch_;
  juce::TextButton close_{"Close"};
};

}  // namespace player
