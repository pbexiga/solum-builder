#pragma once
#include <memory>
#include <vector>

#include "desk.h"
#include "widgets.h"

namespace player {

// The amp's box, or the cab's: its knobs work whether or not it's the block chosen.
class Box : public juce::Component {
 public:
  Box(Desk &desk, Kind kind) : desk_(desk), kind_(kind) {}
  void refresh();
  void resized() override;
  void paint(juce::Graphics &g) override;
  void mouseDown(const juce::MouseEvent &e) override;

 private:
  void build(const Entry *its);
  const Entry *its() const { return desk_.rig().first(kind_); }

  Desk &desk_;
  const Kind kind_;
  juce::String made_{"nothing yet"};  // what the parts were made for
  std::vector<std::unique_ptr<Knob>> knobs_;
  std::unique_ptr<Foot> on_;
  std::unique_ptr<Dots> dots_;
  std::unique_ptr<juce::TextButton> first_, second_;  // Amp..., or what to do about a problem
};

// The last knob before the speakers.
class VolumeBox : public juce::Component {
 public:
  explicit VolumeBox(Desk &desk);
  void refresh() { knob_.show(desk_.rig().volume()); }
  void resized() override;
  void paint(juce::Graphics &g) override;

 private:
  Desk &desk_;
  Knob knob_;
};

}  // namespace player
