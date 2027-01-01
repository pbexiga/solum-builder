#include "passing.h"

#include <algorithm>
#include <cmath>

#include "widgets.h"

namespace player {
namespace {

using Area = juce::Rectangle<float>;
constexpr float kLow = 4, kDim = .16f;  // how far down a card is while it moves, and how dark

double now() { return juce::Time::getMillisecondCounterHiRes() / 1000; }

float eased(double t) {  // slow, fast, slow
  t = std::clamp(t, 0.0, 1.0);
  return static_cast<float>(t < .5 ? 4 * t * t * t : 1 - std::pow(2 - 2 * t, 3) / 2);
}

}  // namespace

juce::Image photographed(juce::Component &what, juce::Rectangle<int> in, const juce::Component &like) {
  const juce::ComponentPeer *peer = like.getPeer();
  const auto scale = static_cast<float>(peer == nullptr ? 1 : peer->getPlatformScaleFactor()) * juce::Component::getApproximateScaleFactorForComponent(&like);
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
  if (lasts > 0) startTimerHz(60);
  else moved_();
}

void Passing::slide(Cards before, Cards after, float by, double lasts) {
  const bool joins = slides() && juce::approximatelyEqual(std::abs(by), std::abs(by_));
  const float at = joins ? off() : 0;
  if (!joins) cards_ = std::move(before);
  for (Card &each : cards_) each.along -= by;
  std::erase_if(cards_, [by](const Card &each) { return std::abs(each.along) < std::abs(by) / 2; });  // it's the one that comes back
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
  return id == to_ ? from + (1 - from) * eased((way_ - .3) / .7) : from * (1 - eased(way_ / .7));
}

float Passing::off() const { return slid_ >= 1 ? 0 : began_ * (1 - eased(slid_)); }

void Passing::draw(juce::Graphics &g) const {
  const auto down = static_cast<float>(std::min(1.0, std::min(slid_, 1 - slid_) / .18));
  for (const Card &card : cards_) {
    const Theme &theme = *card.theme;
    const float used = card.id == 0 ? 0 : inUse(card.id), raised = static_cast<float>(theme.manner.rises) * used - kLow * down;
    const juce::Graphics::ScopedSaveState kept(g);
    g.addTransform(theme.swollen(card.area, used).translated(off() + card.along - raised, -raised));
    for (const Area &box : card.boxes) theme.sides(g, box, raised);
    g.setOpacity(1);
    g.drawImage(card.picture, card.area);
    for (const Area &box : card.boxes) theme.shade(g, box, kDim * down);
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
  picture_ = photographed(what, gone ? what.getLocalBounds() : area - getParentComponent()->getLocalPoint(&what, juce::Point<int>()), *this);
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
}

void Drop::timerCallback() {
  if (where_ != nullptr) {  // only now is all of it in its place
    if (comes_ == nullptr) return stop();
    photograph(*comes_, where_());
    toFront(false);  // of what has come with it
    where_ = nullptr;
    since_ = now();
  }
  const Theme::Manner &manner = themeOf(*this).manner;
  way_ = (now() - since_) / (comes_ != nullptr ? manner.drops : manner.lifts);
  if (way_ >= 1) return stop();
  repaint();
}

void Drop::paint(juce::Graphics &g) {
  if (picture_.isNull()) return;
  const float out = comes_ != nullptr ? 1 - eased(way_) : eased(way_);
  g.drawImage(picture_, area_.toFloat().translated(0, -out * static_cast<float>(area_.getHeight())) - getPosition().toFloat());
}

}  // namespace player
