#include "boxes.h"

#include "art.h"

namespace player {
namespace {
using Area = juce::Rectangle<float>;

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

juce::String missingWords(const Entry &block) {
  const juce::File there = block.source.file.getParentDirectory();
  return block.source.file == juce::File() ? juce::String("The sound goes past it.") : "It was last in " + there.getFullPathName();
}
}  // namespace

void Box::refresh() {
  const Entry *block = its();
  const juce::String now = block == nullptr ? juce::String()
                                            : juce::String(block->id) + "/" + block->source.checksum + block->source.called + "/" + block->problem +
                                                  (block->global ? "/global" : "");
  if (now != made_) {
    made_ = now;
    build(block);
    resized();
  }
  if (block != nullptr) {
    for (size_t k = 0; k < knobs_.size(); k++) knobs_[k]->show(block->controls[k].at);
    if (on_ != nullptr) {
      on_->show(block->on, {block->on ? "On" : "Off"});
      on_->setEnabled(!block->out);
    }
  }
  repaint();
}

void Box::build(const Entry *block) {
  knobs_.clear();
  on_.reset();
  dots_.reset();
  first_.reset();
  second_.reset();
  if (block == nullptr) {
    first_ = std::make_unique<juce::TextButton>(kind_ == Kind::amp ? "Amp..." : "Cab...");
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
  for (size_t k = 0; k < block->controls.size(); k++) {
    knobs_.push_back(std::make_unique<Knob>(block->controls[k], 30.0f, false,
                                            [this, id, k](double place) { desk_.turn(id, k, place); }));
    addAndMakeVisible(*knobs_.back());
  }
  on_ = std::make_unique<Foot>(kind_ == Kind::amp ? "Amp on" : "Cab on", 21.0f);
  on_->onClick = [this, id] {
    if (const Entry *now = desk_.rig().find(id))
      desk_.change([id, on = !now->on](Rig &rig) { rig.switchOn(id, on); });
  };
  addAndMakeVisible(*on_);
  dots_ = std::make_unique<Dots>();
  dots_->onClick = [this, id] { desk_.menu(id, *dots_); };
  addAndMakeVisible(*dots_);
}

void Box::resized() {
  const float wide = static_cast<float>(getWidth());
  for (size_t k = 0; k < knobs_.size(); k++)
    knobs_[k]->centre({wide - 52 - 106 * static_cast<float>(knobs_.size() - k), 88}, 100);
  if (on_ != nullptr) on_->centre({wide - 52, 92}, 90);
  if (dots_ != nullptr) dots_->setBounds(getWidth() - 46, 18, 28, 26);
  if (first_ != nullptr) first_->setBounds(24, 116, 90, 30);
  if (second_ != nullptr) second_->setBounds(122, 116, 80, 30);
}

void Box::mouseDown(const juce::MouseEvent &e) {
  const Entry *block = its();
  if (block == nullptr) return;
  if (e.mods.isPopupMenu() && dots_ != nullptr) desk_.menu(block->id, *dots_);
  else desk_.open(block->id);
}

void Box::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  const Entry *block = its();
  const Area all = getLocalBounds().toFloat();
  const juce::String word = kind_ == Kind::amp ? "Amp" : "Cab";
  const bool wrong = block != nullptr && block->problem.isNotEmpty();
  theme.panel(g, all, aimed_ ? Theme::kHigh : wrong ? Theme::kWarning : block != nullptr && desk_.open() == block->id ? Theme::kAccent : Theme::kLine);
  if (block == nullptr) {
    theme.write(g, (desk_.rig().global() ? "No global " : "No ") + word.toLowerCase(), theme.title(19, false), Theme::kText2, 24, 36, 300);
    theme.write(g, kind_ == Kind::amp ? "A NAM capture (.nam)" : "An impulse response (.wav)", theme.text(12), Theme::kText2, 24, 64, 340);
    return;
  }
  theme.write(g, block->name, theme.title(19, false), block->out ? Theme::kText3 : Theme::kText, 24, 36, all.getWidth() - 200);
  if (block->out) theme.write(g, "Taken out", theme.text(12), Theme::kText2, all.getWidth() - 156, 35, 100, juce::Justification::right);
  if (wrong) {
    theme.write(g, juce::String::charToString(0x25b2) + (block->missing ? " File not found" : " Can't be played"), theme.text(13),
                Theme::kWarning, 24, 64, 400);
    theme.write(g, block->missing ? missingWords(*block) : block->problem,
                theme.text(12), Theme::kText2, 24, 86, all.getWidth() - 48);
    return;
  }
  if (block->global)
    theme.write(g, block->instead.isEmpty() ? juce::String("Global") : "Global, instead of " + block->instead, theme.text(12), Theme::kText2, 24, 56,
                all.getWidth() - 48);
  const bool lit = block->on && !block->out;
  art::icon(g, Area(92, 92).withCentre({72, 108}), art::lookOf(*block), juce::Colour(lit ? Theme::kText2 : Theme::kEdge), 1.6f);
  if (block->out) theme.dashed(g, all.reduced(5), Theme::kText3);
}

VolumeBox::VolumeBox(Desk &desk)
    : desk_(desk), knob_(volumeControl(), 41.0f, false, [this](double db) { desk_.change([db](Rig &rig) { rig.setVolume(db); }); }),
      whose_({"Preset", "Global"}, false, [this](int which) { desk_.setGlobal(which == 1); }) {
  whose_.button(0).setTooltip("The amp and cab saved in the preset");
  whose_.button(1).setTooltip("Your own amp and cab, the same with every preset");
  mute_.setTooltip("No sound, until you press it again. It isn't saved in the preset");
  mute_.onClick = [this] { desk_.setMute(!desk_.muted()); };
  addAndMakeVisible(knob_);
  addAndMakeVisible(whose_);
  addAndMakeVisible(mute_);
}

void VolumeBox::refresh() {
  knob_.show(desk_.rig().volume());
  whose_.show(desk_.rig().global() ? 1 : 0);
  mute_.setToggleState(desk_.muted(), juce::dontSendNotification);
  mute_.setTitle(desk_.muted() ? "Muted" : "Mute");
}

void VolumeBox::resized() {
  const float wide = static_cast<float>(getWidth());
  knob_.centre({wide / 2, 93}, 120, 32);
  whose_.setBounds(getWidth() - 121, 8, 109, 25);
  mute_.setBounds(getWidth() - 62, 52, 50, 66);
}

void VolumeBox::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  theme.panel(g, getLocalBounds().toFloat());
  theme.write(g, "Amp and cab", theme.text(12), Theme::kText2, 20, 25, 100);
  g.setColour(juce::Colour(Theme::kLine));
  g.fillRect(0, 42, getWidth(), 1);
}

void VolumeBox::Mute::paintButton(juce::Graphics &g, bool over, bool) {
  themeOf(*this).mute(g, {static_cast<float>(getWidth()) / 2, 32}, getToggleState(), over || hasKeyboardFocus(true));
}

}  // namespace player
