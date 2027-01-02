#include "sheets.h"

#include <algorithm>
#include <cmath>

#include "links.h"
#include "newer.h"

namespace player {
namespace {
using Area = juce::Rectangle<float>;
constexpr int kSide = 24, kTitled = 58, kAnswer = 30;
}  // namespace

// ---- what's in them ----

void Words::say(const juce::String &words) {
  words_ = words;
  setTitle(words);
  repaint();
}

juce::AttributedString Words::laid() const {
  juce::AttributedString out(words_);
  out.setFont(themeOf(*this).text(size_));
  out.setColour(themeOf(*this).colour(colour_));
  out.setLineSpacing(3);
  if (centred_) out.setJustification(juce::Justification::horizontallyCentred);
  return out;
}

int Words::highAt(int width) const {
  if (words_.isEmpty()) return 0;
  juce::TextLayout layout;
  layout.createLayout(laid(), static_cast<float>(width));
  return static_cast<int>(std::ceil(layout.getHeight())) + 1;
}

void Words::paint(juce::Graphics &g) {
  if (!oneLine_) return laid().draw(g, getLocalBounds().toFloat());
  const Theme &theme = themeOf(*this);
  const juce::Font font = theme.text(size_);
  theme.write(g, words_, font, colour_, 0, font.getAscent(), static_cast<float>(getWidth()));
}

void Tick::paintButton(juce::Graphics &g, bool over, bool) {
  const Theme &theme = themeOf(*this);
  const Area box(0, static_cast<float>(getHeight() - 16) / 2, 16, 16);
  theme.tick(g, box, getToggleState(), over);
  if (hasKeyboardFocus(true)) theme.focus(g, box.expanded(3), 5);
  theme.write(g, getButtonText(), theme.text(13), Theme::kText, 27,
              static_cast<float>(getHeight()) / 2 + 5, static_cast<float>(getWidth()) - 27);
}

Note::Note(const juce::String &words, const juce::String &does) : button(does), words_(words) {
  button.getProperties().set("list", true);
  addAndMakeVisible(words_);
  addAndMakeVisible(button);
}
void Note::resized() {
  button.setBounds(getWidth() - 165, (getHeight() - 30) / 2, 152, 30);
  const int wide = getWidth() - 190, high = words_.highAt(wide);
  words_.setBounds(13, (getHeight() - high) / 2, wide, high);
}

Line::Line(const juce::String &title, const juce::String &hint) : hint_(hint) {
  setTitle(title);
  setName(title);
  setSelectAllWhenFocused(true);
  setEscapeAndReturnKeysConsumed(false);  // they're the sheet's
}
void Line::lookAndFeelChanged() {  // as Figure's
  if (const auto *theme = dynamic_cast<const Theme *>(&getLookAndFeel()))
    setTextToShowWhenEmpty(hint_, theme->colour(Theme::kText3));
}
void Line::resized() {
  applyFontToAllText(themeOf(*this).text(13));
  setJustification(juce::Justification::centredLeft);
  setIndents(10, 0);
  TextEditor::resized();
}

// ---- one ----

Sheet::Sheet(const juce::String &title, int width) : title_(title), width_(width) {
  setTitle(title);
  setFocusContainerType(FocusContainerType::keyboardFocusContainer);
  setWantsKeyboardFocus(true);
  addChildComponent(warning_);
}
Sheet::Sheet(const juce::String &title, int width, int high) : Sheet(title, width) {
  setSize(width, high);
}

void Sheet::addRow(std::unique_ptr<juce::Component> part, int high, int under, int in) {
  addAndMakeVisible(*part);
  rows_.push_back({std::move(part), high, under, in});
}

juce::TextButton &Sheet::answer(const juce::String &words, bool main,
                                std::function<void()> pressed) {
  answers_.push_back(std::make_unique<juce::TextButton>(words));
  juce::TextButton &out = *answers_.back();
  out.onClick = std::move(pressed);
  out.setToggleState(main, juce::dontSendNotification);
  if (main) main_ = &out;
  addAndMakeVisible(out);
  return out;
}

juce::TextButton &Sheet::aside(const juce::String &words, std::function<void()> pressed) {
  aside_ = std::make_unique<juce::TextButton>(words);
  aside_->getProperties().set("quiet", true);
  aside_->onClick = std::move(pressed);
  addAndMakeVisible(*aside_);
  return *aside_;
}

void Sheet::warn(const juce::String &words) {
  warning_.say(words);
  warning_.setVisible(words.isNotEmpty());
  fit();
}

void Sheet::attempt(const std::function<void()> &how) {
  try {
    how();
  } catch (const std::runtime_error &why) {
    warn(why.what());
  }
}

void Sheet::fit() {
  const int wide = width_ - 2 * kSide;
  int y = kTitled;
  for (const Row &row : rows_) {
    if (!row.part->isVisible()) continue;
    const auto *words = dynamic_cast<const Words *>(row.part.get());
    const int high = row.high > 0       ? row.high
                     : words != nullptr ? words->highAt(wide - row.in)
                                        : row.part->getHeight();
    row.part->setBounds(kSide + row.in, y, wide - row.in, high);
    y += high + row.under;
  }
  if (warning_.isVisible()) {
    warning_.setBounds(kSide, y, wide, warning_.highAt(wide));
    y += warning_.getHeight() + kBetween;
  }
  setSize(width_, y + 4 + kAnswer + kSide - 2);
  resized();
}

void Sheet::resized() {
  if (answers_.empty()) return;
  const int y = getHeight() - kSide + 2 - kAnswer;
  const auto wide = [&](const juce::TextButton &button) {
    return juce::roundToInt(juce::GlyphArrangement::getStringWidth(themeOf(*this).text(13),
                                                                   button.getButtonText())) +
           28;
  };
  int right = getWidth() - kSide;
  for (const auto &each : answers_) {
    each->setBounds(right - wide(*each), y, wide(*each), kAnswer);
    right -= wide(*each) + 8;
  }
  if (aside_ != nullptr) {
    // its words in line, or its edge
    const int left = aside_->getProperties()["quiet"] ? kSide - 10 : kSide;
    aside_->setBounds(left, y, std::min(wide(*aside_), right - left), kAnswer);
  }
}

void Sheet::begin() {
  for (const Row &row : rows_)
    if (auto *line = dynamic_cast<Line *>(row.part.get())) return line->grabKeyboardFocus();
  grabKeyboardFocus();
}

void Sheet::enter() {
  if (main_ != nullptr && main_->isEnabled()) main_->triggerClick();
}

bool Sheet::keyPressed(const juce::KeyPress &key) {
  if (key.isKeyCode(juce::KeyPress::escapeKey))
    cancel();
  else if (key.isKeyCode(juce::KeyPress::returnKey))
    enter();
  else
    return false;
  return true;
}

void Sheet::paint(juce::Graphics &g) {
  const Theme &theme = themeOf(*this);
  theme.window(g, getLocalBounds().toFloat(), marked_.value_or(Theme::kEdge));
  const float in = marked_ ? 24.0f : 0.0f;
  if (marked_)
    theme.write(g, juce::String::charToString(0x25b2), theme.text(15), *marked_, kSide, 39, 20);
  theme.write(g, title_, theme.title(19, false), marked_.value_or(Theme::kText), kSide + in, 40,
              static_cast<float>(getWidth() - 2 * kSide) - in);
}

std::unique_ptr<juce::AccessibilityHandler> Sheet::createAccessibilityHandler() {
  return std::make_unique<juce::AccessibilityHandler>(*this, juce::AccessibilityRole::dialogWindow);
}

// ---- all of them ----

Sheets::Sheets() { setVisible(false); }

void Sheets::show(std::unique_ptr<Sheet> sheet) {
  if (sheets_.empty())
    before_ = getCurrentlyFocusedComponent();
  else
    sheets_.back()->setVisible(false);
  Sheet &its = *sheet;
  sheets_.push_back(std::move(sheet));
  addAndMakeVisible(its);
  setVisible(true);
  toFront(false);
  its.fit();
  resized();
  its.begin();
  if (changed) changed();
}

void Sheets::close(const juce::Component *sheet) {
  if (!has(sheet)) return;
  while (!sheets_.empty()) {
    const bool last = sheets_.back().get() == sheet;
    removeChildComponent(sheets_.back().get());
    closed_.push_back(std::move(sheets_.back()));
    sheets_.pop_back();
    if (last) break;
  }
  juce::MessageManager::callAsync([safe = SafePointer<Sheets>(this)] {
    if (safe != nullptr) safe->closed_.clear();
  });
  if (sheets_.empty()) {
    unfocusAllComponents();  // or it'd go to whatever comes first
    setVisible(false);
    if (before_ != nullptr && before_->isShowing()) before_->grabKeyboardFocus();
  } else {
    sheets_.back()->setVisible(true);
    sheets_.back()->begin();
  }
  if (changed) changed();
}

void Sheets::closeLast() {
  if (!sheets_.empty()) close(sheets_.back().get());
}

void Sheets::tell(const juce::String &title, const juce::String &words) {
  auto sheet = std::make_unique<Sheet>(title, 420);
  sheet->say(words);
  sheet->answer("OK", true, [this] { closeLast(); });
  sheet->cancelled = [this] { closeLast(); };
  show(std::move(sheet));
}

void opensLatest(juce::TextButton &button) {
  button.setButtonText("Get the latest version");
  button.setTooltip(juce::String("Opens in your browser: ") + kLatest);
  button.onClick = [] { juce::URL(kLatest).launchInDefaultBrowser(); };
}

void Sheets::refused(const juce::String &title, const std::runtime_error &why) {
  tell(title, why.what());
  if (dynamic_cast<const Newer *>(&why) != nullptr) offerLatest();
}

void Sheets::offerLatest() {
  opensLatest(sheets_.back()->answer({}, false, [] {}));
  sheets_.back()->fit();
  resized();
}

void Sheets::ask(const juce::String &title, const juce::String &words, const juce::String &yes,
                 std::function<void()> then, const juce::String &no) {
  auto sheet = std::make_unique<Sheet>(title, 420);
  sheet->say(words);
  sheet->answer(yes, true, [this, then = std::move(then)] {
    closeLast();
    then();
  });
  sheet->answer(no, false, [this] { closeLast(); });
  sheet->cancelled = [this] { closeLast(); };
  show(std::move(sheet));
}

void Sheets::name(const juce::String &title, const juce::String &label, const juce::String &now,
                  const juce::String &yes, std::function<void(const juce::String &)> done) {
  auto sheet = std::make_unique<Sheet>(title, 420);
  Sheet &its = *sheet;
  its.label(label);
  Line &line = its.row(std::make_unique<Line>(label), 32);
  line.setInputRestrictions(40);
  line.setText(now, false);
  its.answer(yes, true, [this, &its, &line, done = std::move(done)] {
    its.attempt([&] {
      done(line.getText());
      close(&its);
    });
  });
  its.answer("Cancel", false, [this] { closeLast(); });
  its.cancelled = [this] { closeLast(); };
  show(std::move(sheet));
}

void Sheets::resized() {
  for (const auto &each : sheets_) {
    if (const auto corner = each->hung())
      each->setTopRightPosition(getWidth() - corner->x, corner->y);
    else
      each->setTopLeftPosition((getWidth() - each->getWidth()) / 2,
                               std::max(8, (getHeight() - each->getHeight()) / 2));
  }
}

void Sheets::mouseDown(const juce::MouseEvent &) {
  if (!sheets_.empty() && sheets_.back()->hung()) sheets_.back()->cancel();
}

void Sheets::paintCovered(juce::Graphics &g) {
  for (size_t k = 0; k + 1 < sheets_.size(); k++) {
    const juce::Graphics::ScopedSaveState kept(g);
    g.setOrigin(sheets_[k]->getPosition());
    sheets_[k]->paintEntireComponent(g, false);
  }
}

}  // namespace player
