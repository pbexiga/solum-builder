#include "boxes.h"

#include "amp.h"
#include "art.h"
#include "cab.h"

namespace player {
namespace {
using Area = juce::Rectangle<float>;

// Where things are in the two boxes, from their left.
constexpr float kFoot = 44, kCabFoot = 43;  // the On switch, from the right
constexpr float kOnWide = 88, kCabOnWide = 84;  // its part of the box
constexpr float kLeft = 206, kCabLeft = 159;  // the line past the levels and the knobs
constexpr float kBand = 252, kBands = 46;  // the EQ's first slider, and from one to the next
constexpr float kBandTop = 82, kBandFoot = 136;
constexpr float kEqMiddle = kBand + 2 * kBands, kEqSwitch = 478;
constexpr float kLowCut = 197, kCuts = 58;  // the cab's two: as near as their figures allow
constexpr float kOff = .4f;  // how much is left of the EQ's sliders when it's off

Control volumeControl() {
  Control out;
  out.ref = "volume";
  out.name = "Volume";
  out.unit = "dB";
  out.low = kLeastVolume;
  out.high = kMostVolume;
  out.at = out.usual = kNewVolume;
  return out;
}
}  // namespace

void Box::refresh() {
  const Entry *block = its();
  Theme &window = themeOf(*getParentComponent());
  const bool used = block != nullptr && desk_.marked() == block->id;
  lit_ = block != nullptr && block->on;
  wearIn(*this, block == nullptr ? window
                : block->problem.isNotEmpty()
                    ? window.grey(used)
                    : window.painted(art::lookOf(*block), block->on, used));
  const juce::String now = block == nullptr
                               ? juce::String(waits() != nullptr ? "waits" : "")
                               : juce::String(block->id) + "/" + block->source.checksum +
                                     block->source.called + "/" + block->problem +
                                     (block->global ? "/global" : "");
  if (now != made_) {
    made_ = now;
    build(block);
    resized();
  }
  setTooltip(block == nullptr || block->instead.isEmpty()
                 ? juce::String()
                 : block->name + ", instead of " + block->instead);
  if (block != nullptr) {
    for (size_t k = 0; k < turned_.size(); k++)
      if (turned_[k] != nullptr) turned_[k]->show(block->controls[k].at);
    if (eq_ != nullptr) {
      const double at = block->controls[Amp::eqSwitch].at;
      eq_->show(at);
      for (size_t k = Amp::firstBand; k < turned_.size(); k++)
        turned_[k]->setAlpha(at > .5 ? kOff : 1.0f);
    }
    if (on_ != nullptr) on_->show(block->on, {block->on ? "On" : "Bypassed"});
  }
  repaint();
}

juce::String Box::said(const Entry &block) const {
  if (!block.global) return {};
  // what it's instead of only where there's room for it: it's in the tooltip too
  const juce::String instead = "Global, instead of " + block.instead;
  const auto wide = [&](const juce::String &words, const juce::Font &font) {
    return juce::GlyphArrangement::getStringWidth(font, words);
  };
  const Theme &theme = themeOf(*this);
  const bool room = wide(block.name, theme.title(19, false)) + wide(instead, theme.text(12)) + 140 <
                    static_cast<float>(getWidth());
  return block.instead.isNotEmpty() && room ? instead : juce::String("Global");
}

void Box::build(const Entry *block) {
  turned_.clear();
  eq_.reset();
  on_.reset();
  dots_.reset();
  levels_.reset();
  first_.reset();
  second_.reset();
  if (block == nullptr) {
    first_ = std::make_unique<juce::TextButton>(waits() != nullptr   ? "Add"
                                                : kind_ == Kind::amp ? "Amp..."
                                                                     : "Cab...");
    first_->setTitle(first_->getButtonText() + (waits() == nullptr   ? ""
                                                : kind_ == Kind::amp ? " the global amp"
                                                                     : " the global cab"));
    first_->onClick = [this] { desk_.add(kind_); };
    addAndMakeVisible(*first_);
    return;
  }
  const int id = block->id;
  if (block->problem.isNotEmpty()) {
    first_ = std::make_unique<juce::TextButton>("Find it...");
    first_->setToggleState(true, juce::dontSendNotification);
    first_->onClick = [this, id] { desk_.replace(id); };
    second_ = std::make_unique<juce::TextButton>("Remove");
    second_->onClick = [this, id] { desk_.change([id](Rig &rig) { rig.remove(id); }); };
    addAndMakeVisible(*first_);
    addAndMakeVisible(*second_);
    return;
  }
  const bool amp = kind_ == Kind::amp;
  for (size_t k = 0; k < block->controls.size(); k++) {
    const Control &control = block->controls[k];
    const auto turn = [this, id, k](double place) { desk_.turn(id, k, place); };
    turned_.emplace_back();
    if (control.isSwitch()) {
      eq_ = makeSwitch(control, Names::only, [this, turn](double place) {
        turn(place);
        refresh();
      });
      addAndMakeVisible(*eq_);
      continue;
    }
    if (k < static_cast<size_t>(amp ? int{Amp::firstBand} : int{Cab::lowCut}))
      turned_.back() = std::make_unique<Knob>(control, amp ? 20.0f : 24.0f,
                                              amp ? Knob::Words::beside : Knob::Words::under, turn);
    else
      turned_.back() = std::make_unique<Fader>(control, amp, turn);
    addAndMakeVisible(*turned_.back());
  }
  on_ = std::make_unique<Foot>(kind_ == Kind::amp ? "Amp on" : "Cab on", 21.0f);
  on_->onClick = [this, id] {
    if (const Entry *now = desk_.rig().find(id))
      desk_.change([id, on = !now->on](Rig &rig) { rig.switchOn(id, on); });
  };
  addAndMakeVisible(*on_);
  levels_ = std::make_unique<InOut>(
      amp ? "In is after Input, as the capture gets it. Its line is the most this capture was made "
            "for: past it, it may not sound as the amp would."
          : "The line is where the sound card is full with Volume at 0 dB.");
  addAndMakeVisible(*levels_);
  dots_ = std::make_unique<Dots>();
  dots_->onClick = [this, id] { desk_.menu(id, *dots_); };
  addAndMakeVisible(*dots_);
}

void Box::resized() {
  const float wide = static_cast<float>(getWidth());
  const auto knob = [&](size_t k, float x, float y, float words) {
    static_cast<Knob &>(*turned_[k]).centre({x, y}, words);
  };
  const auto fader = [&](size_t k, float x, float top, float foot, float width) {
    static_cast<Fader &>(*turned_[k]).place(x, top, foot, width);
  };
  if (eq_ != nullptr) {
    knob(Amp::input, 99, 77, 61);
    knob(Amp::output, 99, 136, 61);
    for (size_t k = Amp::firstBand; k < turned_.size(); k++)
      fader(k, kBand + kBands * static_cast<float>(k - Amp::firstBand), kBandTop, kBandFoot,
            kBands);
    eq_->setBounds(Area(kEqSwitch - 20, 87, 40, 76).toNearestInt());
  } else if (!turned_.empty()) {
    static_cast<Knob &>(*turned_[Cab::level]).centre({103, 90}, 72, 38);
    fader(Cab::lowCut, kLowCut, kBandTop, kBandFoot, kCuts);
    fader(Cab::highCut, kLowCut + kCuts, kBandTop, kBandFoot, kCuts);
  }
  if (on_ != nullptr) on_->centre({wide - (kind_ == Kind::amp ? kFoot : kCabFoot), 93}, 76);
  if (levels_ != nullptr) levels_->setBounds(12, 58, 46, 102);
  if (dots_ != nullptr) dots_->setBounds(getWidth() - 46, 18, 28, 26);
  if (first_ != nullptr) first_->setBounds(24, 116, 90, 30);
  if (second_ != nullptr) second_->setBounds(122, 116, 80, 30);
}

void Box::showLevels(const Meters &meters) {
  if (const Entry *block = its(); block != nullptr && levels_ != nullptr)
    levels_->show(meters.blocks[kind_ == Kind::amp ? Meters::amp : Meters::cab],
                  desk_.rig().most(block->id), desk_.rig().trimmed(block->id));
}

void Box::mouseDown(const juce::MouseEvent &e) {
  const Entry *block = its();
  if (block == nullptr) return;
  if (e.mods.isPopupMenu() && dots_ != nullptr) desk_.menu(block->id, *dots_);
  // only the chain chooses, unless nothing is chosen
  else if (!e.mods.isPopupMenu())
    desk_.pointOut(block->id);
}

void Box::drawGround(juce::Graphics &g) {
  if (desk_.bare()) return;
  const Theme &theme = themeOf(*this);
  const Entry *block = its();
  const Area all = getLocalBounds().toFloat();
  const bool wrong = block != nullptr && block->problem.isNotEmpty();
  theme.panel(g, all,
              wrong ? Theme::kWarning
              : block != nullptr && theme.manner.rises == 0 && desk_.marked() == block->id
                  ? Theme::kAccent
                  : Theme::kLine);
  const juce::uint64 mark = kind_ == Kind::amp ? 4 : 5;  // the box's, whatever is in it
  if (block == nullptr) return theme.worn(g, all, {mark, lightOver(*this)});
  theme.worn(
      g, all,
      {mark, lightOver(*this),
       wrong ? juce::Point<float>()
             : juce::Point<float>(all.getWidth() - (kind_ == Kind::amp ? kFoot : kCabFoot), 93)});
  shadows(g, *this);
}

void Box::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const Entry *block = its();
  const Area all = getLocalBounds().toFloat();
  const juce::String word = kind_ == Kind::amp ? "Amp" : "Cab";
  const bool wrong = block != nullptr && block->problem.isNotEmpty();
  paintGround(g);
  if (block == nullptr) {
    const Entry *waits = this->waits();
    theme.write(g,
                (waits != nullptr       ? "This preset has no "
                 : desk_.rig().global() ? "No global "
                                        : "No ") +
                    word.toLowerCase(),
                theme.title(19, false), Theme::kText2, 24, 36, 300);
    theme.write(g,
                waits != nullptr     ? "Add your global one: " + waits->name
                : kind_ == Kind::amp ? juce::String("A NAM capture (.nam)")
                                     : juce::String("An impulse response (.wav)"),
                theme.text(12), Theme::kText2, 24, 64, all.getWidth() - 48);
    return;
  }
  const bool lit = lit_ && !wrong;
  art::icon(g, Area(44, 44).withCentre({kind_ == Kind::amp ? 38.0f : 37.0f, 30}),
            art::lookOf(*block), theme.colour(lit ? Theme::kText2 : Theme::kEdge), 1.75f);
  const juce::Font title = theme.title(19, false), small = theme.text(12);
  const juce::String more = said(*block);
  const float room = all.getWidth() - 62 - 54,
              wants = more.isEmpty() ? 0 : juce::GlyphArrangement::getStringWidth(small, more) + 14;
  theme.write(g, block->name, title, Theme::kText, 62, 36, room - wants);
  if (wants > 0)
    theme.write(g, more, small, Theme::kText2, 62 + room - wants, 35, wants,
                juce::Justification::right);
  if (wrong) {
    theme.write(g,
                juce::String::charToString(0x25b2) +
                    (block->missing ? " File not found" : " Can't be played"),
                theme.text(13), Theme::kWarning, 24, 64, 400);
    theme.write(g, block->missing ? block->needs() : block->problem, theme.text(12), Theme::kText2,
                24, 86, all.getWidth() - 48);
    return;
  }
  theme.rule(g, {all.getWidth() - (kind_ == Kind::amp ? kOnWide : kCabOnWide), 50, 1, 110});
  theme.rule(g, {kind_ == Kind::amp ? kLeft : kCabLeft, 50, 1, 110});
  if (kind_ == Kind::amp) {
    theme.centred(g, "5-band EQ", theme.text(13), Theme::kText, kEqMiddle, 53, 100);
    theme.write(g, "dB", theme.text(10), Theme::kText3, kBand - 43, 72, 20,
                juce::Justification::horizontallyCentred);
    theme.write(g, "Hz", theme.text(10), Theme::kText3, kBand - 43, 156, 20,
                juce::Justification::horizontallyCentred);
    const float dashes[] = {2, 3};
    g.setColour(theme.colour(Theme::kText2).withAlpha(.55f));
    g.drawDashedLine({kBand - 20, (kBandTop + kBandFoot) / 2, kBand + 4 * kBands + 20,
                      (kBandTop + kBandFoot) / 2},
                     dashes, 2);
  }
}

