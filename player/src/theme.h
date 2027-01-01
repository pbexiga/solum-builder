// Every colour, letter and shape of the window (docs/DESIGN.md): what's where is not its business,
// so another theme is another one of these. Classic: thin lines, round corners.
#pragma once
#include <juce_gui_basics/juce_gui_basics.h>

#include <array>

#include "art.h"

namespace player {

class Theme : public juce::LookAndFeel_V4 {
 public:
  // Its colours, by what they're for. A part keeps the name and never the colour, which is whatever
  // the theme it's drawn in has for it.
  enum class Tone { kBack, kPanel, kRaised, kLine, kEdge, kText, kText2, kText3, kAccent, kHigh, kChosen, kWell, kCap, kOk, kWarning, kError };
  using enum Tone;
  static constexpr size_t kTones = 16;

  // What one theme has different from another, besides how it draws.
  struct Manner {
    std::array<juce::uint32, kTones> colours;  // by Tone
    float corner, slotCorner, tileCorner;  // of boxes and buttons, of a switch's slot, and of a tile 52 wide
    double opens, closes;  // how long the window under the + takes to come and go, and the glass behind any, in seconds
    double switches;       // a lever, or the lit part of a pill, going to its new place, in seconds
    double viewSlides;     // a view closing or opening, and the EQ made larger, in seconds
    float stillArt;        // how strong the art is where both views are closed
  };
  static const Manner kClassic;

  explicit Theme(const Manner &manner = kClassic);
  const Manner manner;
  juce::Colour colour(Tone tone) const { return juce::Colour(manner.colours[static_cast<size_t>(tone)]); }
  // A type's own; `lit` false: of a block that isn't heard.
  juce::Colour colour(art::Look look, bool lit = true) const { return lit ? art::colourOf(look) : colour(kText3); }

  // What's behind a window: how far it goes towards kBack, and how blurred it is, in pixels.
  static constexpr float kGlassFades = .55f, kGlassBlurs = 3;

  // How long a tile swells for, pointed out from its card, in seconds, and by how much of its size.
  static constexpr double kSwells = .4;
  static constexpr float kSwell = .16f;

  static constexpr float kGrid = .55f;  // of kLine, behind the views' curves

  static constexpr float kFaderThumb = 10;  // a fader's, along its way

  // Letters, by their size in pixels.
  juce::Font title(float size, bool light = true) const;  // Fahkwang
  juce::Font text(float size, bool bold = false) const;
  juce::Font figures(float size) const;

  // `words` on the line `y`, cut with "..." when they're wider than `width`.
  void write(juce::Graphics &g, const juce::String &words, const juce::Font &font,
             juce::Colour colour, float x, float y, float width,
             juce::Justification side = juce::Justification::left) const;
  void write(juce::Graphics &g, const juce::String &words, const juce::Font &font, Tone tone, float x, float y, float width,
             juce::Justification side = juce::Justification::left) const { write(g, words, font, colour(tone), x, y, width, side); }
  // Between two lines of text and its box: `write` centred at `x`.
  void centred(juce::Graphics &g, const juce::String &words, const juce::Font &font,
               Tone tone, float x, float y, float width) const;

