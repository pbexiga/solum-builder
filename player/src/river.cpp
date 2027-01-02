#include "river.h"

#include <algorithm>
#include <chrono>
#include <cmath>

#include "glass.h"

namespace player {
namespace {

using Area = juce::Rectangle<float>;
using Point = juce::Point<float>;
const juce::Colour kSheet(0xff383832), kStrip(0xff262622), kDark(0xff262622),
    kWindowPanel(0xff282824), kGrey(0xffb0b8bd);
constexpr float kTabRound = 18;
// how strong the ground's art is; of a block that isn't heard; and added where there's room for it
constexpr float kArt = .38f, kDull = .22f, kMore = .22f;
constexpr int kSmall = 4;
// how blurred what's behind a box is, in pixels; it's drawn kSmall times smaller for that
constexpr float kFrost = 9;
// the art in a box: how blurred it is in the middle; and how far in from the edge its lines bend,
// and are clear
constexpr float kSoft = 1.2f, kBends = 7, kClears = 21;
// how far past its card the art by a pedal's name goes, where the flow does
constexpr float kGoesOn = 24;

// clang-format off
const Theme::Manner kWindow{
    {0xff1e1e1b, 0xff282824, 0xff34342f, 0xff45453f,
     0xff565a5c, 0xfff0ede8, 0xff9da8b0, 0xff868e94,
     0xff8b7d5e, 0xffb3a47e, 0xff484b4a, 0xff141412,
     0xff3c3c36, 0xff7fa07a, 0xffc9a24a, 0xffcf7466},
    26, 15, 6, 14, .42, .28, .12, .30, .46, 0, 13, 70, 116, 0, 0, 0, 0, 0, .5f, .46, .34, .52,
    true, 116};
// clang-format on

Theme::Manner with(juce::Colour colour, bool used) {
  Theme::Manner its = kWindow;
  const auto set = [&its](Theme::Tone tone, juce::Colour to) {
    its.colours[static_cast<size_t>(tone)] = to.getARGB();
  };
  set(Theme::kHigh, colour);
  if (!used) return its;
  set(Theme::kPanel, kSheet);
  set(Theme::kRaised, juce::Colour(0xff45453e));
  set(Theme::kLine, juce::Colour(0xff55554d));
  set(Theme::kCap, kDark);
  return its;
}

Area disc(Point centre, float radius) { return Area(2 * radius, 2 * radius).withCentre(centre); }

Area tabOf(const Theme::Scene &its) {
  const float wide = std::min(kWindow.tab, its.tab.getWidth());
  return its.tab.withSizeKeepingCentre(wide, its.tab.getHeight())
      .withTop(its.all.getY() + 4)
      .withBottom(its.hole.getY());
}

// A quarter of a circle round `corner`, from where the path is.
void turn(juce::Path &path, Point corner, Point to) {
  constexpr float kCircle = .5523f;
  const Point from = path.getCurrentPosition();
  path.cubicTo(from + (corner - from) * kCircle, to + (corner - to) * kCircle, to);
}

// Three ways in: straight down into a box that's under the tile; a long way to the left, along the
// box's top, for a tile past its right end; and down behind what's between, to the amp's or the
// cab's. `tight`: how much of its usual size the bend at the foot of the tab has. `circle`: the
// tab's shoulders are this round, and quarters of a circle; 0: a tile's.
constexpr float kBend = 34;  // how far beside the tab it bends into the box
constexpr float kPast = 20;  // the tab this far right of the box, it rises to it
juce::Path flow(Area tab, Area box, float round, float tight = 1, float circle = 0) {
  const float a = tab.getX(), b = tab.getRight(), top = tab.getY(), y = box.getY(), l = box.getX(),
              r = box.getRight(), foot = box.getBottom();
  const float wide = box.getWidth(),
              cap = std::min(circle > 0 ? circle : kTabRound, tab.getWidth() / 2),
              bend = kBend * tight;
  juce::Path p;
  const auto corner = [&] { p.quadraticTo(l, y, l + round, y); };
  const auto rightCorner = [&] {
    p.lineTo(r - round, y);
    p.quadraticTo(r, y, r, y + round);
  };
  const auto over = [&] {  // the tab's own top, from its left side to its right
    p.lineTo(a, top + cap);
    if (circle > 0)
      turn(p, {a, top}, {a + cap, top});
    else
      p.quadraticTo(a, top, a + cap, top);
    p.lineTo(b - cap, top);
    if (circle > 0)
      turn(p, {b, top}, {b, top + cap});
    else
      p.quadraticTo(b, top, b, top + cap);
  };
  p.startNewSubPath(l, foot - round);
  if (y - tab.getBottom() > 60) {  // the amp's or the cab's
    const float low = top + 74;
    const bool right = tab.getCentreX() >= box.getCentreX();
    if (right) {
      p.lineTo(l, y + round);
      corner();
      p.lineTo(l + .3f * wide, y);
      p.cubicTo(l + .67f * wide, y, a, y - 156, a, low);
      over();
      p.lineTo(b, low);
      p.cubicTo(b, y - 156, r, y - 136, r, y + 30);
    } else {
      p.lineTo(l, y + 30);
      p.cubicTo(l, y - 136, a, y - 156, a, low);
      over();
      p.lineTo(b, low);
      p.cubicTo(b, y - 156, r - .67f * wide, y, r - .3f * wide, y);
      rightCorner();
    }
  } else {
    const bool past = a >= r + kPast, atEnd = !past && b + bend > r - round,
               atStart = a - bend < l + round;
    if (atStart) {
      p.lineTo(l, y + 70 * tight);
      p.cubicTo(l, y + 6, a, y + 6, a, y - 46 * tight);
    } else {
      p.lineTo(l, y + round);
      corner();
      if (past) {
        // one long rise, under the names, then up into the tab
        const float from = r - 360, to = a - 44;
        p.lineTo(from, y);
        p.cubicTo(from + .5f * (to - from), y, to - 80, y - 7, to, y - 17);
        p.cubicTo(to + 26, y - 20, a, y - 35, a, y - 62);
      } else if (atEnd) {
        const float from = std::max(l + round, a - 438 * tight);
        p.lineTo(from, y);
        p.cubicTo(std::max(from, a - 46 * tight), y, a, y - 2, a, y - 46 * tight);
      } else {
        p.lineTo(a - bend, y);
        p.cubicTo(a - .4f * bend, y, a, y - 14 * tight, a, y - 36 * tight);
      }
    }
    over();
    if (past) {
      p.lineTo(b, y - 60);
      p.cubicTo(b, y - 24, b - 22, y - 4, b - 62, y + 5);
      p.cubicTo(b - 80, y + 9, r + 60, y + 8, r + 50, y + 9);
      p.cubicTo(r + 18, y + 12, r, y + 38, r, y + 108);
    } else if (atEnd) {
      p.lineTo(b, y - 60 * tight);
      p.cubicTo(b, y - 6 * tight, r, y - 6 * tight, r, y + 70 * tight);
    } else {
      p.lineTo(b, y - 36 * tight);
      p.cubicTo(b, y - 14 * tight, b + .4f * bend, y, b + bend, y);
      rightCorner();
    }
  }
  p.lineTo(r, foot - round);
  p.quadraticTo(r, foot, r - round, foot);
  p.lineTo(l + round, foot);
  p.quadraticTo(l, foot, l, foot - round);
  p.closeSubPath();
  return p;
}

// An outline as points, so one can turn into another: as many from its start to the tab's left
// shoulder, over the tab, down to the box's lower right corner and along its foot, whatever its
// shape.
constexpr std::array<int, 4> kParts{180, 80, 220, 120};
constexpr int kPoints = kParts[0] + kParts[1] + kParts[2] + kParts[3];

std::vector<Point> pointsOf(const juce::Path &path, Area tab, float round = kTabRound) {
  std::vector<Point> all;
  for (juce::PathFlatteningIterator each(path, {}, .1f); each.next();) {
    if (all.empty()) all.push_back({each.x1, each.y1});
    all.push_back({each.x2, each.y2});
  }
  const auto near = [&](Point to, size_t from) {
    size_t best = from;
    for (size_t k = from; k < all.size(); k++)
      if (all[k].getDistanceSquaredFrom(to) < all[best].getDistanceSquaredFrom(to)) best = k;
    return best;
  };
  const Area box = path.getBounds();
  const float cap = std::min(round, tab.getWidth() / 2);
  const size_t left = near({tab.getX(), tab.getY() + cap}, 0),
               right = near({tab.getRight(), tab.getY() + cap}, left);
  size_t foot = right;
  while (foot + 1 < all.size() && all[foot].y < box.getBottom() - .2f) foot++;
  const std::array<size_t, 5> ends{0, left, right, foot, all.size() - 1};
  std::vector<Point> out;
  for (size_t part = 0; part < kParts.size(); part++) {
    std::vector<float> along{0};
    for (size_t k = ends[part]; k < ends[part + 1]; k++)
      along.push_back(along.back() + all[k].getDistanceFrom(all[k + 1]));
    size_t k = 0;
    for (int j = 0; j < kParts[part]; j++) {
      const float at = along.back() * static_cast<float>(j) / static_cast<float>(kParts[part]);
      while (k + 2 < along.size() && along[k + 1] < at) k++;
      const Point a = all[ends[part] + k], b = all[std::min(ends[part] + k + 1, all.size() - 1)];
      const float step = k + 1 < along.size() ? along[k + 1] - along[k] : 0;
      out.push_back(a + (b - a) * (step > 0 ? (at - along[k]) / step : 0));
    }
  }
  return out;
}

// How late a point sets out: the tab's first, 0, and the far side of the box last, 1.
float lateness(int k) {
  if (k < kParts[0]) return 1 - static_cast<float>(k) / static_cast<float>(kParts[0]);
  k -= kParts[0];
  if (k < kParts[1]) return 0;
  k -= kParts[1];
  return k < kParts[2] ? static_cast<float>(k) / static_cast<float>(kParts[2]) : 1;
}

std::vector<Point> between(const std::vector<Point> &a, const std::vector<Point> &b, float way,
                           float late) {
  std::vector<Point> out(a);
  for (int k = 0; k < kPoints; k++) {
    const auto at = static_cast<size_t>(k);
    out[at] += (b[at] - a[at]) * Theme::eased(way * (1 + late) - late * lateness(k));
  }
  return out;
}

// All of it drawn in to `area`, a button or a tile.
std::vector<Point> shut(Area area, float round) {
  juce::Path out;
  out.startNewSubPath(area.getX(), area.getBottom() - round);
  out.lineTo(area.getX(), area.getY() + round);
  turn(out, {area.getX(), area.getY()}, {area.getX() + round, area.getY()});
  out.lineTo(area.getRight() - round, area.getY());
  turn(out, {area.getRight(), area.getY()}, {area.getRight(), area.getY() + round});
  out.lineTo(area.getRight(), area.getBottom() - round);
  turn(out, {area.getRight(), area.getBottom()}, {area.getRight() - round, area.getBottom()});
  out.lineTo(area.getX() + round, area.getBottom());
  turn(out, {area.getX(), area.getBottom()}, {area.getX(), area.getBottom() - round});
  return pointsOf(out, area, round);
}

// The tile in the tab of an outline.
Area tileIn(const std::vector<Point> &points) {
  const Point left = points[static_cast<size_t>(kParts[0])],
              right = points[static_cast<size_t>(kParts[0] + kParts[1])];
  return Area(48, 48).withCentre({(left.x + right.x) / 2, left.y - kTabRound + 41});
}

juce::Path closed(const std::vector<Point> &points) {
  juce::Path out;
  if (points.empty()) return out;
  out.startNewSubPath(points.front());
  for (const Point &each : points) out.lineTo(each);
  out.closeSubPath();
  return out;
}

// What a block does to one swing of a note, from -1 to 1: for the wire after it.
float played(art::Look look, float s) {
  using art::Look;
  switch (look) {
    case Look::fuzz:
      return .95f * std::tanh(7 * s + 1.4f) + .12f * s;
    case Look::distortion:
      return std::clamp(2.6f * s, -.85f, .85f);
    case Look::overdrive:
      return .85f * std::tanh(2.6f * s);
    case Look::amp:
      return .85f * std::tanh(1.7f * s) + .12f * s * s;
    case Look::preamp:
      return s > 0 ? .95f * s : .5f * std::tanh(2.4f * s);
    case Look::octave:
      return 1.7f * std::abs(s) - .85f;
    case Look::boost:
      return s;
    case Look::modulation:
      return .9f * s;
    case Look::compressor:
    case Look::delay:
    case Look::reverb:
    case Look::eq:
    case Look::filter:
    case Look::cab:
    case Look::gate:
    case Look::other:
    case Look::pedal:
    case Look::builtIn:
    default:
      return .78f * s;
  }
}

}  // namespace

River::River() : Theme(kWindow), window_(nullptr), clear_(true) {}
River::River(const Manner &its, River &window, bool clear)
    : Theme(its), window_(&window), clear_(clear) {}

Theme &River::made(juce::Colour its, bool used, bool clear) {
  if (window_ != nullptr) return window_->made(its, used, clear);
  auto &made = made_[{its.getARGB(), used, clear}];
  if (made == nullptr) made.reset(new River(with(its, used), *this, clear));
  return *made;
}
Theme &River::painted(art::Look look, bool lit, bool used) { return made(colour(look, lit), used); }
Theme &River::grey(bool used) { return made(kGrey, used); }

// ---- the ground, and what runs over it ----

const juce::Image &River::artOf(art::Look look, bool lit, Area area, float scale) const {
  const int wide = juce::roundToInt(std::ceil(area.getWidth() * scale)),
            high = juce::roundToInt(std::ceil(area.getHeight() * scale));
  const auto of = std::make_tuple(look, lit, wide, high, scale);
  for (const Art &each : art_)
    if (each.of == of && each.picture.isValid()) return each.picture;
  std::rotate(art_.begin(), art_.end() - 1, art_.end());
  art_[0] = {juce::Image(juce::Image::ARGB, std::max(1, wide), std::max(1, high), true), of};
  juce::Graphics to(art_[0].picture);
  to.addTransform(juce::AffineTransform::scale(scale));
  art::behind(to, area.withZeroOrigin(), look, colour(look, lit));
  return art_[0].picture;
}

namespace {

bool same(const Theme::Scene &a, const Theme::Scene &b) {
  return a.all == b.all && a.hole == b.hole && a.rest == b.rest &&
         juce::exactlyEqual(a.restMuch, b.restMuch) && a.tab == b.tab && a.box == b.box &&
         a.look == b.look && a.lit == b.lit && a.waves == b.waves && a.reshapes == b.reshapes &&
         a.narrow == b.narrow && a.wide == b.wide && a.way >= 1 && b.way >= 1 &&
         std::equal(a.panes.begin(), a.panes.end(), b.panes.begin(), b.panes.end(),
                    [](const auto &one, const auto &other) {
                      return one.area == other.area && juce::exactlyEqual(one.much, other.much);
                    });
}

// How much of the art of the one before is still seen, and of the one now.
std::pair<float, float> arts(const Theme::Scene &its) {
  if (its.way >= 1 || (its.look == its.oldLook && its.lit == its.oldLit)) return {0.0f, 1.0f};
  return {its.oldMuch * Theme::goes(its.way), Theme::comes(its.way)};
}

// The art keeps clear of the words under the tiles.
void clearNames(juce::Graphics &g, const Theme::Scene &its, juce::Colour paper) {
  const float end = its.hole.getY();
  g.setGradientFill({paper, 0, end - 10, paper.withAlpha(0.0f), 0, end + 26, false});
  g.fillRect(its.all.withBottom(end + 30));
}

// From 0 to 1, slow at both ends.
float smooth(float t) {
  t = std::clamp(t, 0.0f, 1.0f);
  return t * t * (3 - 2 * t);
}

// How far inside a shape each place is: 1 deep in it, half at its edge, none outside. Half as
// large, as it changes slowly.
class Inside {
 public:
  Inside(const juce::Path &shape, Area around, float reach)
      : from_(around.getPosition() - Point(kPast, kPast)) {
    picture_ = juce::Image(juce::Image::RGB, juce::roundToInt(around.getWidth() / 2 + kPast) + 2,
                           juce::roundToInt(around.getHeight() / 2 + kPast) + 2, true,
                           juce::SoftwareImageType());
    {
      juce::Graphics g(picture_);
      g.setColour(juce::Colours::white);
      g.fillPath(shape, juce::AffineTransform::translation(-from_).scaled(.5f));
    }
    blur(picture_, reach / 2);
    pixels_ =
        std::make_unique<juce::Image::BitmapData>(picture_, juce::Image::BitmapData::readOnly);
  }
  float at(float x, float y) const {
    x = std::clamp((x - from_.x) / 2 - .5f, 0.0f, static_cast<float>(pixels_->width) - 1.01f);
    y = std::clamp((y - from_.y) / 2 - .5f, 0.0f, static_cast<float>(pixels_->height) - 1.01f);
    const int ix = static_cast<int>(x), iy = static_cast<int>(y);
    const float fx = x - static_cast<float>(ix), fy = y - static_cast<float>(iy);
    const juce::uint8 *a = pixels_->getPixelPointer(ix, iy), *b = a + pixels_->lineStride;
    const int next = pixels_->pixelStride;
    return ((a[0] * (1 - fx) + a[next] * fx) * (1 - fy) + (b[0] * (1 - fx) + b[next] * fx) * fy) /
           255;
  }

