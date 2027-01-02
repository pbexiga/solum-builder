#include "built_in.h"

#include "art.h"
#include "echo.h"
#include "gate.h"
#include "reverb.h"

namespace player {
namespace {
constexpr int kRow = 60;

constexpr BuiltIn kBuiltIn[] = {
    {Kind::eq,
     "EQ",
     "Five bands, and a level. Flat, it works as a volume.",
     "anywhere in the chain",
     {{"Controls", "Low cut, Low, Mid, High, High cut, Level"}, {}}},
    {Kind::gate,
     "Noise gate",
     "Silences the hiss when you stop playing.",
     "after the pedals with gain, before a delay or a reverb",
     {{"Controls", "Threshold, Decay"}, {"Modes", "Guitar or Classic"}}},
    {Kind::delay,
     "Delay",
     "Repeats what you play, each softer than the last.",
     "between the amp and the cab, before a reverb",
     {{"Controls", "Time, Note, Repeats, Tone, Mix"}, {"Tails", "Ring out when bypassed, or not"}}},
    {Kind::reverb,
     "Reverb",
     "A space around what you play, from a small room to a slow wash.",
     "between the amp and the cab, after a delay",
     {{"Types", "Room, Hall, Church, Plate, Spring, Serein"},
      {"Tails", "Rings out when bypassed, or not"}}}};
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
  bool taken() const { return !isEnabled(); }
  void mouseDoubleClick(const juce::MouseEvent &) override { again(); }
  bool keyPressed(const juce::KeyPress &key) override {
    if (!key.isKeyCode(juce::KeyPress::returnKey)) return Button::keyPressed(key);
    again();
    return true;
  }
  void again() {  // later: it may do away with this row
    if (of.twice && !taken())
      juce::MessageManager::callAsync([does = of.twice, kind = its.kind] { does(kind); });
  }
  void paintButton(juce::Graphics &g, bool over, bool) override {
    const Theme &theme = themeOf(*this);
    const auto all = getLocalBounds().withTrimmedBottom(2);
    const bool chosen = of.chosen_ == its.kind;
    if (chosen || (over && !taken())) theme.row(g, all.toFloat(), chosen);
    const art::Look look = art::lookOf(its.kind);
    const juce::Rectangle<float> box(20, 11, 36, 36);
    theme.tile(g, box, theme.colour(look, !taken()), true, true);
    art::icon(g, box.reduced(2), look, theme.colour(Theme::kBack), 2.3f);
    const float room = static_cast<float>(getWidth()) - 72 - 16;
    theme.write(g, its.name, theme.text(15), taken() ? Theme::kText3 : Theme::kText, 72, 26, room);
    theme.write(g, taken() ? "There's one in the chain already, the most there can be." : its.does,
                theme.text(12), Theme::kText2, 72, 44, room);
    if (hasKeyboardFocus(true)) theme.focus(g, all.toFloat().reduced(1));
  }
  BuiltInList &of;
  const BuiltIn &its;
};

BuiltInList::BuiltInList() {
  for (const BuiltIn &each : kBuiltIn) add(std::make_unique<Row>(*this, each), kRow);
  walked = [](juce::Button &row) {
    if (row.isEnabled()) row.onClick();
  };
}

juce::String settingOf(const Entry &its) {
  const auto rounded = [](double value, const char *unit) {
    return juce::String(juce::roundToInt(value)) + unit;
  };
  if (its.kind == Kind::gate)
    return rounded(its.controls.at(Gate::heard(its.controls, Gate::threshold)).at, " dB");
  if (its.kind == Kind::delay) return rounded(1000 * Echo::between(its.controls), " ms");
  if (its.kind == Kind::reverb)
    return its.controls.at(Reverb::type)
        .positions[juce::roundToInt(its.controls.at(Reverb::type).at)];
  return its.kind == Kind::eq ? "5-band" : juce::String();
}

void BuiltInList::refresh(bool reverb) {
  for (juce::Button *each : buttons())
    if (Row *row = dynamic_cast<Row *>(each); row != nullptr && row->its.kind == Kind::reverb)
      row->setEnabled(!reverb);
}

void BuiltInList::choose(std::optional<Kind> kind) {
  chosen_ = kind;
  repaint();
}

}  // namespace player
