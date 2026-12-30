#include "delay.h"

#include <algorithm>

namespace player {
namespace {

constexpr int kWideBox = 288, kRound = 16, kFigure = 80, kRowHigh = 22;
constexpr int kSums = 4;        // the card's in and out, the chain and the total: before the details in `lines`
constexpr int kGap = 10;        // under the card's
constexpr int kOneColumn = 6;   // details, at most
constexpr int kBetween = 28;    // columns
constexpr int kOverLine = 1, kUnderLine = 7, kOverTotal = 12;  // room at a line across: a row has some of its own under its words

juce::String milliseconds(double seconds) { return juce::String(1000 * seconds, 2) + " ms"; }

}  // namespace

// A name, and its figure at the right.
class DelayWindow::Row : public juce::Component {
 public:
  explicit Row(const Line &line) : name_(line.name, line.strong ? Theme::kText : Theme::kText2), figure_(line.figure, Theme::kText) {
    for (Words *each : {&name_, &figure_}) {
      each->keepToOneLine();
      addAndMakeVisible(each);
    }
    setInterceptsMouseClicks(false, false);
  }
  void resized() override {
    name_.setBounds(getLocalBounds().withTrimmedRight(kFigure + 4));
    figure_.setBounds(getLocalBounds().removeFromRight(kFigure));
  }

 private:
  Words name_, figure_;
};

DelayWindow::DelayWindow(Desk &desk) : desk_(desk) {
  setTitle("Delay");
  setFocusContainerType(FocusContainerType::keyboardFocusContainer);
  setWantsKeyboardFocus(true);
  words_.setInterceptsMouseClicks(false, false);
  details_.getProperties().set("quiet", true);
  details_.onClick = [this] {
    all_ = !all_;
    refresh();
  };
  addAndMakeVisible(details_);
  addChildComponent(words_);
  setVisible(false);
}

DelayWindow::~DelayWindow() = default;

void DelayWindow::open(bool open) {
  if (open == isOpen()) return;
  if (!open) unfocusAllComponents();
  setVisible(open);
  if (!open) return;
  all_ = false;
  toFront(false);
  refresh();
  grabKeyboardFocus();
}

void DelayWindow::show(double in, double out) {
  in_ = in;
  out_ = out;
  if (isOpen() && lines() != shown_) refresh();
}

void DelayWindow::hang(juce::Point<int> corner) {
  corner_ = corner;
  if (isOpen()) lay();
}

std::vector<DelayWindow::Line> DelayWindow::lines() const {
  const Rig &rig = desk_.rig();
  const bool plays = in_ >= 0;
  std::vector<Line> out{{"Sound card, in", plays ? milliseconds(in_) : "-"},
                        {"Sound card, out", plays ? milliseconds(out_) : "-"},
                        {"Pedal chain", milliseconds(rig.delay() / kRate)},
                        {"Total", milliseconds(std::max(0.0, in_) + std::max(0.0, out_) + rig.delay() / kRate), true}};
  if (all_)
    for (const Entry &each : rig.blocks()) {
      const Rig::Delay its = rig.delay(each.id);
      out.push_back({rig.nameOf(each),
                     each.missing                 ? juce::String("Not found")
                     : each.problem.isNotEmpty()  ? juce::String("Can't play")
                     : each.out                   ? juce::String("Taken out")
                     : !each.heard()              ? juce::String("Bypassed")
                     : its.shared                 ? juce::String("Shared")
                     : its.samples > 0            ? milliseconds(its.samples / kRate)
                                                  : juce::String("0 ms")});
    }
  return out;
}

void DelayWindow::refresh() {
  shown_ = lines();
  rows_.clear();
  for (const Line &each : shown_) addAndMakeVisible(*rows_.emplace_back(std::make_unique<Row>(each)));
  details_.setButtonText(all_ ? "Less" : "Details");
  const Rig &rig = desk_.rig();
  words_.say(rig.delay() > 0 && !rig.lowLatency() ? "Pedals in a row share one delay. Low latency, in Advanced, makes it a tenth."
                                                  : "Pedals in a row share one delay. A smaller buffer shortens the sound card's.");
  words_.setVisible(all_);
  lay();
}

// The card's, side by side when there are two columns; the chain's, with the details between two
// lines; the total.
void DelayWindow::lay() {
  const int details = static_cast<int>(rows_.size()) - kSums, columns = details > kOneColumn ? 2 : 1, column = kWideBox - 2 * kRound;
  const int down = (details + columns - 1) / columns, wide = columns * column + (columns - 1) * kBetween;
  const int left = corner_.x + kRound;
  int y = 12;  // from the top of the box, whose height comes last
  lines_.clear();
  std::vector<juce::Point<int>> at(rows_.size());
  const auto line = [&](int over, int under) {
    lines_.push_back(y + over);
    y += over + 1 + under;
  };
  at[0] = {left, y};
  if (columns == 1) y += kRowHigh;
  at[1] = {left + (columns - 1) * (column + kBetween), y};
  y += kRowHigh + kGap;
  at[2] = {left, y};
  y += kRowHigh - 3;  // close to its line
  line(kOverLine, details > 0 ? kUnderLine : kOverTotal);
  for (int k = 0; k < details; k++) at[static_cast<size_t>(kSums + k)] = {left + k / down * (column + kBetween), y + k % down * kRowHigh};
  y += down * kRowHigh;
  if (details > 0) line(kOverLine, kOverTotal);
  at[3] = {left, y};
  y += kRowHigh;
  const int words = all_ ? words_.highAt(wide) : 0, wordsAt = y + 10;
  if (all_) y = wordsAt + words;
  y += 38;
  box_ = {corner_.x, corner_.y - y, wide + 2 * kRound, y};
  for (size_t k = 0; k < rows_.size(); k++) rows_[k]->setBounds(at[k].x, box_.getY() + at[k].y, column, kRowHigh);
  words_.setBounds(left, box_.getY() + wordsAt, wide, words);
  details_.setBounds(box_.getRight() - 72, box_.getBottom() - 34, 64, 28);
  repaint();
}

void DelayWindow::paint(juce::Graphics &g) {
  themeOf(*this).sheet(g, box_.toFloat());
  g.setColour(juce::Colour(Theme::kLine));
  for (const int y : lines_) g.fillRect(box_.getX() + kRound, box_.getY() + y, box_.getWidth() - 2 * kRound, 1);
}

void DelayWindow::mouseDown(const juce::MouseEvent &e) {
  if (!box_.contains(e.getPosition())) open(false);
}

bool DelayWindow::keyPressed(const juce::KeyPress &key) {
  if (!key.isKeyCode(juce::KeyPress::escapeKey)) return false;
  open(false);
  return true;
}

}  // namespace player
