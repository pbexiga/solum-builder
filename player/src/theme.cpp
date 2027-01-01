#include "theme.h"

#include <algorithm>

#include "LookData.h"

namespace player {
namespace {
constexpr float kCorner = 4;
juce::Colour colour(juce::uint32 which) { return juce::Colour(which); }
}  // namespace

Theme::Theme()
    : light_(juce::Typeface::createSystemTypefaceFor(LookData::FahkwangLight_ttf,
                                                     LookData::FahkwangLight_ttfSize)),
      thin_(juce::Typeface::createSystemTypefaceFor(LookData::FahkwangExtraLight_ttf,
                                                    LookData::FahkwangExtraLight_ttfSize)),
      logo_(juce::Drawable::createFromImageData(LookData::solumlogooutlined_svg,
                                                LookData::solumlogooutlined_svgSize)) {
  setColourScheme({colour(kBack), colour(kPanel), colour(kRaised), colour(kLine), colour(kText),
                   colour(kAccent), colour(kText), colour(kChosen), colour(kText)});
  setColour(juce::ResizableWindow::backgroundColourId, colour(kBack));
  setColour(juce::PopupMenu::backgroundColourId, colour(kRaised));
  setColour(juce::PopupMenu::textColourId, colour(kText));
  setColour(juce::PopupMenu::highlightedBackgroundColourId, colour(kChosen));
  setColour(juce::PopupMenu::highlightedTextColourId, colour(kText));
  setColour(juce::TooltipWindow::backgroundColourId, colour(kRaised));
  setColour(juce::TooltipWindow::textColourId, colour(kText));
  setColour(juce::TooltipWindow::outlineColourId, colour(kLine));
  setColour(juce::Label::textColourId, colour(kText));
  setColour(juce::TextEditor::backgroundColourId, colour(kBack));
  setColour(juce::TextEditor::focusedOutlineColourId, colour(kAccent));
}

// ---- letters ----

juce::Font Theme::title(float size, bool light) const {
  return juce::Font(juce::FontOptions(light ? thin_ : light_).withPointHeight(size));
}
juce::Font Theme::text(float size, bool bold) const {
  return juce::Font(juce::FontOptions(juce::Font::getDefaultSansSerifFontName(), size,
                                      bold ? juce::Font::bold : juce::Font::plain)
                        .withPointHeight(size));
}
juce::Font Theme::figures(float size) const {
  return juce::Font(juce::FontOptions(juce::Font::getDefaultMonospacedFontName(), size,
                                      juce::Font::plain)
                        .withPointHeight(size));
}

void Theme::write(juce::Graphics &g, const juce::String &words, const juce::Font &font,
                  juce::uint32 which, float x, float y, float width,
                  juce::Justification side) const {
  g.setColour(colour(which));
  g.setFont(font);
  g.drawText(words,
             juce::Rectangle<float>(x, y - font.getAscent(), width, font.getHeight()),
             side.getOnlyHorizontalFlags() | juce::Justification::top, true);
}
void Theme::centred(juce::Graphics &g, const juce::String &words, const juce::Font &font,
                    juce::uint32 which, float x, float y, float width) const {
  write(g, words, font, which, x - width / 2, y, width, juce::Justification::horizontallyCentred);
}

// ---- shapes ----

void Theme::panel(juce::Graphics &g, juce::Rectangle<float> area, juce::uint32 edge) const {
  g.setColour(colour(kPanel));
  g.fillRoundedRectangle(area, kCorner);
  g.setColour(colour(edge));
  g.drawRoundedRectangle(area.reduced(.5f), kCorner, edge == kLine ? 1.0f : 1.6f);
}

void Theme::card(juce::Graphics &g, juce::Rectangle<float> area, bool over) const {
  g.setColour(colour(over ? kRaised : kBack));
  g.fillRoundedRectangle(area, kCorner);
  g.setColour(colour(over ? kAccent : kLine));
  g.drawRoundedRectangle(area.reduced(over ? .8f : .5f), kCorner, over ? 1.6f : 1.0f);
}

void Theme::sheet(juce::Graphics &g, juce::Rectangle<float> area) const {
  g.setColour(colour(kPanel));
  g.fillRoundedRectangle(area, kCorner);
  g.setColour(colour(kEdge));
  g.drawRoundedRectangle(area.reduced(.5f), kCorner, 1);
}

void Theme::hung(juce::Graphics &g, juce::Rectangle<float> area, const juce::String &name, float in) const {
  sheet(g, area);
  const auto band = area.reduced(1).withHeight(kBand - 1);
  {
    const juce::Graphics::ScopedSaveState whole(g);
    g.reduceClipRegion(band.toNearestInt());
    g.setColour(colour(kRaised));
    g.fillRoundedRectangle(area.reduced(1), kCorner - 1);
  }
  g.setColour(colour(kLine));
  g.fillRect(band.withTop(band.getBottom()).withHeight(1));
  capitals(g, name, 15, area.getX() + in, area.getY() + 27, 260);
}

void Theme::capitals(juce::Graphics &g, const juce::String &words, float size, float x, float y, float width) const {
  write(g, words.toUpperCase(), title(size, false).withExtraKerningFactor(.08f), kText, x, y, width);
}

void Theme::window(juce::Graphics &g, juce::Rectangle<float> area) const {
  g.setColour(colour(kRaised));
  g.fillRoundedRectangle(area, kCorner);
  g.setColour(colour(kEdge));
  g.drawRoundedRectangle(area.reduced(.5f), kCorner, 1);
}

void Theme::star(juce::Graphics &g, juce::Rectangle<float> area, bool on) const {
  juce::Path star;
  star.addStar(area.getCentre().translated(0, .5f), 5, area.getWidth() * .21f, area.getWidth() / 2);
  g.setColour(colour(on ? kHigh : kText3));
  if (on) g.fillPath(star);
  else g.strokePath(star, juce::PathStrokeType(1));
}

void Theme::dashed(juce::Graphics &g, juce::Rectangle<float> area, juce::uint32 which) const {
  juce::Path box, dashes;
  box.addRoundedRectangle(area, kCorner - 1);
  const float each[] = {4, 4};
  juce::PathStrokeType(1).createDashedStroke(dashes, box, each, 2);
  g.setColour(colour(which));
  g.fillPath(dashes);
}

void Theme::wire(juce::Graphics &g, const juce::Path &path) const {
  g.setColour(colour(kText2));
  g.strokePath(path, juce::PathStrokeType(1.2f));
}

void Theme::tile(juce::Graphics &g, juce::Rectangle<float> area, juce::Colour its, bool on, bool framed) const {
  const float part = area.getWidth() / 52;
  float corner = 6 * part;
  g.setColour(on ? its : colour(kText3));
  if (framed) {
    const float line = 1.8f * part;
    g.drawRoundedRectangle(area.reduced(line / 2), corner, line);
    area = area.reduced(4.6f * part);
    corner = 3 * part;
  }
  if (on) g.fillRoundedRectangle(area, corner);
  else g.drawRoundedRectangle(area.reduced(.8f), corner, 1.6f);
}

void Theme::chosen(juce::Graphics &g, juce::Rectangle<float> area) const {
  g.setColour(colour(kChosen));
  g.fillRoundedRectangle(area, kCorner - 1);
  g.setColour(colour(kAccent));
  g.drawRoundedRectangle(area.reduced(.6f), kCorner - 1, 1.2f);
}

void Theme::lamp(juce::Graphics &g, juce::Point<float> centre, bool on) const {
  const auto dot = juce::Rectangle<float>(10, 10).withCentre(centre);
  g.setColour(colour(on ? kOk : kText3));
  if (on) g.fillEllipse(dot);
  else g.drawEllipse(dot.reduced(.6f), 1.2f);
}

void Theme::level(juce::Graphics &g, juce::Rectangle<float> area, float full, float highest, float line) const {
  const bool past = highest > line, up = area.getHeight() > area.getWidth();
  const auto mark = [&](float at, float over) {
    if (up) g.fillRect(area.withHeight(1.5f).withY(area.getBottom() - 1.5f - (area.getHeight() - 1.5f) * at).expanded(over, 0));
    else g.fillRect(area.withWidth(1.5f).translated((area.getWidth() - 1.5f) * at, 0).expanded(0, over));
  };
  g.setColour(colour(kWell));
  g.fillRect(area);
  g.setColour(colour(kOk));
  g.fillRect(up ? area.withTrimmedTop(area.getHeight() * (1 - full)) : area.withWidth(area.getWidth() * full));
  g.setColour(colour(past ? kWarning : kText2));
  mark(line, 3);
  g.setColour(colour(past ? kWarning : kText));
  if (highest > 0) mark(highest, 0);
}

void Theme::mute(juce::Graphics &g, juce::Point<float> centre, bool on, bool over) const {
  const auto ring = [&](float r, float down = 0) { return juce::Rectangle<float>(2 * r, 2 * r).withCentre(centre.translated(0, down)); };
  g.setColour(colour(on ? kError : kEdge));
  if (on) g.fillEllipse(ring(3.8f, -19));
  else g.drawEllipse(ring(3.5f, -19), 1);
  g.setColour(colour(kError));
  if (on) g.fillEllipse(ring(11));
  g.setColour(colour(over ? kHigh : kText));
  g.drawEllipse(ring(11), 1.3f);
  g.setColour(on ? colour(kError).darker(.25f) : colour(kCap));
  g.fillEllipse(ring(7.5f));
  g.setColour(on ? colour(kError).darker(.6f) : colour(kLine));
  g.drawEllipse(ring(7.5f), 1);
  centred(g, on ? "Muted" : "Mute", text(12, on), on ? kError : kText2, centre.x, centre.y + 31, 60);
}

void Theme::footswitch(juce::Graphics &g, juce::Point<float> centre, float radius,
                       bool over) const {
  const auto ring = [&](float r) { return juce::Rectangle<float>(2 * r, 2 * r).withCentre(centre); };
  g.setColour(colour(over ? kHigh : kText));
  g.drawEllipse(ring(radius), 1.4f);
  g.setColour(colour(kCap));
  g.fillEllipse(ring(radius * 19 / 26));
  g.setColour(colour(kLine));
  g.drawEllipse(ring(radius * 19 / 26), 1);
}

namespace {
juce::Path through(juce::Rectangle<float> area, const std::vector<float> &heights) {
  juce::Path path;
  path.preallocateSpace(static_cast<int>(3 * heights.size()) + 16);
  const float step = area.getWidth() / static_cast<float>(heights.size() - 1);
  path.startNewSubPath(area.getX(), heights[0]);
  for (size_t k = 1; k < heights.size(); k++) path.lineTo(area.getX() + step * static_cast<float>(k), heights[k]);
  return path;
}
}  // namespace

// Filled as one ribbon, its edges where a round pen would leave them: less than half the work of a stroke (D-1053).
void Theme::trace(juce::Graphics &g, juce::Rectangle<float> area, const std::vector<float> &heights, juce::Colour its, bool main) const {
  if (heights.size() < 2) return;
  const float half = main ? .8f : .5f, step = area.getWidth() / static_cast<float>(heights.size() - 1), slant = .7f * half;
  const auto at = [&](float x) {
    const float point = std::clamp(x / step, 0.0f, static_cast<float>(heights.size()) - 1.001f);
    const auto k = static_cast<size_t>(point);
    return heights[k] + (point - static_cast<float>(k)) * (heights[k + 1] - heights[k]);
  };
  std::vector<float> under(heights.size());
  juce::Path path;
  path.preallocateSpace(static_cast<int>(6 * heights.size()) + 16);
  for (size_t k = 0; k < heights.size(); k++) {
    const float x = step * static_cast<float>(k), left = at(x - half), right = at(x + half), nearLeft = at(x - slant), nearRight = at(x + slant);
    const float over = std::min({heights[k] - half, nearLeft - slant, nearRight - slant, left, right});
    under[k] = std::max({heights[k] + half, nearLeft + slant, nearRight + slant, left, right});
    if (k == 0) path.startNewSubPath(area.getX(), over);
    else path.lineTo(area.getX() + x, over);
  }
  for (size_t k = heights.size(); k-- > 0;) path.lineTo(area.getX() + step * static_cast<float>(k), under[k]);
  path.closeSubPath();
  g.setColour(its);
  g.fillPath(path);
}

void Theme::fill(juce::Graphics &g, juce::Rectangle<float> area, const std::vector<float> &heights, juce::Colour its) const {
  if (heights.size() < 2) return;
  juce::Path path = through(area, heights);
  path.lineTo(area.getBottomRight());
  path.lineTo(area.getBottomLeft());
  path.closeSubPath();
  g.setColour(its.withAlpha(.16f));
  g.fillPath(path);
}

void Theme::grid(juce::Graphics &g, juce::Rectangle<float> area, const std::vector<float> &upright, const std::vector<float> &level) const {
  juce::RectangleList<float> lines;
  for (const float x : upright) lines.addWithoutMerging({area.getX() + std::min(x, area.getWidth() - 1), area.getY(), 1, area.getHeight()});
  for (const float y : level) lines.addWithoutMerging({area.getX(), area.getY() + std::min(y, area.getHeight() - 1), area.getWidth(), 1});
  g.setColour(colour(kLine).withAlpha(kGrid));
  g.fillRectList(lines);
}

void Theme::dotted(juce::Graphics &g, juce::Rectangle<float> area, const std::vector<float> &heights, juce::Colour its) const {
  if (heights.size() < 2) return;
  const float each[] = {3, 4};
  juce::Path dots;
  juce::PathStrokeType(1.2f).createDashedStroke(dots, through(area, heights), each, 2);
  g.setColour(its);
  g.fillPath(dots);
}

void Theme::point(juce::Graphics &g, juce::Point<float> centre, juce::Colour its, bool chosen) const {
  const auto ring = juce::Rectangle<float>(12, 12).withCentre(centre);
  g.setColour(chosen ? its : colour(kBack));
  g.fillEllipse(ring);
  g.setColour(its);
  g.drawEllipse(ring, 2);
}

void Theme::well(juce::Graphics &g, juce::Rectangle<float> area) const {
  g.setColour(colour(kBack));
  g.fillRect(area);
}

void Theme::tuned(juce::Graphics &g, juce::Rectangle<float> area, bool in) const {
  well(g, area);
  g.setColour(colour(kOk).withAlpha(in ? .2f : 0));
  g.fillRect(area);
}

void Theme::arc(juce::Graphics &g, juce::Point<float> centre, float radius, float cents, bool any, juce::uint32 which) const {
  constexpr float each = .0227f;  // radians
  const auto part = [&](float from, float to, float wide, juce::uint32 its) {
    juce::Path path;
    path.addCentredArc(centre.x, centre.y, radius, radius, 0, each * from, each * to, true);
    g.setColour(colour(its));
    g.strokePath(path, {wide, juce::PathStrokeType::curved, juce::PathStrokeType::rounded});
  };
  const auto line = [&](float at, float from, float to, float wide, juce::uint32 its) {
    juce::Path path;
    path.startNewSubPath(centre.getPointOnCircumference(from, each * at));
    path.lineTo(centre.getPointOnCircumference(to, each * at));
    g.setColour(colour(its));
    g.strokePath(path, {wide, juce::PathStrokeType::curved, juce::PathStrokeType::rounded});
  };
  part(-50, 50, 3, kEdge);
  for (int k = -50; k <= 50; k += 5)
    line(static_cast<float>(k), radius - 8, radius - (k == 0 ? 19.0f : k % 10 == 0 ? 15.0f : 12.0f), k == 0 ? 2.0f : 1.0f, k == 0 ? kText2 : kEdge);
  if (!any) return;
  part(std::min(0.0f, cents), std::max(0.0f, cents), 4, which);
  line(cents, radius - 24, radius + 10, 5, which);
}

void Theme::strobe(juce::Graphics &g, juce::Rectangle<float> area, double along, float trail, juce::uint32 which) const {
  constexpr int soft = 3;
  const juce::Graphics::ScopedSaveState kept(g);
  g.reduceClipRegion(area.getSmallestIntegerContainer());
  const float high = (area.getHeight() - 6) / 3;
  float step = 44, y = area.getY();
  for (const float strong : {.95f, .75f, .55f}) {
    const float bar = step / 2, tail = std::clamp(trail, -bar, bar);
    juce::RectangleList<float> bars, tails[soft];
    const float first = area.getCentreX() - bar / 2 + static_cast<float>(std::fmod(along, static_cast<double>(step)));
    for (float x = first - step * std::ceil((first - area.getX()) / step + 1); x < area.getRight() + step; x += step) {
      bars.addWithoutMerging({x, y, bar, high});
      if (std::abs(tail) < .5f) continue;
      const float edge = tail > 0 ? x + bar : x + tail;
      for (int k = 0; k < soft; k++) {  // over one another: strongest by the bar
        const float wide = std::abs(tail) * static_cast<float>(k + 1) / soft;
        tails[k].addWithoutMerging({tail > 0 ? edge : x - wide, y, wide, high});
      }
    }
    g.setColour(colour(which).withAlpha(strong));
    g.fillRectList(bars);
    g.setColour(colour(which).withAlpha(.2f * strong));
    for (const auto &each : tails) g.fillRectList(each);
    y += high + 3;
    step /= 2;
  }
}

void Theme::power(juce::Graphics &g, juce::Point<float> centre, bool on, bool over) const {
  juce::Path sign;
  sign.addCentredArc(centre.x, centre.y + .5f, 5.7f, 5.7f, 0, .75f, 2 * juce::MathConstants<float>::pi - .75f, true);
  sign.startNewSubPath(centre.x, centre.y - 6.5f);
  sign.lineTo(centre.x, centre.y - 1);
  g.setColour(colour(over ? kText : on ? kHigh : kText3));
  g.strokePath(sign, {1.6f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded});
}

void Theme::lever(juce::Graphics &g, juce::Rectangle<float> slot, int places, int at,
                  bool lit) const {
  g.setColour(colour(kBack));
  g.fillRoundedRectangle(slot, kCorner);
  g.setColour(colour(kEdge));
  g.drawRoundedRectangle(slot.reduced(.5f), kCorner, 1);
  g.setColour(colour(lit ? kHigh : kText3));
  if (slot.getWidth() > slot.getHeight()) {
    const juce::Rectangle<float> way = slot.reduced(3.5f, 3);
    const float step = way.getWidth() / static_cast<float>(places);
    return g.fillRoundedRectangle(way.withWidth(step).translated(step * static_cast<float>(at), 0), 3);
  }
  const juce::Rectangle<float> way = slot.reduced(slot.getWidth() * .17f, 3);
  const float step = way.getHeight() / static_cast<float>(places);
  g.fillRoundedRectangle(way.withHeight(step).translated(0, step * static_cast<float>(at)), 3);
}

void Theme::divide(juce::Graphics &g, float x, float top, float bottom) const {
  g.setColour(colour(kLine));
  g.fillRect(x, top, 1.0f, bottom - top);
}

void Theme::logo(juce::Graphics &g, juce::Rectangle<float> area) const {
  logo_->drawWithin(g, area, juce::RectanglePlacement::centred, 1);
}

void Theme::focus(juce::Graphics &g, juce::Rectangle<float> area) const {
  g.setColour(colour(kHigh));
  g.drawRoundedRectangle(area.reduced(.75f), kCorner, 1.5f);
}

void Theme::drawScrollbar(juce::Graphics &g, juce::ScrollBar &, int x, int y, int width, int height, bool upright,
                          int start, int size, bool over, bool) {
  if (!upright) return;
  g.setColour(colour(over ? kText3 : kEdge));
  g.fillRoundedRectangle(juce::Rectangle<int>(x + width / 2 - 2, y + start, 4, juce::jmin(size, height)).toFloat(), 2);
}

void Theme::drawRotarySlider(juce::Graphics &g, int x, int y, int width, int height, float place,
                             float start, float end, juce::Slider &slider) {
  const auto centre = juce::Rectangle<int>(x, y, width, height).toFloat().getCentre();
  const float r = static_cast<float>(juce::jmin(width, height)) / 2 - 4;
  const float at = start + place * (end - start);
  const auto arc = [&](float from, float to, juce::uint32 which) {
    juce::Path path;
    path.addCentredArc(centre.x, centre.y, r + 3, r + 3, 0, from, to, true);
    g.setColour(colour(which));
    g.strokePath(path, juce::PathStrokeType(2));
  };
  arc(start, end, kLine);
  const juce::uint32 lit = slider.isEnabled() ? kHigh : kEdge;
  if (slider.getProperties().contains("centred")) {
    const float middle = (start + end) / 2;
    if (std::abs(place - .5f) > .005f) arc(std::min(middle, at), std::max(middle, at), lit);
    g.setColour(colour(kText2));
    g.drawLine({centre.getPointOnCircumference(r - 1, middle), centre.getPointOnCircumference(r + 4, middle)}, 1.5f);
  } else if (place > .005f) {
    arc(start, at, lit);
  }
  const auto cap = juce::Rectangle<float>(2 * r - 6, 2 * r - 6).withCentre(centre);
  g.setColour(colour(kCap));
  g.fillEllipse(cap);
  g.setColour(colour(slider.isMouseOverOrDragging() || slider.hasKeyboardFocus(true) ? kHigh : kLine));
  g.drawEllipse(cap, 1);
  g.setColour(colour(slider.isEnabled() ? kText : kText3));
  g.drawLine({centre.getPointOnCircumference(r * .42f, at), centre.getPointOnCircumference(r * .8f, at)},
             2.2f);
}

// Upright: `y` and `height` are its way, `place` where it is on it.
void Theme::drawLinearSlider(juce::Graphics &g, int x, int y, int width, int height, float place, float, float,
                             juce::Slider::SliderStyle, juce::Slider &slider) {
  const float middle = static_cast<float>(x) + static_cast<float>(width) / 2;
  const auto groove = juce::Rectangle<int>(x, y, width, height).toFloat().withSizeKeepingCentre(5, static_cast<float>(height) + 8);
  g.setColour(colour(kWell));
  g.fillRoundedRectangle(groove, 2.5f);
  g.setColour(colour(kLine));
  g.drawRoundedRectangle(groove, 2.5f, 1);
  const auto thumb = juce::Rectangle<float>(24, kFaderThumb).withCentre({middle, place});
  g.setColour(colour(kHigh));
  g.fillRoundedRectangle(thumb, 2);
  g.setColour(colour(kBack));
  g.fillRect(thumb.withSizeKeepingCentre(20, 1.4f));
  if (slider.isMouseOverOrDragging() || slider.hasKeyboardFocus(true)) {
    g.setColour(colour(kText));
    g.drawRoundedRectangle(thumb, 2, 1.2f);
  }
}

// A button is dark with a thin edge; the one chosen of several is blue with a brass edge; with
// "quiet" set it's only its words, until the mouse is on it. With "wrong" set they're amber.
void Theme::drawButtonBackground(juce::Graphics &g, juce::Button &button, const juce::Colour &,
                                 bool over, bool down) {
  const auto area = button.getLocalBounds().toFloat();
  const bool on = button.getToggleState();
  if (!button.getProperties()["quiet"]) {
    g.setColour(colour(on ? kChosen : down ? kRaised : kBack));
    g.fillRoundedRectangle(area, kCorner);
    g.setColour(colour(on ? kAccent : over && button.isEnabled() ? kEdge : kLine));
    g.drawRoundedRectangle(area.reduced(.5f), kCorner, 1);
  }
  if (button.hasKeyboardFocus(true)) focus(g, area);
}

void Theme::drawButtonText(juce::Graphics &g, juce::TextButton &button, bool over, bool) {
  const bool quiet = button.getProperties()["quiet"];
  const bool one = button.getProperties()["one of several"];
  g.setColour(colour(!button.isEnabled()                                  ? kText3
                     : button.getProperties()["wrong"]                    ? kWarning
                     : button.getToggleState() || over || !(quiet || one) ? kText
                                                                          : kText2));
  g.setFont(getTextButtonFont(button, button.getHeight()));
  if (button.getProperties()["list"]) {  // there's more under it
    auto area = button.getLocalBounds().toFloat().reduced(12, 0);
    const auto arrow = juce::Rectangle<float>(8, 6).withCentre({area.getRight() - 4, area.getCentreY() + 1});
    juce::Path down;
    down.addTriangle(arrow.getTopLeft(), arrow.getTopRight(), {arrow.getCentreX(), arrow.getBottom()});
    g.fillPath(down);
    return g.drawText(button.getButtonText(), area.withTrimmedRight(16), juce::Justification::centredLeft, true);
  }
  g.drawFittedText(button.getButtonText(), button.getLocalBounds().reduced(4, 0),
                   juce::Justification::centred, 1, .85f);
}

juce::Font Theme::getTextButtonFont(juce::TextButton &button, int) {
  return text(button.getProperties()["one of several"] ? 12.0f : 13.0f);
}

}  // namespace player
