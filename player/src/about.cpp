#include "about.h"

#include "keys.h"
#include "links.h"
#include "solum_engine.h"

namespace player {
namespace {

constexpr int kAboutWide = 800, kAboutHigh = 578, kEdge = 24, kLogo = 124, kText = 176;
constexpr int kKeysTop = 270, kKeyHigh = 23, kFootTop = 466;

juce::String engineVersion() {
  int major = 0, minor = 0;
  solum_engine_version(&major, &minor);
  return "solum-engine " + juce::String(major) + "." + juce::String(minor);
}

}  // namespace

// Words that open a page in the browser.
class About::Link : public juce::Button {
 public:
  Link(const juce::String &words, const juce::String &page) : Button(words) {
    setTooltip(page);
    setMouseCursor(juce::MouseCursor::PointingHandCursor);
    onClick = [page] { juce::URL(page).launchInDefaultBrowser(); };
  }
  int wide() const {
    return juce::roundToInt(
               juce::GlyphArrangement::getStringWidth(themeOf(*this).text(13), getName())) +
           2;
  }
  void paintButton(juce::Graphics &g, bool over, bool) override {
    const Theme &theme = themeOf(*this);
    const auto wide = static_cast<float>(getWidth());
    theme.write(g, getName(), theme.text(13), Theme::kText, 0, 12, wide);
    g.setColour(theme.colour(over ? Theme::kText : Theme::kText3));
    g.fillRect(0.0f, 15.0f, wide - 2, 1.0f);
    if (hasKeyboardFocus(true)) theme.focus(g, getLocalBounds().toFloat());
  }
};

About::About()
    : Sheet("About Solum Player", kAboutWide, kAboutHigh),
      what_(
          "Plays the pedals you draw in Solum Builder, live: your guitar through a chain of them, "
          "an amp and a cab.",
          Theme::kText),
      credits_(
          "Built on JUCE (the window and the sound card), Neural Amp Modeler's core (the amps), "
          "Eigen and the Fahkwang typeface.",
          Theme::kText2, 12),
      rights_(
          juce::String::fromUTF8("Copyright \xc2\xa9 2026 Pedro Miguel Bexiga. Free software, with "
                                 "no warranty. The names and the logo aren't licensed with it."),
          Theme::kText2, 12),
      site_(std::make_unique<Link>("solumfx.com", "https://solumfx.com")),
      licence_(std::make_unique<Link>("AGPL-3.0", juce::String(kRepo) + "/blob/main/LICENSE")),
      names_(std::make_unique<Link>("Names and logo",
                                    juce::String(kRepo) + "/blob/main/TRADEMARKS.md")) {
  for (juce::Component *each : std::initializer_list<juce::Component *>{
           &what_, &credits_, &rights_, site_.get(), licence_.get(), names_.get()})
    addAndMakeVisible(each);
  facts_.push_back(
      row("Version", std::make_unique<Words>(JUCE_APPLICATION_VERSION_STRING, Theme::kText)));
  facts_.push_back(row("Engine", std::make_unique<Words>(engineVersion(), Theme::kText)));
  facts_.push_back(
      row("Source", std::make_unique<Link>("github.com/pbexiga/solum-builder", kRepo)));
  for (const Listed &each : listedKeys())
    keys_.push_back(row(each.keys, std::make_unique<Words>(each.does)));
  for (const Row &each : keys_) each.name->tint(Theme::kText);
  answer("Close", true, [this] { cancel(); });
  const juce::String guide = juce::String(kRepo) + "/blob/main/docs/solum-player/README.md";
  answer("Guide", false, [guide] {
    juce::URL(guide).launchInDefaultBrowser();
  }).setTooltip("Opens in your browser: " + guide);
}

About::~About() = default;

About::Row About::row(const juce::String &name, std::unique_ptr<juce::Component> says) {
  Row out{std::make_unique<Words>(name), std::move(says)};
  addAndMakeVisible(*out.name);
  addAndMakeVisible(*out.says);
  return out;
}

void About::resized() {
  if (keys_.empty()) return;
  Sheet::resized();
  const auto link = [](Link &its, int x, int y) { its.setBounds(x, y, its.wide(), 20); };
  link(*site_, kEdge + (kLogo - site_->wide()) / 2, 68 + kLogo + 8);
  what_.setBounds(kText, 68, kAboutWide - kText - kEdge, 42);
  int y = 124;
  for (const Row &each : facts_) {
    each.name->setBounds(kText, y, 70, 20);
    if (auto *its = dynamic_cast<Link *>(each.says.get()))
      link(*its, kText + 76, y);
    else
      each.says->setBounds(kText + 76, y, 300, 20);
    y += 24;
  }
  const size_t half = (keys_.size() + 1) / 2;
  for (size_t k = 0; k < keys_.size(); k++) {
    const int x = k < half ? kEdge : kAboutWide / 2 + 4,
              high = kKeysTop + kKeyHigh * static_cast<int>(k % half), names = k < half ? 92 : 142;
    keys_[k].name->setBounds(x, high, names, 20);
    keys_[k].says->setBounds(x + names, high, kAboutWide / 2 - names - kEdge, 20);
  }
  credits_.setBounds(kEdge, kFootTop + 14, kAboutWide - 2 * kEdge, 18);
  rights_.setBounds(kEdge, kFootTop + 34, kAboutWide - 2 * kEdge, 18);
  link(*licence_, kEdge, kFootTop + 62);
  link(*names_, licence_->getRight() + 18, kFootTop + 62);
}

void About::paint(juce::Graphics &g) {
  Sheet::paint(g);
  const Theme &theme = themeOf(*this);
  theme.logo(g, juce::Rectangle<float>(kLogo, kLogo).withPosition(kEdge, 68));
  theme.write(g, "KEYS", theme.title(12, false).withExtraKerningFactor(.14f), Theme::kText, kEdge,
              kKeysTop - 12, 200);
  for (const int y : {kKeysTop - 36, kFootTop})
    theme.rule(g, {static_cast<float>(kEdge), static_cast<float>(y),
                   static_cast<float>(kAboutWide - 2 * kEdge), 1});
}

}  // namespace player
