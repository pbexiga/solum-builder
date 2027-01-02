#include "panel.h"

#include "add_block.h"
#include "art.h"
#include "calm.h"
#include "delay_card.h"
#include "echo.h"
#include "reverb.h"
#include "gate.h"
#include "gate_card.h"
#include "meters.h"
#include "sheets.h"

namespace player {
namespace {
using Area = juce::Rectangle<float>;
constexpr float kBetween = kTitleHigh + 34, kGuitarList = 24;

const char *const kGuitarHelp =
    "Buffered, your guitar goes in as it comes. A fuzz loads the pickup it's plugged into, which "
    "changes its "
    "sound, and your interface keeps your real pickup from feeling that. Choose the pickup in your "
    "guitar and "
    "the first pedal that's on loads one like it. Then leave your guitar's volume at 10 and turn "
    "this one.";

// Beside the type of a pedal that reacts to what's plugged into it: whether it loads that, or a
// buffer stands between.
class Fed : public Words, public juce::SettableTooltipClient {
 public:
  Fed() : Words("Buffered input") {}
  void show(bool loads) {
    loads_ = loads;
    say(loads ? "Loads the guitar" : "Buffered input");
    setTooltip(loads
                   ? "It's plugged straight into your pickup, and the two change each other's sound"
                   : "This pedal sounds different plugged straight into a guitar. First in the "
                     "chain, with a pickup chosen in Guitar, it does here too");
    repaint();
  }
  float wide() const {
    return kWords + juce::GlyphArrangement::getStringWidth(themeOf(*this).text(13), said()) + 2;
  }
  void paint(juce::Graphics &g) override {
    const Theme &theme = themeOf(*this);
    const Theme::Tone colour = loads_ ? Theme::kHigh : Theme::kText3;
    const float y = static_cast<float>(getHeight()) / 2;
    g.setColour(theme.colour(colour));
    g.drawEllipse(Area(13, 13).withCentre({7.5f, y}), 1);
    const Area inside = Area(6, 6).withCentre({7.5f, y});
    loads_ ? g.fillEllipse(inside) : g.drawEllipse(inside, 1);
    theme.write(g, said(), theme.text(13), colour, kWords, y + 4.5f,
                static_cast<float>(getWidth()) - kWords);
  }

