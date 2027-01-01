// Every colour, letter and shape of the window (docs/DESIGN.md): what's where is not its business,
// so another theme is another one of these. Classic: thin lines, corners of 4.
#pragma once
#include <juce_gui_basics/juce_gui_basics.h>

namespace player {

class Theme : public juce::LookAndFeel_V4 {
 public:
  Theme();

  static constexpr juce::uint32 kBack = 0xff1e1e1b, kPanel = 0xff262622, kRaised = 0xff2f2f2b,
                                kLine = 0xff3d4145, kEdge = 0xff565a5c, kText = 0xfff0ede8,
                                kText2 = 0xff9da8b0, kText3 = 0xff868e94, kAccent = 0xff8b7d5e,
                                kHigh = 0xffb3a47e, kChosen = 0xff2c3d4f, kWell = 0xff141412,
                                kCap = 0xff30302b, kOk = 0xff7fa07a, kWarning = 0xffc9a24a,
                                kError = 0xffcf7466;

  // How long the window under the + takes to come and go, and the glass behind any, in seconds: they fade.
  static constexpr double kOpens = .12, kCloses = .10;
  // What's behind a window: how far it goes towards kBack, and how blurred it is, in pixels.
  static constexpr float kGlassFades = .55f, kGlassBlurs = 3;

  // How long a tile swells for, pointed out from its card, in seconds, and by how much of its size.
  static constexpr double kSwells = .4;
  static constexpr float kSwell = .16f;

  static constexpr double kViewSlides = .16;  // a view closing or opening, in seconds
  static constexpr float kGrid = .55f;        // of kLine, behind their curves
  static constexpr float kStillArt = .26f;    // how strong the art is where both are closed

  static constexpr float kFaderThumb = 10;  // a fader's, along its way

  // Letters, by their size in pixels.
  juce::Font title(float size, bool light = true) const;  // Fahkwang
  juce::Font text(float size, bool bold = false) const;
  juce::Font figures(float size) const;

  // `words` on the line `y`, cut with "..." when they're wider than `width`.
  void write(juce::Graphics &g, const juce::String &words, const juce::Font &font,
             juce::uint32 colour, float x, float y, float width,
             juce::Justification side = juce::Justification::left) const;
  // Between two lines of text and its box: `write` centred at `x`.
  void centred(juce::Graphics &g, const juce::String &words, const juce::Font &font,
               juce::uint32 colour, float x, float y, float width) const;

  void panel(juce::Graphics &g, juce::Rectangle<float> area, juce::uint32 edge = kLine) const;
  void window(juce::Graphics &g, juce::Rectangle<float> area) const;  // over everything else
  void card(juce::Graphics &g, juce::Rectangle<float> area, bool over) const;  // a box to pick
  void sheet(juce::Graphics &g, juce::Rectangle<float> area) const;  // what opens over the rest
  // One that hangs from its button: that, with a band along its top and its name there, `in` from the left.
  static constexpr int kBand = 44;
  void hung(juce::Graphics &g, juce::Rectangle<float> area, const juce::String &name, float in) const;
  void capitals(juce::Graphics &g, const juce::String &words, float size, float x, float y, float width) const;
  void dashed(juce::Graphics &g, juce::Rectangle<float> area, juce::uint32 colour) const;
  void wire(juce::Graphics &g, const juce::Path &path) const;
  // A block's tile: full when it's on, an outline when it isn't.
  // `framed`: a built-in block's, smaller in a frame of its colour.
  void tile(juce::Graphics &g, juce::Rectangle<float> area, juce::Colour colour, bool on, bool framed = false) const;
  void chosen(juce::Graphics &g, juce::Rectangle<float> area) const;  // behind the open block's
  void star(juce::Graphics &g, juce::Rectangle<float> area, bool on) const;
  void mute(juce::Graphics &g, juce::Point<float> centre, bool on, bool over) const;  // its button, lamp and word
  // How loud, lying down, or upright in an area that is: to `full`, its highest a mark at `highest`; a line at `line`, amber with the mark that has passed it. All 0 to 1.
  void level(juce::Graphics &g, juce::Rectangle<float> area, float full, float highest, float line) const;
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
  void arc(juce::Graphics &g, juce::Point<float> centre, float radius, float cents, bool any, juce::uint32 colour) const;
  // Three rows of bars, finer and finer, `along` pixels from the middle; `trail`: what they leave
  // behind as they go, in pixels, to the right when it's over 0.
  void strobe(juce::Graphics &g, juce::Rectangle<float> area, double along, float trail, juce::uint32 colour) const;
  void power(juce::Graphics &g, juce::Point<float> centre, bool on, bool over) const;
  void lamp(juce::Graphics &g, juce::Point<float> centre, bool on) const;
  void footswitch(juce::Graphics &g, juce::Point<float> centre, float radius, bool over) const;
  // A switch's slot with its lever at one of `places`, from the top, or from the left when it lies down.
  void lever(juce::Graphics &g, juce::Rectangle<float> slot, int places, int at, bool lit) const;
  void divide(juce::Graphics &g, float x, float top, float bottom) const;  // two parts of a card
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
  juce::Font getTextButtonFont(juce::TextButton &, int height) override;
  juce::Font getPopupMenuFont() override { return text(13); }

 private:
  juce::Typeface::Ptr light_, thin_;
  std::unique_ptr<juce::Drawable> logo_;
};

}  // namespace player
