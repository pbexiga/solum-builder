// Windows inside the window: what asks, tells or lists, over everything else (D-1031).
#pragma once
#include <algorithm>
#include <functional>
#include <memory>
#include <optional>
#include <vector>

#include "widgets.h"

namespace player {

// Words that go on over several lines, as many as they need.
class Words : public juce::Component {
 public:
  explicit Words(const juce::String &words, Theme::Tone colour = Theme::kText2, float size = 13)
      : colour_(colour), size_(size) {
    say(words);
  }
  void say(const juce::String &words);
  void tint(Theme::Tone colour) {
    colour_ = colour;
    repaint();
  }
  juce::String said() const { return words_; }
  void centre() { centred_ = true; }
  void keepToOneLine() { oneLine_ = true; }  // cut short with dots when there's no room
  int highAt(int width) const;  // needs a theme: only once it's in a window
  void paint(juce::Graphics &g) override;

 private:
  juce::AttributedString laid() const;
  juce::String words_;
  Theme::Tone colour_;
  const float size_;
  bool oneLine_ = false, centred_ = false;
};

// A box to tick, with its words.
class Tick : public juce::ToggleButton {
 public:
  explicit Tick(const juce::String &words) : ToggleButton(words) {}
  void paintButton(juce::Graphics &g, bool over, bool down) override;
};

// Something to know, with what can be done about it beside it.
class Note : public juce::Component {
 public:
  Note(const juce::String &words, const juce::String &does);
  void resized() override;
  void paint(juce::Graphics &g) override { themeOf(*this).panel(g, getLocalBounds().toFloat()); }
  juce::TextButton button;

 private:
  Words words_;
};

// A line to type in. Enter is the sheet's main answer.
class Line : public juce::TextEditor {
 public:
  explicit Line(const juce::String &title, const juce::String &hint = {});
  void resized() override;
  void lookAndFeelChanged() override;
  bool keyPressed(const juce::KeyPress &key) override {  // up and down are the list's under it
    return !key.isKeyCode(juce::KeyPress::upKey) && !key.isKeyCode(juce::KeyPress::downKey) &&
           TextEditor::keyPressed(key);
  }

 private:
  const juce::String hint_;
};

// Makes `button` the one that opens the page with the latest version.
void opensLatest(juce::TextButton &button);

// One of them: a title, rows under one another, and its answers along the bottom.
class Sheet : public juce::Component {
 public:
  Sheet(const juce::String &title, int width);

  // Rows, from the top. `high` 0: as high as its words need.
  template <class Part>
  Part &row(std::unique_ptr<Part> part, int high = 0, int under = kBetween, int in = 0) {
    Part &out = *part;
    addRow(std::move(part), high, under, in);
    return out;
  }
  Words &say(const juce::String &words) { return row(std::make_unique<Words>(words)); }
  Tick &tick(const juce::String &words, const juce::String &more) {  // `more`: under its words
    Tick &out = row(std::make_unique<Tick>(words), 20, 5);
    row(std::make_unique<Words>(more, Theme::kText2, 12), 0, kBetween, 27);
    return out;
  }
  // of the row under it
  Words &label(const juce::String &words) {
    return row(std::make_unique<Words>(words, Theme::kText2, 12), 0, 5);
  }
  // At the bottom, the first the furthest right; the `main` one is Enter's.
  juce::TextButton &answer(const juce::String &words, bool main, std::function<void()> pressed);
  juce::TextButton &aside(const juce::String &words, std::function<void()> pressed);  // at the left
  void mark(Theme::Tone colour) { marked_ = colour; }  // its title, as a warning
  // What went wrong, over the answers; empty: nothing.
  void warn(const juce::String &words);
  // `how`, or what's wrong with it said here.
  void attempt(const std::function<void()> &how);

  virtual void begin();  // the keyboard to where it's wanted
  virtual void cancel() {
    if (cancelled) cancelled();
  }  // Esc
  std::function<void()> cancelled;
  virtual void fit();  // its size, by what's in it
  // Where it hangs from the top, so far from the right; none: it's in the middle.
  void hang(juce::Point<int> corner) { corner_ = corner; }
  std::optional<juce::Point<int>> hung() const { return corner_; }

  void resized() override;
  void paint(juce::Graphics &g) override;
  bool keyPressed(const juce::KeyPress &key) override;
  std::unique_ptr<juce::AccessibilityHandler> createAccessibilityHandler() override;

  static constexpr int kBetween = 14;  // rows

 protected:
  Sheet(const juce::String &title, int width, int high);  // one that lays itself out
  void addRow(std::unique_ptr<juce::Component> part, int high, int under, int in);
  void enter();

 private:
  struct Row {
    std::unique_ptr<juce::Component> part;
    int high, under, in;  // `in`: from the left
  };
  const juce::String title_;
  const int width_;
  std::vector<Row> rows_;
  std::vector<std::unique_ptr<juce::TextButton>> answers_;
  std::unique_ptr<juce::TextButton> aside_;
  juce::TextButton *main_ = nullptr;
  std::optional<Theme::Tone> marked_;
  std::optional<juce::Point<int>> corner_;
  Words warning_{{}, Theme::kWarning};
};

// Where they show, one over another: only the last can be used.
class Sheets : public juce::Component {
 public:
  Sheets();
  void show(std::unique_ptr<Sheet> sheet);
  void close(const juce::Component *sheet);  // it, and those over it
  void closeLast();
  bool any() const { return !sheets_.empty(); }
  bool has(const juce::Component *sheet) const {
    return std::any_of(sheets_.begin(), sheets_.end(),
                       [&](const auto &each) { return each.get() == sheet; });
  }
  std::function<void()> changed;  // one came or went
  // the only one, if it does
  Sheet *hanging() const {
    return sheets_.size() == 1 && sheets_[0]->hung() ? sheets_[0].get() : nullptr;
  }
  // the one in front
  Sheet *last() const { return sheets_.empty() ? nullptr : sheets_.back().get(); }
  // those under the last, which aren't shown while it's there
  void paintCovered(juce::Graphics &g);

  // What went wrong, with nothing to choose.
  void tell(const juce::String &title, const juce::String &words);
  // What went wrong; of a file that's too new, with a button to the page that has the latest.
  void refused(const juce::String &title, const std::runtime_error &why);
  void offerLatest();  // that button, in the window in front
  // A question with an answer beside Cancel.
  void ask(const juce::String &title, const juce::String &words, const juce::String &yes,
           std::function<void()> then, const juce::String &no = "Cancel");
  // Asks for a name. `done` may refuse it, with words to show.
  void name(const juce::String &title, const juce::String &label, const juce::String &now,
            const juce::String &yes, std::function<void(const juce::String &)> done);

  void resized() override;
  void mouseDown(const juce::MouseEvent &e) override;  // beside one that hangs: it's closed
  void childBoundsChanged(juce::Component *) override { resized(); }

 private:
  // `closed_`: not freed at once, as it may be asking
  std::vector<std::unique_ptr<Sheet>> sheets_, closed_;
  juce::Component::SafePointer<juce::Component> before_;  // had the keyboard
};

}  // namespace player
