#pragma once
#include <memory>
#include <vector>

#include "desk.h"
#include "in_out.h"
#include "out_meter.h"
#include "widgets.h"

namespace player {

// The amp's box, or the cab's: its knobs work whether or not it's the block chosen.
class Box : public juce::Component, public juce::SettableTooltipClient, public Ground {
 public:
  void drawGround(juce::Graphics &g) override;
  Box(Desk &desk, Kind kind) : desk_(desk), kind_(kind) {}
  void refresh();
  void resized() override;
  void paint(juce::Graphics &g) override;
  void mouseDown(const juce::MouseEvent &e) override;
  void showLevels(const Meters &meters);

 private:
  void build(const Entry *its);
  juce::String said(const Entry &its) const;  // by its name, a global one's
  const Entry *its() const { return desk_.rig().first(kind_); }
  // the global one, when the preset has no place for it
  const Entry *waits() const { return desk_.rig().waiting(kind_); }

  Desk &desk_;
  const Kind kind_;
  bool lit_ = false;  // it was on when last refreshed
  juce::String made_{"nothing yet"};  // what the parts were made for
  std::vector<std::unique_ptr<Turned>> turned_;  // by their control; null: `eq_`'s
  std::unique_ptr<Thrown> eq_;  // an amp's
  std::unique_ptr<Foot> on_;
  std::unique_ptr<Dots> dots_;
  std::unique_ptr<InOut> levels_;
  std::unique_ptr<juce::TextButton> first_, second_;  // Amp..., or what to do about a problem
};

// The last knob before the speakers, with Mute and the meter of what goes to them, and over it
// whose amp and cab are heard.
class VolumeBox : public juce::Component, public Ground {
 public:
  void drawGround(juce::Graphics &g) override;
  explicit VolumeBox(Desk &desk);
  void refresh();
  void showOut(const Meter &out, bool muted) { out_.show(out, muted); }
  const OutMeter &out() const { return out_; }
  void resized() override;
  void paint(juce::Graphics &g) override;

 private:
  // Small, and red when it's on.
  struct Mute : juce::Button, Stands {
    Mute() : Button("Mute") {}
    void shadow(juce::Graphics &g, const Theme &theme) const override {
      theme.shadow(g, {static_cast<float>(getWidth()) / 2, 32}, 11.5f, false);
    }
    Slide press_{*this};
    void paintButton(juce::Graphics &g, bool over, bool down) override;
  };
  Desk &desk_;
  Knob knob_;
  OneOf whose_;
  Mute mute_;
  OutMeter out_{"Main out",
                "What goes to the speakers: its highest, under the most the sound card can take. "
                "When it clips, turn Volume down"};
};

}  // namespace player
