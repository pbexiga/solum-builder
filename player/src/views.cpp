#include "views.h"

#include <algorithm>
#include <cmath>

#include "art.h"
#include "calm.h"

namespace player {
namespace {

using Area = juce::Rectangle<float>;
constexpr float kGap = 14, kSide = 20;  // between the two; from a box's side to its picture
constexpr float kNameWide = 76;         // of the chosen block, on the toggle, in a window as wide as it's drawn
constexpr float kDbWide = 16;           // the dB before the spectrum's picture, with the box's own margin
constexpr float kDrawnWide = 502;

juce::String cut(juce::String words, const juce::Font &font, float width) {
  const auto fits = [&](const juce::String &what) { return juce::GlyphArrangement::getStringWidth(font, what) <= width; };
  if (fits(words)) return words;
  while (words.isNotEmpty() && !fits(words.trimEnd() + "...")) words = words.dropLastCharacters(1);
  return words.trimEnd() + "...";
}

std::unique_ptr<Thrown> onOff(const juce::String &name, const juce::String &tip, bool on, std::function<void(bool)> put) {
  Control control;
  control.name = name;
  control.positions = {"Off", "On"};
  control.at = on ? 1 : 0;
  std::unique_ptr<Thrown> its = makeSwitch(control, Names::across, [put = std::move(put)](double at) { put(at > 0); });
  for (juce::Component *each : its->getChildren())
    if (auto *button = dynamic_cast<juce::Button *>(each)) button->setTooltip(tip);
  return its;
}

}  // namespace

// ---- what both are ----

View::View(const juce::String &name, juce::PropertiesFile &settings, std::function<void()> changed)
    : settings_(settings), changed_(std::move(changed)), power_(name),
      which_({"Block", "Main out"}, false, [this, name](int which) {
        main_ = which == 1;
        settings_.setValue(key("main out"), main_);
        changed_();
      }) {
  setName(name);
  open_ = settings.getBoolValue(key("open"), true);
  main_ = settings.getBoolValue(key("main out"), false);
  which_.show(main_ ? 1 : 0);
  which_.button(1).setTitle(name + ": Main out");
  which_.button(0).setTooltip(name == "Spectrum" ? "What comes out of the block chosen in the chain. 0 dB is 4.4 V at its peak" : "The block chosen in the chain: what goes in, thin, and what comes out");
  which_.button(1).setTooltip(name == "Spectrum" ? "What the sound card gets. 0 dB is the most it takes" : "What the sound card gets, in % of the most it takes");
  power_.onClick = [this] { turn(!open_); };
  addAndMakeVisible(plot_);
  addAndMakeVisible(which_);
  addAndMakeVisible(power_);
  shape(open_ ? 1 : 0);
}

void View::turn(bool open) {
  open_ = open;
  settings_.setValue(key("open"), open);
  forget();
  changed_();
}

void View::shape(float open) {
  way_ = open;
  power_.setToggleState(open_, juce::dontSendNotification);
  power_.setTooltip(open_ ? "Close it, which also saves its work" : "Open it");
  std::vector<juce::Component *> all{&which_};
  for (const auto &each : more_) all.push_back(each.get());
  for (juce::Component *each : all) {
    each->setAlpha(open);
    each->setVisible(open > 0);
  }
  plot_.setAlpha(open);
  plot_.setVisible(open > 0 && seen_.says.isEmpty() && picture().getHeight() > 10);
  setMouseCursor(open_ ? juce::MouseCursor::NormalCursor : juce::MouseCursor::PointingHandCursor);
  repaint();
}

void View::call(const juce::String &block) {
  block_ = block;
  which_.button(0).setTitle(getName() + ": " + block);
  resized();
}

void View::see(const Seen &seen) {
  if (seen == seen_) return;
  const bool other = seen.after != seen_.after || seen.in != seen_.in;
  seen_ = seen;
  if (other) forget();
  shape(way_);
}

void View::look(double passed, bool heard) {
  if (!open_) return;
  trace(passed, heard && seen_.after != nullptr);
}

Area View::area() const {
  return {kSide, 42, static_cast<float>(getWidth()) - 2 * kSide, static_cast<float>(getHeight()) - 42 - 9};
}

void View::resized() {
  const auto wide = static_cast<float>(getWidth());
  power_.setBounds(Area(wide - 38, 6, 28, 28).toNearestInt());
  which_.button(0).setButtonText(cut(block_, themeOf(*this).text(12), kNameWide + std::max(0.0f, wide - kDrawnWide)));
  float words = 0;
  for (int k = 0; k < 2; k++) words += 18 + juce::GlyphArrangement::getStringWidth(themeOf(*this).text(12), which_.button(k).getButtonText());
  which_.setBounds(114, 8, juce::roundToInt(std::ceil(words)), 24);
  placeMore(wide - 40);
  plot_.setBounds(picture().toNearestInt());
}

void View::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  theme.panel(g, getLocalBounds().toFloat());
  theme.write(g, getName().toUpperCase(), theme.title(13, false).withExtraKerningFactor(.08f), open_ ? Theme::kText : Theme::kText2, kSide, 26, 100);
  if (way_ <= 0 || area().getHeight() < 20) return;
  if (seen_.says.isNotEmpty())
    return theme.centred(g, seen_.says, theme.text(12), Theme::kText3, area().getCentreX(), area().getCentreY() + 4, area().getWidth());
  if (way_ >= 1) drawAround(g, plot_.getBounds().toFloat());
}

