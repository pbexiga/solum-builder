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

// The same where the block in use and its box are one shape (D-1070): that flows from one to the next, which the theme
// draws, and what's in the boxes gives way to what's next, both of them pictures without their ground.
class Flowing : private juce::Timer {
 public:
  struct Picture {
    juce::Image image;
    juce::Rectangle<float> area;
    bool comes = true;            // or goes
    bool stays = false;           // the same block's, lit or not: one covers the other at all times
    float from = 1;               // how much of one that goes was seen
  };
  struct Box {
    juce::Component *box;
    float from = 0, to = 0;       // in use
  };
  explicit Flowing(std::function<void()> moved) : moved_(std::move(moved)) {}
  // `before`: how all was; what comes and goes, and the boxes whose own selves aren't seen meanwhile.
  void go(const Theme::Scene &before, std::vector<juce::Point<float>> from, std::vector<Picture> pictures, std::vector<Box> boxes, double lasts);
  void stop();  // all is where it goes
  bool moves() const { return way_ < 1; }
  bool has(const juce::Component *box) const;  // it's a picture now
  float inUse(const Box &box) const { return box.from + (box.to - box.from) * Theme::eased(way_); }
  const std::vector<Box> &boxes() const { return boxes_; }
  std::vector<Picture> left() const;  // those seen now, all of them to go
  void fill(Theme::Scene &its) const;  // with how far it is
  void draw(juce::Graphics &g) const;  // the pictures

 private:
  void timerCallback() override;
  float seen(const Picture &its) const;
  const std::function<void()> moved_;
  Theme::Scene before_;
  std::vector<juce::Point<float>> from_;
  std::vector<Picture> pictures_;
  std::vector<Box> boxes_;
  double since_ = 0, lasts_ = 0, way_ = 1;
};

// What hangs from the top bar comes down from under it, and goes back up there; or, where the theme joins the two,
// flows out of its button: a picture of it, in front of everything while it moves.
class Drop : public juce::Component, private juce::Timer {
 public:
  Drop();
  // `what` has just been shown, or hidden; `area`: of it, in the window.
  void come(juce::Component &what, std::function<juce::Rectangle<int>()> area);
  void go(juce::Component &what, juce::Rectangle<int> area);
  void stop();
  void paint(juce::Graphics &g) override;
  bool moves() const { return way_ < 1; }
  float out() const;  // how far from its button, 0 to 1
  juce::Rectangle<int> area() const { return area_; }
  std::function<void()> moved;
  juce::Rectangle<int> button;  // what it hangs from, in the window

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
