// What's behind a window that's open: a picture of it, blurred and faded as through frosted glass
// (D-1061).
#pragma once
#include <juce_gui_basics/juce_gui_basics.h>

#include <functional>

namespace player {

// Over the part of the window it covers, and under what opened. The picture is taken once and again
// only when it's told, so what's under it stands still, however much it moves.
class Glass : public juce::Component, private juce::Timer, private juce::AsyncUpdater {
 public:
  // `behind` draws what's under it, from the window's own corner.
  explicit Glass(std::function<void(juce::Graphics &)> behind);
  ~Glass() override;
  void cover(juce::Rectangle<int> area);  // comes there; there already, its picture is taken again
  void uncover();
  void paint(juce::Graphics &g) override;

 private:
  void handleAsyncUpdate() override;  // once, however often it's asked for in one go
  void timerCallback() override;
  void come(bool on);
  void show();

  const std::function<void(juce::Graphics &)> behind_;
  juce::Rectangle<int> area_;
  juce::Image picture_;
  bool on_ = false;
  double way_ = 0, last_ = 0;  // how far it has come, 0 to 1; when that was, in milliseconds
};

// `image` blurred as by a lens, its edges going on as they are: three boxes one after another,
// which is a bell curve to the eye. `size`: the curve's own, in pixels. Its cost doesn't grow with
// it.
void blur(juce::Image &image, float size);

}  // namespace player
