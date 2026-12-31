#pragma once
#include <memory>
#include <vector>

#include "desk.h"
#include "in_out.h"
#include "out_meter.h"
#include "widgets.h"

namespace player {

// The amp's box, or the cab's: its knobs work whether or not it's the block chosen.
class Box : public juce::Component, public juce::SettableTooltipClient {
 public:
  Box(Desk &desk, Kind kind) : desk_(desk), kind_(kind) {}
  void refresh();
  void resized() override;
  void paint(juce::Graphics &g) override;
  void mouseDown(const juce::MouseEvent &e) override;
  void showLevels(const Meters &meters);
  void aim(bool here) { aimed_ = here; repaint(); }  // a file is being dragged to it

 private:
  void build(const Entry *its);
  juce::String said(const Entry &its) const;  // by its name: taken out, global
  const Entry *its() const { return desk_.rig().first(kind_); }

  Desk &desk_;
  const Kind kind_;
  bool aimed_ = false;
  juce::String made_{"nothing yet"};  // what the parts were made for
  std::vector<std::unique_ptr<Turned>> turned_;  // by their control; null: `eq_`'s
  std::unique_ptr<Thrown> eq_;                   // an amp's
  std::unique_ptr<Foot> on_;
  std::unique_ptr<Dots> dots_;
  std::unique_ptr<InOut> levels_;
  std::unique_ptr<juce::TextButton> first_, second_;  // Amp..., or what to do about a problem
};

// The last knob before the speakers, with Mute and the meter of what goes to them, and over it whose amp and cab are heard.
class VolumeBox : public juce::Component {
 public:
  explicit VolumeBox(Desk &desk);
  void refresh();
  void showOut(const Meter &out, bool muted) { out_.show(out, muted); }
  const OutMeter &out() const { return out_; }
  void resized() override;
  void paint(juce::Graphics &g) override;

 private:
  // Small, and red when it's on.
  struct Mute : juce::Button {
    Mute() : Button("Mute") {}
    void paintButton(juce::Graphics &g, bool over, bool down) override;
  };
  Desk &desk_;
  Knob knob_;
  OneOf whose_;
  Mute mute_;
  OutMeter out_{"Main out", "What goes to the speakers: its highest, under the most the sound card can take. When it clips, turn Volume down"};
};

}  // namespace player
