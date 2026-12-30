#include "panel.h"

#include "add_block.h"
#include "art.h"
#include "sheets.h"

namespace player {
namespace {
using Area = juce::Rectangle<float>;
constexpr float kBetween = kTitleHigh + 34, kGuitarList = 24;

const char *const kGuitarHelp =
    "Buffered, your guitar goes in as it comes. A fuzz loads the pickup it's plugged into, which changes its "
    "sound, and your interface keeps your real pickup from feeling that. Choose the pickup in your guitar and "
    "the first pedal that's on loads one like it. Then leave your guitar's volume at 10 and turn this one.";

// Beside the type of a pedal that reacts to what's plugged into it: whether it loads that, or a
// buffer stands between.
class Fed : public Words, public juce::SettableTooltipClient {
 public:
  Fed() : Words("Buffered input") {}
  void show(bool loads) {
    loads_ = loads;
    say(loads ? "Loads the guitar" : "Buffered input");
    setTooltip(loads ? "It's plugged straight into your pickup, and the two change each other's sound"
                     : "This pedal sounds different plugged straight into a guitar. First in the chain, with a pickup chosen in Guitar, it does here too");
    repaint();
  }
  float wide() const { return kWords + juce::GlyphArrangement::getStringWidth(themeOf(*this).text(13), said()) + 2; }
  void paint(juce::Graphics &g) override {
    const Theme &theme = themeOf(*this);
    const juce::uint32 colour = loads_ ? Theme::kHigh : Theme::kText3;
    const float y = static_cast<float>(getHeight()) / 2;
    g.setColour(juce::Colour(colour));
    g.drawEllipse(Area(13, 13).withCentre({7.5f, y}), 1);
    const Area inside = Area(6, 6).withCentre({7.5f, y});
    loads_ ? g.fillEllipse(inside) : g.drawEllipse(inside, 1);
    theme.write(g, said(), theme.text(13), colour, kWords, y + 4.5f, static_cast<float>(getWidth()) - kWords);
  }