void View::mouseUp(const juce::MouseEvent &e) {
  if (!open_ && !e.mouseWasDraggedSinceMouseDown()) turn(true);  // anywhere on the bar
}

void View::Power::paintButton(juce::Graphics &g, bool over, bool) {
  const Theme &theme = themeOf(*this);
  theme.power(g, getLocalBounds().toFloat().getCentre(), getToggleState(), over);
  if (hasKeyboardFocus(true)) theme.focus(g, getLocalBounds().toFloat());
}

// ---- the scope ----

void Scope::forget() {
  most_ = kLeast;
  fit();
  in_.clear();
  after_.clear();
}

void Scope::trace(double passed, bool heard) {
  const bool still = after_.empty();
  in_.clear();
  after_.clear();
  if (heard) {
    const int times = seen_.after->times(), all = kSamples * times, search = kSearch * times;
    std::uint64_t end = seen_.after->count();
    if (seen_.in != nullptr) end = std::min(end, seen_.in->count());  // what comes out is written a moment later
    const auto size = static_cast<size_t>(all + search);
    const auto read = [&](const Tape &tape, std::vector<float> &x) {
      x.resize(size);
      tape.read(end, x.data(), all + search);
      double high = 0;
      for (const float each : x) high = std::max(high, static_cast<double>(std::abs(each)));
      return high;
    };
    const double after = read(*seen_.after, y_), in = seen_.in != nullptr ? read(*seen_.in, x_) : 0;
    most_ = std::max({after, in, kLeast, most_ * fromDb(-kCloser * passed)});
    fit();
    // it begins where the sound going in rises through the middle to its highest, so that a note
    // stands still; a delay ringing on by itself has only what comes out
    const std::vector<float> &by = in > .05 * after ? x_ : y_;
    size_t begins = 0;
    float best = 0;
    for (size_t j = 1; j < static_cast<size_t>(search); j++) {
      if (by[j - 1] >= 0 || by[j] < 0) continue;
      const float high = *std::max_element(by.begin() + static_cast<long>(j), by.begin() + static_cast<long>(j) + 60 * times);
      if (high <= 1.02f * best) continue;  // of two alike the first
      best = high;
      begins = j;
    }
    // two points a step, so that no peak is lost
    const size_t steps = static_cast<size_t>(std::max(1.0f, picture().getWidth()));
    const auto points = [&](const std::vector<float> &x, std::vector<float> &out) {
      for (size_t k = 0; k < steps; k++) {
        const auto from = x.begin() + static_cast<long>(begins + k * static_cast<size_t>(all) / steps), to = x.begin() + static_cast<long>(begins + (k + 1) * static_cast<size_t>(all) / steps);
        const auto [low, high] = std::minmax_element(from, to);
        out.push_back(low < high ? *low : *high);
        out.push_back(low < high ? *high : *low);
      }
    };
    if (after > 0 || in > 0) {
      points(y_, after_);
      if (seen_.in != nullptr) points(x_, in_);
    }
  }
  if (!still || !after_.empty()) redraw();
}

int Scope::down() const { return 2 * std::max(1, juce::roundToInt(area().getHeight() / 62)); }

void Scope::fit() {
  const double wanted = most_ / (down() / 2), ten = std::pow(10, std::floor(std::log10(wanted) + 1e-9));
  double each = 10 * ten;
  for (const double step : {5.0, 2.0, 1.0})
    if (wanted <= step * ten * 1.0001) each = step * ten;
  if (juce::approximatelyEqual(each, each_)) return;
  each_ = each;
  repaint();
}