 private:
  static constexpr float kPast = 40;
  Point from_;
  juce::Image picture_;
  std::unique_ptr<juce::Image::BitmapData> pixels_;
};

// One still light from the top right, in a band across all the boxes.
juce::ColourGradient light(const Theme::Scene &its, float wide, float much) {
  const Point across(.94f, .34f), middle(.75f * its.all.getWidth(), its.all.getY());
  const juce::Colour with(0xfffff6e6);
  juce::ColourGradient band(with.withAlpha(0.0f), middle - across * (wide / 2),
                            with.withAlpha(0.0f), middle + across * (wide / 2), false);
  for (const auto &[at, share] : {std::pair{.3, .55f}, {.5, 1.0f}, {.7, .55f}})
    band.addColour(at, with.withAlpha(share * much));
  return band;
}

// Where that band is, row by row: there's nothing of it anywhere else, and working that out takes
// long.
juce::RectangleList<int> bandOf(const Theme::Scene &its, float wide) {
  constexpr int kRow = 24;
  juce::RectangleList<int> out;
  const juce::Rectangle<int> all = its.all.getSmallestIntegerContainer();
  for (int y = all.getY(); y < all.getBottom(); y += kRow) {
    const float down = static_cast<float>(y) - its.all.getY(), middle = .75f * its.all.getWidth(),
                half = wide / 2 + 2;
    const float from = middle + (-half - .34f * (down + kRow)) / .94f,
                to = middle + (half - .34f * down) / .94f;
    out.addWithoutMerging(
        Area::leftTopRightBottom(from, static_cast<float>(y), to, static_cast<float>(y + kRow))
            .getSmallestIntegerContainer());
  }
  return out;
}

juce::Path rounded(Area area) {
  juce::Path out;
  out.addRoundedRectangle(area.reduced(.5f), kWindow.corner);
  return out;
}

// All but `shape`.
juce::Path outside(juce::Path shape, Area all) {
  shape.addRectangle(all.expanded(400));
  shape.setUsingNonZeroWinding(false);
  return shape;
}

}  // namespace

// What's drawn for one shape and kept, in the screen's own pixels.
void River::Kept::draw(juce::Graphics &g, const Scene &its, float scale, float much) const {
  if (much <= 0) return;
  g.setOpacity(much);
  g.drawImageTransformed(picture, juce::AffineTransform::scale(1 / scale).translated(
                                      its.all.getPosition() + at.toFloat() / scale));
}

// The one kept under `key`, or a new one, which `make` draws; the oldest goes.
template <typename Make>
const River::Kept &River::kept(const Key &key, Make &&make) const {
  const auto found =
      std::find_if(kept_.begin(), kept_.end(), [&](const Kept &each) { return each.key == key; });
  if (found != kept_.end()) {
    std::rotate(kept_.begin(), found, found + 1);
    return kept_.front();
  }
  if (coming_.has(key)) {
    take(true);
    return kept(key, make);
  }
  Kept its = make();
  its.key = key;
  kept_.insert(kept_.begin(), std::move(its));
  if (kept_.size() > kMostKept) kept_.pop_back();
  return kept_.front();
}

// The open block's art on its paper, as it's seen in the boxes: clear, and a little out of focus.
const River::Canvas &River::canvasOf(art::Look look, bool lit, const Scene &its,
                                     float scale) const {
  const Canvas of{look, lit, its.all, its.hole.getY(), scale, {}, {}};
  for (const Canvas &each : canvases_)
    if (of.same(each)) return each;
  if (coming_.canvas.valid() && of.same(coming_.of)) {
    take(true);
    return canvases_.front();
  }
  return keep(canvas(artOf(look, lit, its.all, scale), colour(kBack), look, lit, its, scale));
}

const River::Canvas &River::keep(Canvas its) const {
  std::rotate(canvases_.begin(), canvases_.end() - 1, canvases_.end());
  return canvases_.front() = std::move(its);
}

River::Canvas River::canvas(const juce::Image &drawn, juce::Colour paper, art::Look look, bool lit,
                            const Scene &its, float scale) {
  Canvas out{look,
             lit,
             its.all,
             its.hole.getY(),
             scale,
             juce::Image(juce::Image::RGB,
                         std::max(1, juce::roundToInt(std::ceil(its.all.getWidth() * scale))),
                         std::max(1, juce::roundToInt(std::ceil(its.all.getHeight() * scale))),
                         false, juce::SoftwareImageType()),
             {}};
  {
    juce::Graphics g(out.clear);
    g.fillAll(paper);
    g.addTransform(juce::AffineTransform::translation(-its.all.getPosition()).scaled(scale));
    g.setOpacity(1.35f * (lit ? kArt : kDull));
    g.drawImageTransformed(
        drawn, juce::AffineTransform::scale(1 / scale).translated(its.all.getPosition()));
    clearNames(g, its, paper);
  }
  out.soft = out.clear.createCopy();
  blur(out.soft, kSoft * scale);
  return out;
}

namespace {

juce::Rectangle<int> pixelsOf(const juce::Path &shape, const Theme::Scene &its, float scale) {
  return ((shape.getBounds().expanded(1) - its.all.getPosition()) * scale)
      .getSmallestIntegerContainer()
      .getIntersection((its.all.withZeroOrigin() * scale).getSmallestIntegerContainer());
}

constexpr float kSeen = .40f;  // how strong the art is in a box

}  // namespace

River::Key River::keyOf(const Canvas &art, Area tab, Area box) {
  return {tab, box, art.all, art.scale, static_cast<int>(art.look), art.lit};
}

// The art in one box: its lines bend where the edge dips, clear there, and out of focus further in.
const River::Kept &River::printOf(const Canvas &art, const juce::Path &shape, Area tab, Area box,
                                  const Scene &its) const {
  return kept(keyOf(art, tab, box), [&] { return print(art, shape, its); });
}

River::Kept River::print(const Canvas &art, const juce::Path &shape, const Scene &its) {
  const float scale = art.scale;
  const juce::Rectangle<int> area =
      pixelsOf(shape, its, scale).getIntersection(art.clear.getBounds());
  Kept out{{},
           area.getPosition(),
           juce::Image(juce::Image::ARGB, std::max(1, area.getWidth()),
                       std::max(1, area.getHeight()), true, juce::SoftwareImageType())};
  const Inside near(shape, shape.getBounds(), kBends), deep(shape, shape.getBounds(), kClears);
  const juce::Image::BitmapData clear(art.clear, juce::Image::BitmapData::readOnly),
      soft(art.soft, juce::Image::BitmapData::readOnly);
  juce::Image::BitmapData to(out.picture, juce::Image::BitmapData::writeOnly);
  const auto set = [&](int x, int y, float red, float green, float blue, float much) {
    const auto byte = [much](float v) { return static_cast<juce::uint8>(v * much + .5f); };
    *reinterpret_cast<juce::PixelARGB *>(to.getPixelPointer(x, y)) =
        juce::PixelARGB(byte(255), byte(red), byte(green), byte(blue));
  };
  const auto pixel = [](const juce::Image::BitmapData &of, int x, int y) {
    return *reinterpret_cast<const juce::PixelRGB *>(of.getPixelPointer(x, y));
  };
  const float right = static_cast<float>(clear.width) - 1.01f,
              foot = static_cast<float>(clear.height) - 1.01f;
  const auto placeOf = [&](int px, int py) {
    return its.all.getPosition() +
           Point(static_cast<float>(px) + .5f, static_cast<float>(py) + .5f) / scale;
  };
  const auto strong = [](float in) {
    return 1 - (1 - kSeen) * (1 - .38f * std::clamp((.88f - in) / .31f, 0.0f, 1.0f));
  };
  constexpr int kRun = 16;  // most of a box is deep in it, which is found out for so many at a time
  bool all = false;
  for (int y = 0; y < area.getHeight(); y++)
    for (int x = 0; x < area.getWidth(); x++) {
      const int px = area.getX() + x, py = area.getY() + y;
      const Point at = placeOf(px, py);
      if (x % kRun == 0) {
        const Point end = placeOf(px + kRun - 1, py);
        all = deep.at(at.x, at.y) > .992f && deep.at(end.x, end.y) > .992f;
      }
      const float in = all ? 1 : deep.at(at.x, at.y);
      if (in > .989f) {
        const juce::PixelRGB its_ = pixel(soft, px, py);
        set(x, y, its_.getRed(), its_.getGreen(), its_.getBlue(), kSeen);
        continue;
      }
      Point from(static_cast<float>(px), static_cast<float>(py));
      const float edge = std::clamp(2 * (1 - near.at(at.x, at.y)), 0.0f, 1.0f);
      if (edge > .01f) {
        const Point way(near.at(at.x + 2, at.y) - near.at(at.x - 2, at.y),
                        near.at(at.x, at.y + 2) - near.at(at.x, at.y - 2));
        const float length = way.getDistanceFromOrigin();
        // none at the very edge, nor further in
        if (length > .004f)
          from += way * (8 * scale * std::sin(juce::MathConstants<float>::pi * edge) / length);
      } else {  // none of its lines bend there
        const juce::PixelRGB one = pixel(clear, px, py), other = pixel(soft, px, py);
        const float blurred = smooth((in - .68f) / .31f);
        const auto mix = [blurred](juce::uint8 a, juce::uint8 b) {
          return (1 - blurred) * a + blurred * b;
        };
        set(x, y, mix(one.getRed(), other.getRed()), mix(one.getGreen(), other.getGreen()),
            mix(one.getBlue(), other.getBlue()), strong(in));
        continue;
      }
      from = {std::clamp(from.x, 0.0f, right), std::clamp(from.y, 0.0f, foot)};
      const int ix = static_cast<int>(from.x), iy = static_cast<int>(from.y);
      const float fx = from.x - static_cast<float>(ix), fy = from.y - static_cast<float>(iy),
                  blurred = smooth((in - .68f) / .31f);
      std::array<float, 3> sum{};
      for (const auto &[dx, dy, share] : {std::tuple{0, 0, (1 - fx) * (1 - fy)},
                                          {1, 0, fx * (1 - fy)},
                                          {0, 1, (1 - fx) * fy},
                                          {1, 1, fx * fy}})
        for (const auto &[of, part] : {std::pair{&clear, 1 - blurred}, {&soft, blurred}}) {
          const juce::PixelRGB its_ = pixel(*of, ix + dx, iy + dy);
          sum[0] += share * part * its_.getRed(), sum[1] += share * part * its_.getGreen(),
              sum[2] += share * part * its_.getBlue();
        }
      set(x, y, sum[0], sum[1], sum[2], strong(in));
    }
  return out;
}

// A box's edge, as if it were pressed into the paper: away from the light it falls off, and towards
// it it's lit. `flows`: it's the block in use, whose tab is flat ink.
const River::Kept &River::edgeOf(const juce::Path &shape, Area tab, Area box, const Scene &its,
                                 float scale) const {
  return kept({tab, box, its.all, scale, -1, false},
              [&] { return edge(shape, !tab.isEmpty(), its, scale); });
}

River::Kept River::edge(const juce::Path &shape, bool flows, const Scene &its, float scale) {
  const juce::Rectangle<int> area = pixelsOf(shape, its, scale);
  Kept out{{},
           area.getPosition(),
           juce::Image(juce::Image::ARGB, std::max(1, area.getWidth()),
                       std::max(1, area.getHeight()), true, juce::SoftwareImageType())};
  juce::Graphics g(out.picture);
  g.addTransform(juce::AffineTransform::translation(-its.all.getPosition())
                     .scaled(scale)
                     .translated(-area.getPosition().toFloat()));
  const float top = its.hole.getY() + 10;
  // of the shape, what's left uncovered when it's moved
  const auto strip = [&](float dx, float dy, juce::Colour with) {
    if (flows)
      g.setGradientFill({with.withAlpha(0.0f), 0, top, with, 0, top + 90, false});
    else
      g.setColour(with);
    juce::Path moved(shape);
    moved.applyTransform(juce::AffineTransform::translation(dx, dy));
    g.fillPath(outside(moved, its.all));
  };
  {
    const juce::Graphics::ScopedSaveState whole(g);
    g.reduceClipRegion(shape);
    constexpr int kSteps = 12;
    for (int k = 1; k <= kSteps; k++) {
      const float way = static_cast<float>(k) / kSteps, far = 9 * std::pow(way, 1.4f),
                  share = (1 - .7f * way) * 1.5f / kSteps;
      strip(-.62f * far, far, juce::Colours::black.withAlpha(.36f * share));
      strip(.62f * far, -far, juce::Colour(0xfffff6e6).withAlpha(.085f * share));
    }
  }
  if (flows) return out;
  g.setGradientFill(light(its, 700, .30f));
  g.strokePath(shape, juce::PathStrokeType(1));
  return out;
}

namespace {

// `small`, kSmall times as large, from each of its pixels straight to the next. To draw it that
// much larger does the same, and takes several times as long. First each of its rows is made
// longer, then those between two are mixed.
juce::Image enlarged(const juce::Image &small, int wide, int high) {
  constexpr int kOne = 2 * kSmall;  // a pixel of `small`, in halves of ours
  using Row = std::vector<std::uint16_t>;
  juce::Image out(juce::Image::RGB, std::max(1, wide), std::max(1, high), false,
                  juce::SoftwareImageType());
  const juce::Image::BitmapData from(small, juce::Image::BitmapData::readOnly);
  juce::Image::BitmapData to(out, juce::Image::BitmapData::writeOnly);
  const size_t length = static_cast<size_t>(to.width) * 3;
  const auto longer = [&](int y, Row &row) {
    const juce::uint8 *its = from.getLinePointer(std::min(y, from.height - 1));
    for (int x = 0; x < to.width; x++) {
      const int halves = std::max(0, 2 * x + 1 - kSmall), nearer = halves % kOne,
                left = std::min(halves / kOne, from.width - 1),
                right = std::min(left + 1, from.width - 1);
      for (int c = 0; c < 3; c++)
        row[static_cast<size_t>(3 * x + c)] =
            static_cast<std::uint16_t>(its[left * from.pixelStride + c] * (kOne - nearer) +
                                       its[right * from.pixelStride + c] * nearer);
    }
  };
  Row above(length), below(length);
  int at = -1;
  for (int y = 0; y < to.height; y++) {
    const int halves = std::max(0, 2 * y + 1 - kSmall), nearer = halves % kOne,
              upper = halves / kOne;
    if (upper != at) {
      if (at < 0)
        longer(upper, above);
      else
        std::swap(above, below);
      longer(upper + 1, below);
      at = upper;
    }
    const auto a = static_cast<std::uint16_t>(kOne - nearer),
               b = static_cast<std::uint16_t>(nearer);
    const std::uint16_t *one = above.data(), *other = below.data();
    juce::uint8 *line = to.getLinePointer(y);
    for (size_t k = 0; k < length; k++)
      line[k] = static_cast<juce::uint8>(
          static_cast<std::uint16_t>(one[k] * a + other[k] * b + kOne * kOne / 2) / (kOne * kOne));
  }
  return out;
}

}  // namespace

// What's seen through the boxes, drawn a quarter as large, as it's blurred anyway; `flow`: with
// that one behind them.
juce::Image River::through(const Scene &its, const juce::Path &flow, juce::Colour colour_,
                           float scale) const {
  const float small = scale / kSmall;
  juce::Image out(juce::Image::RGB,
                  std::max(1, juce::roundToInt(std::ceil(its.all.getWidth() * small))),
                  std::max(1, juce::roundToInt(std::ceil(its.all.getHeight() * small))), false,
                  juce::SoftwareImageType());
  {
    juce::Graphics g(out);
    g.fillAll(colour(kBack));
    g.addTransform(juce::AffineTransform::translation(-its.all.getPosition()).scaled(small));
    const auto lay = [&](art::Look look, bool lit, float much) {
      if (much <= 0) return;
      g.setOpacity(much * (lit ? 1.0f : .45f));  // a blur takes most of it
      g.drawImageTransformed(
          artOf(look, lit, its.all, small),
          juce::AffineTransform::scale(1 / small).translated(its.all.getPosition()));
    };
    const auto [before, now] = arts(its);
    lay(its.oldLook, its.oldLit, before);
    lay(its.look, its.lit, now);
    clearNames(g, its, colour(kBack));
    g.setColour(kSheet.interpolatedWith(colour_, .16f).withAlpha(.85f));
    if (!flow.isEmpty()) g.fillPath(flow);
  }
  blur(out, kFrost * small);
  return enlarged(out, juce::roundToInt(std::ceil(its.all.getWidth() * scale)),
                  juce::roundToInt(std::ceil(its.all.getHeight() * scale)));
}

void River::compose(juce::Graphics &g, const Scene &its, float scale) const {
  g.setColour(colour(kBack));
  g.fillRect(its.all);
  const auto lay = [&](art::Look look, bool lit, float much) {
    if (much <= 0) return;
    const juce::Image &picture = artOf(look, lit, its.all, scale);
    const auto at = juce::AffineTransform::scale(1 / scale).translated(its.all.getPosition());
    g.setOpacity(much * (lit ? kArt : kDull));
    g.drawImageTransformed(picture, at);
    if (its.rest.isEmpty() || its.restMuch <= 0) return;
    const juce::Graphics::ScopedSaveState whole(g);
    g.reduceClipRegion(its.rest.toNearestInt());
    g.setOpacity(much * its.restMuch * kMore);
    g.drawImageTransformed(picture, at);
  };
  const auto [before, now] = arts(its);
  lay(its.oldLook, its.oldLit, before);
  lay(its.look, its.lit, now);
  clearNames(g, its, colour(kBack));

  const bool used = !its.tab.isEmpty() && !its.box.isEmpty(), moves = its.way < 1;
  const Area tab = used ? tabOf(its) : Area();
  const juce::Path there = used ? flow(tab, its.box, manner.corner) : juce::Path(),
                   flowing = moves || !its.wide.isEmpty() ? closed(outline(its)) : there;
  const juce::Colour tint =
      colour(its.oldLook, its.oldLit)
          .interpolatedWith(colour(its.look, its.lit), moves ? eased(its.way) : 1);
  if (moves) ink_ = tint;
  // Each of the two arts that's seen, as `draw` shows it.
  const auto both = [&](auto &&draw) {
    if (before > 0) draw(canvasOf(its.oldLook, its.oldLit, its, scale), before);
    if (now > 0) draw(canvasOf(its.look, its.lit, its, scale), now);
  };
  const auto within = [&](const juce::Path &shape, const juce::Image &seen, juce::Colour with,
                          float much, auto &&art) {
    const juce::Graphics::ScopedSaveState whole(g);
    g.reduceClipRegion(shape);
    g.setOpacity(much);
    g.drawImageTransformed(
        seen, juce::AffineTransform::scale(1 / scale).translated(its.all.getPosition()));
    both(art);
    g.setColour(with.withMultipliedAlpha(much));
    g.fillRect(shape.getBounds());
  };
  const auto shine = [&, band = bandOf(its, 420)](const juce::Path &shape, float much) {
    const juce::Graphics::ScopedSaveState whole(g);
    if (!g.reduceClipRegion(band)) return;
    g.setGradientFill(light(its, 420, .04f * much));
    g.fillPath(shape);
  };
  const auto rim = [&](const juce::Path &shape, float much) {
    const Area at = shape.getBounds();
    juce::ColourGradient line(juce::Colours::white.withAlpha(.11f * much), at.getX(), at.getY(),
                              juce::Colours::white.withAlpha(.03f * much), at.getRight(),
                              at.getBottom(), false);
    line.addColour(.45, juce::Colours::white.withAlpha(.025f * much));
    g.setGradientFill(line);
    g.strokePath(shape, juce::PathStrokeType(1));
  };
  const auto soft = [&](const Canvas &art, float much) {
    g.setOpacity(kSeen * much);
    g.drawImageTransformed(
        art.soft, juce::AffineTransform::scale(1 / scale).translated(its.all.getPosition()));
  };
  const auto isKept = [&](const Key &key) {
    return std::any_of(kept_.begin(), kept_.end(),
                       [&](const Kept &each) { return each.key == key; });
  };
  const Area clip = g.getClipBounds().toFloat();
  const juce::Image behind = through(its, flowing, tint, scale);
  const auto box = [&](Area area, float much) {
    if (much <= 0 || !area.expanded(2).intersects(clip)) return;
    const juce::Path shape = rounded(area);
    within(shape, behind, kWindowPanel.withAlpha(.4f), much, [&](const Canvas &art, float share) {
      // `ahead` comes to it: a step waits for none
      if (moves && !isKept(keyOf(art, {}, area))) return soft(art, much * share);
      printOf(art, shape, {}, area, its).draw(g, its, scale, much * share);
    });
    shine(shape, much);
    rim(shape, much);
    edgeOf(shape, {}, area, its, scale).draw(g, its, scale, much);
  };
  const auto stream = [&] {
    if (flowing.isEmpty() || !flowing.getBounds().expanded(2).intersects(clip)) return;
    const auto ready = [&] {
      return used && isKept({tab, its.box, its.all, scale, -1, false}) &&
             isKept({tab, its.box, its.all, scale, static_cast<int>(its.look), its.lit});
    };
    // on the way its lines don't bend
    const float lands = its.reshapes ? 0 : !moves ? 1 : ready() ? smooth((its.way - .7f) / .3f) : 0;
    within(flowing, through(its, {}, tint, scale), kSheet.withAlpha(.44f), 1,
           [&](const Canvas &art, float share) {
             if (lands < 1) soft(art, share * (1 - lands));
             if (lands > 0)
               printOf(art, there, tab, its.box, its).draw(g, its, scale, share * lands);
           });
    const juce::Graphics::ScopedSaveState whole(g);
    g.reduceClipRegion(flowing);
    const float top = its.all.getY();
    // strongest at its tile
    juce::ColourGradient down(tint.withAlpha(.34f), 0, top, tint.withAlpha(.035f), 0, top + 420,
                              false);
    down.addColour(.2, tint.withAlpha(.24f));
    down.addColour(.45, tint.withAlpha(.1f));
    g.setGradientFill(down);
    g.fillRect(flowing.getBounds());
    shine(flowing, 1);
    rim(flowing, 1);
    // ink gathers at the edge, the same all round
    for (const auto &[wide, much] :
         {std::pair{9.0f, .035f}, {5.5f, .05f}, {3.0f, .08f}, {1.6f, .20f}}) {
      g.setColour(tint.withAlpha(much));
      g.strokePath(flowing, juce::PathStrokeType(wide));
    }
    // the art by its name goes on with it
    if (const float much = moves ? comes(its.way) : 1; its.waves && much > 0) {
      const juce::Graphics::ScopedSaveState beyond(g);
      juce::Path card;
      card.addRoundedRectangle(its.box.withTrimmedRight(manner.artEnds), manner.corner);
      g.reduceClipRegion(outside(card, its.all));
      const Area area = its.box.withTrimmedLeft(kArtFrom)
                            .withTrimmedRight(manner.artEnds - kGoesOn)
                            .withTrimmedTop(manner.artTop)
                            .withHeight(manner.artHigh);
      art::engrave(
          g, area, its.look,
          colour(its.look, its.lit).withMultipliedAlpha((its.lit ? 1.0f : kUnheard) * much),
          .4f * area.getWidth());
    }
    if (lands > 0) edgeOf(there, tab, its.box, its, scale).draw(g, its, scale, lands);
  };
  for (const Scene::Box &each : its.boxes) box(each.area, 1);
  stream();
  for (const Scene::Box &each : its.boxes)
    if (!each.comes) box(each.area, 1 - each.used);  // what flows past goes behind it from now on
  for (const Scene::Pane &each : its.panes) box(each.area, each.much);
  if (moves) ahead(its, there, tab, scale);
}

// What the one it's on the way to will need is made beside the steps, which wait for none of it
// until it's seen.
void River::ahead(const Scene &its, const juce::Path &flow, Area tab, float scale) const {
  take(false);
  if (coming_.canvas.valid() || coming_.rest.valid()) return;
  const auto isKept = [&](const Key &key) {
    return std::any_of(kept_.begin(), kept_.end(),
                       [&](const Kept &each) { return each.key == key; });
  };
  struct Shape {
    juce::Path path;
    Area tab, box;
  };
  std::vector<Shape> prints;
  const Canvas of{its.look, its.lit, its.all, its.hole.getY(), scale, {}, {}};
  const auto want = [&](juce::Path path, Area with, Area box) {
    if (!isKept(keyOf(of, with, box))) prints.push_back({std::move(path), with, box});
  };
  for (const Scene::Pane &each : its.panes) want(rounded(each.area), {}, each.area);
  for (const Scene::Box &each : its.boxes)
    if (!each.comes) want(rounded(each.area), {}, each.area);
  if (!flow.isEmpty()) want(flow, tab, its.box);
  const bool edged = flow.isEmpty() || isKept({tab, its.box, its.all, scale, -1, false});
  const auto made = std::find_if(canvases_.begin(), canvases_.end(),
                                 [&](const Canvas &each) { return of.same(each); });
  const bool there = made != canvases_.end();
  if (there && prints.empty() && edged) return;
  coming_.of = of;
  coming_.keys.clear();
  for (const Shape &each : prints) coming_.keys.push_back(keyOf(of, each.tab, each.box));
  if (!edged) coming_.keys.push_back({tab, its.box, its.all, scale, -1, false});
  std::promise<Canvas> first;
  const std::shared_future<Canvas> canvas = first.get_future().share();
  if (there)
    first.set_value(*made);
  else
    coming_.canvas = canvas;
  coming_.rest = std::async(
      std::launch::async, [its, scale, flow, tab, edged, there, canvas, first = std::move(first),
                           drawn = there ? juce::Image() : artOf(its.look, its.lit, its.all, scale),
                           paper = colour(kBack), prints = std::move(prints)]() mutable {
        if (!there) first.set_value(River::canvas(drawn, paper, its.look, its.lit, its, scale));
        std::vector<Kept> out;
        for (const Shape &each : prints) {
          out.push_back(print(canvas.get(), each.path, its));
          out.back().key = keyOf(canvas.get(), each.tab, each.box);
        }
        if (!edged) {
          out.push_back(edge(flow, true, its, scale));
          out.back().key = {tab, its.box, its.all, scale, -1, false};
        }
        return out;
      });
}

bool River::Coming::has(const Key &key) const {
  return rest.valid() && std::find(keys.begin(), keys.end(), key) != keys.end();
}

// Keeps what has been made; `wait`: and what hasn't yet.
void River::take(bool wait) const {
  const auto ready = [](const auto &its) {
    return its.valid() && its.wait_for(std::chrono::seconds(0)) == std::future_status::ready;
  };
  if (coming_.canvas.valid() && (wait || ready(coming_.canvas))) {
    keep(coming_.canvas.get());
    coming_.canvas = {};
    if (wait) return;  // the rest may not be needed yet
  }
  if (!coming_.rest.valid() || !(wait || ready(coming_.rest))) return;
  for (Kept &each : coming_.rest.get()) kept_.insert(kept_.begin(), std::move(each));
  if (kept_.size() > kMostKept) kept_.resize(kMostKept);
}

// What moves with the sound draws it again behind itself: that takes only a picture of it.
const juce::Image &River::wholeOf(const Scene &its, float scale) const {
  Whole &whole = whole_[its.lit ? 1 : 0];
  if (!juce::exactlyEqual(scale, whole.scale) || !same(its, whole.of)) whole = {its, scale, {}};
  if (whole.picture.isNull()) {
    whole.picture = juce::Image(
        juce::Image::ARGB, std::max(1, juce::roundToInt(std::ceil(its.all.getWidth() * scale))),
        std::max(1, juce::roundToInt(std::ceil(its.all.getHeight() * scale))), false);
    juce::Graphics to(whole.picture);
    to.addTransform(juce::AffineTransform::translation(-its.all.getPosition()).scaled(scale));
    compose(to, its, scale);
  }
  return whole.picture;
}

void River::ground(juce::Graphics &g, const Scene &its) const {
  const float scale = g.getInternalContext().getPhysicalPixelScaleFactor();
  if (its.line) return drain(g, its, scale);
  ink_ = its.way < 1 ? ink_ : colour(its.look, its.lit);
  Whole &whole = whole_[its.lit ? 1 : 0];
  if (!juce::exactlyEqual(scale, whole.scale) || !same(its, whole.of)) {
    whole = {its, scale, {}};
    return compose(g, its, scale);
  }
  g.setOpacity(1);
  g.drawImageTransformed(wholeOf(its, scale),
                         juce::AffineTransform::scale(1 / scale).translated(its.all.getPosition()));
}

// The block in use as it is on and as it is bypassed, one above the line and the other below it;
// round it, one fades into the other.
void River::drain(juce::Graphics &g, const Scene &its, float scale) const {
  Scene each = its;
  each.line.reset();
  each.full = 1;
  const auto draw = [&](bool lit, float much) {
    each.lit = lit;
    g.setOpacity(much);
    g.drawImageTransformed(wholeOf(each, scale), juce::AffineTransform::scale(1 / scale).translated(
                                                     its.all.getPosition()));
  };
  const juce::Path shape = flow(tabOf(its), its.box, manner.corner);
  {
    const juce::Graphics::ScopedSaveState whole(g);
    g.reduceClipRegion(outside(shape, its.all));
    draw(false, 1);
    draw(true, its.full);
  }
  ink_ = colour(its.look, false).interpolatedWith(colour(its.look, true), its.full);
  const juce::Graphics::ScopedSaveState whole(g);
  g.reduceClipRegion(shape);
  const juce::Path above = filled(its.all, *its.line);
  {
    const juce::Graphics::ScopedSaveState part(g);
    g.reduceClipRegion(outside(above, its.all));
    draw(false, 1);
  }
  {
    const juce::Graphics::ScopedSaveState part(g);
    g.reduceClipRegion(above);
    draw(true, 1);
  }
  juce::Path edge;
  for (float x = its.all.getX(); x <= its.all.getRight(); x += 4) {
    const Point at(x, ripple(x, *its.line));
    edge.isEmpty() ? edge.startNewSubPath(at) : edge.lineTo(at);
  }
  // ink gathers there
  for (const auto &[wide, much] : {std::pair{9.0f, .07f}, {4.0f, .14f}, {1.5f, .5f}}) {
    g.setColour(colour(its.look).withAlpha(much));
    g.strokePath(edge, juce::PathStrokeType(wide));
  }
}

// From one to the other each point goes its own way, and the tab leads: what's furthest from it
// comes last. With none before, or none after, it comes out of its tile, or goes back into it.
std::vector<Point> River::outline(const Scene &its) const {
  std::vector<Point> to;
  if (!its.tab.isEmpty() && !its.box.isEmpty()) {
    const Area tab = tabOf(its);
    const auto shape = [&](float right) {
      return pointsOf(flow(tab, its.box.withRight(right), manner.corner), tab);
    };
    // While its right side passes under the tab, from how it flows before to how it does after,
    // which are far apart.
    const float right = its.box.getRight(),
                before = std::max(its.narrow.getRight(), tab.getX() - kPast),
                after = std::min(its.wide.getRight(), tab.getRight() + kBend + manner.corner + 1);
    if (!its.wide.isEmpty() && before < right && right < after) {
      const std::vector<Point> other = shape(after);
      to = shape(before);
      for (size_t k = 0; k < to.size(); k++)
        to[k] += (other[k] - to[k]) * ((right - before) / (after - before));
    } else
      to = shape(right);
  }
  if (its.way >= 1) return to;
  if (to.empty() && its.from.empty()) return {};
  const auto tile = [](const std::vector<Point> &of) { return shut(tileIn(of), 12); };
  return between(its.from.empty() ? tile(to) : its.from, to.empty() ? tile(its.from) : to, its.way,
                 .38f);
}

juce::Colour River::windowColour() const { return kSheet; }

// As far from its button all round, so the shoulders go with the button's own ends.
juce::Path River::hanging(Area button, Area window, float way) const {
  if (window.isEmpty() || way <= 0) return {};
  constexpr float kOff = kAside, kTile = 12;
  const float end = std::min(button.getWidth(), button.getHeight()) / 2,
              round = kOff + (button.getHeight() > 40 ? kTile : end);
  const Area tab = button.expanded(kOff).withBottom(window.getY());
  const juce::Path whole = flow(tab, window, manner.corner, .36f, round);
  if (way >= 1) return whole;
  const std::vector<Point> to = pointsOf(whole, tab, round);
  return closed(between(shut(button, end - .5f), to, way, 0));
}

void River::hangs(juce::Graphics &g, Area button, Area window, float way) const {
  Theme::hangs(g, button, window, way);
  const juce::Path shape = hanging(button, window, way);
  if (shape.isEmpty()) return;
  const float top = shape.getBounds().getY(), foot = std::max(top + 1, window.getY());
  const juce::Graphics::ScopedSaveState whole(g);
  g.reduceClipRegion(shape);
  // inked like its button, as far as the window
  for (const auto &[wide, much] : {std::pair{6.0f, .08f}, {1.8f, .55f}}) {
    g.setGradientFill({ink_.withAlpha(much), 0, top, ink_.withAlpha(0.0f), 0, foot + 8, false});
    g.strokePath(shape, juce::PathStrokeType(wide));
  }
}

// ---- boxes ----

void River::panel(juce::Graphics &g, Area area, Tone edge) const {
  g.setColour(colour(kPanel));
  if (!clear_) g.fillRoundedRectangle(area, manner.corner);  // else `ground` has drawn it
  if (edge == kLine || edge == kAccent) return;  // the flow marks the one in use
  g.setColour(colour(edge));
  g.drawRoundedRectangle(area.reduced(.8f), manner.corner - .8f, 1.6f);
}

void River::window(juce::Graphics &g, Area area, Tone edge) const {
  sheet(g, area);
  if (edge == kEdge) return;
  g.setColour(colour(edge));
  g.drawRoundedRectangle(area.reduced(.8f), manner.corner - .8f, 1.6f);
}

void River::sheet(juce::Graphics &g, Area area) const {
  g.setColour(kSheet);
  g.fillRoundedRectangle(area, manner.corner);
}

void River::hung(juce::Graphics &g, Area area, const juce::String &name, float in) const {
  sheet(g, area);
  capitals(g, name, 15, area.getX() + in, area.getY() + 27, 260);
}

void River::card(juce::Graphics &g, Area area, bool over) const {
  g.setColour(over ? colour(kRaised).brighter(.06f) : kDark);
  g.fillRoundedRectangle(area, 20);
  if (!over) return;
  g.setColour(colour(kHigh));
  g.drawRoundedRectangle(area.reduced(.8f), 19.2f, 1.6f);
}

void River::foot(juce::Graphics &g, Area area) const {
  g.setColour(kStrip);
  g.fillRect(area);
}

void River::well(juce::Graphics &g, Area area) const {
  g.setColour(colour(kBack));
  g.fillRoundedRectangle(area, 8);
}

void River::engraving(juce::Graphics &g, Area area, art::Look look, juce::Colour its) const {
  const juce::Graphics::ScopedSaveState whole(g);
  juce::Path card;  // its right end, whose corner the lines go round
  card.addRoundedRectangle(area.withTop(0).withBottom(area.getBottom() + 2 * manner.corner),
                           manner.corner);
  g.reduceClipRegion(card);
  area.setWidth(area.getWidth() + kGoesOn);  // the rest is `compose`'s
  art::engrave(g, area, look, its, .4f * area.getWidth());
}

// The sound as the block before it leaves it, in that block's colour.
void River::wires(juce::Graphics &g, const std::vector<Wire> &all) const { waves(g, all); }

void River::waves(juce::Graphics &g, const std::vector<Wire> &all) {
  constexpr int kLines = 4;
  // `kEnds`: how long it takes to swell, and to die away; `kApart`: from a tile to it
  constexpr float kTall = 13, kEnds = 33, kApart = 7;
  const auto of = [](Tone tone) {
    return juce::Colour(kWindow.colours[static_cast<size_t>(tone)]);
  };
  for (const Wire &each : all) {
    const juce::Graphics::ScopedSaveState whole(g);
    if (!g.reduceClipRegion(each.path.getBounds().expanded(2, 22).getSmallestIntegerContainer()))
      continue;
    const std::optional<Live> &live = each.live;
    // `before`: the + stands closer than a tile
    const bool last = &each == &all.back(), before = &each + 1 == &all.back();
    const float wide = each.to - each.from - (before ? kApart : 0);
    const juce::Colour its = last          ? of(kText2)
                             : each.guitar ? of(kText)
                                           : art::colourOf(each.after);
    g.setColour(its);
    if (last || wide < 20 || all.size() == 2) {  // `all`: nothing in the chain yet
      g.strokePath(each.path, juce::PathStrokeType(1.5f));
      continue;
    }
    const int swings = std::max(2, juce::roundToInt(wide / 33)), steps = (live ? 16 : 45) * swings;
    const float ends = std::min(.5f, kEnds / wide);
    for (int k = kLines - 1; k >= 0; k--) {  // turned down, line by line
      const float much = 1 - .27f * static_cast<float>(k);
      juce::Path wave;
      for (int j = 0; j <= steps; j++) {
        const float u = static_cast<float>(j) / static_cast<float>(steps),
                    turn = juce::MathConstants<float>::twoPi * static_cast<float>(swings) * u;
        const float swell = std::pow(std::sin(juce::MathConstants<float>::halfPi *
                                              std::min(1.0f, std::min(u, 1 - u) / ends)),
                                     .6f);
        const auto left = [&](float s, float guitar) {
          return each.guitar ? guitar * s : played(each.after, s);
        };
        float high = 0;
        if (live) {  // wilder the harder it's played
          const float l = live->loud, s = std::sin(turn - 7 * live->clock);
          high = live->open * (.28f + .95f * l) * (each.guitar ? .6f * s : left(s * (.5f + l), 1)) +
                 .3f * l * l * std::sin(2.7f * turn + 11 * live->clock + static_cast<float>(k));
        } else {
          high = left(std::sin(turn), .45f);
        }
        const Point at(each.from + 1 + (wide - 2) * u, each.y - kTall * much * swell * high);
        if (j == 0)
          wave.startNewSubPath(at);
        else
          wave.lineTo(at);
      }
      g.setColour(its.withAlpha(.95f - .2f * static_cast<float>(k)));
      g.strokePath(wave, {k == 0 ? 1.7f : .9f,
                          live ? juce::PathStrokeType::mitered : juce::PathStrokeType::curved,
                          juce::PathStrokeType::rounded});
    }
  }
}

// The picture is of a window 1280 wide with these six blocks, a tile every 132, and has no waves of
// its own.
void River::onPicture(juce::Graphics &g, Area area, const std::optional<Live> &live) {
  using art::Look;
  const float y = 99;
  std::vector<Wire> all;
  float from = 86, next = 166;
  bool guitar = true;
  Look before = Look::other;
  const auto to = [&](float x) {
    all.push_back({{}, from, x, y, before, guitar, live});
    all.back().path.startNewSubPath(from, y);
    all.back().path.lineTo(x, y);
  };
  // the second is bypassed
  for (const Look each :
       {Look::fuzz, Look::fuzz, Look::overdrive, Look::amp, Look::cab, Look::eq}) {
    to(next - 33);
    from = next + 33;
    next += 132;
    before = each;
    guitar = false;
  }
  to(1176);
  from = 1220;
  to(1238);
  const juce::Graphics::ScopedSaveState whole(g);
  g.addTransform(
      juce::AffineTransform::scale(area.getWidth() / 1280).translated(area.getPosition()));
  waves(g, all);
}

// ---- what a hand turns and presses: on is inked, and off an outline ----

juce::Colour River::ink() const { return window_ == nullptr ? ink_ : colour(kHigh); }

// What can be pressed: an outline, and enough behind it to keep the art off its words.
void River::paper(juce::Graphics &g, Area area, float corner) const {
  g.setColour(colour(kBack).withAlpha(.55f));
  g.fillRoundedRectangle(area, corner);
  g.setColour(kGrey.withAlpha(.36f));
  g.drawRoundedRectangle(area.reduced(.6f), corner - .6f, 1.1f);
}

// On, or pressed: a little more ink at the edge.
void River::inked(juce::Graphics &g, Area area, float corner, juce::Colour its, float much) const {
  g.setColour(its.withAlpha(much));
  g.fillRoundedRectangle(area, corner);
  g.setColour(its.withAlpha(std::min(1.0f, .25f + 1.2f * much)));
  g.drawRoundedRectangle(area.reduced(.6f), corner - .6f, 1.2f);
}

// Where the keys go: a pale line, which no ink is.
void River::focus(juce::Graphics &g, Area area, float corner) const {
  g.setColour(colour(kText));
  g.drawRoundedRectangle(area.reduced(.9f), corner < 0 ? manner.small : corner, 1.8f);
}

void River::lever(juce::Graphics &g, Area slot, int places, float at, bool lit) const {
  const bool flat = slot.getWidth() > slot.getHeight();
  const float corner = std::min(slot.getWidth(), slot.getHeight()) / 2;
  paper(g, slot, corner);
  const juce::Colour its = colour(lit ? kHigh : kText3);
  if (lit) {
    g.setColour(its.withAlpha(.24f));
    g.fillRoundedRectangle(slot, corner);
  }
  const Area way = slot.reduced(3);
  const float step = (flat ? way.getWidth() : way.getHeight()) / static_cast<float>(places);
  const Area thumb = flat ? way.withWidth(step).translated(step * at, 0)
                          : way.withHeight(step).translated(0, step * at);
  const float round = std::min(thumb.getWidth(), thumb.getHeight()) / 2;
  g.setColour(its);
  if (lit)
    g.fillRoundedRectangle(thumb, round);
  else
    g.drawRoundedRectangle(thumb.reduced(.7f), round - .7f, 1.4f);
}

void River::chosen(juce::Graphics &g, Area area, juce::Colour) const {
  g.setColour(kSheet);
  g.fillRoundedRectangle(area, manner.tileCorner);
}

void River::several(juce::Graphics &g, Area area, float each, Area lit, bool still) const {
  const float corner = std::min(manner.small, each / 2);
  paper(g, area, corner);
  if (!lit.isEmpty()) inked(g, lit, corner, still ? kGrey : ink(), .34f);
}

void River::level(juce::Graphics &g, Area area, float full, float highest, float line,
                  Tone tone) const {
  const bool past = highest > line, up = area.getHeight() > area.getWidth();
  const float round = std::min(area.getWidth(), area.getHeight()) / 2;
  const auto mark = [&](float at, float over) {
    g.fillRect(
        up ? area.withHeight(1.5f)
                 .withY(area.getBottom() - 1.5f - (area.getHeight() - 1.5f) * at)
                 .expanded(over, 0)
           : area.withWidth(1.5f).translated((area.getWidth() - 1.5f) * at, 0).expanded(0, over));
  };
  {
    juce::Path tube;
    tube.addRoundedRectangle(area, round);
    g.setColour(colour(kWell));
    g.fillPath(tube);
    const juce::Graphics::ScopedSaveState whole(g);
    g.reduceClipRegion(tube);
    g.setColour(colour(tone));
    g.fillRect(up ? area.withTrimmedTop(area.getHeight() * (1 - full))
                  : area.withWidth(area.getWidth() * full));
    g.setColour(colour(past ? kWarning : kText));
    if (highest > 0) mark(highest, 0);
  }
  g.setColour(colour(past ? kWarning : kText2));
  if (line <= 1) mark(line, 3);
}

void River::ring(juce::Graphics &g, Point centre, float radius, juce::Colour its, bool full,
                 float down) const {
  g.setColour(colour(kBack).withAlpha(.45f));
  g.fillEllipse(disc(centre, radius - 1));
  if (full) {
    g.setColour(its.withAlpha(.16f));
    g.fillEllipse(disc(centre, radius - 1));
  }
  g.setColour(its.withAlpha(full ? 1.0f : .85f));
  g.drawEllipse(disc(centre, radius - 1), 2);
  g.setColour(its.withAlpha(full ? .6f : .45f));
  g.drawEllipse(disc(centre, .78f * radius), 1.3f);
  g.setColour(its.withAlpha(full ? 1.0f : .3f * down));
  if (full || down > 0) g.fillEllipse(disc(centre, .54f * radius * (1 - .12f * down)));
}

// It is its own lamp: two rings, full when it's on.
void River::stomp(juce::Graphics &g, Point centre, float radius, bool lit, bool over,
                  float down) const {
  const juce::Colour its = colour(lit ? kHigh : kText3);
  ring(g, centre, radius, over ? its.brighter(.25f) : its, lit, down);
}

void River::mute(juce::Graphics &g, Point centre, bool on, bool over, float down) const {
  const juce::Colour its = colour(on ? kError : kText3);
  ring(g, centre, 13, over ? its.brighter(.25f) : its, on, down);
  centred(g, on ? "Muted" : "Mute", text(12, on), on ? kError : kText2, centre.x, centre.y + 31,
          60);
}

// The art's own lines, drawn out towards where it points, where its colour gathers too; round it a
// pencil's line, as far as it's turned.
void River::drawRotarySlider(juce::Graphics &g, int x, int y, int width, int height, float place,
                             float start, float end, juce::Slider &slider) {
  const Point centre = juce::Rectangle<int>(x, y, width, height).toFloat().getCentre();
  const float half = static_cast<float>(juce::jmin(width, height)) / 2,
              part = half > 32 ? 1.0f : .8f;
  const float all =
      std::min(half, static_cast<float>(slider.getProperties().getWithDefault("name from", 1000)) -
                         centre.y);
  const bool on = slider.isEnabled(), held = slider.isMouseOverOrDragging(),
             keys = slider.hasKeyboardFocus(true);
  const juce::Colour its = !on ? colour(kEdge) : window_ == nullptr ? kGrey : colour(kHigh);
  const float angle = start + place * (end - start),
              zero = slider.getProperties().contains("centred") ? (start + end) / 2 : start;
  const float low = std::min(zero, angle), high = std::max(zero, angle);
  // of the pencil, and of the knob in its dark border
  const float line = all - 1.6f, edge = line - 3.6f * part;
  const auto fill = [&](float radius) { g.fillEllipse(disc(centre, radius)); };
  g.setColour(colour(kWell).interpolatedWith(its, .1f));
  fill(line);
  g.setColour(colour(kWell).withAlpha(.62f));
  fill(edge);
  const Point at = centre.getPointOnCircumference(.62f * edge, angle);
  const float more = held ? 1.35f : 1;
  juce::ColourGradient glow(its.withAlpha(.46f * more), at, its.withAlpha(.1f * more),
                            at.translated(1.5f * edge, 0), true);
  glow.addColour(.45, its.withAlpha(.22f * more));
  g.setGradientFill(glow);
  fill(edge);
  const int lines = all > 32 ? 5 : 4;
  constexpr int kSteps = 120;
  for (int k = 1; k <= lines; k++) {
    const float in = static_cast<float>(k) / static_cast<float>(lines),
                radius = edge * (1 - .76f * in),
                pull = .3f * edge * std::sin(juce::MathConstants<float>::pi * .92f * in);
    juce::Path round, turned;
    bool was = false;
    for (int i = 0; i <= kSteps; i++) {
      const float way = start + juce::MathConstants<float>::twoPi * static_cast<float>(i) / kSteps,
                  away = std::remainder(way - angle, juce::MathConstants<float>::twoPi);
      const Point to = centre.getPointOnCircumference(
          std::min(edge - 2, radius + pull * std::exp(-away * away / .16f)), way);
      i == 0 ? round.startNewSubPath(to) : round.lineTo(to);
      const bool now = way >= low && way <= high;
      if (now) was ? turned.lineTo(to) : turned.startNewSubPath(to);
      was = now;
    }
    g.setColour(its.withAlpha(.13f));
    g.strokePath(round, juce::PathStrokeType(1.1f * part));
    g.setColour(its.withAlpha(.29f));
    g.strokePath(turned, juce::PathStrokeType(1.1f * part));
  }
  g.setColour(keys ? colour(kText) : its.withAlpha(held ? .6f : .28f));
  g.drawEllipse(disc(centre, line), 1.2f * part);
  if (high - low > .02f) {
    juce::Path arc;
    arc.addCentredArc(centre.x, centre.y, line, line, 0, low, high, true);
    g.setColour(its);
    g.strokePath(arc, {2.9f * part, juce::PathStrokeType::curved, juce::PathStrokeType::rounded});
  }
  g.setColour(colour(on ? kText : kText3));
  g.fillEllipse(disc(centre.getPointOnCircumference(.7f * edge, angle), 3.5f * part));
}

// Upright: a pill in its groove.
void River::drawLinearSlider(juce::Graphics &g, int x, int y, int width, int height, float place,
                             float, float, juce::Slider::SliderStyle, juce::Slider &slider) {
  const float middle = static_cast<float>(x) + static_cast<float>(width) / 2;
  const Area groove = juce::Rectangle<int>(x, y, width, height)
                          .toFloat()
                          .withSizeKeepingCentre(4, static_cast<float>(height) + 6);
  g.setColour(colour(kBack));
  g.fillRoundedRectangle(groove, 2);
  const bool over = slider.isMouseOverOrDragging() || slider.hasKeyboardFocus(true);
  const juce::Colour its = window_ == nullptr ? kGrey : colour(kHigh);
  g.setColour(over ? its.brighter(.3f) : its);
  g.fillRoundedRectangle(Area(22, kFaderThumb).withCentre({middle, place}), kFaderThumb / 2);
}

void River::drawButtonBackground(juce::Graphics &g, juce::Button &button, const juce::Colour &,
                                 bool over, bool down) {
  const Area area = button.getLocalBounds().toFloat();
  const bool on = button.getToggleState(),
             bare = button.getProperties()["quiet"] || button.getProperties()["one of several"];
  if (!bare) {
    const bool can = button.isEnabled();
    paper(g, area, manner.small);
    if (const float much = can && down ? .46f : on ? .34f : can && over ? .14f : 0; much > 0)
      inked(g, area, manner.small, ink(), much);
  }
  if (button.hasKeyboardFocus(true)) focus(g, area);
}

}  // namespace player