 private:
  static constexpr float kWords = 21;
  bool loads_ = false;
};

// Shown while a pedal plays in CPU saver, its own or the whole chain's: a leaf, as for saving
// power.
class Leaf : public Words, public juce::SettableTooltipClient {
 public:
  Leaf() : Words("CPU saver") {
    setTooltip(
        "CPU saver: a bit over half the work, and no added delay. Loud high notes may sound "
        "harsher. Change it under the three dots");
  }
  void paint(juce::Graphics &g) override {
    juce::Path leaf;  // in a square of 18
    leaf.startNewSubPath(5, 13);
    leaf.cubicTo(1.5f, 6, 8, 2.5f, 16, 2.5f);
    leaf.cubicTo(16, 10.5f, 12, 16.5f, 5, 13);
    leaf.startNewSubPath(2.5f, 15.5f);
    leaf.lineTo(11, 7.5f);
    const Area all = getLocalBounds().toFloat();
    // there to be found, not to be seen first
    g.setColour(themeOf(*this).colour(Theme::kOk).withMultipliedAlpha(.5f));
    g.strokePath(
        leaf,
        juce::PathStrokeType(1.4f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded),
        juce::AffineTransform::translation(all.getCentreX() - 9, all.getCentreY() - 9));
  }
};
// the bottom row: the levels, then a block's own switch and its words
constexpr float kLevelsWide = 126, kOwnAt = 178, kOwnWordsAt = 282;
constexpr float kDragged = .12f;  // of a page: let go past it, it goes to the next
constexpr double kSlides = .2;  // seconds
constexpr double kFlows = .42;  // where they flow across

// How far a control of page `page` is from where its page has it, with `at` of them gone by: they
// go one after another as a stream does, those ahead first, along a bend. They never overtake each
// other, as all of them set out in their order.
juce::AffineTransform stray(const juce::Component &its, int page, float at, float wide) {
  constexpr float kLate = .5f, kBend = 12;
  const float before = std::floor(at), part = at - before;
  if (part <= 0) return {};
  // 0 to 2, in the order they go by
  const float place =
      (static_cast<float>(page) - before) + its.getBounds().toFloat().getCentreX() / wide;
  const float own = Theme::eased(
      juce::jlimit(0.0f, 1.0f, part * (1 + kLate) - kLate * juce::jlimit(0.0f, 1.0f, place / 2)));
  return juce::AffineTransform::translation(
      (part - own) * wide, -kBend *
                               std::sin(juce::MathConstants<float>::twoPi * (own - place / 4)) *
                               std::sin(juce::MathConstants<float>::pi * own));
}
constexpr float kTitleWide = 288, kApart = 15;

juce::String typeOf(const Entry &block) {  // "Fuzz, AC128"
  const juce::String more = variant(block.name);
  return art::wordOf(block) + (more.isEmpty() ? "" : ", " + more);
}

constexpr float kTypesEnd = 198;  // a reverb's line between its type and its knobs
size_t typeIn(const Entry &reverb) {
  return static_cast<size_t>(reverb.controls.at(Reverb::type).at);
}
const char *const kTypesAre[] = {"Small, with close walls", "Wide, slow to begin",
                                 "Vast, stone, long",       "Dense and bright at once",
                                 "The one in an amp",       "A wash with no walls"};

// The knobs of the type it's set to, and Mix the last, in two rows as a pedal's six.
Page reverbPage(size_t type) {
  const size_t decay = Reverb::own(type, Reverb::decay), tone = Reverb::own(type, Reverb::tone),
               pre = Reverb::own(type, Reverb::preDelay);
  std::vector<size_t> knobs{decay, tone, pre, Reverb::mix};
  if (type == Reverb::spring) knobs = {Reverb::dwell, decay, tone, pre, Reverb::mix};
  if (type == Reverb::wash) knobs = {Reverb::swell, Reverb::motion, tone, decay, pre, Reverb::mix};
  const bool few = knobs.size() == 4;
  const size_t row = few ? 2 : 3;
  Page out;
  out.two = true;
  out.radius = 27;
  for (size_t k = 0; k < knobs.size(); k++)
    out.dials.push_back(
        {knobs[k],
         {(few ? 296.0f : 252.0f) + (few ? 140.0f : 115.0f) * static_cast<float>(k % row),
          134 + 103 * static_cast<float>(k / row)},
         108});
  return out;
}

// The controls of a block that has no page of its own to lay out.
std::vector<Page> pagesOf(const Entry &block) {
  if (block.kind == Kind::eq || block.kind == Kind::gate) return {Page()};
  if (block.kind == Kind::delay) {  // the rest is its card's; they keep clear of the footswitch
    Page page;
    for (const size_t k : {Echo::repeats, Echo::tone, Echo::mix})
      page.dials.push_back({k, {328 + 82 * static_cast<float>(page.dials.size()), 182}, 80, 30});
    return {page};
  }
  if (block.kind == Kind::reverb) return {reverbPage(typeIn(block))};
  return pages(block.controls, block.bypass);
}

// An EQ in the chain, for its screen.
class BlockEq : public EqOwner {
 public:
  BlockEq(Desk &desk, const Entry &its) : desk_(desk), id_(its.id), last_(its) {}
  const std::vector<Control> &controls() const override { return its().controls; }
  void turn(size_t control, double place) override { desk_.turn(id_, control, place); }
  EqView view() const override { return its().view; }
  void setView(const EqView &view) override {
    desk_.change([this, view](Rig &rig) { rig.setView(id_, view); });
  }
  Seen seen() const override {
    Seen out;
    const Entry &now = its();
    if (now.heard()) out.after = &desk_.rig().chain.heard.blocks[Meters::card].after.tape;
    out.full = fullScaleVolts(kDefaultDbu);
    out.look = art::lookOf(now);
    out.lit = now.heard();
    return out;
  }