juce::String Scope::say(double each, bool main) {
  if (main) return juce::String(juce::roundToInt(100 * each)) + " %/div";
  return (each < .0999 ? juce::String(juce::roundToInt(1000 * each)) + " mV" : juce::String(juce::roundToInt(10 * each) / 10.0) + " V") + "/div";
}

void Scope::drawAround(juce::Graphics &g, Area) {
  themeOf(*this).write(g, say(each_, seen_.main) + "   " + juce::String(kTime) + " ms/div", themeOf(*this).figures(11), Theme::kText3, right_ - 180, 25, 176, juce::Justification::right);
}

void Scope::draw(juce::Graphics &g, Area area) {
  const Theme &theme = themeOf(*this);
  const int rows = down();
  const float middle = area.getCentreY(), row = area.getHeight() / static_cast<float>(rows), tall = row / static_cast<float>(each_);
  std::vector<float> upright, level;
  for (int k = 0; k <= kAcross; k++) upright.push_back(area.getWidth() * static_cast<float>(k) / kAcross);
  for (int k = 0; k <= rows; k++) level.push_back(row * static_cast<float>(k));
  theme.grid(g, area, upright, level);
  g.setColour(juce::Colour(Theme::kLine));
  g.fillRect(area.withHeight(1).withY(middle));
  const auto line = [&](std::vector<float> of, juce::Colour colour, bool main) {
    for (float &each : of) each = middle - tall * each;
    theme.trace(g, area, of, colour, main);
  };
  // what goes in is dimmer beside an amp's grey
  line(in_, juce::Colour(seen_.colour == art::colourOf(art::Look::other) ? Theme::kText3 : Theme::kText2), false);
  line(after_, seen_.colour, true);
}

// ---- the spectrum ----

SpectrumView::SpectrumView(juce::PropertiesFile &settings, std::function<void()> changed)
    : View("Spectrum", settings, std::move(changed)),
      peaks_(settings.getBoolValue("peaks", true)), wide_(settings.getBoolValue("full range", false)) {
  more_.push_back(onOff("Peaks", "The highest each frequency has just been: it stands a second, then sinks", peaks_, [this](bool on) {
    peaks_ = on;
    settings_.setValue("peaks", on);
    redraw();
  }));
  more_.push_back(onOff("Full range", "20 Hz to 20 kHz, for hum and fizz. Off: 50 Hz to 10 kHz, where a guitar is", wide_, [this](bool on) {
    wide_ = on;
    settings_.setValue("full range", on);
    repaint();
  }));
  for (const auto &each : more_) addAndMakeVisible(*each);
}

void SpectrumView::placeMore(float right) {
  constexpr float kLever = 36, kApart = 14;
  for (size_t k = more_.size(); k-- > 0;) {
    const float wide = kLever + 1 + juce::GlyphArrangement::getStringWidth(themeOf(*this).text(12), k == 0 ? "Peaks" : "Full range");
    more_[k]->setBounds(Area(right - wide, 10, wide + 1, 20).toNearestInt());
    right -= wide + kApart;
  }
}

void SpectrumView::forget() { after_.clear(); }

void SpectrumView::trace(double passed, bool heard) {
  const auto flat = [this] { return *std::max_element(after_.held().begin(), after_.held().end()) < static_cast<float>(Spectrum::kFloor); };
  const bool still = flat();
  if (heard) after_.look(*seen_.after, seen_.after->count(), passed, seen_.full);
  else after_.quiet(passed);
  if (!still || !flat()) redraw();
}

Area SpectrumView::picture() const { return area().withTrimmedLeft(kDbWide).withTrimmedBottom(13); }

std::vector<float> SpectrumView::curve(const Spectrum::Curve &of, Area area) const {
  const double low = Spectrum::at(wide_ ? 20 : 50), high = Spectrum::at(wide_ ? 20000 : 10000);
  const int steps = juce::roundToInt(area.getWidth());
  std::vector<float> out;
  for (int k = 0; k <= steps; k++) {
    const double point = std::min(low + (high - low) * k / steps, Spectrum::kPoints - 1.001);
    const auto j = static_cast<size_t>(point);
    const double db = of[j] + (point - static_cast<double>(j)) * (of[j + 1] - of[j]);
    out.push_back(area.getBottom() - area.getHeight() * static_cast<float>(std::clamp((db - Spectrum::kFloor) / (Spectrum::kTop - Spectrum::kFloor), 0.0, 1.0)));
  }
  return out;
}

