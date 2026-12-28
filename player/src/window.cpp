#include "window.h"

#include <algorithm>
#include <stdexcept>

namespace player {
namespace {

constexpr int kRow = 28, kGap = 10, kDial = 92, kDials = kDial + 20, kKnobsInRow = 7;
constexpr double kQuiet = -40;  // dB, where the volume starts every time

const char *const kPedal = "pedal", *const kAmp = "amp", *const kCab = "cab";
const char *const kCard = "sound card", *const kInterface = "interface dBu", *const kPickup = "pickup";

}  // namespace

// ---- the sound card's thread ----

void Sound::audioDeviceAboutToStart(juce::AudioIODevice *device) {
  guitar_.assign(static_cast<size_t>(device->getCurrentBufferSizeSamples()), 0.0f);
  load.startAgain();
  cardRate = device->getCurrentSampleRate();
}

void Sound::audioDeviceIOCallbackWithContext(const float *const *in, int ins, float *const *out,
                                             int outs, int n,
                                             const juce::AudioIODeviceCallbackContext &) {
  for (int c = 0; c < outs; c++)
    if (out[c] != nullptr) std::fill_n(out[c], n, 0.0f);
  if (n < 1 || !juce::approximatelyEqual(cardRate.load(), kRate)) return;
  if (ins < 1 || in[0] == nullptr || outs < 1 || out[0] == nullptr) return;
  if (n > static_cast<int>(guitar_.size())) return;  // more than the card said it would ask for
  const auto started = Load::Clock::now();
  chain.process(in[0], guitar_.data(), n);
  load.add(started, n);
  for (int c = 0; c < outs; c++)
    if (out[c] != nullptr) std::copy_n(guitar_.data(), n, out[c]);
}

// ---- the window ----

Main::Main(juce::PropertiesFile &settings) : settings_(settings) {
  addBlock(openPedal_, pedalName_, kPedal, "*.solum", &Main::openPedal);
  addBlock(openAmp_, ampName_, kAmp, "*.nam", &Main::openAmp);
  addBlock(openCab_, cabName_, kCab, "*.wav", &Main::openCab);
  pedalName_.setText("No pedal: the guitar goes straight to the amp", juce::dontSendNotification);
  ampName_.setText("No amp", juce::dontSendNotification);
  cabName_.setText("No cab", juce::dontSendNotification);

  for (juce::ToggleButton *on : {&ampOn_, &cabOn_}) {
    on->setToggleState(true, juce::dontSendNotification);
    on->setEnabled(false);
    addAndMakeVisible(on);
  }
  ampOn_.onClick = [this] {
    amp_->switchOn(ampOn_.getToggleState());
    input_.slider.setEnabled(ampOn_.getToggleState());
    sound_.load.startAgain();
  };
  cabOn_.onClick = [this] {
    cab_->switchOn(cabOn_.getToggleState());
    sound_.load.startAgain();
  };

  pickup_.setTextWhenNothingSelected("Your guitar's pickup");
  pickup_.setTooltip("Which pickup is in your guitar, for the pedal to load. Off: as after a buffer");
  pickup_.setEnabled(false);
  pickup_.onChange = [this] { changePickup(); };
  addAndMakeVisible(pickup_);

  addDial(input_, "Amp input");
  input_.slider.setRange(-40, 20, 0.5);  // the builder's own (TRIM_DB)
  input_.slider.setValue(0, juce::dontSendNotification);
  input_.slider.setDoubleClickReturnValue(true, 0);
  input_.slider.setTextValueSuffix(" dB");
  input_.slider.setEnabled(false);
  input_.slider.onValueChange = [this] { amp_->setInput(input_.slider.getValue()); };

  addDial(volume_, "Volume");
  volume_.slider.setRange(-60, 12, 0.5);
  volume_.slider.setValue(kQuiet, juce::dontSendNotification);
  volume_.slider.setTextValueSuffix(" dB");
  volume_.slider.onValueChange = [this] { sound_.chain.setVolume(volume_.slider.getValue()); };
  sound_.chain.setVolume(kQuiet);

  addDial(interface_, "Interface input level");
  interface_.slider.setSliderStyle(juce::Slider::IncDecButtons);
  interface_.slider.setTextBoxStyle(juce::Slider::TextBoxLeft, false, 80, kRow);
  interface_.slider.setRange(-20, 40, 0.1);
  interface_.slider.setTextValueSuffix(" dBu");
  interface_.slider.setValue(settings_.getDoubleValue(kInterface, kDefaultDbu),
                             juce::dontSendNotification);
  interface_.slider.onValueChange = [this] {
    settings_.setValue(kInterface, interface_.slider.getValue());
    sound_.chain.setInterfaceLevel(interface_.slider.getValue());
  };
  sound_.chain.setInterfaceLevel(interface_.slider.getValue());
  interfaceHelp_.setText(
      "In your interface's manual: the maximum level of its instrument input. It holds with the "
      "input's gain at minimum, so leave it there.",
      juce::dontSendNotification);

  openCard_.onClick = [this] { openSoundCard(); };
  loadAgain_.onClick = [this] { sound_.load.startAgain(); };
  for (juce::Component *each : std::initializer_list<juce::Component *>{
           &interfaceHelp_, &card_, &load_, &muted_, &openCard_, &loadAgain_})
    addAndMakeVisible(each);

  playBlocks();
  using Opener = void (Main::*)(const juce::File &);
  for (const auto &[key, load] : {std::pair<const char *, Opener>{kPedal, &Main::openPedal},
                                  {kAmp, &Main::openAmp},
                                  {kCab, &Main::openCab}})
    if (const juce::File last(settings_.getValue(key)); last.existsAsFile()) open(key, last, load);

  juce::AudioDeviceManager::AudioDeviceSetup first;
  first.sampleRate = kRate;
  first.bufferSize = 128;
  const std::unique_ptr<juce::XmlElement> card = settings_.getXmlValue(kCard);
  cards_.initialise(1, 2, card.get(), true, {}, &first);
  cards_.addAudioCallback(&sound_);
  fit();
  startTimerHz(10);
}

Main::~Main() {
  if (const std::unique_ptr<juce::XmlElement> card = cards_.createStateXml())
    settings_.setValue(kCard, card.get());
  cards_.removeAudioCallback(&sound_);
}

void Main::addDial(Dial &dial, const juce::String &name) {
  dial.name.setText(name, juce::dontSendNotification);
  dial.name.setJustificationType(juce::Justification::centred);
  dial.slider.setSliderStyle(juce::Slider::RotaryHorizontalVerticalDrag);
  dial.slider.setTextBoxStyle(juce::Slider::TextBoxBelow, false, 70, 18);
  addAndMakeVisible(dial.name);
  addAndMakeVisible(dial.slider);
}

void Main::addBlock(juce::TextButton &open, juce::Label &name, const char *key,
                    const char *pattern, void (Main::*load)(const juce::File &)) {
  open.onClick = [this, key, pattern, load] { choose(key, pattern, load); };
  addAndMakeVisible(open);
  addAndMakeVisible(name);
}

// ---- opening files ----

void Main::choose(const char *key, const char *pattern, void (Main::*load)(const juce::File &)) {
  const juce::File last(settings_.getValue(key));
  const juce::File from = last.getParentDirectory().isDirectory()
                              ? last
                              : juce::File::getSpecialLocation(juce::File::userHomeDirectory);
  chooser_ = std::make_unique<juce::FileChooser>("Open " + juce::String(key), from, pattern);
  chooser_->launchAsync(
      juce::FileBrowserComponent::openMode | juce::FileBrowserComponent::canSelectFiles,
      [this, key, load](const juce::FileChooser &chosen) {
        if (const juce::File file = chosen.getResult(); file.existsAsFile()) open(key, file, load);
      });
}

void Main::open(const char *key, const juce::File &file, void (Main::*load)(const juce::File &)) {
  try {
    (this->*load)(file);
  } catch (const std::exception &err) {
    juce::AlertWindow::showMessageBoxAsync(juce::MessageBoxIconType::WarningIcon,
                                           "Can't open " + file.getFileName(), err.what());
    return;
  }
  settings_.setValue(key, file.getFullPathName());
  playBlocks();
}

void Main::openPedal(const juce::File &file) {
  PedalFile read = readPedalFile(file);
  pedal_ = makePedal(read);
  drawn_ = std::move(read);
  pickup_.clear(juce::dontSendNotification);
  for (const Guitar &guitar : drawn_.guitars)
    pickup_.addItem("Pickup: " + guitar.name, pickup_.getNumItems() + 1);
  pickup_.setSelectedItemIndex(static_cast<int>(drawn_.guitarCalled(settings_.getValue(kPickup))),
                               juce::dontSendNotification);
  pickup_.setEnabled(true);
  pedalName_.setText(pedal_->file().name + (pedal_->sameEngine()
                                                ? juce::String()
                                                : "  (written for another version of the engine)"),
                     juce::dontSendNotification);
  knobs_.clear();
  for (size_t k = 0; k < pedal_->file().knobs.size(); k++) {
    const Knob &knob = pedal_->file().knobs[k];
    knobs_.push_back(std::make_unique<Dial>());
    addDial(*knobs_.back(), knob.name);
    juce::Slider &slider = knobs_.back()->slider;
    slider.setRange(0, 100, 0.1);
    slider.setNumDecimalPlacesToDisplay(0);
    slider.setTextValueSuffix(" %");
    slider.setValue(100 * knob.at, juce::dontSendNotification);
    slider.setDoubleClickReturnValue(true, 100 * knob.at);
    slider.onValueChange = [this, k, &slider] { pedal_->turn(k, slider.getValue() / 100); };
  }
  fit();
}

std::shared_ptr<Pedal> Main::makePedal(const PedalFile &file) const {
  return std::make_shared<Pedal>(file, file.guitarCalled(settings_.getValue(kPickup)));
}

void Main::changePickup() {
  settings_.setValue(kPickup, drawn_.guitars[static_cast<size_t>(pickup_.getSelectedItemIndex())].name);
  try {
    PedalFile here = drawn_;  // its knobs where they are now
    for (size_t k = 0; k < knobs_.size(); k++) here.knobs[k].at = knobs_[k]->slider.getValue() / 100;
    pedal_ = makePedal(here);
  } catch (const std::exception &err) {
    juce::AlertWindow::showMessageBoxAsync(juce::MessageBoxIconType::WarningIcon,
                                           "Can't change the pickup", err.what());
    return;
  }
  playBlocks();
}

void Main::openAmp(const juce::File &file) {
  const auto amp = std::make_shared<Amp>(file);
  amp->setInput(input_.slider.getValue());
  amp->switchOn(ampOn_.getToggleState());
  amp_ = amp;
  ampName_.setText(file.getFileNameWithoutExtension(), juce::dontSendNotification);
  ampOn_.setEnabled(true);
  input_.slider.setEnabled(ampOn_.getToggleState());
}

void Main::openCab(const juce::File &file) {
  const auto cab = std::make_shared<Cab>(file);
  cab->switchOn(cabOn_.getToggleState());
  cab_ = cab;
  cabName_.setText(file.getFileNameWithoutExtension(), juce::dontSendNotification);
  cabOn_.setEnabled(true);
}

void Main::playBlocks() {
  Chain::Blocks blocks;
  if (pedal_ != nullptr) blocks.push_back(pedal_);
  blocks.push_back(amp_);
  if (cab_ != nullptr) blocks.push_back(cab_);
  sound_.chain.setBlocks(std::move(blocks));
  sound_.load.startAgain();
}

// ---- how it's doing ----

void Main::openSoundCard() {
  auto choice = std::make_unique<juce::AudioDeviceSelectorComponent>(cards_, 1, 1, 1, 2, false,
                                                                     false, false, false);
  choice->setSize(500, 420);
  juce::DialogWindow::LaunchOptions window;
  window.content.setOwned(choice.release());
  window.dialogTitle = "Sound card";
  window.dialogBackgroundColour = getLookAndFeel().findColour(juce::ResizableWindow::backgroundColourId);
  window.useNativeTitleBar = true;
  window.resizable = false;
  window.launchAsync();
}

juce::String Main::cardText() const {
  const double rate = sound_.cardRate;
  juce::AudioIODevice *device = cards_.getCurrentAudioDevice();
  if (rate <= 0 || device == nullptr) return "No sound card. Choose one with Sound card...";
  const juce::String at = device->getName() + ", " + juce::String(rate / 1000) + " kHz";
  if (!juce::approximatelyEqual(rate, kRate))
    return at + ": silent, as the player only plays at 48 kHz. Change it with Sound card...";
  if (device->getActiveInputChannels().isZero()) return at + ": no input chosen (Sound card...)";
  return at + ", " + juce::String(device->getCurrentBufferSizeSamples()) + " samples at a time";
}

void Main::timerCallback() {
  const auto percent = [](double share) { return juce::String(juce::roundToInt(100 * share)) + " %"; };
  card_.setText(cardText(), juce::dontSendNotification);
  load_.setText("CPU " + percent(sound_.load.now()) + " now, " + percent(sound_.load.worst()) +
                    " at worst",
                juce::dontSendNotification);
  const bool muted = pedal_ != nullptr && pedal_->muted();
  muted_.setText(muted ? "Muted: the engine can't follow the pedal" : "", juce::dontSendNotification);
}

int Main::knobRows() const {
  return std::max(1, (static_cast<int>(knobs_.size()) + kKnobsInRow - 1) / kKnobsInRow);
}

void Main::fit() {
  setSize(kGap * 2 + kKnobsInRow * kDial,
          kGap + 6 * (kRow + kGap) + (knobRows() + 1) * (kDials + kGap));
  resized();  // the knobs may be new ones though the size is the same
}

void Main::resized() {
  juce::Rectangle<int> area = getLocalBounds().reduced(kGap);
  const auto row = [&area](int height) {
    const juce::Rectangle<int> taken = area.removeFromTop(height);
    area.removeFromTop(kGap);
    return taken;
  };
  const auto block = [&row](juce::Component &open, juce::Component &name, juce::Component *on,
                           int width) {
    juce::Rectangle<int> line = row(kRow);
    open.setBounds(line.removeFromLeft(kDial));
    on->setBounds(line.removeFromRight(width));
    name.setBounds(line);
  };
  const auto dial = [](Dial &each, juce::Rectangle<int> place) {
    each.name.setBounds(place.removeFromTop(20));
    each.slider.setBounds(place);
  };

  block(openPedal_, pedalName_, &pickup_, 210);
  for (size_t k = 0, r = 0; r < static_cast<size_t>(knobRows()); r++) {
    juce::Rectangle<int> line = row(kDials);
    for (int j = 0; j < kKnobsInRow && k < knobs_.size(); j++, k++)
      dial(*knobs_[k], line.removeFromLeft(kDial));
  }
  block(openAmp_, ampName_, &ampOn_, 60);
  block(openCab_, cabName_, &cabOn_, 60);
  juce::Rectangle<int> levels = row(kDials);
  dial(input_, levels.removeFromLeft(kDial));
  dial(volume_, levels.removeFromLeft(kDial));
  levels.removeFromLeft(kGap * 2);
  interface_.name.setBounds(levels.removeFromTop(20));
  interface_.slider.setBounds(levels.removeFromTop(kRow).withSizeKeepingCentre(160, kRow));
  interfaceHelp_.setBounds(levels);

  juce::Rectangle<int> card = row(kRow);
  openCard_.setBounds(card.removeFromLeft(130));
  card_.setBounds(card);
  juce::Rectangle<int> load = row(kRow);
  loadAgain_.setBounds(load.removeFromLeft(130));
  load_.setBounds(load);
  muted_.setBounds(row(kRow));
}

}  // namespace player