VolumeBox::VolumeBox(Desk &desk)
    : desk_(desk),
      knob_(volumeControl(), 35.0f, Knob::Words::under,
            [this](double db) { desk_.change([db](Rig &rig) { rig.setVolume(db); }); }),
      whose_({"Preset", "Global"}, false, [this](int which) { desk_.setGlobal(which == 1); }) {
  whose_.still();
  whose_.button(0).setTooltip("The amp and cab saved in the preset");
  whose_.button(1).setTooltip("Your own amp and cab, the same with every preset");
  mute_.setTooltip("No sound, until you press it again. It isn't saved in the preset");
  mute_.onClick = [this] { desk_.setMute(!desk_.muted()); };
  addAndMakeVisible(knob_);
  addAndMakeVisible(whose_);
  addAndMakeVisible(mute_);
  addAndMakeVisible(out_);
}

void VolumeBox::refresh() {
  knob_.show(desk_.rig().volume());
  whose_.show(desk_.rig().global() ? 1 : 0);
  mute_.setToggleState(desk_.muted(), juce::dontSendNotification);
  mute_.setTitle(desk_.muted() ? "Muted" : "Mute");
}

void VolumeBox::resized() {
  knob_.centre({112, 95}, 106, 32);  // as far from its meter as the amp's and the cab's from theirs
  out_.setBounds(12, 56, 52, 104);
  whose_.setBounds(getWidth() - 121, 8, 109, 25);
  mute_.setBounds(getWidth() - 62, 63, 50, 66);  // its button level with the knob
}

void VolumeBox::drawGround(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  theme.panel(g, getLocalBounds().toFloat());
  theme.worn(g, getLocalBounds().toFloat(), {2, lightOver(*this)});
  shadows(g, *this);
}

void VolumeBox::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  paintGround(g);
  theme.write(g, "Amp and cab", theme.text(12), Theme::kText2, 20, 25, 100);
  theme.split(g, {0, 42, static_cast<float>(getWidth()), 1});
}

void VolumeBox::Mute::paintButton(juce::Graphics &g, bool over, bool down) {
  press_.to(down ? 1.0f : 0.0f);
  themeOf(*this).mute(g, {static_cast<float>(getWidth()) / 2, 32}, getToggleState(),
                      over || hasKeyboardFocus(true), press_.at());
}

}  // namespace player
