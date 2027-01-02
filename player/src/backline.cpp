#include "backline.h"

#include <algorithm>
#include <cmath>
#include <tuple>

namespace player {
namespace {

using Area = juce::Rectangle<float>;
const juce::Colour kInk(0xff1e1e1b), kBone(0xfff0ede8), kSteel(0xffd9ddde), kDull(0xff868e94),
    kFace(0xff33332e);
const juce::Colour kFrame(0xff2b2b27), kVoid(0xff050504), kSheet(0xff383832);
const juce::Colour kRed(0xffcf3f2e), kOut(0xff4a2a24), kLit(0xffff4a30);  // a lamp, on and off
constexpr float kDeep = 9, kWall = 7;  // how far a box's sides go, and the opening's
constexpr float kWellRound = 6;
constexpr float kOnPaint = 1.7f;  // the light there

// clang-format off
const Theme::Manner kWindow{
    {0xff1e1e1b, 0xff2a2a26, 0xff30302b, 0xff3d4145,
     0xff565a5c, 0xfff0ede8, 0xff9da8b0, 0xff868e94,
     0xff8b7d5e, 0xffb3a47e, 0xff2c3d4f, 0xff11110f,
     0xff33332e, 0xff7fa07a, 0xffc9a24a, 0xffcf7466},
    18, 9, 5, 9, .30, .22, .17, .16, .36, .38f, 13, 70, 110, 8, 2, 5, .50, .26, .95f, .38, .28};
// clang-format on

juce::Colour mix(juce::Colour a, juce::Colour b, float much) { return a.interpolatedWith(b, much); }

Theme::Manner with(juce::Colour ground, bool paint) {
  Theme::Manner its = kWindow;
  const auto set = [&its](Theme::Tone tone, juce::Colour colour) {
    its.colours[static_cast<size_t>(tone)] = colour.getARGB();
  };
  set(Theme::kPanel, ground);
  if (!paint) return its;
  const juce::Colour red(0xff6e1c12);
  for (const auto &[tone, colour] : std::initializer_list<std::pair<Theme::Tone, juce::Colour>>{
           {Theme::kRaised, mix(ground, kBone, .2f)},
           {Theme::kLine, mix(ground, kInk, .42f)},
           {Theme::kEdge, mix(ground, kInk, .6f)},
           {Theme::kText, kInk},
           {Theme::kText2, juce::Colour(0xff2f2f29)},
           {Theme::kText3, mix(kInk, ground, .18f)},
           {Theme::kAccent, kInk},
           {Theme::kHigh, kInk},
           {Theme::kWell, kInk},
           {Theme::kOk, kInk},
           {Theme::kWarning, red},
           {Theme::kError, red}})
    set(tone, colour);
  return its;
}

// `of`, and all it passes over on its way to the right and down by `far`.
juce::Path swept(Area of, float corner, float far) {
  juce::Path path;
  path.addRoundedRectangle(of, corner);
  path.addRoundedRectangle(of.translated(far, far), corner);
  const float in = corner * (1 - std::sqrt(.5f));
  const juce::Point<float> right = of.getTopRight().translated(-in, in),
                           left = of.getBottomLeft().translated(in, -in), way(far, far);
  path.addQuadrilateral(right.x, right.y, right.x + way.x, right.y + way.y, left.x + way.x,
                        left.y + way.y, left.x, left.y);
  return path;
}

// A side's colour that becomes the next side's round the corner between them.
juce::ColourGradient turning(juce::Colour a, juce::Point<float> from, juce::Colour b,
                             juce::Point<float> to) {
  juce::ColourGradient out(a, from, b, to, false);
  out.addColour(.15, a);
  out.addColour(.85, b);
  return out;
}

Area disc(juce::Point<float> centre, float radius) {
  return Area(2 * radius, 2 * radius).withCentre(centre);
}

// The light comes from the top left. Something round, so far out, in that light: `tones` from its
// lit side to its dark one.
juce::ColourGradient across(juce::Point<float> centre, float radius,
                            std::initializer_list<std::pair<double, int>> tones) {
  const juce::Point<float> way(.707f * radius, .707f * radius);
  const auto grey = [](int v) {
    return juce::Colour::fromRGB(static_cast<juce::uint8>(v), static_cast<juce::uint8>(v),
                                 static_cast<juce::uint8>(std::max(0, v - 2)));
  };
  juce::ColourGradient out(grey(tones.begin()->second), centre - way,
                           grey((tones.end() - 1)->second), centre + way, false);
  for (const auto &[at, v] : tones)
    if (at > 0 && at < 1) out.addColour(at, grey(v));
  return out;
}

void round(juce::Graphics &g, juce::Point<float> centre, float radius, const juce::FillType &fill) {
  g.setFillType(fill);
  g.fillEllipse(disc(centre, radius));
}
void round(juce::Graphics &g, juce::Point<float> centre, float radius, juce::uint32 colour) {
  round(g, centre, radius, juce::FillType(juce::Colour(colour)));
}

// From `colour` in the middle, all of it until `full` of the way out, to nothing at `radius`.
void soft(juce::Graphics &g, juce::Point<float> centre, float radius, juce::Colour colour,
          double full = 0) {
  juce::ColourGradient its(colour, centre, colour.withAlpha(0.0f), centre.translated(radius, 0),
                           true);
  if (full > 0) its.addColour(full, colour);
  its.addColour(full + .45 * (1 - full), colour.withMultipliedAlpha(.42f));
  round(g, centre, radius, juce::FillType(its));
}

// a knob's own radius, its marks reaching so far
float dialOf(float reach) { return reach - std::clamp(.19f * reach, 5.0f, 8.5f); }

// A moulded knob: a ribbed skirt, the slope up from it, and a dished top, with its pointer.
void knob(juce::Graphics &g, juce::Point<float> centre, float radius, float angle,
          juce::Colour pointer, bool over) {
  round(g, centre, radius, 0xff11110f);
  round(g, centre, radius * .985f,
        juce::FillType(across(centre, radius, {{0, 78}, {.28, 50}, {.6, 24}, {1, 13}})));
  const int ribs = radius > 30 ? 48 : radius > 20 ? 36 : 28;
  juce::Path dark, light;
  for (int k = 0; k < ribs; k++) {
    const float at = angle + juce::MathConstants<float>::twoPi * static_cast<float>(k) /
                                 static_cast<float>(ribs),
                next = at + 2.0f / static_cast<float>(ribs);
    for (auto &[path, where] :
         std::initializer_list<std::pair<juce::Path &, float>>{{dark, at}, {light, next}}) {
      path.startNewSubPath(centre.getPointOnCircumference(radius * .87f, where));
      path.lineTo(centre.getPointOnCircumference(radius * .955f, where));
    }
  }
  g.setColour(juce::Colours::black);
  g.strokePath(dark, juce::PathStrokeType(std::max(.7f, radius * .028f)));
  const juce::Point<float> way(.707f * radius, .707f * radius);
  g.setGradientFill({juce::Colours::white.withAlpha(.27f), centre - way,
                     juce::Colours::white.withAlpha(.04f), centre + way, false});
  g.strokePath(light, juce::PathStrokeType(std::max(.5f, radius * .018f)));
  round(g, centre, radius * .84f, 0xff090908);
  round(g, centre, radius * .825f,
        juce::FillType(across(centre, radius * .825f, {{0, 132}, {.2, 84}, {.5, 38}, {1, 24}})));
  const float top = radius * .745f;
  juce::ColourGradient dish(
      juce::Colour(0xff45453e), centre.translated(.18f * radius, .24f * radius),
      juce::Colour(0xff232320), centre.translated(-.67f * radius, -.61f * radius), true);
  dish.addColour(.55, juce::Colour(0xff34342f));
  round(g, centre, top, juce::FillType(dish));
  if (over) {
    g.setColour(juce::Colour(0xffb3a47e));
    g.drawEllipse(disc(centre, top), 1.2f);
  }
  juce::Path line;
  line.startNewSubPath(centre.getPointOnCircumference(radius * .36f, angle));
  line.lineTo(centre.getPointOnCircumference(radius * .94f, angle));
  const float wide = std::max(2.0f, radius * .075f);
  g.setColour(juce::Colours::black);
  g.strokePath(line, {wide + .6f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded},
               juce::AffineTransform::translation(.5f, .6f));
  g.setColour(pointer);
  g.strokePath(line, {wide, juce::PathStrokeType::curved, juce::PathStrokeType::rounded});
}

const std::initializer_list<std::pair<double, int>> kSteelTones{{0, 232},   {.22, 205}, {.45, 148},
                                                                {.62, 110}, {.8, 168},  {1, 112}};

// A lamp in its steel ring. Lit, a little of it falls on what's round it.
void bulb(juce::Graphics &g, juce::Point<float> centre, float radius, bool on,
          juce::Colour its = kLit) {
  const auto glows = [&](juce::uint32 red, juce::Colour other) {
    return its == kLit ? juce::Colour(red) : other;
  };
  const auto dark = [&](juce::uint32 red, float bright) {
    return glows(red, its.withMultipliedSaturation(.7f).withMultipliedBrightness(bright));
  };
  if (on) soft(g, centre, 2.5f * radius, its.withAlpha(.4f));
  round(g, centre, radius + 1.6f, juce::FillType(across(centre, radius + 1.6f, kSteelTones)));
  round(g, centre, radius + .2f, dark(0xff3a0d08, .22f));
  juce::ColourGradient glass(on ? glows(0xffffb3a2, its.brighter(2.5f)) : dark(0xff7d4a41, .5f),
                             centre.translated(-.3f * radius, -.35f * radius),
                             on ? glows(0xff8d2317, its.darker(.35f)) : dark(0xff2c1411, .18f),
                             centre.translated(.75f * radius, .75f * radius), true);
  glass.addColour(.4, on ? glows(0xffe0503c, its) : dark(0xff4a2a24, .3f));
  round(g, centre, radius - .3f, juce::FillType(glass));
  g.setColour(juce::Colours::white.withAlpha(on ? .8f : .28f));
  g.fillEllipse(Area(.62f * radius, .38f * radius)
                    .withCentre(centre.translated(-.3f * radius, -.4f * radius)));
}

// Chance that's the same each time for the same `of`, and for each `which` its own, whatever came
// before.
struct Chance {
  Chance(juce::uint64 of, juce::uint64 which) : state(of ^ (which * 0xd6e8feb86659fd93u)) {
    (*this)();
  }
  float operator()() {
    juce::uint64 z = (state += 0x9e3779b97f4a7c15u);
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9u;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebu;
    return static_cast<float>((z ^ (z >> 31)) >> 40) / static_cast<float>(1 << 24);
  }
  float operator()(float from, float to) { return from + (to - from) * (*this)(); }
  juce::uint64 state;
};

// The fine grain of paint: dark specks on nothing, to lay side by side.
const juce::Image &grain() {
  static const juce::Image its = [] {
    juce::Image out(juce::Image::ARGB, 256, 256, true, juce::SoftwareImageType());
    juce::Image::BitmapData to(out, juce::Image::BitmapData::writeOnly);
    Chance chance(7, 7);
    for (int y = 0; y < 256; y++)
      for (int x = 0; x < 256; x++)
        to.setPixelColour(x, y, juce::Colours::black.withAlpha(std::pow(chance(), 3.0f)));
    return out;
  }();
  return its;
}

}  // namespace

Backline::Backline() : Theme(kWindow), window_(nullptr), paint_(false) {}

Backline::Backline(const Manner &its, Backline &window, bool paint)
    : Theme(its), window_(&window), paint_(paint) {
  if (!paint) return;  // what's typed is on a dark ground all the same
  for (const int id : std::initializer_list<int>{juce::TextEditor::textColourId,
                                                 juce::Label::textWhenEditingColourId,
                                                 juce::CaretComponent::caretColourId})
    setColour(id, kBone);
}

juce::Colour Backline::colour(art::Look look, bool lit) const {
  if (paint_) return kInk;
  if (!lit) return colour(kText3);
  return look == art::Look::amp   ? juce::Colour(0xffb79c6b)
         : look == art::Look::cab ? juce::Colour(0xff93a0a9)
                                  : art::colourOf(look);
}

Theme &Backline::painted(art::Look look, bool lit, bool used) {
  if (window_ != nullptr) return window_->painted(look, lit, used);
  if (look == art::Look::eq) return grey(used);  // its screen is what's in colour
  const juce::Colour its = look == art::Look::pedal ? juce::Colour(0xffd8d2c4) : colour(look),
                     paint = lit ? its : mix(its, kSheet, .42f);
  auto &made = made_[paint.getARGB()];
  if (made == nullptr) made.reset(new Backline(with(paint, true), *this, true));
  return *made;
}

Theme &Backline::grey(bool used) {
  if (window_ != nullptr) return window_->grey(used);
  auto &made = made_[kSheet.getARGB()];
  if (made == nullptr) made.reset(new Backline(with(kSheet, false), *this, false));
  return *made;
}

// ---- the boxes and what they stand in ----

void Backline::ground(juce::Graphics &g, const Scene &its) const {
  const Area all = its.all, hole = its.hole;
  constexpr float round = kHoleRound;
  g.setColour(kFrame);
  g.fillRect(all);
  // of its inner walls the left one shows and the top one
  g.setGradientFill(turning(juce::Colour(0xff1b1b18), hole.getTopLeft().translated(0, round),
                            juce::Colour(0xff121210), hole.getTopLeft().translated(round, 0)));
  g.fillRoundedRectangle(hole, round);
  {
    juce::Path edge;
    edge.addRoundedRectangle(hole, round);
    const juce::Graphics::ScopedSaveState whole(g);
    g.reduceClipRegion(edge);
    g.setColour(kVoid);
    g.fillRoundedRectangle(hole.translated(kWall, kWall), round);
  }
  g.setColour(colour(kEdge));
  g.drawRoundedRectangle(hole, round, 1);
  rule(g, all.withHeight(1));
}

// Folded steel: it bends over at the edge, where it catches the light, and darkens on its way down
// until it's nearly lost in the dark. Drawn from its foot up, each step over the one before.
void Backline::sides(juce::Graphics &g, Area face, float raised) const {
  // grey steel would be lost in the dark
  const juce::Colour its = mix(colour(kPanel), juce::Colours::white,
                               paint_               ? 0
                               : window_ != nullptr ? .3f
                                                    : .12f);
  const float corner = cornerOf(face), far = kDeep + raised;
  const juce::Path all = swept(face.reduced(.5f), corner, far);
  g.setColour(mix(its, juce::Colours::black, .92f));
  g.fillPath(all);
  constexpr float kStep = .75f;
  for (float down = far; down > 0; down -= kStep) {
    const float way = down / far, bend = std::max(0.0f, 1 - down / 2.2f);
    const auto side = [&](float top, float foot) {
      const juce::Colour plain =
          mix(its, juce::Colours::black, top + (foot - top) * std::sqrt(way));
      return mix(plain, its, .5f * bend);
    };
    const Area at = face.reduced(.6f).translated(down, down);
    g.setGradientFill(turning(side(.52f, .92f), at.getBottomRight().translated(0, -corner),
                              side(.38f, .88f), at.getBottomRight().translated(-corner, 0)));
    g.drawRoundedRectangle(at, corner, 1.3f);
  }
}

void Backline::panel(juce::Graphics &g, Area area, Tone edge) const {
  const float corner = cornerOf(area);
  g.setColour(colour(kPanel));
  g.fillRoundedRectangle(area, corner);
  if (window_ != nullptr) inner(g, area);
  {  // the bend all round: lit at the top and the left, dark where it turns away
    const float strong = window_ == nullptr ? .5f : 1;
    juce::ColourGradient bend(juce::Colours::white.withAlpha((paint_ ? .62f : .34f) * strong),
                              area.getTopLeft(), juce::Colours::black.withAlpha(.42f * strong),
                              area.getBottomRight(), false);
    bend.addColour(.42, juce::Colours::white.withAlpha((paint_ ? .3f : .14f) * strong));
    bend.addColour(.6, juce::Colours::black.withAlpha(.14f * strong));
    for (const auto &[in, wide, much] : std::initializer_list<std::tuple<float, float, float>>{
             {.7f, 1.4f, 1.0f}, {1.9f, 1.2f, .5f}, {3.0f, 1.2f, .2f}}) {
      juce::ColourGradient its = bend;
      its.multiplyOpacity(much);
      g.setGradientFill(its);
      g.drawRoundedRectangle(area.reduced(in), corner - in, wide);
    }
  }
  if (edge == kLine) return;
  g.setColour((window_ != nullptr ? *window_ : *this).colour(edge));
  g.drawRoundedRectangle(area.reduced(1.1f), corner - 1.1f, 2.2f);
}

// Near the lamp it's light and far from it dark, and over that lie the beams, so wide that they
// melt into each other.
void Backline::beam(juce::Graphics &g, const Light &light, Area well) const {
  if (light.beams.empty()) return;
  const float much = paint_ ? kOnPaint : 1;
  const auto fill = [&](const juce::ColourGradient &its) {
    g.setGradientFill(its);
    if (well.isEmpty())
      g.fillRect(g.getClipBounds());
    else
      g.fillRoundedRectangle(well, kWellRound);
  };
  juce::ColourGradient lamp(juce::Colours::white.withAlpha(.08f * much), light.lamp,
                            juce::Colours::black.withAlpha(.16f),
                            light.lamp.translated(light.reach, 0), true);
  lamp.addColour(.3, juce::Colours::white.withAlpha(.035f * much));
  lamp.addColour(.55, juce::Colours::transparentWhite);
  lamp.addColour(.551, juce::Colours::transparentBlack);
  fill(lamp);

  constexpr float kWide = 240;  // from a beam's middle to where there's nothing of it
  const auto [first, last] = std::minmax_element(light.beams.begin(), light.beams.end());
  const float from = *first - kWide, to = *last + kWide;
  const auto bright = [&](float at) {
    float all = 0;
    for (const float beam : light.beams) {
      const float near = std::max(0.0f, 1 - std::abs(at - beam) / kWide);
      all += near * near * (3 - 2 * near);
    }
    return juce::Colours::white.withAlpha(.095f * much * all);
  };
  juce::ColourGradient beams(bright(from), Light::kAlong * from, bright(to), Light::kAlong * to,
                             false);
  constexpr int kSteps = 60;
  for (int k = 1; k < kSteps; k++) {
    const float way = static_cast<float>(k) / kSteps;
    beams.addColour(way, bright(from + (to - from) * way));
  }
  fill(beams);
}

// Where a box gets it: its corners and edges, where the paint is gone to the metal, and round the
// switch a foot goes for. Each mark has a chance of its own, so that none changes as the box grows.
void Backline::worn(juce::Graphics &g, Area face, const Wear &wear) const {
  const auto &[mark, light, foot, clear] = wear;
  const float corner = cornerOf(face),
              size = std::sqrt(face.getWidth() * face.getHeight() / (708 * 360.0f));
  Chance all(mark, 0);
  const float much = all(1, 1.7f), low = all();  // `low`: how much of it is on the lower corners
  const Area clip = g.getClipBounds().toFloat();
  const juce::Graphics::ScopedSaveState whole(g);
  juce::Path round;
  round.addRoundedRectangle(face, corner);
  if (!face.reduced(corner).contains(clip)) g.reduceClipRegion(round);
  beam(g, light);
  {
    const juce::Graphics::ScopedSaveState fine(g);
    g.addTransform(juce::AffineTransform::scale(.5f));
    g.setTiledImageFill(grain(), 0, 0, paint_ ? .085f : .12f);
    g.fillRect(face * 2.0f);
  }
  if (clear.contains(clip)) return;

  const auto scratch = [&](Chance &its, juce::Point<float> from, float angle, float length,
                           float strong, float wide) {
    const juce::Point<float> to = from.getPointOnCircumference(length, angle),
                             by = (to - from) * its(-.06f, .06f);
    const float bend = its(0, 1);
    const Area room = Area(from, to).expanded(3);
    if (!room.intersects(clip) || room.intersects(clear)) return;
    juce::Path line;
    line.startNewSubPath(from);
    line.quadraticTo(from + (to - from) * (.3f + .4f * bend) + juce::Point<float>(-by.y, by.x), to);
    g.setColour(juce::Colours::black.withAlpha(.8f * strong));
    g.strokePath(line, juce::PathStrokeType(wide), juce::AffineTransform::translation(-.4f, -.5f));
    g.setColour(juce::Colours::white.withAlpha(strong));
    g.strokePath(line, juce::PathStrokeType(wide));
  };
  const auto many = [&](float count) { return juce::roundToInt(count * much * size); };
  for (int k = 0; k < many(15); k++) {
    Chance its(mark, 1000 + static_cast<juce::uint64>(k));
    const juce::Point<float> from(face.getX() + its() * face.getWidth(),
                                  face.getY() + its() * face.getHeight());
    const float angle = its(.5f, 1.7f), length = its(10, 62);
    scratch(its, from, angle, length, its(.12f, .3f), .55f);
  }
  // over the footswitch and beside it, not on its words
  for (int k = 0; !foot.isOrigin() && k < juce::roundToInt(26 * much); k++) {
    Chance its(mark, 2000 + static_cast<juce::uint64>(k));
    const juce::Point<float> from =
        foot.getPointOnCircumference(its(32, 56) * (face.getHeight() > 200 ? 1 : .85f), its(-2, 2));
    const float angle = its(.95f, 1.7f), length = its(4, 17);
    scratch(its, from, angle, length, its(.12f, .33f), .6f);
  }

  const juce::Colour metal = paint_ ? juce::Colour(0xff3a3a36) : juce::Colour(0xff767a7a),
                     bright = paint_ ? juce::Colour(0xff8b8d8b) : juce::Colour(0xffa9adad);
  const auto chip = [&](Chance &its, juce::Point<float> at, float wide, float high, float angle) {
    const Area room = Area(1, 1).withCentre(at).expanded(1.3f * wide + 2);
    if (!room.intersects(clip) || Area(1, 1).withCentre(at).expanded(wide).intersects(clear))
      return;
    juce::Path blob;
    for (int k = 0; k < 11; k++) {
      const float t = juce::MathConstants<float>::twoPi * static_cast<float>(k) / 11,
                  far = its(.55f, 1.15f);
      const juce::Point<float> to(wide * far * std::cos(t), high * far * std::sin(t));
      if (k == 0)
        blob.startNewSubPath(to);
      else
        blob.lineTo(to);
    }
    blob.closeSubPath();
    blob.applyTransform(juce::AffineTransform::rotation(angle).translated(at));
    // the paint's own edge, lit where it faces the light
    g.setColour(juce::Colours::white.withAlpha(.45f));
    g.fillPath(blob, juce::AffineTransform::translation(.7f, .8f));
    g.setColour(metal);
    g.fillPath(blob);
    g.setColour(bright.withAlpha(.55f));
    g.fillPath(blob, juce::AffineTransform::scale(.5f, .5f, at.x, at.y));
  };
  const float pi = juce::MathConstants<float>::pi;
  for (int k = 0; k < many(27); k++) {
    Chance its(mark, 3000 + static_cast<juce::uint64>(k));
    const bool large = k < juce::roundToInt(3 * much);
    const float wide = large ? its(5, 12) * std::min(1.0f, .35f + .65f * size) : its(1, 4),
                high = wide * its(.3f, .5f), which = its(), along = its(.06f, .94f),
                off = its(-.3f, .3f) + its(-.3f, .3f);
    juce::Point<float> at;
    float angle;  // the way the edge faces, from the top
    if (k % 5 < 3) {
      const bool under = which < .45f + .4f * low, right = its() < .55f;
      angle = (under ? right ? .75f : 1.25f : right ? .25f : 1.75f) * pi + off;
      at = juce::Point<float>(right ? face.getRight() - corner : face.getX() + corner,
                              under ? face.getBottom() - corner : face.getY() + corner)
               .getPointOnCircumference(corner - .35f * high, angle);
    } else {
      const int side = static_cast<int>(which * 4);
      angle = static_cast<float>(side) * pi / 2;
      const float x = face.getX() + along * face.getWidth(),
                  y = face.getY() + along * face.getHeight(), in = .35f * high;
      at = side == 0   ? juce::Point<float>(x, face.getY() + in)
           : side == 1 ? juce::Point<float>(face.getRight() - in, y)
           : side == 2 ? juce::Point<float>(x, face.getBottom() - in)
                       : juce::Point<float>(face.getX() + in, y);
    }
    chip(its, at, wide, high, angle);
  }
  for (int k = 0; k < many(5); k++) {  // small ones near the edges, off what's written
    Chance its(mark, 4000 + static_cast<juce::uint64>(k));
    const float x = its(.03f, .97f), y = its() < .5f ? its(.015f, .05f) : its(.95f, .985f);
    chip(its, face.getRelativePoint(x, y), its(.9f, 2.1f), its(.6f, 1.3f), 0);
  }
}

void Backline::shadow(juce::Graphics &g, juce::Point<float> centre, float reach, bool dial) const {
  const float radius = dial ? dialOf(reach) : reach;
  soft(g, centre.translated(.26f * radius, .32f * radius), 1.3f * radius,
       juce::Colours::black.withAlpha(.3f), .45);
  soft(g, centre.translated(.09f * radius, .11f * radius), 1.13f * radius,
       juce::Colours::black.withAlpha(.55f), .82);
}

void Backline::shade(juce::Graphics &g, Area face, float much) const {
  if (much <= 0) return;
  g.setColour(kVoid.withAlpha(much));
  g.fillRoundedRectangle(face, cornerOf(face));
}

void Backline::under(juce::Graphics &g, Area area) const {
  g.setGradientFill({kVoid.withAlpha(0.0f), area.getX(), 0, kVoid, area.getX() + 39, 0, false});
  g.fillRect(area);
}

void Backline::inner(juce::Graphics &g, Area area) const {
  constexpr float in = 7;
  g.setColour(!paint_      ? juce::Colour(0xff6a6e6e).withAlpha(window_ != nullptr ? 1.0f : .5f)
              : tall(area) ? kInk
                           : kInk.withAlpha(.4f));
  g.drawRoundedRectangle(area.reduced(in), cornerOf(area) - in + 1, 1.3f);
}

void Backline::card(juce::Graphics &g, Area area, bool over) const {
  g.setColour(colour(kPanel));
  g.fillRoundedRectangle(area, 14);
  g.setColour(paint_ ? kInk.withAlpha(.55f) : juce::Colour(0xff6a6e6e));
  g.drawRoundedRectangle(area.reduced(5), 9, 1.2f);
  g.setColour(kBone);
  if (over) g.drawRoundedRectangle(area.reduced(1.1f), 13, 2.2f);
}

void Backline::cardIcon(juce::Graphics &g, Area area, art::Look look, float wide) const {
  art::icon(g, area, look, paint_ ? kInk : colour(look), 1.8f);
  if (look != art::Look::pedal) return;
  using art::Look;  // for a pedal of any type: their colours side by side
  constexpr Look of[] = {Look::compressor, Look::fuzz,  Look::distortion,
                         Look::overdrive,  Look::boost, Look::modulation};
  const float each = (wide - 11) / static_cast<float>(std::size(of));
  for (size_t k = 0; k < std::size(of); k++) {
    g.setColour(art::colourOf(of[k]));
    g.fillRect(Area(5.5f + each * static_cast<float>(k), area.getBottom() + 4, each + .5f, 5));
  }
}

void Backline::band(juce::Graphics &g, Area area) const {
  g.setColour(kFrame);
  g.fillRect(area);
  rule(g, area.withHeight(1));
}

void Backline::well(juce::Graphics &g, Area area) const {
  g.setColour(colour(kBack));
  g.fillRoundedRectangle(area, kWellRound);
}

void Backline::chosen(juce::Graphics &g, Area area, juce::Colour its) const {
  g.setColour(colour(kChosen));
  g.fillRoundedRectangle(area, manner.small);
  g.setColour(its.isTransparent() ? colour(kText2) : its);
  g.drawRoundedRectangle(area.reduced(.8f), manner.small, 1.6f);
}

void Backline::several(juce::Graphics &g, Area area, float each, Area lit, bool) const {
  const float corner = std::min(manner.small, each / 2);
  slot(g, area, corner);
  if (!lit.isEmpty()) key(g, lit.reduced(1.5f), true, false, false);
}

void Backline::slot(juce::Graphics &g, Area area, float corner) const {
  const Area in = area.reduced(.6f);
  g.setColour(juce::Colours::white.withAlpha(paint_ ? .4f : .2f));  // its lower lip, in the light
  g.fillRoundedRectangle(in.translated(.6f, .6f), corner);
  g.setColour(juce::Colour(0xff0a0a09));
  g.fillRoundedRectangle(in, corner);
  juce::ColourGradient floor(juce::Colour(0xff0c0c0b), in.getTopLeft(), juce::Colour(0xff20201d),
                             in.getTopLeft().translated(std::min(6.0f, .4f * in.getWidth()),
                                                        std::min(7.0f, .4f * in.getHeight())),
                             false);
  g.setGradientFill(floor);
  g.fillRoundedRectangle(in.reduced(.8f), std::max(1.0f, corner - .8f));
}

void Backline::key(juce::Graphics &g, Area area, bool on, bool over, bool down) const {
  const float corner = std::min(manner.small, area.getHeight() / 2);
  g.setColour(juce::Colour(0xff0b0b0a));  // the side under it
  g.fillRoundedRectangle(area, corner);
  const Area top = down ? area.withTrimmedTop(1.2f).reduced(.5f, 0)
                        : area.withTrimmedBottom(1.6f).reduced(.5f, 0);
  const auto its = [&](juce::uint32 dark, juce::uint32 blue) {
    return juce::Colour(on ? blue : dark).brighter(over ? .12f : 0);
  };
  if (!down) {
    g.setColour(its(0xff5c5c54, 0xff577189));
    g.fillRoundedRectangle(top, corner);
  }
  juce::ColourGradient face(its(0xff35352f, 0xff3b5166), 0, top.getY(), its(0xff20201d, 0xff263747),
                            0, top.getBottom(), false);
  face.addColour(.16, its(0xff2c2c28, 0xff324659));
  g.setGradientFill(face);
  g.fillRoundedRectangle(down ? top : top.withTrimmedTop(.9f), corner);
}

// ---- what a hand turns and presses ----

// A row of small lights behind dark glass, set into the box: each comes on little by little.
void Backline::level(juce::Graphics &g, Area area, float full, float highest, float line,
                     Tone tone) const {
  const Theme &its = buttons();
  const bool up = area.getHeight() > area.getWidth(), past = highest > line;
  const Area frame = area.expanded(1.5f);
  slot(g, frame, 2.5f);
  const float length = up ? area.getHeight() : area.getWidth();
  const int count = juce::roundToInt(length / 3);
  const float each = length / static_cast<float>(count);
  const auto light = [&](int k) {
    const float from = static_cast<float>(k) * each + .4f, far = each - .8f;
    return up ? Area(area.getX(), area.getBottom() - from - far, area.getWidth(), far)
              : Area(area.getX() + from, area.getY(), far, area.getHeight());
  };
  const juce::Colour amber = its.colour(kWarning).brighter(.25f),
                     on = tone == kOk ? juce::Colour(0xff9ad58a) : its.colour(tone).brighter(.15f);
  juce::RectangleList<float> lit[2], dark[2];
  const float lights = full * static_cast<float>(count);
  for (int k = 0; k < count; k++) {
    const size_t over = (static_cast<float>(k) + .5f) / static_cast<float>(count) > line ? 1 : 0;
    (static_cast<float>(k) + 1 <= lights ? lit : dark)[over].addWithoutMerging(light(k));
  }
  for (const size_t over : {size_t(0), size_t(1)}) {
    const juce::Colour colour = over == 1 ? amber : on;
    g.setColour(colour.withAlpha(.13f));
    g.fillRectList(dark[over]);
    if (lit[over].isEmpty()) continue;
    g.setColour(colour.withAlpha(.16f));  // what falls on the glass round them
    g.fillRect(lit[over].getBounds().expanded(1.2f));
    juce::ColourGradient glow(colour.darker(.35f), area.getTopLeft(), colour.darker(.45f),
                              up ? area.getTopRight() : area.getBottomLeft(), false);
    glow.addColour(.45, colour.brighter(.35f));
    g.setGradientFill(glow);
    g.fillRectList(lit[over]);
  }
  const int last = static_cast<int>(lights);
  if (last < count) {
    g.setColour(on.withAlpha(.87f * (lights - static_cast<float>(last))));
    g.fillRect(light(last));
  }
  if (highest > 0) {
    g.setColour(past ? amber : kBone);
    g.fillRect(light(std::min(count - 1, static_cast<int>(highest * static_cast<float>(count)))));
  }
  g.setColour(juce::Colours::white.withAlpha(.1f));  // the glass
  g.fillRect(up ? frame.withWidth(.35f * frame.getWidth()).reduced(.8f)
                : frame.withHeight(.4f * frame.getHeight()).reduced(.8f));
  if (line > 1) return;
  g.setColour(paint_ ? kInk : its.colour(past ? kWarning : kText2));
  const float at = line * length;
  for (const float side : {-1.0f, 1.0f})
    g.fillRect(up ? Area(1.6f, 1.6f)
                        .withCentre({area.getCentreX() + side * (area.getWidth() / 2 + 2.3f),
                                     area.getBottom() - at})
                  : Area(1.6f, 1.6f)
                        .withCentre({area.getX() + at,
                                     area.getCentreY() + side * (area.getHeight() / 2 + 2.3f)}));
}

// brighter than the paint it's on
void Backline::lamp(juce::Graphics &g, juce::Point<float> centre, bool on,
                    std::optional<juce::Colour> its) const {
  bulb(g, centre, 4.6f, on, its ? its->withMultipliedSaturation(1.5f).brighter(.5f) : kLit);
}

void Backline::footswitch(juce::Graphics &g, juce::Point<float> centre, float radius, bool over,
                          float down) const {
  round(g, centre, radius, 0xff2c2e31);
  round(g, centre, radius * .985f, juce::FillType(across(centre, radius, kSteelTones)));
  round(g, centre, radius * .9f,
        juce::FillType(
            across(centre, radius * .9f, {{0, 128}, {.35, 172}, {.6, 216}, {.8, 176}, {1, 222}})));
  round(g, centre, radius * .775f, 0xff24262a);
  round(g, centre, radius * .75f,
        juce::FillType(across(centre, radius * .75f, {{0, 44}, {.6, 74}, {1, 146}})));
  round(g, centre, radius * .7f, 0xff0d0d0c);
  const float cap = radius * .665f * (1 - .1f * down);
  juce::ColourGradient satin(juce::Colour(0xfffdfcf9), centre.translated(-.24f * cap, -.34f * cap),
                             juce::Colour(0xff9c9991), centre.translated(.82f * cap, .76f * cap),
                             true);
  satin.addColour(.3, juce::Colour(over ? 0xfff6f4f0 : 0xffe6e3dd));
  satin.addColour(.7, juce::Colour(over ? 0xffd2cec6 : 0xffb9b5ad));
  satin.addColour(.9, juce::Colour(0xff87847d));
  round(g, centre, cap, juce::FillType(satin));
  soft(g, centre.translated(-.3f * cap, -.38f * cap), .34f * cap,
       juce::Colours::white.withAlpha(.85f));
  if (over) {
    g.setColour(juce::Colours::white.withAlpha(.55f));
    g.drawEllipse(disc(centre, radius * .94f), radius * .07f);
  }
}

void Backline::mute(juce::Graphics &g, juce::Point<float> centre, bool on, bool over,
                    float down) const {
  bulb(g, centre.translated(0, -19), 3.2f, on);
  footswitch(g, centre, 11.5f, over, down);
  centred(g, on ? "Muted" : "Mute", text(12, on), on ? kError : kText2, centre.x, centre.y + 31,
          60);
}

void Backline::tab(juce::Graphics &g, Area area, float corner, bool lit) const {
  const auto its = [lit](juce::uint32 on, juce::uint32 off) {
    return juce::Colour(lit ? on : off);
  };
  g.setColour(its(0xffa9a497, 0xff5a6166));
  g.fillRoundedRectangle(area, corner);
  g.setColour(its(0xfffffefa, 0xffa9b0b5));
  g.fillRoundedRectangle(area.withTrimmedRight(.8f).withTrimmedBottom(.9f), corner);
  g.setColour(its(0xffe9e5dd, 0xff858d93));
  g.fillRoundedRectangle(area.reduced(1).withTrimmedBottom(.3f), corner - .8f);
}

void Backline::lever(juce::Graphics &g, Area area, int places, float at, bool lit) const {
  slot(g, area, manner.slotCorner);
  const bool lies = area.getWidth() > area.getHeight();
  const Area way = area.reduced(3);
  const float step = (lies ? way.getWidth() : way.getHeight()) / static_cast<float>(places);
  const Area tab = lies ? way.withWidth(step).translated(step * at, 0)
                        : way.withHeight(step).translated(0, step * at);
  for (const float far : {2.4f, 1.2f}) {
    g.setColour(juce::Colours::black.withAlpha(.45f));
    g.fillRoundedRectangle(tab.translated(.5f * far, far).getIntersection(area.reduced(1)), 3);
  }
  this->tab(g, tab, 3, lit);
  const int ribs = std::max(tab.getWidth(), tab.getHeight()) > 15 ? 5 : 3;
  const float long_ = (lies ? tab.getHeight() : tab.getWidth()) - 5;
  for (int k = 0; k < ribs; k++) {
    const float off = 2.1f * (static_cast<float>(k) - static_cast<float>(ribs - 1) / 2);
    const Area line = Area(lies ? .8f : long_, lies ? long_ : .8f)
                          .withCentre(tab.getCentre().translated(lies ? off : 0, lies ? 0 : off));
    g.setColour(juce::Colours::black.withAlpha(.42f));
    g.fillRect(line);
    g.setColour(juce::Colours::white.withAlpha(lit ? .75f : .3f));
    g.fillRect(line.translated(lies ? .8f : 0, lies ? 0 : .8f));
  }
}

void Backline::stepped(juce::Graphics &g, juce::Point<float> centre,
                       const std::vector<float> &places, size_t at, float angle, bool lit) const {
  for (size_t k = 0; k < places.size(); k++) {
    g.setColour(colour(k == at ? kText : kText3).withAlpha(k == at ? 1.0f : .55f));
    g.fillEllipse(disc(centre.getPointOnCircumference(23, places[k]), k == at ? 2.5f : 1.8f));
  }
  knob(g, centre, 18, angle, kBone, lit);
}

void Backline::pages(juce::Graphics &g, Area area, float at, bool over, bool focused) const {
  if (paint_) return window_->pages(g, area, at, over, focused);
  const float round = area.getHeight() / 2, each = area.getWidth() / 2;
  slot(g, area, round);
  const Area lit = area.withWidth(each).translated(each * at, 0).reduced(2.5f);
  for (const float far : {2.4f, 1.2f}) {
    g.setColour(juce::Colours::black.withAlpha(.45f));
    g.fillRoundedRectangle(lit.translated(.5f * far, far).getIntersection(area.reduced(1)),
                           round - 2.5f);
  }
  tab(g, lit, round - 2.5f, true);
  pageNumbers(g, area, lit, over ? kText : kText2);
  if (focused) focus(g, area, round);
}

void Backline::drawRotarySlider(juce::Graphics &g, int x, int y, int width, int height, float place,
                                float start, float end, juce::Slider &slider) {
  const juce::Point<float> centre = juce::Rectangle<int>(x, y, width, height).toFloat().getCentre();
  const float all = static_cast<float>(juce::jmin(width, height)) / 2, radius = dialOf(all);
  juce::Path marks;
  for (int k = 0; k <= 10; k++) {
    const float angle = start + (end - start) * static_cast<float>(k) / 10;
    marks.startNewSubPath(centre.getPointOnCircumference(radius + .35f * (all - radius), angle));
    marks.lineTo(centre.getPointOnCircumference(all - (k % 5 == 0 ? .3f : 1.5f), angle));
  }
  const bool on = slider.isEnabled();
  g.setColour(colour(paint_ ? kText : kText2).withMultipliedAlpha(on ? 1.0f : .45f));
  g.strokePath(marks, juce::PathStrokeType(all > 30 ? 1.6f : 1.2f));
  knob(g, centre, radius, start + place * (end - start), on ? kBone : kDull,
       slider.isMouseOverOrDragging() || slider.hasKeyboardFocus(true));
}

// Upright, as the other's.
void Backline::drawLinearSlider(juce::Graphics &g, int x, int y, int width, int height, float place,
                                float, float, juce::Slider::SliderStyle, juce::Slider &slider) {
  const float middle = static_cast<float>(x) + static_cast<float>(width) / 2;
  const Area groove = juce::Rectangle<int>(x, y, width, height)
                          .toFloat()
                          .withSizeKeepingCentre(6, static_cast<float>(height) + 8);
  slot(g, groove, 3);
  const Area thumb = Area(21.5f, kFaderThumb).withCentre({middle, place});
  for (const float far : {4.0f, 2.6f, 1.3f}) {
    g.setColour(juce::Colours::black.withAlpha(.24f));
    g.fillRoundedRectangle(thumb.translated(.55f * far, far), 2.5f);
  }
  const bool over = slider.isMouseOverOrDragging() || slider.hasKeyboardFocus(true);
  const auto band = [&](float from, float to, juce::uint32 colour) {
    g.setColour(juce::Colour(colour).brighter(over ? .25f : 0));
    g.fillRect(thumb.reduced(.8f, 0)
                   .withTop(thumb.getY() + from * thumb.getHeight())
                   .withBottom(thumb.getY() + to * thumb.getHeight()));
  };
  g.setColour(juce::Colour(0xff8f8a7e));
  g.fillRoundedRectangle(thumb, 2.2f);
  g.setColour(juce::Colour(0xfffbf9f4));
  g.fillRoundedRectangle(thumb.withTrimmedBottom(.45f * thumb.getHeight()), 2.2f);
  band(.1f, .36f, 0xffdcd7cd);  // the slope down to its groove, the groove, and the slope up again
  band(.36f, .64f, 0xff5b574e);
  band(.43f, .56f, 0xff161613);
  band(.64f, .7f, 0xfff4f1ea);
  band(.7f, .91f, 0xffc6c0b4);
  g.setColour(kInk.withAlpha(.75f));
  g.drawRoundedRectangle(thumb, 2.2f, .7f);
}

void Backline::drawButtonBackground(juce::Graphics &g, juce::Button &button,
                                    const juce::Colour &its, bool over, bool down) {
  if (paint_) return window_->drawButtonBackground(g, button, its, over, down);
  if (button.getProperties()["quiet"] || button.getProperties()["one of several"])
    return Theme::drawButtonBackground(g, button, its, over, down);
  const Area area = button.getLocalBounds().toFloat();
  key(g, area, button.getToggleState(), over && button.isEnabled(), down);
  if (button.hasKeyboardFocus(true)) focus(g, area);
}

void Backline::drawButtonText(juce::Graphics &g, juce::TextButton &button, bool over, bool down) {
  if (paint_) return window_->drawButtonText(g, button, over, down);
  Theme::drawButtonText(g, button, over, down);
}

}  // namespace player
