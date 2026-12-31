#pragma once
#include <functional>
#include <memory>
#include <vector>

#include "desk.h"

namespace player {

// What can be added, as four boxes: a pedal and the built-in blocks, and smaller an amp and a cab, which most
// chains have already; or the pedal's alone. By mouse, or by the arrows and Enter.
class AddBlock : public juce::Component {
 public:
  enum class Boxes { all, pedal };

  // `picked` is told before the block is asked for.
  AddBlock(Desk &desk, Boxes which, std::function<void()> picked);
  ~AddBlock() override;
  void refresh();  // which amp and cab they'd replace
  void begin();    // the keyboard to the first box
  void resized() override;

 private:
  class Card;
  void go(size_t from, const juce::KeyPress &key);

  std::vector<std::unique_ptr<Card>> cards_;  // two by two, row by row
};

// The boxes in a window under the +. It lies over everything, so a click anywhere else closes it,
// the + too; so does Esc, also while it's still opening.
class AddWindow : public juce::Component, private juce::Timer {
 public:
  AddWindow(Desk &desk, std::function<void()> changed);  // `changed`: it was opened or closed
  bool isOpen() const { return open_; }
  void open(bool open);
  void refresh() { boxes_.refresh(); }
  // Under the + at `x`, and over `below`, which it dims.
  void hang(float x, juce::Rectangle<float> below);

  void paint(juce::Graphics &g) override;
  void mouseDown(const juce::MouseEvent &) override { open(false); }
  bool keyPressed(const juce::KeyPress &key) override;
  std::unique_ptr<juce::AccessibilityHandler> createAccessibilityHandler() override;

 private:
  struct Sheet : juce::Component {
    void paint(juce::Graphics &g) override;
  };
  void timerCallback() override;
  void show();

  const std::function<void()> changed_;
  Sheet sheet_;
  AddBlock boxes_;
  juce::Rectangle<float> below_;
  juce::Component::SafePointer<juce::Component> before_;  // had the keyboard
  bool open_ = false;
  double way_ = 0, last_ = 0;  // how far open, 0 to 1; when that was, in milliseconds
};

}  // namespace player