 private:
  static constexpr float kWords = 21;
  bool loads_ = false;
};
constexpr float kTitleWide = 288, kApart = 15;

juce::String typeOf(const Entry &block) {  // "Fuzz, AC128"
  const juce::String more = variant(block.name);
  return art::wordOf(block) + (more.isEmpty() ? "" : ", " + more);
}
}  // namespace

template <class Part>
Part &Panel::part(std::unique_ptr<Part> what, std::function<void(Part &)> place,
                  std::function<void(Part &)> show) {
  Part &its = *what;
  addAndMakeVisible(its);
  parts_.push_back({std::move(what), [place, &its] { place(its); }, [show, &its] { if (show) show(its); }});
  return its;
}

juce::TextButton &Panel::button(const juce::String &words, Area area, std::function<void()> pressed) {
  auto out = std::make_unique<juce::TextButton>(words);
  out->onClick = std::move(pressed);
  return part<juce::TextButton>(std::move(out), [this, area](juce::TextButton &its) {
    its.setBounds(area.translated(0, area.getY() > kPanelHigh - kFootHigh ? extra() : 0).toNearestInt());
  });
}

void Panel::show(int id) {
  if (id != id_) page_ = 0;
  id_ = id;
  refresh();
}

void Panel::begin() {
  for (const Placed &each : parts_)
    if (auto *boxes = dynamic_cast<AddBlock *>(each.what.get())) boxes->begin();
}

void Panel::refresh() {
  const Entry *block = its();
  const juce::String now = juce::String(id_) + "/" + juce::String(static_cast<int>(page_)) +
                           (block == nullptr ? juce::String(desk_.rig().blocks().empty() ? "empty" : "")
                                             : "/" + block->source.called + "/" + block->problem +
                                                   "/" + juce::String(juce::pointer_sized_int(block->source.data.get())) +
                                                   (desk_.rig().muted(id_) ? "/muted" : ""));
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
  parts_.clear();
  const Entry *block = its();
  if (id_ == kGuitar) buildGuitar();
  else if (block == nullptr) buildNothing();
  else if (block->problem.isNotEmpty() || desk_.rig().muted(id_)) buildProblem(*block);
  else buildBlock(*block);
  resized();
}

void Panel::resized() {
  for (const Placed &each : parts_) each.place();
}

// ---- a pedal or an EQ ----

void Panel::buildBlock(const Entry &block) {
  const int id = id_;
  const std::vector<Page> all = pages(block.controls, block.bypass);
  if (block.reacts())
    fed_ = &part<Fed>(std::make_unique<Fed>(), [this](Fed &its) {
                 const Entry *now = desk_.rig().find(id_);
                 if (now == nullptr) return;
                 const float room = kTitleWide - its.wide() - kApart;
                 const float x = 35 + kApart + std::min(room, juce::GlyphArrangement::getStringWidth(themeOf(*this).text(13), typeOf(*now)));
                 its.setBounds(Area(x, 55, its.wide(), 19).toNearestInt());
               },
               [this, id](Fed &its) {
                 const Entry *now = desk_.rig().find(id);
                 its.setVisible(now != nullptr && now->heard());  // else nothing is plugged into it
                 its.show(desk_.rig().loadedBy() == id);
               });
  page_ = std::min(page_, all.size() - 1);
  const Page &page = all[page_];
  const auto middle = [this] { return extra() / 2; };
  const auto at = [this, id](size_t control) {
    const Entry *now = desk_.rig().find(id);
    return now == nullptr ? 0.0 : now->controls[control].at;
  };

  for (const Page::Dial &dial : page.dials)
    part<Knob>(std::make_unique<Knob>(block.controls[dial.control], page.radius, page.two ? Knob::Words::small : Knob::Words::under,
                                      [this, id, k = dial.control](double place) { desk_.turn(id, k, place); }),
               [=, this](Knob &knob) { knob.centre(dial.centre.translated(0, middle()), dial.width); },
               [=, this](Knob &knob) { knob.show(at(dial.control)); });
  for (const Page::Toggle &each : page.toggles)
    part<Thrown>(makeSwitch(block.controls[each.control], each.beside ? Names::beside : Names::under,
                            [this, id, k = each.control](double place) { desk_.turn(id, k, place); }),
                 [=, this](Thrown &its) { its.setBounds(each.area.translated(0, middle()).toNearestInt()); },
                 [=, this](Thrown &its) { its.show(at(each.control)); });

  // the drawn footswitches, then the block's own
  for (const auto &[k, x, width] : page.feet) {
    const Control &control = block.controls[k];
    auto foot = std::make_unique<Foot>(control.name);
    foot->onClick = [this, id, k = k, at, count = control.positions.size()] {
      desk_.turn(id, k, (juce::roundToInt(at(k)) + 1) % count);
      refresh();
    };
    part<Foot>(std::move(foot), [=, this, x = x, width = width](Foot &its) { its.centre({x, 189 + middle()}, width); },
               [k = k, at, name = control.name, places = control.positions](Foot &its) {
                 const int place = juce::roundToInt(at(k));
                 its.show(place > 0, {name, places[place]});
               });
  }
  auto foot = std::make_unique<Foot>("On");
  foot->onClick = [this, id] {
    const Entry *now = desk_.rig().find(id);
    if (now != nullptr) desk_.change([id, on = !now->on](Rig &rig) { rig.switchOn(id, on); });
  };
  part<Foot>(std::move(foot), [=, this](Foot &its) { its.centre({kFootX, 189 + middle()}, 84); },
             [this, id](Foot &its) {
               const Entry *now = desk_.rig().find(id);
               if (now == nullptr) return;
               juce::StringArray words{now->on ? "On" : "Bypassed"};
               if (now->bypass >= 0) words.addArray({"The circuit's", "own bypass"});
               else if (now->kind == Kind::pedal && now->buffered) words.addArray({"Buffered", "bypass"});
               else if (now->kind == Kind::pedal) words.add("True bypass");
               its.setEnabled(!now->out);
               its.show(now->on, words);
             });

  if (all.size() > 1) {
    juce::StringArray numbers;
    for (size_t k = 1; k <= all.size(); k++) numbers.add(juce::String(static_cast<int>(k)));
    const float wide = 32 * static_cast<float>(all.size());
    part<OneOf>(std::make_unique<OneOf>(numbers, false, [this](int which) {
                  page_ = static_cast<size_t>(which);
                  juce::MessageManager::callAsync([safe = SafePointer<Panel>(this)] { if (safe != nullptr) safe->refresh(); });
                }),
                [=, this](OneOf &its) { its.setBounds(Area(kPanelWide - 24 - wide, 33, wide, 26).toNearestInt()); },
                [this](OneOf &its) { its.show(static_cast<int>(page_)); });
  }

  const float y = kPanelHigh - 41;
  if (block.kind == Kind::pedal) {
    auto quality = std::make_unique<OneOf>(juce::StringArray{"Default", "High fidelity", "CPU saver"}, false, [this, id](int which) {
      desk_.change([id, which](Rig &rig) { rig.setQuality(id, static_cast<Quality>(which)); });
    });
    quality->button(0).setTooltip("As the whole chain is set");
    quality->button(1).setTooltip("Worked out at twice the rate: the cleanest treble");
    quality->button(2).setTooltip("A bit over half the work, and less delay. Loud high notes may sound harsher");
    if (block.onlyHigh())
      for (const int which : {0, 2}) {
        quality->button(which).setEnabled(false);
        quality->button(which).setTooltip("This pedal cuts out in CPU saver, so it always plays in High fidelity");
      }
    part<OneOf>(std::move(quality), [=, this](OneOf &its) { its.setBounds(Area(34, y + extra(), 270, 28).toNearestInt()); },
                [this, id](OneOf &its) {
                  if (const Entry *now = desk_.rig().find(id)) its.show(static_cast<int>(now->onlyHigh() ? Quality::high : now->quality));
                });
  }
  const bool file = block.kind == Kind::pedal;
  juce::TextButton &take = button("Take out", {file ? 500.0f : 584.0f, y, 76, 28}, [this, id] {
    const Entry *now = desk_.rig().find(id);
    if (now != nullptr) desk_.change([id, out = !now->out](Rig &rig) { rig.takeOut(id, out); });
  });
  parts_.back().show = [this, id, &take] {
    const Entry *now = desk_.rig().find(id);
    take.setButtonText(now != nullptr && now->out ? "Put back" : "Take out");
  };
  take.setTooltip("Out of the chain for a moment, as if it weren't there");
  if (file) button("Replace...", {582, y, 78, 28}, [this, id] { desk_.replace(id); });
  auto dots = std::make_unique<Dots>();
  dots->onClick = [this, id, &its = *dots] { desk_.menu(id, its); };
  part<Dots>(std::move(dots), [=, this](Dots &its) { its.setBounds(Area(664, y + extra(), 28, 28).toNearestInt()); });
}

void Panel::buildProblem(const Entry &block) {
  const int id = id_;
  const bool muted = block.problem.isEmpty();
  juce::TextButton &first = button(muted ? "Start again" : "Find it...", {34, 206, 104, 30}, [this, id, muted] {
    if (muted) desk_.change([id](Rig &rig) { rig.restart(id); });
    else desk_.replace(id);
  });
  first.setToggleState(true, juce::dontSendNotification);
  button(muted ? "Take out" : "Remove", {148, 206, 90, 30}, [this, id, muted] {
    desk_.change([id, muted](Rig &rig) { muted ? rig.takeOut(id, true) : rig.remove(id); });
  });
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

  part<OneOf>(std::make_unique<OneOf>(pickups, true, [=, this](int which) {
                set([=, this](Guitar &guitar) {
                  guitar.pickup = which - 1;
                  if (!guitar.buffered()) guitar.pot = guitar.its().usualPot;
                });
              }),
              [=, this, count = pickups.size()](OneOf &its) {
                its.setBounds(Area(34, kBetween, 200, kGuitarList * static_cast<float>(count)).toNearestInt());
              },
              [this](OneOf &its) { its.show(desk_.rig().guitar().pickup + 1); });
  part<OneOf>(std::make_unique<OneOf>(pots, true, [=, this](int which) {
                set([=, this](Guitar &guitar) { guitar.pot = static_cast<size_t>(which); });
              }),
              [=, this, count = pots.size()](OneOf &its) {
                its.setBounds(Area(262, kBetween, 120, kGuitarList * static_cast<float>(count)).toNearestInt());
              },
              [this](OneOf &its) {
                its.show(static_cast<int>(desk_.rig().guitar().pot));
                its.setEnabled(!desk_.rig().guitar().buffered());
              });
  Control volume;
  volume.name = "Guitar volume";
  volume.at = desk_.rig().guitar().volume;
  volume.usual = 1;
  part<Knob>(std::make_unique<Knob>(volume, 40.0f, Knob::Words::under,
                                    [=, this](double place) { set([=, this](Guitar &guitar) { guitar.volume = place; }); }),
             [](Knob &its) { its.centre({548, 160}, 140); },
             [this](Knob &its) {  // buffered, the real guitar's is the only one
               const Guitar &guitar = desk_.rig().guitar();
               its.setEnabled(!guitar.buffered());
               its.show(guitar.buffered() ? 1 : guitar.volume);
             });
  auto feels = std::make_unique<Words>(juce::String(), Theme::kHigh, 12.0f);
  part<Words>(std::move(feels), [this](Words &its) { its.setBounds(Area(34, 286, 208, 66 + extra()).toNearestInt()); },
              [this](Words &its) {
                const Entry *pedal = desk_.rig().feelsGuitar();
                its.say(pedal == nullptr ? juce::String()
                                         : "The " + desk_.rig().nameOf(*pedal) + " reacts to the guitar plugged into it. Choose your pickup and it will here too.");
              });
}

void Panel::paintGuitar(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const Rig &rig = desk_.rig();
  title(g, "Guitar", "Before everything else in the chain", Theme::kText2, 400, 400);
  theme.write(g, "Pickup", theme.text(12), Theme::kText2, 34, kBetween - 9, 200);
  theme.write(g, "Volume pot", theme.text(12), Theme::kText2, 262, kBetween - 9, 120);
  const Entry *loads = rig.find(rig.loadedBy());
  const juce::String said = rig.guitar().buffered() ? "Nothing loads your pickup"
                            : loads != nullptr      ? "Loaded by the " + rig.nameOf(*loads)
                                                    : "Nothing loads it: what comes first has a buffer";
  theme.centred(g, said, theme.text(12), Theme::kText2, 548, 268, 300);
  juce::AttributedString help(kGuitarHelp);
  help.setFont(theme.text(12));
  help.setColour(juce::Colour(Theme::kText2));
  help.draw(g, Area(262, 286, kPanelWide - 262 - 30, 66 + extra()));
}

// ---- nothing yet ----

void Panel::buildNothing() {
  const bool all = desk_.rig().blocks().empty();  // with an amp or a cab, only the pedal is missing
  // they go once one is picked: the keyboard isn't to jump to whatever is first in the window
  part<AddBlock>(std::make_unique<AddBlock>(desk_, all ? AddBlock::Boxes::all : AddBlock::Boxes::pedal,
                                            [] { juce::Component::unfocusAllComponents(); }),
                 [this](AddBlock &its) {
                   its.setTopLeftPosition((getWidth() - its.getWidth()) / 2, (getHeight() - its.getHeight()) / 2 + 40);
                   boxes_ = static_cast<float>(its.getY());
                 },
                 [](AddBlock &its) { its.refresh(); });
}

void Panel::paintNothing(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const bool all = desk_.rig().blocks().empty();
  const float x = static_cast<float>(getWidth()) / 2;
  theme.centred(g, all ? "Start a chain" : "No pedal yet", theme.title(32, false), Theme::kText, x, boxes_ - 72, 600);
  theme.centred(g, all ? "Pick what comes first. Everything can be moved later." : "The chain plays without one too.",
                theme.text(14), Theme::kText2, x, boxes_ - 42, 600);
}

// ---- drawing ----

void Panel::title(juce::Graphics &g, const juce::String &name, const juce::String &under, juce::uint32 colour,
                  float width, float below) {
  const Theme &theme = themeOf(*this);
  float size = 30;  // a long name is a little smaller, then cut
  while (size > 22 && juce::GlyphArrangement::getStringWidth(theme.title(size), name) > width) size--;
  theme.write(g, name, theme.title(size), Theme::kText, 34, 45, width);
  theme.write(g, under, theme.text(13), colour, 35, 69, below);
  g.setColour(juce::Colour(Theme::kLine));
  g.fillRect(Area(0, kTitleHigh, kPanelWide, 1));
}

void Panel::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const Entry *block = its();
  const bool muted = desk_.rig().muted(id_);
  const Area all = getLocalBounds().toFloat();
  const bool wrong = block != nullptr && (block->problem.isNotEmpty() || muted);
  const juce::uint32 mark = muted ? Theme::kError : Theme::kWarning;
  theme.panel(g, all, wrong ? mark : Theme::kLine);
  if (id_ == kGuitar) return paintGuitar(g);
  if (block == nullptr) return paintNothing(g);