namespace {
float downTo(int db, Area area) { return area.getHeight() * static_cast<float>((Spectrum::kTop - db) / (Spectrum::kTop - Spectrum::kFloor)); }
}  // namespace

template <class Does> void SpectrumView::hertz(Does does) const {
  const double low = wide_ ? 20 : 50, high = wide_ ? 20000 : 10000;
  for (const auto &[at, word] : {std::pair{50, "50"}, {100, "100"}, {200, "200"}, {500, "500"}, {1000, "1k"}, {2000, "2k"}, {5000, "5k"}, {10000, "10k"}})
    if (at > low && at < high) does(static_cast<float>(std::log(at / low) / std::log(high / low)), word);
}

void SpectrumView::drawAround(juce::Graphics &g, Area area) {
  const Theme &theme = themeOf(*this);
  for (int db = -20; db > Spectrum::kFloor; db -= 20)
    theme.write(g, juce::String(db), theme.figures(10), Theme::kText3, area.getX() - 28, area.getY() + downTo(db, area) + 3.5f, 24, juce::Justification::right);
  hertz([&](float at, const char *word) { theme.centred(g, word, theme.figures(11), Theme::kText3, area.getX() + area.getWidth() * at, area.getBottom() + 15, 40); });
}

void SpectrumView::draw(juce::Graphics &g, Area area) {
  const Theme &theme = themeOf(*this);
  std::vector<float> upright, level;
  hertz([&](float at, const char *) { upright.push_back(area.getWidth() * at); });
  for (int db = -20; db > Spectrum::kFloor; db -= 20) level.push_back(downTo(db, area));
  theme.grid(g, area, upright, level);
  const std::vector<float> after = curve(after_.now(), area);
  theme.fill(g, area, after, seen_.colour);
  theme.trace(g, area, after, seen_.colour, true);
  if (peaks_) theme.trace(g, area, curve(after_.held(), area), juce::Colour(Theme::kText).withAlpha(.5f), false);
}

// ---- both ----

Views::Views(Desk &desk, Chain &chain, juce::PropertiesFile &settings)
    : desk_(desk), chain_(chain), scope_(settings, [this] { changed(); }), spectrum_(settings, [this] { changed(); }) {
  addAndMakeVisible(scope_);
  addAndMakeVisible(spectrum_);
  way_ = from_ = {scope_.isOpen() ? 1.0f : 0.0f, spectrum_.isOpen() ? 1.0f : 0.0f};
}

Seen Views::seen(bool main) {
  Seen out;
  out.main = main;
  out.colour = art::colourOf(art::Look::other);
  if (main) {
    out.after = &chain_.heard.outTape;
    return out;
  }
  out.full = fullScaleVolts(kDefaultDbu);
  if (open_ == kGuitar) {
    out.after = &chain_.heard.guitarTape;
    return out;
  }
  const Entry *its = desk_.rig().find(open_);
  if (its == nullptr) out.says = "Choose a block in the chain.";
  else if (its->out) out.says = "Taken out: no sound goes through it.";
  else if (its->problem.isNotEmpty()) out.says = "It can't be played: the sound goes past it.";
  if (out.says.isNotEmpty()) return out;
  for (size_t k = 0; k < Chain::kWatched; k++) {
    if (desk_.rig().watched(k) != open_) continue;
    Chain::Watched &from = chain_.heard.blocks[k];
    out.after = &from.after.tape;
    // bypassed, what goes in is what comes out, unless it still rings
    if (its->on || (its->bypass < 0 && its->played())) out.in = &from.in.tape;
    if (its->on) out.colour = art::colourOf(art::lookOf(*its));
    break;
  }
  return out;
}

