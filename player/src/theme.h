// Every colour, letter and shape of the window (docs/DESIGN.md): what's where is not its business,
// so another theme is another one of these. Classic: thin lines, round corners.
#pragma once
#include <vector>
#include <juce_gui_basics/juce_gui_basics.h>

#include <array>
#include <optional>

#include "art.h"

namespace player {

// The window's one light: a lamp, and parallel beams, each told by how far along `kAlong` its
// middle is.
struct Light {
  static constexpr juce::Point<float> kAlong{.81f, .586f};  // across the beams
  juce::Point<float> lamp;
  float reach = 0;  // from the lamp to where it's darkest
  std::vector<float> beams;
  Light from(juce::Point<float> corner) const {  // the same light, where that is 0, 0
    Light its = *this;
    its.lamp -= corner;
    for (float &beam : its.beams) beam -= corner.getDotProduct(kAlong);
    return its;
  }
};

class Theme : public juce::LookAndFeel_V4 {
 public:
  // Its colours, by what they're for. A part keeps the name and never the colour, which is whatever
  // the theme it's drawn in has for it.
  enum class Tone {
    kBack,
    kPanel,
    kRaised,
    kLine,
    kEdge,
    kText,
    kText2,
    kText3,
    kAccent,
    kHigh,
    kChosen,
    kWell,
    kCap,
    kOk,
    kWarning,
    kError
  };
  using enum Tone;
  static constexpr size_t kTones = 16;

  // What one theme has different from another, besides how it draws.
  struct Manner {
    std::array<juce::uint32, kTones> colours;  // by Tone
    // of boxes, of buttons and lists, of a switch's slot, and of a tile 52 wide
    float corner, small, slotCorner, tileCorner;
    // how long the window under the + takes to come and go, and the glass behind any, in seconds
    double opens, closes;
    double switches;  // a lever, or the lit part of a pill, going to its new place, in seconds
    double viewSlides;  // a view closing or opening, in seconds
    double grows;  // the EQ made larger, or smaller again, in seconds
    float stillArt;  // how strong the art is where both views are closed
    // the art by a pedal's name; `tallArt`: with one row of knobs
    float artTop = 8, artHigh = 76, tallArt = 76;
    float artEnds = 1;  // how far from the card's edge that art stops
    // how much higher the box in use stands, in pixels, the pedal's too; 0: a mark is all there is
    int rises = 0;
    float swells = 0;  // how much further out each side of it is, as if it came nearer
    // a pedal's card sliding out as the next slides in, and a box rising, in seconds; 0: at once
    double cards = 0, rising = 0;
    float casts = .55f;  // how dark the shadow is of a box that moves over others
    // what hangs from the top bar coming down from under it, and going back, in seconds; 0: it's
    // just there
    double drops = 0, lifts = 0;
    // the block in use and its tile are one shape, which the chain leaves to `ground`: how long it
    // takes from one to another; 0: they aren't
    double flows = 0;
    bool live = false;  // the chain's lines can move with the sound
    float tab = 1000;  // the mark round the chosen tile is at most so wide
  };
  static const Manner kClassic;

  explicit Theme(const Manner &manner = kClassic);
  const Manner manner;
  juce::Colour colour(Tone tone) const {
    return juce::Colour(manner.colours[static_cast<size_t>(tone)]);
  }
  // A type's own; `lit` false: of a block that isn't heard.
  virtual juce::Colour colour(art::Look look, bool lit = true) const {
    return lit ? art::colourOf(look) : colour(kText3);
  }

  // The theme of a box in this one: a block's, in its type's colour where boxes are painted, and
  // that of what stays grey. Themselves only where they differ from the window's. `used`: it's the
  // one in use.
  virtual Theme &painted(art::Look, bool /*lit*/, bool /*used*/) { return *this; }
  virtual Theme &grey(bool /*used*/) { return *this; }
  virtual Theme &windows() { return *this; }  // of what opens over the rest
  virtual const Theme &buttons() const { return *this; }  // what's written on a button goes by