  void panel(juce::Graphics &g, juce::Rectangle<float> area, Tone edge = kLine) const;
  void window(juce::Graphics &g, juce::Rectangle<float> area, Tone edge = kEdge) const;  // over everything else
  void card(juce::Graphics &g, juce::Rectangle<float> area, bool over) const;  // a box to pick
  void sheet(juce::Graphics &g, juce::Rectangle<float> area) const;  // what opens over the rest
  // One that hangs from its button: that, with a band along its top and its name there, `in` from the left.
  static constexpr int kBand = 44;
  void hung(juce::Graphics &g, juce::Rectangle<float> area, const juce::String &name, float in) const;
  void capitals(juce::Graphics &g, const juce::String &words, float size, float x, float y, float width) const;
  void picture(juce::Graphics &g, juce::Rectangle<float> area, const juce::Image &of, bool chosen, bool over) const;  // one to pick
  void several(juce::Graphics &g, juce::Rectangle<float> area, float each, juce::Rectangle<float> lit) const;  // behind buttons of which one is chosen, each so high: one long pill, `lit` the chosen one's part; empty: none is
  void rule(juce::Graphics &g, juce::Rectangle<float> area) const;  // a line between two parts, lying or upright
  void band(juce::Graphics &g, juce::Rectangle<float> area) const;  // behind the chain, edge to edge
  void foot(juce::Graphics &g, juce::Rectangle<float> area) const;  // behind the line along the bottom
  void row(juce::Graphics &g, juce::Rectangle<float> area, bool chosen) const;  // of a list, chosen or under the mouse
  void dashed(juce::Graphics &g, juce::Rectangle<float> area, Tone tone) const;
  void wire(juce::Graphics &g, const juce::Path &path) const;
  // A block's tile: full when it's on, an outline when it isn't.
  // `framed`: a built-in block's, smaller in a frame of its colour.
  void tile(juce::Graphics &g, juce::Rectangle<float> area, juce::Colour colour, bool on, bool framed = false) const;
  void chosen(juce::Graphics &g, juce::Rectangle<float> area) const;  // behind the open block's
  void guitar(juce::Graphics &g, juce::Point<float> centre, float swelling, bool clips, bool over) const;  // the chain's first
  void aimed(juce::Graphics &g, juce::Rectangle<float> area) const;  // round the block a file would take the place of
  void star(juce::Graphics &g, juce::Rectangle<float> area, bool on) const;
  void mute(juce::Graphics &g, juce::Point<float> centre, bool on, bool over) const;  // its button, lamp and word
  // How loud, lying down, or upright in an area that is: to `full`, its highest a mark at `highest`; a line at `line`, amber with the mark that has passed it. All 0 to 1; no line: over that.
  void level(juce::Graphics &g, juce::Rectangle<float> area, float full, float highest, float line, Tone tone = kOk) const;
  void load(juce::Graphics &g, juce::Rectangle<float> area, float now, float worst, Tone tone) const;  // how much of the time there is, 0 to 1
  // A view's curve, by its height at even steps across `area`; `main`: the one to look at. They're drawn 15 times a second.
  void trace(juce::Graphics &g, juce::Rectangle<float> area, const std::vector<float> &heights, juce::Colour colour, bool main) const;
  void fill(juce::Graphics &g, juce::Rectangle<float> area, const std::vector<float> &heights, juce::Colour colour) const;  // under it
  void grid(juce::Graphics &g, juce::Rectangle<float> area, const std::vector<float> &upright, const std::vector<float> &level) const;  // lines so far in, and so far down
  void dotted(juce::Graphics &g, juce::Rectangle<float> area, const std::vector<float> &heights, juce::Colour colour) const;  // a curve that isn't heard now
  void point(juce::Graphics &g, juce::Point<float> centre, juce::Colour colour, bool chosen) const;  // of an EQ's curve, to drag
  void well(juce::Graphics &g, juce::Rectangle<float> area) const;  // behind that curve
  // The tuner's: what's behind the note, `in` tune or not.
  void tuned(juce::Graphics &g, juce::Rectangle<float> area, bool in) const;
  // An arc of 50 cents each way round `centre`, its needle at `cents`; none: `any` is false.
  void arc(juce::Graphics &g, juce::Point<float> centre, float radius, float cents, bool any, Tone tone) const;
  // Three rows of bars, finer and finer, `along` pixels from the middle; `trail`: what they leave
  // behind as they go, in pixels, to the right when it's over 0.
  void strobe(juce::Graphics &g, juce::Rectangle<float> area, double along, float trail, Tone tone) const;
  void power(juce::Graphics &g, juce::Point<float> centre, bool on, bool over) const;
  void lamp(juce::Graphics &g, juce::Point<float> centre, bool on) const;
  void footswitch(juce::Graphics &g, juce::Point<float> centre, float radius, bool over) const;
  // A switch's slot with its lever at one of `places`, from the top, or from the left when it lies down.
  void lever(juce::Graphics &g, juce::Rectangle<float> slot, int places, float at, bool lit) const;
  // A rotary switch's knob at `angle`, with a dot at each of `places`, in radians; `at`: which it's in.
  void stepped(juce::Graphics &g, juce::Point<float> centre, const std::vector<float> &places, size_t at, float angle, bool lit) const;
  void pages(juce::Graphics &g, juce::Rectangle<float> area, float at, bool over, bool focused) const;  // which of two is open, 0 to 1
  void tick(juce::Graphics &g, juce::Rectangle<float> area, bool on, bool over) const;  // a box to tick
  void dots(juce::Graphics &g, juce::Point<float> centre, bool over) const;  // a menu's three
  void opens(juce::Graphics &g, juce::Point<float> at, Tone tone) const;  // that a list does: a triangle down from there
  void held(juce::Graphics &g, juce::Rectangle<float> area, float way) const;  // how far a button held down has come, 0 to 1
  void logo(juce::Graphics &g, juce::Rectangle<float> area) const;
  void focus(juce::Graphics &g, juce::Rectangle<float> area) const;

  void drawScrollbar(juce::Graphics &, juce::ScrollBar &, int x, int y, int width, int height, bool upright, int start,
                     int size, bool over, bool down) override;
  void drawRotarySlider(juce::Graphics &, int x, int y, int width, int height, float place,
                        float start, float end, juce::Slider &) override;
  void drawLinearSlider(juce::Graphics &, int x, int y, int width, int height, float place, float low, float high,
                        juce::Slider::SliderStyle, juce::Slider &) override;
  int getSliderThumbRadius(juce::Slider &) override { return juce::roundToInt(kFaderThumb / 2); }
  void drawButtonBackground(juce::Graphics &, juce::Button &, const juce::Colour &, bool over,
                            bool down) override;
  void drawButtonText(juce::Graphics &, juce::TextButton &, bool over, bool down) override;
  void fillTextEditorBackground(juce::Graphics &, int width, int height, juce::TextEditor &) override;
  void drawTextEditorOutline(juce::Graphics &, int width, int height, juce::TextEditor &) override;
  juce::Font getTextButtonFont(juce::TextButton &, int height) override;
  juce::Font getPopupMenuFont() override { return text(13); }

 private:
  juce::Typeface::Ptr light_, thin_;
  std::unique_ptr<juce::Drawable> logo_;
};

}  // namespace player
