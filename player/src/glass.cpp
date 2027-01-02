#include "glass.h"

#include <algorithm>
#include <cmath>
#include <vector>

#include "calm.h"
#include "widgets.h"

namespace player {
namespace {

constexpr int kColours = 3;
using Bytes = std::vector<juce::uint8>;  // three to a pixel, row after row

// A sum of `count` pixels to their mean, without dividing: that's most of the time it takes.
struct Mean {
  explicit Mean(int count) : half(count / 2), times((1 << 16) / count + 1) {}
  juce::uint8 operator()(int sum) const {
    return static_cast<juce::uint8>(((sum + half) * times) >> 16);
  }
  const int half, times;
};

// The mean of each pixel and `reach` on either side, along a row.
void across(const Bytes &from, Bytes &to, int wide, int high, int reach) {
  const Mean mean(2 * reach + 1);
  // the row, its ends going on
  Bytes longer(static_cast<size_t>((wide + 2 * reach + 1) * kColours));
  for (int y = 0; y < high; y++) {
    const juce::uint8 *row = from.data() + y * wide * kColours;
    std::copy_n(row, wide * kColours, longer.data() + reach * kColours);
    for (int k = 0; k <= reach; k++) {
      if (k < reach) std::copy_n(row, kColours, longer.data() + k * kColours);
      std::copy_n(row + (wide - 1) * kColours, kColours,
                  longer.data() + (reach + wide + k) * kColours);
    }
    const juce::uint8 *goes = longer.data(), *comes = goes + (2 * reach + 1) * kColours;
    juce::uint8 *out = to.data() + y * wide * kColours;
    int sums[kColours] = {};
    for (const juce::uint8 *at = goes; at < comes; at += kColours)
      for (int c = 0; c < kColours; c++) sums[c] += at[c];
    for (int x = 0; x < wide; x++, goes += kColours, comes += kColours, out += kColours)
      for (int c = 0; c < kColours; c++) {
        out[c] = mean(sums[c]);
        sums[c] += comes[c] - goes[c];
      }
  }
}

// And down the columns, all of them at once.
void down(const Bytes &from, Bytes &to, int wide, int high, int reach) {
  const int each = wide * kColours;
  const Mean mean(2 * reach + 1);
  const auto row = [&](int y) { return from.data() + std::clamp(y, 0, high - 1) * each; };
  std::vector<int> sums(static_cast<size_t>(each));
  for (int y = -reach; y <= reach; y++)
    for (int x = 0; x < each; x++) sums[static_cast<size_t>(x)] += row(y)[x];
  for (int y = 0; y < high; y++) {
    juce::uint8 *out = to.data() + y * each;
    const juce::uint8 *comes = row(y + reach + 1), *goes = row(y - reach);
    int *sum = sums.data();
    for (int x = 0; x < each; x++) {
      out[x] = mean(sum[x]);
      sum[x] += comes[x] - goes[x];
    }
  }
}

}  // namespace

void blur(juce::Image &image, float size) {
  const int wide = image.getWidth(), high = image.getHeight();
  // three boxes as wide as the curve
  const int reach = juce::roundToInt((std::sqrt(4 * size * size + 1) - 1) / 2);
  if (reach < 1 || wide < 1 || high < 1) return;
  juce::Image::BitmapData pixels(image, juce::Image::BitmapData::readWrite);
  Bytes one(static_cast<size_t>(wide * high * kColours)), other(one.size());
  const auto each = [&](auto &&what) {
    for (int y = 0; y < high; y++)
      for (int x = 0; x < wide; x++)
        what(pixels.getPixelPointer(x, y), one.data() + (y * wide + x) * kColours);
  };
  each([](const juce::uint8 *pixel, juce::uint8 *kept) { std::copy_n(pixel, kColours, kept); });
  for (int time = 0; time < 3; time++) {
    across(one, other, wide, high, reach);
    down(other, one, wide, high, reach);
  }
  each([](juce::uint8 *pixel, const juce::uint8 *kept) { std::copy_n(kept, kColours, pixel); });
}

Glass::Glass(std::function<void(juce::Graphics &)> behind) : behind_(std::move(behind)) {
  setInterceptsMouseClicks(false, false);
  setAccessible(false);
  setVisible(false);
}

Glass::~Glass() { cancelPendingUpdate(); }

void Glass::cover(juce::Rectangle<int> area) {
  area_ = area;
  on_ = true;
  triggerAsyncUpdate();
}

void Glass::uncover() {
  if (!std::exchange(on_, false)) return;
  cancelPendingUpdate();
  come(false);
}

void Glass::handleAsyncUpdate() {
  if (area_.isEmpty()) return;
  // in its own pixels, not the screen's: blurred, the difference can't be seen
  picture_ = juce::Image(juce::Image::RGB, area_.getWidth(), area_.getHeight(), false,
                         juce::SoftwareImageType());
  {
    juce::Graphics g(picture_);
    g.setOrigin(-area_.getX(), -area_.getY());
    behind_(g);
  }
  blur(picture_, Theme::kGlassBlurs);
  juce::Graphics(picture_).fillAll(
      themeOf(*this).colour(Theme::kBack).withAlpha(Theme::kGlassFades));
  setBounds(area_);
  setVisible(true);
  repaint();
  if (way_ < 1) come(true);
}

void Glass::come(bool on) {
  last_ = juce::Time::getMillisecondCounterHiRes();
  if (calm())
    way_ = on ? 1 : 0;
  else
    startTimerHz(60);
  show();
}

void Glass::timerCallback() {
  const double now = juce::Time::getMillisecondCounterHiRes(), passed = (now - last_) / 1000;
  last_ = now;
  const Theme::Manner &manner = themeOf(*this).manner;
  way_ = std::clamp(way_ + (on_ ? passed / manner.opens : -passed / manner.closes), 0.0, 1.0);
  show();
}

void Glass::show() {
  if (on_ ? way_ >= 1 : way_ <= 0) stopTimer();
  setOpaque(way_ >= 1);  // nothing under it is then drawn
  if (way_ <= 0 && !on_) {
    setVisible(false);
    picture_ = {};
  }
  repaint();
}

void Glass::paint(juce::Graphics &g) {
  g.setOpacity(static_cast<float>(1 - std::pow(1 - way_, 3)));
  g.drawImageAt(picture_, 0, 0);
}

}  // namespace player