  // What's behind a window: how far it goes towards kBack, and how blurred it is, in pixels.
  static constexpr float kGlassFades = .55f, kGlassBlurs = 3;

  // How long a tile swells for, pointed out from its card, in seconds, and by how much of its size.
  static constexpr double kSwells = .4;
  static constexpr float kSwell = .16f;

  // the corners of what the boxes stand in, where that's seen
  static constexpr float kHoleRound = 28;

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
  void write(juce::Graphics &g, const juce::String &words, const juce::Font &font, Tone tone,
             float x, float y, float width,
             juce::Justification side = juce::Justification::left) const {
    write(g, words, font, colour(tone), x, y, width, side);
  }
  // Between two lines of text and its box: `write` centred at `x`.
  void centred(juce::Graphics &g, const juce::String &words, const juce::Font &font, Tone tone,
               float x, float y, float width) const;

  virtual void panel(juce::Graphics &g, juce::Rectangle<float> area, Tone edge = kLine) const;
  // over everything else
  virtual void window(juce::Graphics &g, juce::Rectangle<float> area, Tone edge = kEdge) const;
  // a box to pick
  virtual void card(juce::Graphics &g, juce::Rectangle<float> area, bool over) const;
  // what opens over the rest
  virtual void sheet(juce::Graphics &g, juce::Rectangle<float> area) const;
  // One that hangs from its button: that, with a band along its top and its name there, `in` from
  // the left.
  static constexpr int kBand = 44;
  virtual void hung(juce::Graphics &g, juce::Rectangle<float> area, const juce::String &name,
                    float in) const;
  void capitals(juce::Graphics &g, const juce::String &words, float size, float x, float y,
                float width) const;
  // one to pick; chosen, a ring stands 5 further out
  void picture(juce::Graphics &g, juce::Rectangle<float> area, const juce::Image &of, bool chosen,
               bool over) const;
  // behind buttons of which one is chosen, each so high: one long pill, `lit` the chosen one's
  // part; empty: none is; `still`: it has nothing to do with the open block
  virtual void several(juce::Graphics &g, juce::Rectangle<float> area, float each,
                       juce::Rectangle<float> lit, bool still = false) const;
  // What the boxes stand in, `hole` of the window, and under each, by its own theme, the sides that
  // are seen of it.
  struct Scene {
    juce::Rectangle<float> all, hole;
    juce::Rectangle<float> rest{};  // what both views leave free, closed, and how far they are
    float restMuch = 1;
    // of the block in use: round its tile, and its box; empty: none is
    juce::Rectangle<float> tab{}, box{};
    art::Look look = art::Look::other;  // of the one the views follow
    bool lit = true;  // it's heard
    // On the way here from another: how far, 0 to 1, and how it was.
    float way = 1;
    // the block in use and its box, drawn then; empty: none was
    std::vector<juce::Point<float>> from{};
    art::Look oldLook = art::Look::other;
    bool oldLit = true;
    float oldMuch = 1;  // how much of the old one's art was seen
    struct Box {
      juce::Rectangle<float> area;
      float used;  // 0 to 1
      bool comes;  // into use, or stays in it
    };
    std::vector<Box> boxes{};  // those drawn without their own ground meanwhile
    struct Pane {
      juce::Rectangle<float> area;
      float much;  // of it that's seen
    };
    std::vector<Pane> panes{};  // the other boxes, which aren't the one in use
    bool waves = false;  // the box in use has the art by its name
    // its shape is another at every step, but for `way`: it's made larger, or its tile is moved
    bool reshapes = false;
    // while its box goes from one of these to the other, or back; else empty
    juce::Rectangle<float> narrow{}, wide{};
    // the block in use has just been switched: its colour reaches down to here, whatever `lit` says
    std::optional<float> line{};
    float full = 1;  // and that's how much of it there is, 0 to 1
  };
  static float ripple(float x, float line);  // a colour's edge as it runs in or out, near `line`
  static juce::Path filled(juce::Rectangle<float> area, float line);  // what's above it
  static constexpr float kRipple = 7;  // how far it is from `line` at most
  // `ground` draws the boxes too, and what's behind one is seen through it
  virtual bool clear() const { return false; }
  // The shape of the block in use and its box as it is now, as points: where the next one sets out
  // from.
  virtual std::vector<juce::Point<float>> outline(const Scene &) const { return {}; }
  static float eased(double t);  // slow, fast, slow
  // one picture over another: the new one's part, and the old one's
  static float comes(double t) { return eased((t - .35) / .65); }
  static float goes(double t) { return 1 - eased(t / .6); }
  virtual void ground(juce::Graphics &, const Scene &) const {}
  // The window that's open under its button and what joins them, one shape, so much of the way from
  // the button; empty: nothing does.
  virtual juce::Path hanging(juce::Rectangle<float> /*button*/, juce::Rectangle<float> /*window*/,
                             float /*way*/) const {
    return {};
  }
  // how far round the button that shape goes, where there is one (`Manner::flows`)
  static constexpr int kAside = 4;
  virtual void hangs(juce::Graphics &g, juce::Rectangle<float> button,
                     juce::Rectangle<float> window, float way = 1) const;
  virtual juce::Colour windowColour() const { return colour(kPanel); }
  // how much of what's in it is seen by then
  static float body(double way) { return eased((way - .45) / .55); }
  virtual void sides(juce::Graphics &, juce::Rectangle<float> /*face*/, float /*raised*/) const {}
  static constexpr int kShade = 72;  // how far that of `cast` reaches
  // its shadow on what a box moves over, `much` from 0 to 1
  void cast(juce::Graphics &g, juce::Rectangle<float> face, float much) const;
  // The box in use, so much of it: a little larger, from its middle.
  juce::AffineTransform swollen(juce::Rectangle<float> face, float much) const;
  // A box's finish, over its plain colour: its use, and the light on it.
  struct Wear {
    juce::uint64 mark = 0;  // its own, always the same
    Light light{};  // the window's, from here
    juce::Point<float> foot{};  // its footswitch, with more of it round that; 0, 0: none
    juce::Rectangle<float> clear{};  // no marks there
  };
  // What falls here of the window's light. In a `well`, if it's given.
  virtual void beam(juce::Graphics &, const Light &, juce::Rectangle<float> /*well*/ = {}) const {}
  virtual void worn(juce::Graphics &, juce::Rectangle<float> /*face*/, const Wear &) const {}
  // Under what stands on a box: a knob, its dial reaching so far from its centre, or a footswitch.
  virtual void shadow(juce::Graphics &, juce::Point<float> /*centre*/, float /*reach*/,
                      bool /*dial*/) const {}
  // a box is one colour, and nothing on it has a shadow
  virtual bool plain() const { return true; }
  // over a box further down, 0 to 1
  virtual void shade(juce::Graphics &, juce::Rectangle<float> /*face*/, float /*much*/) const {}
  // over what goes in under a box: `area` is what it covers, from its left side
  virtual void under(juce::Graphics &, juce::Rectangle<float> /*area*/) const {}
  // a box's line in its edge, over what's drawn in it
  virtual void inner(juce::Graphics &, juce::Rectangle<float> /*area*/) const {}
  // a box's to pick, which is so wide
  virtual void cardIcon(juce::Graphics &g, juce::Rectangle<float> area, art::Look look,
                        float wide) const;
  // a box's title, or its foot, from the rest
  virtual void split(juce::Graphics &g, juce::Rectangle<float> area) const { rule(g, area); }
  // a line between two parts, lying or upright
  void rule(juce::Graphics &g, juce::Rectangle<float> area) const;
  // behind the chain, edge to edge
  virtual void band(juce::Graphics &g, juce::Rectangle<float> area) const;
  // behind the line along the bottom
  virtual void foot(juce::Graphics &g, juce::Rectangle<float> area) const;
  // of a list, chosen or under the mouse
  void row(juce::Graphics &g, juce::Rectangle<float> area, bool chosen) const;
  void dashed(juce::Graphics &g, juce::Rectangle<float> area, Tone tone) const;
  void wire(juce::Graphics &g, const juce::Path &path) const;
  struct Live {
    float loud = 0;  // the sound there, 0 to 1
    float clock = 0;  // in seconds, slower the quieter it is; from 0 to two pi and round again
    float open = 1;  // 0: a noise gate has shut it off, and the line is flat
  };
  // The chain's, one from each block to the next.
  struct Wire {
    juce::Path path;
    float from = 0, to = 0, y = 0;  // where it's straight; else `to` is `from`
    art::Look after = art::Look::other;  // the last block that's heard before it
    bool guitar = true;  // there's none
    std::optional<Live> live;  // it moves with the sound
  };
  virtual void wires(juce::Graphics &g, const std::vector<Wire> &all) const;
  // where that art begins, from its card's left; and how strong it is of a block that isn't heard
  static constexpr float kArtFrom = 330, kUnheard = .45f;
  // by a pedal's name, to its card's right edge
  virtual void engraving(juce::Graphics &g, juce::Rectangle<float> area, art::Look look,
                         juce::Colour colour) const {
    art::engrave(g, area, look, colour);
  }
  // A block's tile: full when it's on, an outline when it isn't.
  // `framed`: a built-in block's, smaller in a frame of its colour.
  void tile(juce::Graphics &g, juce::Rectangle<float> area, juce::Colour colour, bool on,
            bool framed = false) const;
  // behind the open block's; `its`: the block's colour
  virtual void chosen(juce::Graphics &g, juce::Rectangle<float> area, juce::Colour its = {}) const;
  // the chain's first
  void guitar(juce::Graphics &g, juce::Point<float> centre, float swelling, bool clips,
              bool over) const;
  // round the block a file would take the place of
  void aimed(juce::Graphics &g, juce::Rectangle<float> area) const;
  void star(juce::Graphics &g, juce::Rectangle<float> area, bool on) const;
  // its button, lamp and word
  virtual void mute(juce::Graphics &g, juce::Point<float> centre, bool on, bool over,
                    float down = 0) const;
  // How loud, lying down, or upright in an area that is: to `full`, its highest a mark at
  // `highest`; a line at `line`, amber with the mark that has passed it. All 0 to 1; no line: over
  // that.
  virtual void level(juce::Graphics &g, juce::Rectangle<float> area, float full, float highest,
                     float line, Tone tone = kOk) const;
  // how much of the time there is, 0 to 1
  void load(juce::Graphics &g, juce::Rectangle<float> area, float now, float worst,
            Tone tone) const;
  // A view's curve, by its height at even steps across `area`; `main`: the one to look at. They're
  // drawn 15 times a second.
  void trace(juce::Graphics &g, juce::Rectangle<float> area, const std::vector<float> &heights,
             juce::Colour colour, bool main) const;
  // under it
  void fill(juce::Graphics &g, juce::Rectangle<float> area, const std::vector<float> &heights,
            juce::Colour colour) const;
  // lines so far in, and so far down
  void grid(juce::Graphics &g, juce::Rectangle<float> area, const std::vector<float> &upright,
            const std::vector<float> &level) const;
  // a curve that isn't heard now
  void dotted(juce::Graphics &g, juce::Rectangle<float> area, const std::vector<float> &heights,
              juce::Colour colour) const;
  // of an EQ's curve, to drag
  void point(juce::Graphics &g, juce::Point<float> centre, juce::Colour colour, bool chosen) const;
  virtual void well(juce::Graphics &g, juce::Rectangle<float> area) const;  // behind that curve
  // The tuner's: what's behind the note, `in` tune or not.
  void tuned(juce::Graphics &g, juce::Rectangle<float> area, bool in) const;
  // An arc of 50 cents each way round `centre`, its needle at `cents`; none: `any` is false.
  void arc(juce::Graphics &g, juce::Point<float> centre, float radius, float cents, bool any,
           Tone tone) const;
  // Three rows of bars, finer and finer, `along` pixels from the middle; `trail`: what they leave
  // behind as they go, in pixels, to the right when it's over 0.
  void strobe(juce::Graphics &g, juce::Rectangle<float> area, double along, float trail,
              Tone tone) const;
  void power(juce::Graphics &g, juce::Point<float> centre, bool on, bool over) const;
  // `its`: its light, where that's a block's
  virtual void lamp(juce::Graphics &g, juce::Point<float> centre, bool on,
                    std::optional<juce::Colour> its = {}) const;
  // a footswitch and its lamp over it
  virtual void stomp(juce::Graphics &g, juce::Point<float> centre, float radius, bool lit,
                     bool over, float down) const;
  // `down`: how far it's pressed, 0 to 1
  virtual void footswitch(juce::Graphics &g, juce::Point<float> centre, float radius, bool over,
                          float down = 0) const;
  // A switch's slot with its lever at one of `places`, from the top, or from the left when it lies
  // down.
  virtual void lever(juce::Graphics &g, juce::Rectangle<float> slot, int places, float at,
                     bool lit) const;
  // A rotary switch's knob at `angle`, with a dot at each of `places`, in radians; `at`: which it's
  // in.
  virtual void stepped(juce::Graphics &g, juce::Point<float> centre,
                       const std::vector<float> &places, size_t at, float angle, bool lit) const;
  // which of two is open, 0 to 1
  virtual void pages(juce::Graphics &g, juce::Rectangle<float> area, float at, bool over,
                     bool focused) const;
  // Their numbers, each dark only as far as `lit`, what slides, is under it.
  void pageNumbers(juce::Graphics &g, juce::Rectangle<float> area, juce::Rectangle<float> lit,
                   Tone off) const;
  // a box to tick
  void tick(juce::Graphics &g, juce::Rectangle<float> area, bool on, bool over) const;
  void dots(juce::Graphics &g, juce::Point<float> centre, bool over) const;  // a menu's three
  // that a list does: a triangle down from there
  void opens(juce::Graphics &g, juce::Point<float> at, Tone tone) const;
  // how far a button held down has come, 0 to 1
  void held(juce::Graphics &g, juce::Rectangle<float> area, float way) const;
  void logo(juce::Graphics &g, juce::Rectangle<float> area) const;
  // `corner`: not a button's
  virtual void focus(juce::Graphics &g, juce::Rectangle<float> area, float corner = -1) const;

