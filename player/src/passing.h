// One block after another being the one in use, where the theme shows that by more than a mark (D-1068):
// its box comes up a little as the one before goes down, and a pedal's card slides out as the next slides in.
#pragma once
#include <functional>
#include <map>
#include <vector>

#include "theme.h"

namespace player {

// The cards are pictures, taken once: what's in them stands still while they move, so that each step is
// only two pictures to draw.
class Passing : private juce::Timer {
 public:
  struct Card {
    juce::Image picture;
    juce::Rectangle<float> area;                 // at rest
    std::vector<juce::Rectangle<float>> boxes;  // in it, each with its sides
    const Theme *theme;
    int id;  // of the block it shows; 0: none
    float along = 0;  // from where the one to be seen stands
  };
  using Cards = std::vector<Card>;
  explicit Passing(std::function<void()> moved) : moved_(std::move(moved)) {}

  // `id` is the one in use from now on, after `lasts` seconds; 0: at once. Another theme: `stop` first.
  void choose(int id, double lasts);
  // `after` comes to where `before` is, for `lasts` seconds; `by`: how far, to the left when it's over 0. While
  // they still slide, `after` joins them, and they go on from where they are.
  void slide(Cards before, Cards after, float by, double lasts);
  void stop();  // all is where it goes
  bool slides() const { return !cards_.empty(); }
  int chosen() const { return to_; }
  float inUse(int id) const;  // 0 to 1

  void draw(juce::Graphics &g) const;  // the cards and their sides

 private:
  void timerCallback() override;
  float off() const;  // how far the cards are from where they go
  const std::function<void()> moved_;
  int to_ = 0;
  std::map<int, float> from_;  // how much each was in use as this began
  double since_ = 0, lasts_ = 0, way_ = 1;
  Cards cards_;  // side by side, like a train
  float by_ = 0, began_ = 0;  // how far off they were as this began
  double slidSince_ = 0, slideLasts_ = 0, slid_ = 1;
};

// What hangs from the top bar comes down from under it, and goes back up there: a picture of it, in
// front of everything while it moves.
class Drop : public juce::Component, private juce::Timer {
 public:
  Drop();
  // `what` has just been shown, or hidden; `area`: of it, in the window.
  void come(juce::Component &what, std::function<juce::Rectangle<int>()> area);
  void go(juce::Component &what, juce::Rectangle<int> area);
  void stop();
  void paint(juce::Graphics &g) override;

 private:
  void timerCallback() override;
  void begin();
  void photograph(juce::Component &what, juce::Rectangle<int> area);
  juce::Component::SafePointer<juce::Component> comes_;  // not seen itself until it's there
  std::function<juce::Rectangle<int>()> where_;
  juce::Image picture_;
  juce::Rectangle<int> area_;
  double since_ = 0, way_ = 1;
};

// The part `in` of it, as sharp as the screen is where `like` is.
juce::Image photographed(juce::Component &what, juce::Rectangle<int> in, const juce::Component &like);

}  // namespace player
