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
  out.low = -60;
  out.high = 12;
  out.at = out.usual = -12;
  return out;
}
}  // namespace

void Box::refresh() {
  const Entry *block = its();
  const juce::String now = block == nullptr ? juce::String()
                                            : juce::String(block->id) + "/" + block->source.file.getFullPathName() + "/" + block->problem;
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
    first_->onClick = [this] { desk_.add(kind_, desk_.rig().blocks().size()); };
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
  theme.panel(g, all, wrong ? Theme::kWarning : block != nullptr && desk_.open() == block->id ? Theme::kAccent : Theme::kLine);
  if (block == nullptr) {
    theme.write(g, "No " + word.toLowerCase(), theme.title(19, false), Theme::kText2, 24, 36, 300);
    theme.write(g, kind_ == Kind::amp ? "A NAM capture (.nam)" : "An impulse response (.wav)", theme.text(12), Theme::kText2, 24, 64, 400);
    return;
  }
  theme.write(g, block->name, theme.title(19, false), block->out ? Theme::kText3 : Theme::kText, 24, 36, all.getWidth() - 200);
  const juce::String said = block->out ? "Taken out" : word;
  theme.write(g, said, theme.text(12), Theme::kText2, all.getWidth() - 156, 35, 100, juce::Justification::right);
  if (wrong) {
    theme.write(g, juce::String::charToString(0x25b2) + (block->missing ? " File not found" : " Can't be played"), theme.text(13),
                Theme::kWarning, 24, 64, 400);
    theme.write(g, block->missing ? "It was last in " + block->source.file.getParentDirectory().getFullPathName() : block->problem,
                theme.text(12), Theme::kText2, 24, 86, all.getWidth() - 48);
    return;
  }
  const bool lit = block->on && !block->out;
  art::icon(g, Area(92, 92).withCentre({76, 104}), art::lookOf(*block), juce::Colour(lit ? Theme::kText2 : Theme::kEdge), 1.6f);
  if (block->out) theme.dashed(g, all.reduced(5), Theme::kText3);
}

VolumeBox::VolumeBox(Desk &desk)
    : desk_(desk), knob_(volumeControl(), 46.0f, false, [this](double db) { desk_.change([db](Rig &rig) { rig.setVolume(db); }); }) {
  addAndMakeVisible(knob_);
}
void VolumeBox::resized() { knob_.centre({static_cast<float>(getWidth()) / 2, 66}, 160); }
void VolumeBox::paint(juce::Graphics &g) { themeOf(*this).panel(g, getLocalBounds().toFloat()); }

}  // namespace player
