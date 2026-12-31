#include "built_in.h"

#include "art.h"

namespace player {
namespace {
constexpr int kRow = 60;

constexpr BuiltIn kBuiltIn[] = {
    {Kind::eq, "EQ", "Five bands, and a level. Flat, it works as a volume.", "anywhere in the chain",
     {{"Controls", "Low cut, Low, Mid, High, High cut, Level"}, {}}},
    {Kind::gate, "Noise gate", "Silences the hiss when you stop playing.", "after the pedals with gain, before a delay or a reverb",
     {{"Controls", "Threshold, Decay"}, {"Modes", "Guitar or Classic"}}},
    {Kind::delay, "Delay", "Repeats what you play, each softer than the last.", "after the pedals with gain, before the amp or between it and the cab",
     {{"Controls", "Time, Note, Repeats, Tone, Mix"}, {"Tails", "Ring out when bypassed, or not"}}}};
}  // namespace

const BuiltIn &aboutBuiltIn(Kind kind) {
  for (const BuiltIn &each : kBuiltIn)
    if (each.kind == kind) return each;
  return kBuiltIn[0];
}

struct BuiltInList::Row : juce::Button {
  Row(BuiltInList &list, const BuiltIn &what) : Button(what.name), of(list), its(what) {
    setTooltip(juce::String("Goes best ") + its.goes);
    onClick = [this] {
      of.choose(its.kind);
      if (of.picked) of.picked(its.kind);
    };
  }
  void mouseDoubleClick(const juce::MouseEvent &) override { again(); }
  bool keyPressed(const juce::KeyPress &key) override {
    if (!key.isKeyCode(juce::KeyPress::returnKey)) return Button::keyPressed(key);
    again();
    return true;
  }
  void again() {  // later: it may do away with this row
    if (of.twice) juce::MessageManager::callAsync([does = of.twice, kind = its.kind] { does(kind); });
  }
  void paintButton(juce::Graphics &g, bool over, bool) override {
    const Theme &theme = themeOf(*this);
    const auto all = getLocalBounds().withTrimmedBottom(2);
    const bool chosen = of.chosen_ == its.kind;
    if (chosen || over) {
      g.setColour(juce::Colour(chosen ? Theme::kChosen : Theme::kPanel));
      g.fillRect(all);
    }
    const art::Look look = art::lookOf(its.kind);
    const juce::Rectangle<float> box(20, 11, 36, 36);
    theme.tile(g, box, art::colourOf(look), true);
    art::icon(g, box.reduced(2), look, juce::Colour(Theme::kBack), 3);
    const float room = static_cast<float>(getWidth()) - 72 - 16;
    theme.write(g, its.name, theme.text(15), Theme::kText, 72, 26, room);
    theme.write(g, its.does, theme.text(12), Theme::kText2, 72, 44, room);
    if (hasKeyboardFocus(true)) theme.focus(g, all.toFloat().reduced(1));
  }
  BuiltInList &of;
  const BuiltIn &its;
};

BuiltInList::BuiltInList() {
  for (const BuiltIn &each : kBuiltIn) add(std::make_unique<Row>(*this, each), kRow);
  walked = [](juce::Button &row) { row.onClick(); };
}

void BuiltInList::choose(std::optional<Kind> kind) {
  chosen_ = kind;
  repaint();
}

}  // namespace player
