#include "window.h"

#include <algorithm>
#include <stdexcept>

namespace player {
namespace {

constexpr int kGuitarButton = 260, kSwitch = 60;
constexpr int kRow = 28, kGap = 10, kDial = 92, kDials = kDial + 20, kControlsInRow = 7;
constexpr double kQuiet = -40;  // dB, where the volume starts every time

const char *const kPedal = "pedal", *const kAmp = "amp", *const kCab = "cab";
const char *const kCard = "sound card", *const kInterface = "interface dBu";

juce::String guitarKey(const char *what, const PedalFile &pedal) {
  return juce::String("guitar ") + what + ": " + pedal.name;
}

juce::String lightKey(const PedalFile &pedal) { return "light: " + pedal.name; }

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

  light_.setEnabled(false);
  light_.onClick = [this] { changeMode(); };
  addAndMakeVisible(light_);

  openGuitar_.setClickingTogglesState(true);
  openGuitar_.setEnabled(false);
  openGuitar_.onClick = [this] { fit(); };
  addDial(guitarVolume_, "Guitar volume");
  guitarVolume_.slider.setRange(0, 10, 0.1);
  guitarVolume_.slider.setDoubleClickReturnValue(true, 10);
  guitarVolume_.slider.onValueChange = [this] {
    guitar_.volume = guitarVolume_.slider.getValue() / 10;
    pedal_->turnGuitar(guitar_.volume);
    rememberGuitar();
    showGuitar();
  };
  pickup_.onChange = [this] {
    changeGuitar(guitarCalled(pickup_.getText(), {}, guitar_.volume));  // with its usual pot
  };
  pot_.onChange = [this] {
    changeGuitar({guitar_.pickup, static_cast<size_t>(pot_.getSelectedItemIndex()), guitar_.volume});
  };
  pickup_.addItem("Off (buffered)", 1);
  for (const Pickup &each : guitarParts().pickups)
    pickup_.addItem(each.name, pickup_.getNumItems() + 1);
  for (const Control &each : guitarParts().pots) pot_.addItem(each.name, pot_.getNumItems() + 1);
  pickupName_.setText("Pickup", juce::dontSendNotification);
  potName_.setText("Volume pot", juce::dontSendNotification);
  guitarHelp_.setText(
      "Choose the pickup in your guitar and the pedal loads it. Leave your guitar's own volume at "
      "10 and turn this one.",
      juce::dontSendNotification);
  for (juce::Component *each : std::initializer_list<juce::Component *>{
           &openGuitar_, &pickup_, &pot_, &pickupName_, &potName_, &guitarHelp_})
    addAndMakeVisible(each);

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
  const Guitar guitar = rememberedGuitar(read);
  const Mode mode = settings_.getBoolValue(lightKey(read)) ? Mode::light : Mode::normal;
  pedal_ = std::make_shared<Pedal>(read, guitar, mode);
  guitar_ = guitar;
  mode_ = mode;
  drawn_ = std::move(read);
  openGuitar_.setEnabled(true);
  light_.setEnabled(true);
  light_.setToggleState(mode_ == Mode::light, juce::dontSendNotification);
  showGuitar();
  pedalName_.setText(pedal_->file().name + (pedal_->rightEngine()
                                                ? juce::String()
                                                : "  (written for another version of the engine)"),
                     juce::dontSendNotification);
  addControls();
  fit();
}

void Main::addControls() {
  knobs_.clear();
  switches_.clear();
  for (size_t k = 0; k < drawn_.controls.size(); k++) {
    const Control &control = drawn_.controls[k];
    const auto put = [this, k](double place) {
      drawn_.controls[k].at = place;
      pedal_->turn(k, place);
    };
    if (control.isSwitch()) {
      Choice &choice = *switches_.emplace_back(std::make_unique<Choice>());
      choice.name.setText(control.name, juce::dontSendNotification);
      choice.name.setJustificationType(juce::Justification::centred);
      choice.box.addItemList(control.positions, 1);
      choice.box.setSelectedItemIndex(static_cast<int>(control.at), juce::dontSendNotification);
      choice.box.onChange = [put, &choice] { put(choice.box.getSelectedItemIndex()); };
      addAndMakeVisible(choice.name);
      addAndMakeVisible(choice.box);
      continue;
    }
    Dial &dial = *knobs_.emplace_back(std::make_unique<Dial>());
    addDial(dial, control.name);
    dial.slider.setRange(0, 100, 0.1);
    dial.slider.setNumDecimalPlacesToDisplay(0);
    dial.slider.setTextValueSuffix(" %");
    dial.slider.setValue(100 * control.at, juce::dontSendNotification);
    dial.slider.setDoubleClickReturnValue(true, 100 * control.at);
    dial.slider.onValueChange = [put, &dial] { put(dial.slider.getValue() / 100); };
  }
}

Guitar Main::rememberedGuitar(const PedalFile &file) const {
  return guitarCalled(settings_.getValue(guitarKey("pickup", file)),
                      settings_.getValue(guitarKey("pot", file)),
                      settings_.getDoubleValue(guitarKey("volume", file), 1));
}

void Main::rememberGuitar() {
  const bool pickup = !guitar_.buffered();
  settings_.setValue(guitarKey("pickup", drawn_), pickup ? guitar_.its().name : juce::String());
  if (pickup) settings_.setValue(guitarKey("pot", drawn_), guitarParts().pots[guitar_.pot].name);
  settings_.setValue(guitarKey("volume", drawn_), guitar_.volume);
}

bool Main::remake(Guitar guitar, Mode mode, const char *failed) {
  try {
    pedal_ = std::make_shared<Pedal>(drawn_, guitar, mode);
  } catch (const std::exception &err) {
    juce::AlertWindow::showMessageBoxAsync(juce::MessageBoxIconType::WarningIcon, failed, err.what());
    return false;
  }
  guitar_ = guitar;
  mode_ = mode;
  playBlocks();
  return true;
}

void Main::changeGuitar(Guitar wanted) {
  if (remake(wanted, mode_, "Can't change the guitar")) rememberGuitar();
  showGuitar();
}

void Main::changeMode() {
  const bool light = light_.getToggleState();
  if (remake(guitar_, light ? Mode::light : Mode::normal, "Can't change the mode"))
    settings_.setValue(lightKey(drawn_), light);
  light_.setToggleState(mode_ == Mode::light, juce::dontSendNotification);
}

void Main::showGuitar() {
  const bool pickup = pedal_->pickup();
  const double volume = 10 * guitar_.volume;
  pickup_.setSelectedItemIndex(guitar_.pickup + 1, juce::dontSendNotification);
  pot_.setSelectedItemIndex(pickup ? static_cast<int>(guitar_.pot) : -1, juce::dontSendNotification);
  guitarVolume_.slider.setValue(volume, juce::dontSendNotification);
  pot_.setEnabled(pickup);
  guitarVolume_.slider.setEnabled(pickup);
  openGuitar_.setButtonText(pickup ? "Guitar: " + guitar_.its().name + ", volume " +
                                         juce::String(juce::roundToInt(10 * volume) / 10.0)
                                   : juce::String("Guitar..."));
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

int Main::controlRows() const {
  const int controls = static_cast<int>(knobs_.size() + switches_.size());
  return std::max(1, (controls + kControlsInRow - 1) / kControlsInRow);
}

void Main::fit() {
  const int dialRows = controlRows() + 1 + (openGuitar_.getToggleState() ? 1 : 0);
  setSize(kGap * 2 + kControlsInRow * kDial, kGap + 6 * (kRow + kGap) + dialRows * (kDials + kGap));
  resized();  // the knobs may be new ones though the size is the same
}

void Main::resized() {
  juce::Rectangle<int> area = getLocalBounds().reduced(kGap);
  const auto row = [&area](int height) {
    const juce::Rectangle<int> taken = area.removeFromTop(height);
    area.removeFromTop(kGap);
    return taken;
  };
  const auto block = [&row](juce::Component &open, juce::Component &name, juce::Component &on) {
    juce::Rectangle<int> line = row(kRow);
    open.setBounds(line.removeFromLeft(kDial));
    on.setBounds(line.removeFromRight(kSwitch));
    name.setBounds(line);
  };
  const auto dial = [](Dial &each, juce::Rectangle<int> place) {
    each.name.setBounds(place.removeFromTop(20));
    each.slider.setBounds(place);
  };

  juce::Rectangle<int> pedal = row(kRow);
  openPedal_.setBounds(pedal.removeFromLeft(kDial));
  openGuitar_.setBounds(pedal.removeFromRight(kGuitarButton));
  light_.setBounds(pedal.removeFromRight(kSwitch + kGap));
  pedalName_.setBounds(pedal);
  const bool guitar = openGuitar_.getToggleState();
  for (juce::Component *each : std::initializer_list<juce::Component *>{
           &guitarVolume_.name, &guitarVolume_.slider, &pickup_, &pot_, &pickupName_, &potName_,
           &guitarHelp_})
    each->setVisible(guitar);
  if (guitar) {
    juce::Rectangle<int> line = row(kDials);
    dial(guitarVolume_, line.removeFromLeft(kDial));
    line.removeFromLeft(kGap * 2);
    const auto choice = [&line](juce::Label &name, juce::ComboBox &box, int width) {
      juce::Rectangle<int> place = line.removeFromLeft(width);
      line.removeFromLeft(kGap);
      name.setBounds(place.removeFromTop(20));
      box.setBounds(place.removeFromTop(kRow));
    };
    choice(pickupName_, pickup_, 180);
    choice(potName_, pot_, 90);
    guitarHelp_.setBounds(line);
  }
  std::vector<juce::Rectangle<int>> places;  // of the knobs, then the switches
  for (int r = 0; r < controlRows(); r++) {
    juce::Rectangle<int> line = row(kDials);
    for (int j = 0; j < kControlsInRow; j++) places.push_back(line.removeFromLeft(kDial));
  }
  for (size_t k = 0; k < knobs_.size(); k++) dial(*knobs_[k], places[k]);
  for (size_t k = 0; k < switches_.size(); k++) {
    juce::Rectangle<int> place = places[knobs_.size() + k];
    switches_[k]->name.setBounds(place.removeFromTop(20));
    switches_[k]->box.setBounds(place.withSizeKeepingCentre(kDial - 6, kRow));
  }
  block(openAmp_, ampName_, ampOn_);
  block(openCab_, cabName_, cabOn_);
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
