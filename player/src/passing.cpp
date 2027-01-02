#include "passing.h"

#include <algorithm>
#include <cmath>

#include "widgets.h"

namespace player {
namespace {

using Area = juce::Rectangle<float>;
constexpr float kLow = 4, kDim = .16f;  // how far down a card is while it moves, and how dark

double now() { return juce::Time::getMillisecondCounterHiRes() / 1000; }

}  // namespace

juce::Image photographed(juce::Component &what, juce::Rectangle<int> in,
                         const juce::Component &like) {
  const float scale =
      screenScale(like) * juce::Component::getApproximateScaleFactorForComponent(&like);
  return what.createComponentSnapshot(in, true, scale);
}

// ---- from block to block ----

void Passing::choose(int id, double lasts) {
  std::map<int, float> from{{to_, inUse(to_)}, {id, inUse(id)}};
  for (const auto &[each, much] : from_) from[each] = inUse(each);
  from_ = std::move(from);
  to_ = id;
  lasts_ = lasts;
  since_ = now();
  way_ = lasts > 0 ? 0 : 1;
  if (lasts > 0)
    startTimerHz(60);
  else
    moved_();
}

void Passing::slide(Cards before, Cards after, float by, double lasts) {
  const bool joins = slides() && juce::approximatelyEqual(std::abs(by), std::abs(by_));
  const float at = joins ? off() : 0;
  if (!joins) cards_ = std::move(before);
  for (Card &each : cards_) each.along -= by;
  // it's the one that comes back
  std::erase_if(cards_, [by](const Card &each) { return std::abs(each.along) < std::abs(by) / 2; });
  for (Card &each : after) cards_.push_back(std::move(each));
  by_ = by;
  began_ = at + by;
  slideLasts_ = lasts;
  slidSince_ = now();
  slid_ = 0;
  startTimerHz(60);
}

void Passing::stop() {
  stopTimer();
  way_ = slid_ = 1;
  from_.clear();
  cards_.clear();
  moved_();
}

void Passing::timerCallback() {
  const double at = now();
  if (way_ < 1) way_ = (at - since_) / lasts_;
  if (slid_ < 1) slid_ = (at - slidSince_) / slideLasts_;
  if (way_ >= 1 && slid_ >= 1) return stop();
  if (slid_ >= 1) cards_.clear();
  moved_();
}

float Passing::inUse(int id) const {
  if (way_ >= 1) return id == to_ ? 1.0f : 0.0f;
  const auto found = from_.find(id);
  const float from = found == from_.end() ? 0 : found->second;
  return id == to_ ? from + (1 - from) * Theme::eased((way_ - .3) / .7)
                   : from * (1 - Theme::eased(way_ / .7));
}

float Passing::off() const { return slid_ >= 1 ? 0 : began_ * (1 - Theme::eased(slid_)); }

void Passing::draw(juce::Graphics &g) const {
  const auto down = static_cast<float>(std::min(1.0, std::min(slid_, 1 - slid_) / .18));
  for (const Card &card : cards_) {
    const Theme &theme = *card.theme;
    const float used = card.id == 0 ? 0 : inUse(card.id),
                raised = static_cast<float>(theme.manner.rises) * used - kLow * down;
    const juce::Graphics::ScopedSaveState kept(g);
    g.addTransform(theme.swollen(card.area, used).translated(off() + card.along - raised, -raised));
    for (const Area &box : card.boxes) theme.sides(g, box, raised);
    g.setOpacity(1);
    g.drawImage(card.picture, card.area);
    for (const Area &box : card.boxes) theme.shade(g, box, kDim * down);
  }
}

// ---- one shape ----

void Flowing::go(const Theme::Scene &before, std::vector<juce::Point<float>> from,
                 std::vector<Picture> pictures, std::vector<Box> boxes, double lasts) {
  before_ = before;
  from_ = std::move(from);
  pictures_ = std::move(pictures);
  boxes_ = std::move(boxes);
  lasts_ = lasts;
  since_ = 0;
  way_ = 0;
  startTimerHz(60);
  moved_();
}

void Flowing::stop() {
  stopTimer();
  if (!moves()) return;
  way_ = 1;
  pictures_.clear();
  moved_();
  boxes_.clear();
}

bool Flowing::has(const juce::Component *box) const {
  return moves() && std::any_of(boxes_.begin(), boxes_.end(),
                                [box](const Box &each) { return each.box == box; });
}

// Two of the same are both wholly seen halfway, so that their words don't grow faint.
float Flowing::seen(const Picture &its) const {
  if (its.comes) return its.stays ? Theme::eased(way_ / .6) : Theme::comes(way_);
  return its.from * (its.stays ? 1 - Theme::eased((way_ - .4) / .6) : Theme::goes(way_));
}

std::vector<Flowing::Picture> Flowing::left() const {
  std::vector<Picture> out;
  for (Picture each : pictures_) {
    each.from = seen(each);
    each.comes = false;
    if (each.from > .02f) out.push_back(std::move(each));
  }
  return out;
}

void Flowing::fill(Theme::Scene &its) const {
  if (!moves()) return;
  its.way = static_cast<float>(way_);
  its.from = from_;
  its.oldLook = before_.look;
  its.oldLit = before_.lit;
  its.oldMuch = before_.oldMuch;
}

void Flowing::draw(juce::Graphics &g) const {
  for (const Picture &each : pictures_) {
    const float much = seen(each);
    if (much <= 0) continue;
    g.setOpacity(much);
    g.drawImage(each.image, each.area);
  }
  g.setOpacity(1);
}

void Flowing::timerCallback() {
  const double at = now();
  if (since_ <= 0) since_ = at;  // what it took to get ready isn't its time
  const double way = (at - since_) / lasts_;
  if (way >= 1) return stop();
  way_ = way;
  moved_();
}

// ---- a colour that runs out, or in ----

const Draining::Each *Draining::of(int id) const {
  const auto its =
      std::find_if(all_.begin(), all_.end(), [id](const Each &each) { return each.id == id; });
  return its == all_.end() ? nullptr : &*its;
}

float Draining::full(const Each &its) const {
  if (its.since <= 0) return its.from;
  const float to = its.on ? 1 : 0, far = std::abs(to - its.from);
  return far <= 0
             ? to
             : its.from + (to - its.from) * Theme::eased((at_ - its.since) / (lasts(its) * far));
}

// Switched back on the way, it turns round where it is.
void Draining::turn(Each its) {
  const Each *before = of(its.id);
  its.from = before != nullptr ? full(*before) : its.on ? 0 : 1;
  std::erase_if(all_, [&](const Each &each) { return each.id == its.id; });
  all_.push_back(std::move(its));
  begun_ = false;
}

void Draining::begin() {
  if (all_.empty() || begun_) return;
  begun_ = true;
  drawn_ = false;
  began_ = now();
  startTimerHz(60);
  moved_();
}

void Draining::stop() {
  stopTimer();
  if (all_.empty()) return;
  for (const Each &each : all_)
    if (each.box != nullptr) each.box->setAlpha(1);
  all_.clear();
  begun_ = false;
  moved_();
}

bool Draining::has(const juce::Component *box) const {
  return begun_ &&
         std::any_of(all_.begin(), all_.end(), [box](const Each &each) { return each.box == box; });
}

void Draining::timerCallback() {
  constexpr double kReady = .2;  // what the first picture takes isn't its time, if it comes by then
  if (!drawn_ && now() - began_ < kReady) return;
  at_ = now();
  for (Each &each : all_)
    if (each.since <= 0) each.since = at_;
  const auto there = [this](const Each &each) {
    return std::abs(full(each) - (each.on ? 1.0f : 0.0f)) < .001f;
  };
  if (std::all_of(all_.begin(), all_.end(), there)) return stop();
  moved_();
}

void Draining::draw(juce::Graphics &g, const std::function<float(const Each &)> &line) const {
  drawn_ = true;
  g.setOpacity(1);
  for (const Each &each : all_) {
    if (!has(each.box) || each.box == nullptr) continue;
    const juce::Path above = Theme::filled(each.area, line(each));
    juce::Path below = above;
    below.addRectangle(each.area);
    below.setUsingNonZeroWinding(false);
    for (const auto &[shape, picture] :
         {std::pair<const juce::Path *, const juce::Image *>{&above, &each.full},
          {&below, &each.empty}}) {
      const juce::Graphics::ScopedSaveState whole(g);
      if (g.reduceClipRegion(*shape)) g.drawImage(*picture, each.area);
    }
  }
}

// ---- from under the top bar ----

Drop::Drop() {
  setInterceptsMouseClicks(false, false);
  setAccessible(false);
  setVisible(false);
}

void Drop::photograph(juce::Component &what, juce::Rectangle<int> area) {
  area_ = area;
  const bool gone = what.getParentComponent() == nullptr;  // then `area` was all of it
  picture_ =
      photographed(what,
                   gone ? what.getLocalBounds()
                        : area - getParentComponent()->getLocalPoint(&what, juce::Point<int>()),
                   *this);
}

void Drop::come(juce::Component &what, std::function<juce::Rectangle<int>()> area) {
  stop();
  comes_ = &what;
  where_ = std::move(area);
  what.setAlpha(0);
  begin();
}

void Drop::go(juce::Component &what, juce::Rectangle<int> area) {
  stop();
  photograph(what, area);
  begin();
}

void Drop::begin() {
  way_ = 0;
  since_ = now();
  setVisible(true);
  toFront(false);
  startTimerHz(60);
  repaint();
}

void Drop::stop() {
  stopTimer();
  if (comes_ != nullptr) comes_->setAlpha(1);
  comes_ = nullptr;
  where_ = nullptr;
  picture_ = {};
  way_ = 1;
  setVisible(false);
  if (moved) moved();
}

float Drop::out() const { return static_cast<float>(comes_ != nullptr ? way_ : 1 - way_); }

void Drop::timerCallback() {
  if (where_ != nullptr) {  // only now is all of it in its place
    if (comes_ == nullptr) return stop();
    photograph(*comes_, where_());
    toFront(false);  // of what has come with it
    where_ = nullptr;
    since_ = now();
  }
  const Theme::Manner &manner = themeOf(*this).manner;
  const double comes = manner.drops > 0 ? manner.drops : manner.opens,
               goes = manner.drops > 0 ? manner.lifts : manner.closes;
  way_ = (now() - since_) / (comes_ != nullptr ? comes : goes);
  if (way_ >= 1) return stop();
  if (moved) moved();
  repaint();
}

void Drop::paint(juce::Graphics &g) {
  if (picture_.isNull()) return;
  const Theme &theme = themeOf(*this);
  if (theme.manner.flows > 0) {
    const juce::Point<float> at = getPosition().toFloat();
    const float much = Theme::body(out());
    // the button is over it, and what's beside that is the window's to draw
    const juce::Graphics::ScopedSaveState below(g);
    g.reduceClipRegion(getLocalBounds().withTop(button.getBottom() - getY()));
    const juce::Path shape = theme.hanging(button.toFloat() - at, area_.toFloat() - at, out());
    theme.hangs(g, button.toFloat() - at, area_.toFloat() - at, out());
    if (much <= 0 || shape.isEmpty()) return;
    const juce::Graphics::ScopedSaveState whole(g);
    g.reduceClipRegion(shape);
    g.setOpacity(much);
    return g.drawImage(picture_, area_.toFloat() - at);
  }
  if (theme.manner.drops <= 0) {  // as Glass does
    g.setOpacity(1 - std::pow(1 - out(), 3.0f));
    return g.drawImage(picture_, area_.toFloat() - getPosition().toFloat());
  }
  const float out = comes_ != nullptr ? 1 - Theme::eased(way_) : Theme::eased(way_);
  g.drawImage(picture_,
              area_.toFloat().translated(0, -out * static_cast<float>(area_.getHeight())) -
                  getPosition().toFloat());
}

// ---- one look after another ----

Fade::Fade() {
  setInterceptsMouseClicks(false, false);
  setAccessible(false);
  setVisible(false);
  setOpaque(true);  // nothing under it is drawn meanwhile
}

void Fade::go(juce::Image before, std::function<juce::Image()> after, double lasts) {
  before_ = std::move(before);
  after_ = {};
  ask_ = std::move(after);
  lasts_ = lasts;
  way_ = 0;
  setVisible(true);
  toFront(false);
  startTimerHz(60);
  repaint();
}

void Fade::timerCallback() {
  if (ask_ != nullptr) {
    after_ = std::exchange(ask_, nullptr)();
    since_ = now();  // what that took isn't its time
    return;
  }
  way_ = (now() - since_) / lasts_;
  if (way_ < 1) return repaint();
  stopTimer();
  setVisible(false);
  before_ = after_ = {};
}

void Fade::paint(juce::Graphics &g) {
  const juce::Rectangle<float> area = getLocalBounds().toFloat();
  g.fillAll(themeOf(*this).colour(Theme::kBack));
  g.drawImage(before_, area);
  if (after_.isNull()) return;
  g.setOpacity(Theme::eased(way_));
  g.drawImage(after_, area);
}

}  // namespace player