void Views::refresh(int shown) {
  const bool other = shown != shown_ || open_ != desk_.open();
  shown_ = shown;
  open_ = desk_.open();
  const Entry *its = desk_.rig().find(open_);
  const juce::String name = open_ == kGuitar ? juce::String("Guitar") : its != nullptr ? shortName(its->name) : juce::String("Block");
  Seen a = seen(scope_.showsMain()), b = seen(spectrum_.showsMain());
  b.in = nullptr;  // it's what the block before gives
  // written only when it's looked at; begun again, it's from now on
  const auto want = [&](std::atomic<bool> &on, std::initializer_list<Tape *> tapes, const Tape *which) {
    const bool wanted = (scope_.isOpen() && a.after == which) || (spectrum_.isOpen() && b.after == which);
    if (wanted && !on)
      for (Tape *each : tapes) each->forget();
    on = wanted;
  };
  want(chain_.heard.outTaped, {&chain_.heard.outTape}, &chain_.heard.outTape);
  want(chain_.heard.guitarTaped, {&chain_.heard.guitarTape}, &chain_.heard.guitarTape);
  for (Chain::Watched &each : chain_.heard.blocks) want(each.taped, {&each.in.tape, &each.after.tape}, &each.after.tape);
  for (View *view : std::initializer_list<View *>{&scope_, &spectrum_}) {
    view->call(name);
    view->see(view == &scope_ ? a : b);
  }
  if (other) repaint();
  place();
}

void Views::look(double passed) {
  if (!isVisible()) return;
  if (const juce::ComponentPeer *peer = getPeer(); peer != nullptr && peer->isMinimised()) return;
  // any of them says whether the sound card still plays
  std::uint64_t now = chain_.heard.outTape.count() + chain_.heard.guitarTape.count();
  for (const Chain::Watched &each : chain_.heard.blocks) now += each.after.tape.count();
  silent_ = now == last_ ? silent_ + passed : 0;
  last_ = now;
  const bool heard = silent_ < .25;  // a large buffer is longer than from one look to the next
  // they take turns, so each is drawn 15 times a second (D-1053)
  scopeWaits_ += passed;
  spectrumWaits_ += passed;
  scopesTurn_ = !scopesTurn_;
  if (scopesTurn_) scope_.look(std::exchange(scopeWaits_, 0), heard);
  else spectrum_.look(std::exchange(spectrumWaits_, 0), heard);
}

void Views::changed() {
  refresh(shown_);
  from_ = way_;
  since_ = juce::Time::getMillisecondCounterHiRes();
  if (!calm()) return startTimerHz(60);
  way_ = {scope_.isOpen() ? 1.0f : 0.0f, spectrum_.isOpen() ? 1.0f : 0.0f};
  place();
}

void Views::timerCallback() {
  const double t = std::min(1.0, (juce::Time::getMillisecondCounterHiRes() - since_) / 1000 / Theme::kViewSlides);
  const auto eased = static_cast<float>(1 - std::pow(1 - t, 3));
  const std::array<bool, 2> open{scope_.isOpen(), spectrum_.isOpen()};
  for (size_t k = 0; k < 2; k++) way_[k] = from_[k] + ((open[k] ? 1.0f : 0.0f) - from_[k]) * eased;
  if (t >= 1) stopTimer();
  place();
}

void Views::resized() { place(); }

// The one that's open takes what the other leaves.
void Views::place() {
  if (getWidth() <= 0) return;
  const float high = static_cast<float>(getHeight()), bar = View::kBar, half = (high - kGap) / 2, all = high - kGap - bar;
  const auto tall = [&](float its, float other) { return bar + its * ((half - bar) + (1 - other) * (all - half)); };
  const float first = tall(way_[0], way_[1]), second = tall(way_[1], way_[0]);
  const auto put = [&](View &view, float y, float h, float way) {
    view.setBounds(Area(0, y, static_cast<float>(getWidth()), h).toNearestInt());
    view.shape(way);
  };
  put(scope_, 0, first, way_[0]);
  put(spectrum_, first + kGap, second, way_[1]);
  repaint(Area(0, first + second + kGap, static_cast<float>(getWidth()), high).getSmallestIntegerContainer());
}

void Views::paint(juce::Graphics &g) {
  const float closed = (1 - way_[0]) * (1 - way_[1]), top = static_cast<float>(spectrum_.getBottom()) + kGap;
  const Area left(0, top, static_cast<float>(getWidth()), static_cast<float>(getHeight()) - top);
  if (closed <= 0 || left.getHeight() < 20) return;
  g.beginTransparencyLayer(closed);
  themeOf(*this).panel(g, left);
  const Entry *its = desk_.rig().find(shown_);
  const art::Look look = its == nullptr ? art::Look::other : art::lookOf(*its);
  g.reduceClipRegion(left.reduced(1).getSmallestIntegerContainer());
  const Area drawn = left.expanded(0, .19f * left.getHeight());  // about one wave of it, as high as the box
  art::engrave(g, drawn.withWidth(drawn.getWidth() * 2), look, art::colourOf(look).withAlpha(Theme::kStillArt));
  g.endTransparencyLayer();
}

}  // namespace player