  void drawScrollbar(juce::Graphics &, juce::ScrollBar &, int x, int y, int width, int height,
                     bool upright, int start, int size, bool over, bool down) override;
  void drawRotarySlider(juce::Graphics &, int x, int y, int width, int height, float place,
                        float start, float end, juce::Slider &) override;
  void drawLinearSlider(juce::Graphics &, int x, int y, int width, int height, float place,
                        float low, float high, juce::Slider::SliderStyle, juce::Slider &) override;
  int getSliderThumbRadius(juce::Slider &) override { return juce::roundToInt(kFaderThumb / 2); }
  void drawButtonBackground(juce::Graphics &, juce::Button &, const juce::Colour &, bool over,
                            bool down) override;
  void drawButtonText(juce::Graphics &, juce::TextButton &, bool over, bool down) override;
  void fillTextEditorBackground(juce::Graphics &, int width, int height,
                                juce::TextEditor &) override;
  void drawTextEditorOutline(juce::Graphics &, int width, int height, juce::TextEditor &) override;
  juce::Font getTextButtonFont(juce::TextButton &, int height) override;
  juce::Font getPopupMenuFont() override { return text(13); }

 private:
  juce::Typeface::Ptr light_, thin_;
  std::unique_ptr<juce::Drawable> logo_;
};

}  // namespace player
