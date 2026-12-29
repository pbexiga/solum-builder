#pragma once
#include <memory>
#include <vector>

#include "desk.h"

namespace player {

// The chain across the window: the guitar, a tile for every block, +, the way out. A tile is
// clicked to open its block and dragged to move it.
class ChainBar : public juce::Component {
 public:
  explicit ChainBar(Desk &desk);
  ~ChainBar() override;
  void refresh();
  juce::Point<float> plus() const;  // the middle of the +
  void resized() override;
  void paint(juce::Graphics &g) override;

 private:
  class Tile;
  void place();                     // the tiles, one being dragged where the mouse is
  void drag(Tile &tile, float x);   // its middle, across the bar
  void drop(Tile &tile);
  float middle(size_t at) const { return kFirst + pitch_ * (static_cast<float>(at) + .5f); }

  static constexpr float kFirst = 100;  // where the first block's place begins

  Desk &desk_;
  std::unique_ptr<Tile> guitar_, add_;
  std::vector<std::unique_ptr<Tile>> tiles_;  // in the chain's order
  Tile *dragged_ = nullptr;
  size_t to_ = 0;  // where the one dragged would go
  float x_ = 0, pitch_ = 132;
};

}  // namespace player
