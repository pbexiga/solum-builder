// What Delay in the bottom line opens: where the delay comes from.
#pragma once
#include <memory>
#include <vector>

#include "desk.h"
#include "sheets.h"

namespace player {

// A small window over Delay: the sound card's part, the chain's and the sum; Details adds each
// block's, in two columns when there are many. It follows what's played while it's open. A click
// anywhere else closes it, or Esc.
class DelayWindow : public juce::Component {
 public:
  explicit DelayWindow(Desk &desk);
  ~DelayWindow() override;
  void open(bool open);
  bool isOpen() const { return isVisible(); }
  // `in`, `out`: seconds, what the sound card's driver says; under 0: no card plays.
  void show(double in, double out);
  void hang(juce::Point<int> corner);  // its lower left one
  juce::Rectangle<int> box() const { return box_; }

  void paint(juce::Graphics &g) override;
  void mouseDown(const juce::MouseEvent &e) override;
  bool keyPressed(const juce::KeyPress &key) override;

 private:
  class Row;
  struct Line {
    juce::String name, figure;
    bool strong = false;
    bool operator==(const Line &) const = default;
  };
  std::vector<Line> lines() const;  // the sums, then the details
  void refresh();
  void lay();

  Desk &desk_;
  double in_ = -1, out_ = -1;
  bool all_ = false;  // with the details
  std::vector<Line> shown_;
  std::vector<std::unique_ptr<Row>> rows_;
  Words words_{{}, Theme::kText2, 12};
  juce::TextButton details_;
  juce::Point<int> corner_;
  juce::Rectangle<int> box_;
  std::vector<int> lines_;  // across it, from its top
};

}  // namespace player
