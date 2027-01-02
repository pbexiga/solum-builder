#pragma once
#include <memory>
#include <optional>
#include <vector>

#include "desk.h"
#include "passed_on.h"
#include "theme.h"

namespace player {

// The chain across the window: the guitar, a tile for every block, +, the way out. A tile is
// clicked to open its block and dragged to move it.
class ChainBar : public juce::Component, private juce::Timer {
 public:
  explicit ChainBar(Desk &desk);
  ~ChainBar() override;
  void refresh();
  void look();  // at what the built-in blocks are set to, written under them
  void pointOut(int id);  // its tile swells once, or, where no motion is wanted, lights up as long
  int pointedOut() const { return pointed_; }  // 0: none
  void showClips(bool clips);  // the sound card's input
  void live(bool on);  // its lines move with the sound, where the theme has such
  void hear(double guitar, double passed);  // how loud it is, of the card's full scale
  juce::Point<float> plus() const;  // the middle of the +
  juce::Rectangle<float> tab() const { return marked_ == kNothing ? juce::Rectangle<float>() : mark_.area; }  // round the chosen one; empty: none is
  juce::Rectangle<float> plusBox() const { return juce::Rectangle<float>(44, 44).withCentre(plus()); }
  struct Adds {
    juce::Rectangle<float> area;  // in the bar
    float way;  // how far open
  };
  std::function<Adds()> adds;  // the window that hangs from the +
  std::function<std::optional<float>(int id)> fills;  // while a tile's colour runs in or out: how far down it reaches, in the bar
  std::function<void()> marks;       // that has moved
  std::function<void()> rests;       // every tile is in its place again, after one was dragged
  bool tabMoves() const;             // the chosen one is being dragged, or gives way to one that is
  // Where something dragged over the bar would go: between two blocks, or over one; or the whole
  // chain gives way to it.
  struct Aim {
    enum What { nowhere, whole, between, over } what = nowhere;
    size_t place = 0;  // `between`: before this one
    int id = 0;        // `over`
  };
  Aim aimAt(float x) const;
  static juce::Range<float> tileHigh();  // from its top to its foot, at its largest
  void show(const Aim &aim);
  void resized() override;
  void paint(juce::Graphics &g) override;
  void paintOverChildren(juce::Graphics &g) override;

 private:
  class Tile;
  struct Mark {  // behind the chosen one
    juce::Rectangle<float> area;
    juce::Colour colour;
  };
  class Volume;
  void timerCallback() override;
  void follow();  // the mark to the chosen one
  Mark mark() const;  // as far as it is
  void swell();  // as far as it is
  float swelling(int id) const;  // how much larger than it is, 0 to Theme::kSwell
  void place();                     // where the tiles go: at once, or while one is dragged and just after, they slide there
  void lay();                       // the tiles where they are, one being dragged where the mouse is
  bool slide();                     // a step further; false: all of them are there
  std::vector<Tile *> order() const;  // from the guitar on, the one dragged where it would go
  void drag(Tile &tile, float x);   // its middle, across the bar
  void drop(Tile &tile);
  float middle(size_t at) const { return kFirst + pitch_ * (static_cast<float>(at) + .5f); }

  static constexpr float kFirst = 100;  // where the first block's place begins

  Desk &desk_;
  std::unique_ptr<Tile> guitar_, add_;
  std::unique_ptr<Volume> volume_;  // the guitar's, in its circle, with a pickup chosen
  std::vector<std::unique_ptr<Tile>> tiles_;  // in the chain's order
  Tile *dragged_ = nullptr;
  bool slides_ = false;  // the tiles do, to where they go
  size_t to_ = 0;  // where the one dragged would go
  float x_ = 0, pitch_ = 132;
  Aim aim_;
  int pointed_ = 0;  // the block pointed out
  double since_ = 0, swells_ = 0;  // when, and how far through it is, 0 to 1
  bool clips_ = false;
  bool moves() const;  // the lines do
  bool live_ = false;
  PassedOn passes_;  // how loud it is between two tiles
  int marked_ = kNothing;  // the one the mark is at, or on its way to (D-1068)
  Mark mark_, left_;       // there, and where it set out from
  double set_ = 0, gone_ = 1;  // when it set out, and how far it is, 0 to 1
};

}  // namespace player
