// The middle of a noise gate's card: whether it's open, and Learn (D-1048). It looks by itself, many
// times a second, as the lamp goes with the playing.
#pragma once
#include "desk.h"
#include "sheets.h"

namespace player {

class GateCard : public juce::Component, private juce::Timer {
 public:
  // `learned`: told when it's over, as the threshold may be another.
  GateCard(Desk &desk, int id, std::function<void()> learned);
  void refresh();
  void resized() override;
  void paint(juce::Graphics &g) override;

  static constexpr int kCardWide = 190, kCardHigh = 90;

 private:
  struct Learn : juce::TextButton {
    Learn() : TextButton("Learn") {}
    void paintOverChildren(juce::Graphics &g) override;
    double way = -1;  // how far it is; under 0: it isn't listening
  };
  void timerCallback() override { refresh(); }

  Desk &desk_;
  const int id_;
  const std::function<void()> learned_;
  bool lit_ = false;
  int still_ = 0;  // looks since it was any further
  Learn learn_;
  Words state_{"Closed"}, note_{"", Theme::kText3, 12};
};

}  // namespace player