 private:
  const Entry &its() const {
    const Entry *now = desk_.rig().find(id_);
    return now != nullptr ? *now : last_;  // it may be drawn once more as it goes
  }
  Desk &desk_;
  const int id_;
  const Entry last_;
};

// A noise gate's two ways, said beside the switch.
const char *const kGuitarWay =
    "Listens to your guitar, wherever the gate stands.\nThe one to use after a lot of gain.";
const char *const kClassicWay =
    "Listens to the sound that reaches it, as most gates do.\nBest with little gain before it.";
bool isClassic(const Entry &gate) { return gate.controls.at(Gate::classic).at > .5; }
}  // namespace

template <class Part>
Part &Panel::part(std::unique_ptr<Part> what, std::function<void(Part &)> place,
                  std::function<void(Part &)> show) {
  Part &its = *what;
  addAndMakeVisible(its);
  parts_.push_back({std::move(what), [place, &its] { place(its); },
                    [show, &its] {
                      if (show) show(its);
                    }});
  return its;
}

juce::TextButton &Panel::button(const juce::String &words, Area area,
                                std::function<void()> pressed) {
  auto out = std::make_unique<juce::TextButton>(words);
  out->onClick = std::move(pressed);
  return part<juce::TextButton>(std::move(out), [this, area](juce::TextButton &its) {
    const bool foot = area.getY() > kPanelHigh - kFootHigh;
    its.setBounds(area.translated(foot ? wider() : 0, foot ? extra() : 0).toNearestInt());
  });
}

void Panel::show(int id) {
  if (id != id_) {
    stopTimer();
    page_ = 0;
    at_ = 0;
    dragged_ = false;
  }
  id_ = id;
  refresh();
}

void Panel::begin() {
  for (const Placed &each : parts_)
    if (auto *boxes = dynamic_cast<AddBlock *>(each.what.get())) boxes->begin();
}

void Panel::refresh() {
  const Entry *block = its();
  Theme &window = themeOf(*getParentComponent());
  const bool used = id_ != kNothing && desk_.marked() == id_;
  lit_ = block != nullptr && block->on;
  if (block == nullptr)
    wearIn(*this, id_ == kGuitar ? window.grey(used) : window.windows());
  else if (block->problem.isNotEmpty() || desk_.rig().muted(id_))
    wearIn(*this, window.grey(used));
  else
    wearIn(*this, window.painted(art::lookOf(*block), block->on, used));
  const juce::String now =
      juce::String(id_) +
      (block == nullptr
           ? juce::String(desk_.rig().blocks().empty() ? "empty" : "")
           : "/" + block->source.called + "/" + block->problem + "/" +
                 juce::String(juce::pointer_sized_int(block->source.data.get())) +
                 (desk_.rig().muted(id_) ? "/muted" : "") +
                 (block->kind == Kind::gate && isClassic(*block) ? "/classic" : "") +
                 (block->kind == Kind::reverb ? "/" + juce::String(static_cast<int>(typeIn(*block)))
                                              : juce::String()));
  if (now != made_ || parts_.empty()) {
    made_ = now;
    build();
  }
  for (const Placed &each : parts_) each.show();
  if (fed_ != nullptr) resized();  // its words may be others
  repaint();
}

void Panel::build() {
  fed_ = nullptr;
  levels_ = nullptr;
  eq_ = nullptr;
  strip_ = nullptr;
  pill_ = nullptr;
  pages_.clear();
  tall_ = false;
  parts_.clear();
  const Entry *block = its();
  if (id_ == kGuitar)
    buildGuitar();
  else if (block == nullptr)
    buildNothing();
  else if (block->problem.isNotEmpty() || desk_.rig().muted(id_))
    buildProblem(*block);
  else
    buildBlock(*block);
  resized();
}

void Panel::resized() {
  for (const Placed &each : parts_) each.place();
  slide();
}

// ---- its pages ----

void Panel::slide() {
  if (strip_ == nullptr) return;
  const float wide = static_cast<float>(strip_->getWidth());
  const bool flows = themeOf(*this).manner.flows > 0;
  for (int k = 0; k < count(); k++) {
    juce::Component &page = *pages_[static_cast<size_t>(k)];
    const float off = static_cast<float>(k) - at_;
    page.setVisible(std::abs(off) < .999f);
    page.setBounds(juce::roundToInt(off * wide) - strip_->getX(), 0, getWidth(), getHeight());
    page.setPaintingIsUnclipped(flows);  // its controls go past it
    for (juce::Component *each : page.getChildren())
      each->setTransform(flows ? stray(*each, k, at_, wide) : juce::AffineTransform());
  }
  if (flows) strip_->repaint();
  if (pill_ != nullptr) pill_->show(at_);
}

void Panel::turnTo(int page) {
  page_ = page;
  from_ = at_;
  since_ = juce::Time::getMillisecondCounterHiRes();
  if (!calm()) return startTimerHz(60);
  at_ = static_cast<float>(page_);
  slide();
}

void Panel::timerCallback() {
  const double t = std::min(1.0, (juce::Time::getMillisecondCounterHiRes() - since_) / 1000 /
                                     (themeOf(*this).manner.flows > 0 ? kFlows : kSlides));
  at_ = from_ + (static_cast<float>(page_) - from_) *
                    (themeOf(*this).manner.flows > 0 ? Theme::eased(t)
                                                     : static_cast<float>(1 - std::pow(1 - t, 3)));
  if (t >= 1) stopTimer();
  slide();
}

void Panel::mouseDown(const juce::MouseEvent &e) {
  dragged_ = false;
  if (!e.mods.isPopupMenu()) desk_.pointOut(id_);
}

void Panel::mouseDrag(const juce::MouseEvent &e) {
  const float from = static_cast<float>(e.getMouseDownY());
  if (count() < 2 || e.mods.isPopupMenu() || from < kTitleHigh ||
      from > static_cast<float>(getHeight()) - kFootHigh)
    return;
  if (!dragged_ && std::abs(e.getDistanceFromDragStartX()) < 6) return;
  if (!dragged_) from_ = at_;
  dragged_ = true;
  stopTimer();
  const float last = static_cast<float>(count() - 1),
              to = from_ - static_cast<float>(e.getDistanceFromDragStartX()) /
                               static_cast<float>(strip_->getWidth());
  at_ = to < 0 ? to / 4 : to > last ? last + (to - last) / 4 : to;  // it gives a little at the ends
  slide();
}

void Panel::mouseUp(const juce::MouseEvent &) {
  if (!std::exchange(dragged_, false)) return;
  const float gone = at_ - static_cast<float>(page_);
  turnTo(juce::jlimit(0, count() - 1, page_ + (gone > kDragged ? 1 : gone < -kDragged ? -1 : 0)));
}

// ---- a pedal or a built-in block ----

void Panel::buildBlock(const Entry &block) {
  const int id = id_;
  if (block.reacts())
    fed_ = &part<Fed>(
        std::make_unique<Fed>(),
        [this](Fed &its) {
          const Entry *now = desk_.rig().find(id_);
          if (now == nullptr) return;
          const float room = kTitleWide - its.wide() - kApart;
          const float x = 35 + kApart +
                          std::min(room, juce::GlyphArrangement::getStringWidth(
                                             themeOf(*this).text(13), typeOf(*now)));
          its.setBounds(Area(x, 55, its.wide(), 19).toNearestInt());
        },
        [this, id](Fed &its) { its.show(desk_.rig().loadsFrom(id)); });
  const auto middle = [this] { return extra() / 2; };
  buildControls(block);
  if (block.kind == Kind::eq) buildEq(block);
  if (block.kind == Kind::gate) buildGate(block);
  if (block.kind == Kind::delay) buildDelay(block);
  if (block.kind == Kind::reverb) buildReverb(block);
  auto foot = std::make_unique<Foot>("On");
  foot->onClick = [this, id] {
    const Entry *now = desk_.rig().find(id);
    if (now != nullptr) desk_.change([id, on = !now->on](Rig &rig) { rig.switchOn(id, on); });
  };
  part<Foot>(
      std::move(foot), [=, this](Foot &its) { its.centre({kFootX + wider(), 189 + middle()}, 84); },
      [this, id](Foot &its) {
        const Entry *now = desk_.rig().find(id);
        if (now == nullptr) return;
        juce::StringArray words{now->on ? "On" : "Bypassed"};
        if (now->bypass >= 0)
          words.add("Own bypass");
        else if (now->kind == Kind::pedal && now->buffered)
          words.add("Buffered bypass");
        else if (now->kind == Kind::pedal)
          words.add("True bypass");
        its.show(now->on, words);
      });

  if (count() > 1)
    pill_ = &part<Pill>(
        std::make_unique<Pill>([this](int page) { turnTo(page); }), [=, this](Pill &its) {
          const juce::Rectangle<int> area(2 * Pill::kEach, Pill::kHigh);
          its.setBounds(area.withCentre(juce::Point<float>(kFootX, 116 + middle()).toInt()));
        });

  const bool pedal = block.kind == Kind::pedal;
  levels_ = &part<InOut>(
      std::make_unique<InOut>("Past the line it's a hot signal for whatever comes next, and may "
                              "distort it more than you want."),
      [=, this](InOut &its) {
        its.setBounds(
            Area(34, kPanelHigh - kFootHigh + extra(), kLevelsWide, kFootHigh).toNearestInt());
      });

  const float y = kPanelHigh - 41;
  if (pedal)  // chosen in its menu
    part<Leaf>(
        std::make_unique<Leaf>(),
        [=, this](Leaf &its) { its.setBounds(Area(8, 8, 24, 24).toNearestInt()); },
        [this, id](Leaf &its) {
          const Entry *now = desk_.rig().find(id);
          its.setVisible(now != nullptr && desk_.rig().saver(*now));
        });
  auto dots = std::make_unique<Dots>();
  dots->onClick = [this, id, &its = *dots] { desk_.menu(id, its); };
  part<Dots>(std::move(dots), [=, this](Dots &its) {
    its.setBounds(Area(664 + wider(), y + extra(), 28, 28).toNearestInt());
  });
}

// Its knobs and switches, page by page, and the drawn footswitches, which are on all of them.
void Panel::buildControls(const Entry &block) {
  const int id = id_;
  const std::vector<Page> all = pagesOf(block);
  page_ = std::min(page_, static_cast<int>(all.size()) - 1);
  tall_ = block.kind == Kind::pedal && all.size() == 1 && !all[0].two &&
          std::none_of(all[0].toggles.begin(), all[0].toggles.end(),
                       [](const Page::Toggle &each) { return each.beside; });
  const std::vector<Page::Foot> &feet = all[0].feet;
  // one page has the whole width; several stop short of the footswitches
  const float end = all.size() == 1 ? kPanelWide
                    : feet.empty()  ? kFootX - 50
                                    : feet[0].x - feet[0].width / 2;
  strip_ =
      &part<juce::Component>(std::make_unique<juce::Component>(), [=, this](juce::Component &its) {
        its.setBounds(1, 0, juce::roundToInt(end) - 1, getHeight());
      });
  // between the controls the panel itself is dragged
  strip_->setInterceptsMouseClicks(false, true);
  const auto middle = [this] { return extra() / 2; };
  const auto at = [this, id](size_t control) {
    const Entry *now = desk_.rig().find(id);
    return now == nullptr ? 0.0 : now->controls[control].at;
  };

  for (const Page &page : all) {
    juce::Component &on =
        part<juce::Component>(std::make_unique<juce::Component>(), [](juce::Component &) {});
    on.setInterceptsMouseClicks(false, true);
    strip_->addChildComponent(on);
    pages_.push_back(&on);
    for (const Page::Dial &dial : page.dials)
      on.addAndMakeVisible(part<Knob>(
          std::make_unique<Knob>(
              block.controls[dial.control], dial.radius > 0 ? dial.radius : page.radius,
              page.two && dial.radius <= 0 ? Knob::Words::small : Knob::Words::under,
              [this, id, k = dial.control](double place) { desk_.turn(id, k, place); }),
          [=, this](Knob &knob) {
            knob.setInterceptsMouseClicks(false, true);
            knob.centre(dial.centre.translated(0, middle()), dial.width);
          },
          [=, this](Knob &knob) { knob.show(at(dial.control)); }));
    for (const Page::Toggle &each : page.toggles)
      on.addAndMakeVisible(part<Thrown>(
          makeSwitch(block.controls[each.control], each.beside ? Names::beside : Names::under,
                     [this, id, k = each.control](double place) { desk_.turn(id, k, place); }),
          [=, this](Thrown &its) {
            its.setBounds(each.area.translated(0, middle()).toNearestInt());
          },
          [=, this](Thrown &its) { its.show(at(each.control)); }));
  }

  // the drawn footswitches; the block's own comes after them
  for (const auto &[k, x, width] : feet) {
    const Control &control = block.controls[k];
    auto foot = std::make_unique<Foot>(control.name);
    foot->onClick = [this, id, k = k, at, count = control.positions.size()] {
      desk_.turn(id, k, (juce::roundToInt(at(k)) + 1) % count);
      refresh();
    };
    part<Foot>(
        std::move(foot),
        [=, this, x = x, width = width](Foot &its) { its.centre({x, 189 + middle()}, width); },
        [k = k, at, name = control.name, places = control.positions](Foot &its) {
          const int place = juce::roundToInt(at(k));
          its.show(place > 0, {name, places[place]});
        });
  }
}

void Panel::buildEq(const Entry &block) {
  eqOwner_ = std::make_unique<BlockEq>(desk_, block);
  eq_ = &part<EqScreen>(
      std::make_unique<EqScreen>(*eqOwner_, EqScreen::Where::card,
                                 [this] { desk_.expand(!desk_.expanded()); }),
      [this](EqScreen &its) {
        its.setBounds(0, 0, getWidth(), getHeight() - juce::roundToInt(kFootHigh));
      },
      [this](EqScreen &its) { its.refresh(desk_.expanded()); });
  eq_->toBack();  // the footswitch is over it
}

bool Panel::looks() const {
  const Entry *block = its();
  return eq_ != nullptr && block != nullptr && block->view.spectrum;
}

void Panel::buildGate(const Entry &block) {
  const int id = id_;
  const auto middle = [this] { return extra() / 2; };
  float x = 102;
  // made again when it goes the other way
  for (const size_t which : {Gate::threshold, Gate::decay}) {
    const size_t k = Gate::heard(block.controls, which);
    part<Knob>(
        std::make_unique<Knob>(block.controls[k], 40.0f, Knob::Words::under,
                               [this, id, k](double place) { desk_.turn(id, k, place); }),
        [=](Knob &knob) { knob.centre({x, 182 + middle()}, 124); },
        [this, id, k](Knob &knob) {
          if (const Entry *now = desk_.rig().find(id)) knob.show(now->controls[k].at);
        });
    x += 130;
  }
  part<GateCard>(
      std::make_unique<GateCard>(desk_, id,
                                 [this] {
                                   for (const Placed &each : parts_) each.show();
                                 }),
      [=](GateCard &its) {
        its.setBounds(
            Area(392, 138 + middle(), GateCard::kCardWide, GateCard::kCardHigh).toNearestInt());
      },
      [](GateCard &its) { its.refresh(); });
  part<Thrown>(makeSwitch(block.controls[Gate::classic], Names::across,
                          [this, id](double place) {
                            desk_.turn(id, Gate::classic, place);
                            juce::MessageManager::callAsync([safe = SafePointer<Panel>(this)] {
                              if (safe != nullptr) safe->refresh();
                            });
                          }),
               [this](Thrown &its) {
                 its.setBounds(Area(kOwnAt, kPanelHigh - 41 + extra(), 100, 28).toNearestInt());
               });
  part<Words>(
      std::make_unique<Words>(isClassic(block) ? kClassicWay : kGuitarWay, Theme::kText2, 12.0f),
      [this](Words &its) {
        its.setBounds(Area(kOwnWordsAt, kPanelHigh - 44 + extra(), 288, 36).toNearestInt());
      });
}

void Panel::buildDelay(const Entry &block) {
  const int id = id_;
  part<DelayCard>(
      std::make_unique<DelayCard>(desk_, id),
      [this](DelayCard &its) {
        its.setBounds(
            Area(12, 108 + extra() / 2, DelayCard::kCardWide, DelayCard::kCardHigh).toNearestInt());
      },
      [](DelayCard &its) { its.refresh(); });
  buildTails(block, Echo::tails, "Bypassed, its repeats ring out.");
}

// The type at the left with what it is, and a spring's number of them. Its knobs are made again
// when it's another.
void Panel::buildReverb(const Entry &block) {
  const int id = id_;
  const size_t type = typeIn(block);
  const bool springs = type == Reverb::spring;
  const float top = springs ? 112 : 146, wide = 134;
  const auto at = [this](Area area) { return area.translated(0, extra() / 2).toNearestInt(); };
  part<Thrown>(makeSwitch(block.controls[Reverb::type], Names::over,
                          [this, id](double place) {
                            desk_.turn(id, Reverb::type, place);
                            juce::MessageManager::callAsync([safe = SafePointer<Panel>(this)] {
                              if (safe != nullptr) safe->refresh();
                            });
                          }),
               [=](Thrown &its) { its.setBounds(at({34, top, wide, 52})); });
  part<Words>(std::make_unique<Words>(kTypesAre[type], Theme::kText3, 12.0f),
              [=](Words &its) { its.setBounds(at({34, top + 57, wide + 24, 18})); });
  if (springs) {
    const Control &many = block.controls[Reverb::springs];
    part<Words>(std::make_unique<Words>(many.name, Theme::kText, 13.0f),
                [=](Words &its) { its.setBounds(at({34, top + 92, wide, 18})); });
    part<OneOf>(
        std::make_unique<OneOf>(many.positions, false,
                                [this, id](int which) {
                                  desk_.turn(id, Reverb::springs, which);
                                  for (const Placed &each : parts_) each.show();
                                }),
        [=](OneOf &its) { its.setBounds(at({34, top + 114, wide, 28})); },
        [this, id](OneOf &its) {
          if (const Entry *now = desk_.rig().find(id))
            its.show(juce::roundToInt(now->controls.at(Reverb::springs).at));
        });
  }
  buildTails(block, Reverb::tails, "Bypassed, it rings out.");
}

// The switch at the bottom of a delay's or a reverb's card, and what it does as it's set.
void Panel::buildTails(const Entry &block, size_t tails, const char *ring) {
  const int id = id_;
  const auto rings = [this, id, tails] {
    const Entry *now = desk_.rig().find(id);
    return now != nullptr && now->controls.at(tails).at > .5;
  };
  part<Thrown>(
      makeSwitch(block.controls[tails], Names::across,
                 [this, id, tails](double place) {
                   desk_.turn(id, tails, place);
                   for (const Placed &each : parts_) each.show();
                 }),
      [this](Thrown &its) {
        its.setBounds(Area(kOwnAt, kPanelHigh - 41 + extra(), 100, 28).toNearestInt());
      },
      [rings](Thrown &its) { its.show(rings() ? 1 : 0); });
  part<Words>(
      std::make_unique<Words>("", Theme::kText2, 12.0f),
      [this](Words &its) {
        its.setBounds(Area(kOwnWordsAt, kPanelHigh - 36 + extra(), 288, 20).toNearestInt());
      },
      [rings, ring](Words &its) { its.say(rings() ? ring : "Bypassed, it stops at once."); });
}

void Panel::buildProblem(const Entry &block) {
  const int id = id_;
  const bool muted = block.problem.isEmpty();
  juce::TextButton &first =
      button(muted ? "Start again" : "Find it...", {34, 206, 104, 30}, [this, id, muted] {
        if (muted)
          desk_.change([id](Rig &rig) { rig.restart(id); });
        else
          desk_.replace(id);
      });
  first.setToggleState(true, juce::dontSendNotification);
  button("Remove", {148, 206, 90, 30},
         [this, id] { desk_.change([id](Rig &rig) { rig.remove(id); }); });
}

// ---- the guitar ----

void Panel::buildGuitar() {
  const GuitarParts &offered = guitarParts();
  const auto set = [this](const std::function<void(Guitar &)> &how) {
    Guitar guitar = desk_.rig().guitar();
    how(guitar);
    desk_.change([&guitar](Rig &rig) { rig.setGuitar(guitar); });
  };
  juce::StringArray pickups{"Buffered"}, pots;
  for (const Pickup &each : offered.pickups) pickups.add(each.name);
  for (const Control &each : offered.pots) pots.add(each.name);

  part<OneOf>(
      std::make_unique<OneOf>(pickups, true,
                              [=, this](int which) {
                                set([=, this](Guitar &guitar) {
                                  guitar.pickup = which - 1;
                                  if (!guitar.buffered()) guitar.pot = guitar.its().usualPot;
                                });
                              }),
      [=, this, count = pickups.size()](OneOf &its) {
        its.setBounds(
            Area(34, kBetween, 200, kGuitarList * static_cast<float>(count)).toNearestInt());
      },
      [this](OneOf &its) { its.show(desk_.rig().guitar().pickup + 1); });
  part<OneOf>(
      std::make_unique<OneOf>(pots, true,
                              [=, this](int which) {
                                set([=, this](Guitar &guitar) {
                                  guitar.pot = static_cast<size_t>(which);
                                });
                              }),
      [=, this, count = pots.size()](OneOf &its) {
        its.setBounds(
            Area(262, kBetween, 120, kGuitarList * static_cast<float>(count)).toNearestInt());
      },
      [this](OneOf &its) {
        its.show(static_cast<int>(desk_.rig().guitar().pot));
        its.setEnabled(!desk_.rig().guitar().buffered());
      });
  Control volume;
  volume.name = "Guitar volume";
  volume.at = desk_.rig().guitar().volume;
  volume.usual = 1;
  part<Knob>(
      std::make_unique<Knob>(
          volume, 40.0f, Knob::Words::under,
          [=, this](double place) { set([=, this](Guitar &guitar) { guitar.volume = place; }); }),
      [](Knob &its) { its.centre({548, 160}, 140); },
      [this](Knob &its) {  // buffered, the real guitar's is the only one
        const Guitar &guitar = desk_.rig().guitar();
        its.setEnabled(!guitar.buffered());
        its.show(guitar.buffered() ? 1 : guitar.volume);
      });
  auto feels = std::make_unique<Words>(juce::String(), Theme::kHigh, 12.0f);
  part<Words>(
      std::move(feels),
      [this](Words &its) { its.setBounds(Area(34, 286, 208, 66 + extra()).toNearestInt()); },
      [this](Words &its) {
        const Entry *pedal = desk_.rig().feelsGuitar();
        its.say(pedal == nullptr ? juce::String()
                                 : "The " + desk_.rig().nameOf(*pedal) +
                                       " reacts to the guitar plugged into it. Choose your pickup "
                                       "and it will here too.");
      });
}

void Panel::paintGuitar(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const Rig &rig = desk_.rig();
  title(g, "Guitar", "Before everything else in the chain", theme.colour(Theme::kText2), 400, 400);
  theme.write(g, "Pickup", theme.text(12), Theme::kText2, 34, kBetween - 9, 200);
  theme.write(g, "Volume pot", theme.text(12), Theme::kText2, 262, kBetween - 9, 120);
  const Entry *loads = rig.find(rig.loadedBy());
  const juce::String said = rig.guitar().buffered() ? "Nothing loads your pickup"
                            : loads != nullptr      ? "Loaded by the " + rig.nameOf(*loads)
                                               : "Nothing loads it: what comes first has a buffer";
  theme.centred(g, said, theme.text(12), Theme::kText2, 548, 268, 300);
  juce::AttributedString help(kGuitarHelp);
  help.setFont(theme.text(12));
  help.setColour(theme.colour(Theme::kText2));
  help.draw(g, Area(262, 286, kPanelWide - 262 - 30, 66 + extra()));
}

// ---- nothing yet ----

void Panel::buildNothing() {
  const bool all = desk_.rig().blocks().empty();  // with an amp or a cab, only the pedal is missing
  // they go once one is picked: the keyboard isn't to jump to whatever is first in the window
  part<AddBlock>(
      std::make_unique<AddBlock>(desk_, all ? AddBlock::Boxes::all : AddBlock::Boxes::pedal,
                                 [] { juce::Component::unfocusAllComponents(); }),
      [this](AddBlock &its) {
        its.setTopLeftPosition((getWidth() - its.getWidth()) / 2,
                               (getHeight() - its.getHeight()) / 2 + 40);
        boxes_ = static_cast<float>(its.getY());
      },
      [](AddBlock &its) { its.refresh(); });
}

void Panel::paintNothing(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const bool all = desk_.rig().blocks().empty();
  const float x = static_cast<float>(getWidth()) / 2;
  theme.centred(g, all ? "Start a chain" : "No pedal yet", theme.title(32, false), Theme::kText, x,
                boxes_ - 72, 600);
  theme.centred(g,
                all ? "Pick what comes first. Everything can be moved later."
                    : "The chain plays without one too.",
                theme.text(14), Theme::kText2, x, boxes_ - 42, 600);
}

// ---- drawing ----

void Panel::title(juce::Graphics &g, const juce::String &name, const juce::String &under,
                  juce::Colour colour, float width, float below) {
  const Theme &theme = themeOf(*this);
  float size = 30;  // a long name is a little smaller, then cut
  while (size > 22 && juce::GlyphArrangement::getStringWidth(theme.title(size), name) > width)
    size--;
  theme.write(g, name, theme.title(size), Theme::kText, 34, 45, width);
  theme.write(g, under, theme.text(13), colour, 35, 69, below);
  theme.split(g, {0, kTitleHigh, kPanelWide, 1});
}

void Panel::drawGround(juce::Graphics &g) {
  if (desk_.bare()) return;
  const Theme &theme = themeOf(*this);
  const Entry *block = its();
  const Area all = getLocalBounds().toFloat();
  const bool muted = desk_.rig().muted(id_),
             wrong = block != nullptr && (block->problem.isNotEmpty() || muted);
  theme.panel(g, all, wrong ? muted ? Theme::kError : Theme::kWarning : Theme::kLine);
  if (block == nullptr && id_ != kGuitar) return theme.worn(g, all, {6, lightOver(*this)});
  theme.worn(g, all,
             {block == nullptr ? 1 : ownMark(desk_.rig(), *block), lightOver(*this),
              block == nullptr || wrong
                  ? juce::Point<float>()
                  : juce::Point<float>(all.getWidth() - (kPanelWide - kFootX), 189 + extra() / 2)});
  shadows(g, *this);
}

void Panel::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const Entry *block = its();
  const bool muted = desk_.rig().muted(id_);
  const Area all = getLocalBounds().toFloat();
  const bool wrong = block != nullptr && (block->problem.isNotEmpty() || muted);
  paintGround(g);
  if (id_ == kGuitar) return paintGuitar(g);
  if (block == nullptr) return paintNothing(g);

