// Backline: pedals, amp and cab as painted steel boxes that stand in a dark opening, seen a little
// from their front right (D-1067).
#pragma once
#include <map>
#include <memory>

#include "theme.h"

namespace player {

class Backline : public Theme {
 public:
  Backline();
  using Theme::colour;
  juce::Colour colour(art::Look look, bool lit = true) const override;
  Theme &painted(art::Look look, bool lit, bool used) override;
  Theme &grey(bool used) override;
  const Theme &buttons() const override { return paint_ ? *window_ : *this; }

  void ground(juce::Graphics &g, const Scene &its) const override;
  void sides(juce::Graphics &g, juce::Rectangle<float> face, float raised) const override;
  void panel(juce::Graphics &g, juce::Rectangle<float> area, Tone edge = kLine) const override;
  void beam(juce::Graphics &g, const Light &light, juce::Rectangle<float> well = {}) const override;
  void worn(juce::Graphics &g, juce::Rectangle<float> face, const Wear &its) const override;
  void shadow(juce::Graphics &g, juce::Point<float> centre, float reach, bool dial) const override;
  bool plain() const override { return false; }
  void shade(juce::Graphics &g, juce::Rectangle<float> face, float much) const override;
  void under(juce::Graphics &g, juce::Rectangle<float> area) const override;
  void inner(juce::Graphics &g, juce::Rectangle<float> area) const override;
  void card(juce::Graphics &g, juce::Rectangle<float> area, bool over) const override;
  void cardIcon(juce::Graphics &g, juce::Rectangle<float> area, art::Look look,
                float wide) const override;
  void split(juce::Graphics &, juce::Rectangle<float>) const override {}
  void band(juce::Graphics &g, juce::Rectangle<float> area) const override;
  void foot(juce::Graphics &, juce::Rectangle<float>) const override {}
  void well(juce::Graphics &g, juce::Rectangle<float> area) const override;
  void chosen(juce::Graphics &g, juce::Rectangle<float> area, juce::Colour its = {}) const override;
  void several(juce::Graphics &g, juce::Rectangle<float> area, float each,
               juce::Rectangle<float> lit, bool still) const override;
  void level(juce::Graphics &g, juce::Rectangle<float> area, float full, float highest, float line,
             Tone tone = kOk) const override;
  void mute(juce::Graphics &g, juce::Point<float> centre, bool on, bool over,
            float down = 0) const override;
  void lamp(juce::Graphics &g, juce::Point<float> centre, bool on,
            std::optional<juce::Colour> its) const override;
  void footswitch(juce::Graphics &g, juce::Point<float> centre, float radius, bool over,
                  float down = 0) const override;
  void lever(juce::Graphics &g, juce::Rectangle<float> slot, int places, float at,
             bool lit) const override;
  void stepped(juce::Graphics &g, juce::Point<float> centre, const std::vector<float> &places,
               size_t at, float angle, bool lit) const override;
  void pages(juce::Graphics &g, juce::Rectangle<float> area, float at, bool over,
             bool focused) const override;
  void drawRotarySlider(juce::Graphics &, int x, int y, int width, int height, float place,
                        float start, float end, juce::Slider &) override;
  void drawLinearSlider(juce::Graphics &, int x, int y, int width, int height, float place,
                        float low, float high, juce::Slider::SliderStyle, juce::Slider &) override;
  void drawButtonBackground(juce::Graphics &, juce::Button &, const juce::Colour &, bool over,
                            bool down) override;
  void drawButtonText(juce::Graphics &, juce::TextButton &, bool over, bool down) override;

 private:
  // a button that stands out
  void key(juce::Graphics &g, juce::Rectangle<float> area, bool on, bool over, bool down) const;
  // what slides in it
  void tab(juce::Graphics &g, juce::Rectangle<float> area, float corner, bool lit) const;
  // what a lever or a fader goes in
  void slot(juce::Graphics &g, juce::Rectangle<float> area, float corner) const;
  // A box's own, in the window's: written dark on its `paint`, or light on grey.
  Backline(const Manner &manner, Backline &window, bool paint);
  // a pedal's box, not an amp's
  bool tall(juce::Rectangle<float> area) const { return area.getHeight() > 200; }
  float cornerOf(juce::Rectangle<float> area) const { return tall(area) ? 22 : manner.corner; }

  Backline *const window_;  // null: this is it
  const bool paint_;
  std::map<juce::uint32, std::unique_ptr<Backline>> made_;  // by their paint
};

}  // namespace player
