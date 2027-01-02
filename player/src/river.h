// River: the signal runs through the window. The wire is the sound, the open block's art is the
// ground, the boxes are pressed into it as into paper, and the block in use is one shape of ink
// from its tile into its box.
#pragma once
#include <future>
#include <array>
#include <map>
#include <memory>
#include <tuple>

#include "theme.h"

namespace player {

class River : public Theme {
 public:
  River();
  Theme &painted(art::Look look, bool lit, bool used) override;
  Theme &grey(bool used) override;
  Theme &windows() override { return made(colour(kHigh), true, false); }
  bool clear() const override { return clear_; }

  void ground(juce::Graphics &g, const Scene &its) const override;
  std::vector<juce::Point<float>> outline(const Scene &its) const override;
  juce::Path hanging(juce::Rectangle<float> button, juce::Rectangle<float> window,
                     float way) const override;
  void hangs(juce::Graphics &g, juce::Rectangle<float> button, juce::Rectangle<float> window,
             float way) const override;
  juce::Colour windowColour() const override;
  void panel(juce::Graphics &g, juce::Rectangle<float> area, Tone edge = kLine) const override;
  void window(juce::Graphics &g, juce::Rectangle<float> area, Tone edge = kEdge) const override;
  void sheet(juce::Graphics &g, juce::Rectangle<float> area) const override;
  void hung(juce::Graphics &g, juce::Rectangle<float> area, const juce::String &name,
            float in) const override;
  void card(juce::Graphics &g, juce::Rectangle<float> area, bool over) const override;
  void split(juce::Graphics &, juce::Rectangle<float>) const override {}
  // `ground` draws it, under the flow
  void band(juce::Graphics &, juce::Rectangle<float>) const override {}
  void foot(juce::Graphics &g, juce::Rectangle<float> area) const override;
  void well(juce::Graphics &g, juce::Rectangle<float> area) const override;
  void wires(juce::Graphics &g, const std::vector<Wire> &all) const override;
  static void waves(juce::Graphics &g, const std::vector<Wire> &all);
  // the chain's, over its picture in the picker
  static void onPicture(juce::Graphics &g, juce::Rectangle<float> area,
                        const std::optional<Live> &live);
  void engraving(juce::Graphics &g, juce::Rectangle<float> area, art::Look look,
                 juce::Colour colour) const override;
  void chosen(juce::Graphics &g, juce::Rectangle<float> area, juce::Colour its = {}) const override;
  void several(juce::Graphics &g, juce::Rectangle<float> area, float each,
               juce::Rectangle<float> lit, bool still) const override;
  void focus(juce::Graphics &g, juce::Rectangle<float> area, float corner = -1) const override;
  void lever(juce::Graphics &g, juce::Rectangle<float> slot, int places, float at,
             bool lit) const override;
  void level(juce::Graphics &g, juce::Rectangle<float> area, float full, float highest, float line,
             Tone tone = kOk) const override;
  void mute(juce::Graphics &g, juce::Point<float> centre, bool on, bool over,
            float down = 0) const override;
  void stomp(juce::Graphics &g, juce::Point<float> centre, float radius, bool lit, bool over,
             float down) const override;
  void drawRotarySlider(juce::Graphics &, int x, int y, int width, int height, float place,
                        float start, float end, juce::Slider &) override;
  void drawLinearSlider(juce::Graphics &, int x, int y, int width, int height, float place,
                        float low, float high, juce::Slider::SliderStyle, juce::Slider &) override;
  void drawButtonBackground(juce::Graphics &, juce::Button &, const juce::Colour &, bool over,
                            bool down) override;

 private:
  // A box's own, in the window's: what's turned on it is in `colour`.
  River(const Manner &manner, River &window, bool clear);
  Theme &made(juce::Colour colour, bool used, bool clear = true);
  // of a button that's on: the box's own, and the open block's on what has none
  juce::Colour ink() const;
  void paper(juce::Graphics &g, juce::Rectangle<float> area, float corner) const;
  void inked(juce::Graphics &g, juce::Rectangle<float> area, float corner, juce::Colour its,
             float much) const;
  // a footswitch
  void ring(juce::Graphics &g, juce::Point<float> centre, float radius, juce::Colour colour,
            bool full, float down) const;