  const art::Look look = art::lookOf(*block);
  const bool lit = block->on && !block->out && !wrong;
  const juce::Colour colour = lit ? art::colourOf(look) : juce::Colour(Theme::kText3);
  const size_t count = wrong ? 1 : pages(block->controls, block->bypass).size();
  const float end = count > 1 ? kPanelWide - 40 - 32 * static_cast<float>(count) : kPanelWide - 1;
  art::engrave(g, {330, 8, end - 330, 76}, look, colour.withMultipliedAlpha(lit ? 1.0f : .45f));
  title(g, shortName(block->name), typeOf(*block), lit ? art::colourOf(look).getARGB() : Theme::kText3, kTitleWide,
        fed_ != nullptr && fed_->isVisible() ? static_cast<float>(fed_->getX()) - kApart - 35 + 1 : kTitleWide);

  if (wrong) {
    const juce::String sign = juce::String::charToString(0x25b2) + " ";
    theme.write(g, sign + (muted ? "Muted" : block->missing ? "File not found" : "Can't be played"),
                theme.text(13), mark, 34, 126, 640);
    juce::AttributedString why(muted ? "The engine can't follow this pedal as it's set. No sound gets through it. Turn "
                                       "one of its knobs back, start it again, or take it out."
                               : block->missing ? block->source.called +
                                                      (block->source.file == juce::File() ? juce::String(" isn't in the preset.")
                                                                                          : " was last in " + block->source.file.getParentDirectory().getFullPathName() + ".") +
                                                      " The sound goes past it."
                                                : block->problem + " The sound goes past it.");
    why.setFont(theme.text(13));
    why.setColour(juce::Colour(Theme::kText2));
    why.draw(g, {34, 140, kPanelWide - 68, 60});
    return;
  }
  g.setColour(juce::Colour(Theme::kLine));
  g.fillRect(Area(0, all.getBottom() - kFootHigh, kPanelWide, 1));
  if (block->out) {
    theme.dashed(g, all.reduced(5), Theme::kText3);
    theme.write(g, "Taken out: no sound goes through it.", theme.text(12), Theme::kText2, 34, kTitleHigh + 20, 400);
  }
}

}  // namespace player