  const art::Look look = art::lookOf(*block);
  const bool lit = lit_ && !wrong;
  const juce::Colour colour = theme.colour(look, lit);
  if (eq_ != nullptr) {  // its curve has the title's room
    theme.write(g, shortName(block->name), theme.title(30), Theme::kText, 34, 41, 50);
    theme.write(g, typeOf(*block), theme.text(13), colour, 92, 41, 80);
  } else
    theme.engraving(
        g,
        {Theme::kArtFrom, theme.manner.artTop, kPanelWide - theme.manner.artEnds - Theme::kArtFrom,
         tall_ ? theme.manner.tallArt : theme.manner.artHigh},
        look, colour.withMultipliedAlpha(lit ? 1.0f : Theme::kUnheard));
  if (eq_ == nullptr)
    title(g, shortName(block->name), typeOf(*block), colour, kTitleWide,
          fed_ != nullptr && fed_->isVisible() ? static_cast<float>(fed_->getX()) - kApart - 35 + 1
                                               : kTitleWide);

  if (wrong) {
    const juce::String sign = juce::String::charToString(0x25b2) + " ";
    theme.write(g,
                sign + (muted            ? "Muted"
                        : block->missing ? "File not found"
                                         : "Can't be played"),
                theme.text(13), muted ? Theme::kError : Theme::kWarning, 34, 126, 640);
    juce::AttributedString why(
        muted ? "The engine can't follow this pedal as it's set. No sound gets through it. Turn "
                "one of its knobs back, start it again, or remove it."
        : block->missing ? block->needs()
                         : block->problem + " The sound goes past it.");
    why.setFont(theme.text(13));
    why.setColour(theme.colour(Theme::kText2));
    why.draw(g, {34, 140, kPanelWide - 68, 60});
    return;
  }
  theme.split(g, {0, all.getBottom() - kFootHigh, all.getWidth(), 1});
  if (block->kind == Kind::reverb) theme.rule(g, {kTypesEnd, 110 + extra() / 2, 1, 180});
  if (block->kind == Kind::delay) theme.rule(g, {272, 110 + extra() / 2, 1, 180});
}

}  // namespace player