  River *const window_;  // null: this is it
  mutable juce::Colour ink_{0xffb0b8bd};  // the open block's, as the ground was last drawn
  const bool clear_;  // the ground draws it; else of what opens over the rest
  // by their colour, in use or not, and `clear_`
  std::map<std::tuple<juce::uint32, bool, bool>, std::unique_ptr<River>> made_;
  // The ground's art takes long to draw, and stays the same while a block is open.
  struct Art {
    juce::Image picture;
    std::tuple<art::Look, bool, int, int, float> of{art::Look::other, false, 0, 0, 0.0f};
  };
  const juce::Image &artOf(art::Look look, bool lit, juce::Rectangle<float> area,
                           float scale) const;
  // the one before too, as one gives way to the other, and both small; the newest first
  mutable std::array<Art, 4> art_;
  // The same on its paper, all over the window, as the boxes have it.
  struct Canvas {
    art::Look look = art::Look::other;
    bool lit = false;
    juce::Rectangle<float> all;
    float hole = 0, scale = 0;
    juce::Image clear, soft;
    // but for the pictures
    bool same(const Canvas &other) const {
      return look == other.look && lit == other.lit && all == other.all &&
             juce::exactlyEqual(hole, other.hole) && juce::exactlyEqual(scale, other.scale);
    }
  };
  const Canvas &canvasOf(art::Look look, bool lit, const Scene &its, float scale) const;
  const Canvas &keep(Canvas its) const;
  // `drawn`: its art
  static Canvas canvas(const juce::Image &drawn, juce::Colour paper, art::Look look, bool lit,
                       const Scene &its, float scale);
  mutable std::array<Canvas, 2> canvases_;  // the one before too
  // What takes long to draw for one shape, and stays the same while the shape does. The key:
  // its tab, if any, and its box; all there is; how large; and the art's look, or -1
  using Key = std::tuple<juce::Rectangle<float>, juce::Rectangle<float>, juce::Rectangle<float>,
                         float, int, bool>;
  struct Kept {
    Key key;
    juce::Point<int> at;
    juce::Image picture;
    void draw(juce::Graphics &g, const Scene &its, float scale, float much) const;
  };
  static constexpr size_t kMostKept = 32;  // all the boxes' with two arts, and their edges
  template <typename Make>
  const Kept &kept(const Key &key, Make &&make) const;
  static Key keyOf(const Canvas &art, juce::Rectangle<float> tab, juce::Rectangle<float> box);
  const Kept &printOf(const Canvas &art, const juce::Path &shape, juce::Rectangle<float> tab,
                      juce::Rectangle<float> box, const Scene &its) const;
  const Kept &edgeOf(const juce::Path &shape, juce::Rectangle<float> tab,
                     juce::Rectangle<float> box, const Scene &its, float scale) const;
  static Kept print(const Canvas &art, const juce::Path &shape, const Scene &its);
  static Kept edge(const juce::Path &shape, bool flows, const Scene &its, float scale);
  mutable std::vector<Kept> kept_;  // the newest first
  // Those being made on a thread of their own for where the flow goes: its art on its paper first,
  // then the rest.
  struct Coming {
    Canvas of;  // without its pictures
    std::vector<Key> keys{};
    std::shared_future<Canvas> canvas{};
    std::future<std::vector<Kept>> rest{};
    bool has(const Key &key) const;
  };
  mutable Coming coming_;
  void take(bool wait) const;
  void ahead(const Scene &its, const juce::Path &flow, juce::Rectangle<float> tab,
             float scale) const;
  void compose(juce::Graphics &g, const Scene &its, float scale) const;
  juce::Image through(const Scene &its, const juce::Path &flow, juce::Colour colour,
                      float scale) const;
  // All of the ground, once it has been asked for twice the same.
  struct Whole {
    Scene of;
    float scale = 0;
    juce::Image picture;
  };
  const juce::Image &wholeOf(const Scene &its, float scale) const;
  void drain(juce::Graphics &g, const Scene &its, float scale) const;
  mutable std::array<Whole, 2> whole_;  // bypassed, and on: one runs into the other
};

}  // namespace player
