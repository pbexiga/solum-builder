#include "art.h"

#include <algorithm>
#include <cmath>
#include <functional>

namespace player::art {
namespace {

struct Style {
  const char *word;
  juce::uint32 colour;
};
constexpr juce::uint32 kGrey = 0xffb0b8bd;
constexpr Style kStyles[] = {{"Overdrive", 0xffa9ae78},
                             {"Distortion", 0xffd39a6c},
                             {"Fuzz", 0xffa78dc6},
                             {"Boost", 0xffd3c294},
                             {"Compressor", 0xffcb8078},
                             {"Modulation", 0xff93a3ce},
                             {"Delay", 0xff8db3d1},
                             {"Octave", 0xffac8468},
                             {"EQ", 0xff93b8ae},
                             {"Preamp", 0xffc8ab8c},
                             {"Filter", 0xff78afb4},
                             {"Amp", kGrey},
                             {"Cab", kGrey},
                             {"Pedal", kGrey},
                             {"Pedal", kGrey},
                             {"Built in", 0xff8fb887},
                             {"Built in", kGrey},
                             {"Built in", 0xffc793b0}};
constexpr int kTypes = static_cast<int>(Look::amp);

double turn(double x) { return std::sin(2 * juce::MathConstants<double>::pi * x); }
double bump(double u, double at, double width) { return std::exp(-std::pow((u - at) / width, 2)); }

// Line k (0 to 1) of the engraving, u (0 to 1) along it. Turning k up is turning the pedal up, so
// the lines pile up where the pedal acts.
double wave(Look look, double u, double k) {
  switch (look) {
    case Look::overdrive:
      return .92 * std::tanh((.25 + 4.2 * std::pow(k, 1.5)) * turn(2.5 * u));
    case Look::distortion: {
      const double top = .56 + .36 * k;
      return std::clamp((.4 + 7 * std::pow(k, 1.3)) * turn(2.5 * u), -top, top);
    }
    case Look::fuzz: {
      const double x = std::fmod(4 * u, 1), top = .3 + .65 * k;
      return (x < .36 ? top * (1 - .45 * x / .36) : -top * (.55 - .3 * (x - .36) / .64)) +
             .02 * turn(36 * u + k * 2.3);
    }
    case Look::boost:
      return k * (.1 + .9 * std::pow(u, 1.5)) * turn(5 * u);
    case Look::compressor:
      return turn(9 * u) * (.4 + .6 * std::exp(-5 * u));
    case Look::modulation:
      return .85 * turn(2 * u + .67 * (k - .5) * turn(u + .25));
    case Look::delay: {
      const int echo = std::min(4, static_cast<int>(5 * u));
      const double x = 5 * u - echo;
      return .95 * k * std::pow(.64, echo) * turn(4 * x) * bump(x, .42, .2);
    }
    case Look::reverb:
      return .95 * k * std::min(1.0, u / .05) * std::exp(-1.9 * u) *
             turn(5.5 * u + .35 * k * u * turn(2 * u));
    case Look::octave: {
      const double much = std::pow(k, .55);
      return .9 * ((1 - much) * turn(2 * u) + much * (2 * std::abs(turn(2 * u)) - 1));
    }
    case Look::eq:  // five bands: where one's up the lines part, where it's down they meet
      return (2 * k - 1) *
             (.62 * bump(u, .1, .06) - .66 * bump(u, .29, .065) + .5 * bump(u, .49, .075) -
              .5 * bump(u, .7, .06) + .66 * bump(u, .88, .065));
    case Look::preamp: {
      const double s = turn(3 * u);
      return s > 0 ? .95 * k * s : .36 * std::tanh(7 * k * s) + .1 * k * s;
    }
    case Look::filter: {
      const double at = .16 + .66 * std::pow(k, .8);
      return -.78 + 1.3 * bump(u, at, .045) + (u < at ? .32 : .32 * std::exp(-9 * (u - at)));
    }
    case Look::gate: {  // notes that ring, each cut to silence
      const double x = std::fmod(3 * u, 1);
      const double rings =
          x > .72 ? 0 : std::min({1.0, x / .04, (.72 - x) / .1}) * (.45 + .55 * std::exp(-2.2 * x));
      return (2 * k - 1) * (.02 + rings) * (.75 + .25 * turn(25 * u));
    }
    case Look::amp:
    case Look::cab:
    case Look::other:
    case Look::pedal:
    case Look::builtIn:
    default:
      return .7 * k * turn(1.5 * u);
  }
}

// How the lines of an engraving stand: over how much of the height, how tall, and which `k`.
struct Sheet {
  double spread = .5, tall = .27, k = 0;
};
Sheet sheet(Look look, double k, double much) {
  switch (look) {
    case Look::overdrive:
      return {.46, .29 * (.3 + .7 * much), much};
    case Look::distortion:
      return {.42, .30 * (.25 + .75 * much), much};
    case Look::fuzz:
      return {.44, .27 * (.15 + .85 * much), much};
    case Look::boost:
    case Look::reverb:
    case Look::delay:
      return {.40, .38, much};
    case Look::compressor:
      return {.30, .36 * (.3 + .7 * much), 1};
    case Look::modulation:
      return {.42, .27 * (.35 + .65 * much), k};
    case Look::octave:
      return {.5, .27 * (.3 + .7 * much), .15 + .85 * much};
    case Look::eq:
      return {.4, .36, k};
    case Look::filter:
      return {.44, .2, k};
    case Look::gate:
      return {0, .42, k};
    case Look::preamp:
    case Look::amp:
    case Look::cab:
    case Look::other:
    case Look::pedal:
    case Look::builtIn:
    default:
      return {.5, .27, much};
  }
}

juce::Path drawn(const std::function<double(double)> &shape, double x, double y, double width,
                 double tall, int points) {
  juce::Path out;
  for (int i = 0; i <= points; i++) {
    const double u = static_cast<double>(i) / points;
    const auto at = juce::Point<double>(x + width * u, y - tall * shape(u)).toFloat();
    if (i == 0)
      out.startNewSubPath(at);
    else
      out.lineTo(at);
  }
  return out;
}

// The icon's lines, in 48 by 48.
juce::Path glyph(Look look) {
  const auto line = [](const std::function<double(double)> &shape) {
    return drawn(shape, 7, 24, 34, 13, 120);
  };
  const auto written = [](const char *path) { return juce::Drawable::parseSVGPath(path); };
  switch (look) {
    case Look::overdrive:
      return line([](double u) { return .85 * std::tanh(2.2 * turn(1.5 * u)); });
    case Look::distortion:
      return line([](double u) { return std::clamp(5 * turn(1.5 * u), -.8, .8); });
    case Look::fuzz:
      return written("M7 24V12l7 5V35l6-4V11l6 6V36l6-5V12l5 4v20l4-3");
    case Look::boost:
      return line([](double u) { return (.12 + .88 * std::pow(u, 1.3)) * turn(3 * u); });
    case Look::compressor:
      return written("M9 9h30M9 39h30M12 23.5v1M18 17v14M24 15v18M30 15v18M36 15v18");
    case Look::modulation: {
      juce::Path both = line([](double u) { return .8 * turn(1.5 * u); });
      both.addPath(line([](double u) { return .8 * turn(1.5 * u + .28); }));
      return both;
    }
    case Look::delay:
      return written("M10 11v26M19 16v16M28 20v8M37 23v2");
    case Look::octave:
      return line([](double u) { return 1.7 * std::abs(turn(1.5 * u)) - .85; });
    case Look::eq:
      return written("M14 10v28M24 10v28M34 10v28");  // its handles: icon()
    case Look::preamp:
      return line(
          [](double u) { return turn(2 * u) > 0 ? turn(2 * u) : std::max(-.3, 3 * turn(2 * u)); });
    case Look::filter:
      return line([](double u) {
        return -.6 + (u < .6 ? .35 : .35 * std::exp(-14 * (u - .6))) + 1.25 * bump(u, .6, .07);
      });
    case Look::amp:
      return written("M9 17h30v20H9zM9 24h30M19 17v-5h10v5");
    case Look::cab: {
      juce::Path rings;
      rings.addEllipse(10, 10, 28, 28);
      rings.addEllipse(19, 19, 10, 10);
      return rings;
    }
    // vaults
    case Look::reverb:
      return written("M8 38V24a16 16 0 0 1 32 0v14M17.5 38V25a6.5 6.5 0 0 1 13 0v13");
    case Look::gate:
      return written("M9 17v14M15.5 10v28M22 14.5v19M28.5 24H40");
    case Look::builtIn: {
      juce::Path four;
      for (const float x : {8.0f, 25.5f})
        for (const float y : {8.0f, 25.5f}) four.addRoundedRectangle(x, y, 14.5f, 14.5f, 2.5f);
      return four;
    }
    case Look::pedal: {
      juce::Path box;
      box.addRoundedRectangle(11, 5, 26, 38, 3.5f);
      box.addEllipse(14.6f, 10.1f, 6.8f, 6.8f);
      box.addEllipse(26.6f, 10.1f, 6.8f, 6.8f);
      box.addEllipse(19, 28.5f, 10, 10);
      return box;
    }
    case Look::other:
    default:
      return line([](double u) { return .6 * turn(u); });
  }
}

}  // namespace

Look lookOf(const Entry &entry) {
  return entry.kind == Kind::pedal ? lookOf(entry.types) : lookOf(entry.kind);
}

Look lookOf(Kind kind) {
  switch (kind) {
    case Kind::amp:
      return Look::amp;
    case Kind::cab:
      return Look::cab;
    case Kind::eq:
      return Look::eq;
    case Kind::gate:
      return Look::gate;
    case Kind::delay:
      return Look::delay;
    case Kind::reverb:
      return Look::reverb;
    case Kind::pedal:
    default:
      return Look::other;
  }
}

Look lookOf(const juce::StringArray &types) {
  for (int k = 0; k < kTypes; k++)
    if (types[0].equalsIgnoreCase(kStyles[k].word)) return static_cast<Look>(k);
  return Look::other;
}

juce::Colour colourOf(Look look) { return juce::Colour(kStyles[static_cast<int>(look)].colour); }

juce::String wordOf(const Entry &entry) {
  // a delay and an EQ have their pedals' look
  if (builtIn(entry.kind)) return kStyles[static_cast<int>(Look::builtIn)].word;
  return entry.kind == Kind::pedal ? wordOf(entry.types)
                                   : juce::String(kStyles[static_cast<int>(lookOf(entry))].word);
}

juce::String wordOf(const juce::StringArray &types) {
  const Look look = lookOf(types);
  if (look != Look::other || types.isEmpty()) return kStyles[static_cast<int>(look)].word;
  return types[0].substring(0, 1).toUpperCase() + types[0].substring(1);
}

static void lay(juce::Graphics &g, juce::Rectangle<float> area, Look look, juce::Colour colour,
                int more, float fades) {
  // fewer where the shape is busy enough
  const int lines =
      look == Look::compressor || look == Look::delay || look == Look::filter || look == Look::gate
          ? 12
      : look == Look::fuzz   ? 13
      : look == Look::reverb ? 14
      : look == Look::eq     ? 16
                             : 20 + more;
  const bool fine = look == Look::fuzz || look == Look::compressor || look == Look::delay ||
                    look == Look::gate || look == Look::reverb;
  const juce::Rectangle<double> in = area.toDouble();
  for (int i = 0; i < lines; i++) {
    const double k = static_cast<double>(i) / (lines - 1);
    const double much = std::sin(juce::MathConstants<double>::pi * (i + .6) / (lines + .2));
    const Sheet how = sheet(look, k, much);
    const double y = in.getY() + in.getHeight() * (.5 + how.spread * (k - .5) * 1.35);
    const juce::Colour its = colour.withMultipliedAlpha(static_cast<float>(.35 + .6 * much));
    if (fades > 0)
      g.setGradientFill({its.withAlpha(0.0f), area.getX(), 0, its, area.getX() + fades, 0, false});
    else
      g.setColour(its);
    g.strokePath(drawn([&](double u) { return wave(look, u, how.k); }, in.getX(), y, in.getWidth(),
                       in.getHeight() * how.tall, fine ? 420 : 200),
                 juce::PathStrokeType(1, juce::PathStrokeType::curved));
  }
}

void engrave(juce::Graphics &g, juce::Rectangle<float> area, Look look, juce::Colour colour,
             float fades) {
  lay(g, area, look, colour, 0, fades);
}

void behind(juce::Graphics &g, juce::Rectangle<float> area, Look look, juce::Colour colour) {
  constexpr int kRings = 34, kLines = 26;
  const double wide = area.getWidth(), high = area.getHeight();
  if (look == Look::cab) {
    const juce::Point<float> cone = area.getRelativePoint(.62f, .5f);
    for (int i = 1; i <= kRings; i++) {
      const float k = static_cast<float>(i) / kRings,
                  r = .67f * area.getWidth() * std::pow(k, 1.15f);
      g.setColour(colour.withMultipliedAlpha(.95f - .6f * k));
      g.drawEllipse(juce::Rectangle<float>(2 * r, 2 * r).withCentre(cone), 1);
    }
    return;
  }
  if (look != Look::amp) return lay(g, area, look, colour, 6, 0);
  for (int i = 0; i < kLines; i++) {
    const double k = 2.0 * i / (kLines - 1) - 1;
    g.setColour(colour.withMultipliedAlpha(static_cast<float>(.95 - .55 * std::abs(k))));
    g.strokePath(drawn(
                     [k](double u) {
                       const double swell = .1 + .9 * std::pow(u, 1.5);
                       return -(k * .4 * (.18 + .82 * std::pow(u, 1.2)) +
                                .3 * (1 - .75 * std::abs(k)) * swell *
                                    std::tanh((.8 + 1.8 * u) * turn(3 * u + .1 * k)));
                     },
                     area.getX(), area.getY() + high / 2, wide, .95 * high, 240),
                 juce::PathStrokeType(1, juce::PathStrokeType::curved));
  }
}

void icon(juce::Graphics &g, juce::Rectangle<float> area, Look look, const juce::FillType &colour,
          float line) {
  const auto draw = [&](const juce::Path &path, float wide) {
    g.strokePath(path, {wide, juce::PathStrokeType::curved, juce::PathStrokeType::rounded},
                 juce::AffineTransform::scale(area.getWidth() / 48, area.getHeight() / 48)
                     .translated(area.getPosition()));
  };
  g.setFillType(colour);
  draw(glyph(look), line);
  if (look == Look::eq) draw(juce::Drawable::parseSVGPath("M10 18h8M20 30h8M30 15h8"), 1.6f * line);
}

float note(juce::Graphics *g, juce::Point<float> foot, const juce::String &name,
           juce::Colour colour) {
  constexpr float kHead = 5.6f, kHigh = 12;
  const bool eighth = name.contains("1/8");
  const bool dotted = name.startsWith("Dotted"), triplet = name.contains("triplet");
  const float side = eighth ? 4 : 0,
              wide = kHead + std::max(side, dotted ? 3.6f : 0) + (triplet ? 5.5f : 0);
  if (g == nullptr) return wide;
  const juce::Point<float> head = foot.translated(kHead / 2, -2.2f);
  const float stem = foot.x + kHead - .6f, top = foot.y - kHigh;
  juce::Path all;
  all.addEllipse(juce::Rectangle<float>(kHead, 4).withCentre(head));
  all.applyTransform(juce::AffineTransform::rotation(-.35f, head.x, head.y));
  if (dotted) all.addEllipse(foot.x + kHead + 1.4f, foot.y - 3.4f, 2.2f, 2.2f);
  g->setColour(colour);
  g->fillPath(all);
  juce::Path lines;
  lines.startNewSubPath(stem, head.y - .8f);
  lines.lineTo(stem, top);
  if (eighth) {
    lines.startNewSubPath(stem, top);
    lines.quadraticTo(stem + .4f, top + 2.4f, stem + 3.6f, top + 4.6f);
  }
  g->strokePath(lines, juce::PathStrokeType(1.1f));
  if (triplet) {
    g->setFont(juce::Font(juce::FontOptions(9)));
    g->drawText("3", juce::Rectangle<float>(foot.x + kHead + side, top - 1.5f, 6, 9),
                juce::Justification::centred, false);
  }
  return wide;
}

juce::FillType anyType(juce::Rectangle<float> area) {
  constexpr Look kSome[] = {Look::compressor, Look::fuzz,  Look::distortion,
                            Look::overdrive,  Look::boost, Look::modulation};
  juce::ColourGradient down(colourOf(kSome[0]), area.getTopLeft(), colourOf(kSome[5]),
                            area.getBottomLeft(), false);
  for (int k = 1; k < 5; k++) down.addColour(k / 5.0, colourOf(kSome[k]));
  return down;
}

}  // namespace player::art
