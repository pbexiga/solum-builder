// solum-player: guitar in, pedals drawn in Solum Builder, an amp, a cab, out.
#include <juce_audio_utils/juce_audio_utils.h>

#include <memory>

#include "LookData.h"
#include "window.h"

namespace {

class Window : public juce::DocumentWindow {
 public:
  explicit Window(juce::PropertiesFile &settings)
      : DocumentWindow("solum-player", juce::Colours::black, allButtons), settings_(settings) {
    setUsingNativeTitleBar(true);
    setContentOwned(main_ = new player::Main(settings, sound_, &cards_, library()), true);
    setBackgroundColour(player::themeOf(*main_).colour(player::Theme::kBack));
    setResizable(true, false);
    setResizeLimits(player::kLeastWide, player::kLeastHigh, 1 << 15, 1 << 15);
    const juce::String place = settings_.getValue(kPlace);
    if (place.isEmpty() || !restoreWindowStateFromString(place))
      centreWithSize(getWidth(), getHeight());
    setVisible(true);
#if JUCE_LINUX  // on a Mac it's the app's own file
    if (auto *peer = getPeer())
      peer->setIcon(juce::ImageFileFormat::loadFrom(LookData::solumplayer_png,
                                                    LookData::solumplayer_pngSize));
#endif
  }
  ~Window() override {
    settings_.setValue(kPlace, getWindowStateAsString());
    clearContentComponent();  // before the sound it plays
  }
  void closeButtonPressed() override {
    juce::JUCEApplication::getInstance()->systemRequestedQuit();
  }
  void activeWindowStatusChanged() override {
    DocumentWindow::activeWindowStatusChanged();
    if (isActiveWindow() && main_ != nullptr) main_->lookAgain();
  }
  bool keyPressed(const juce::KeyPress &key) override {  // when nothing in it has the keyboard
    return main_->keyPressed(key) || DocumentWindow::keyPressed(key);
  }
  void leave(std::function<void()> then) { main_->leave(std::move(then)); }

 private:
  static juce::File library() {
    return juce::File::getSpecialLocation(juce::File::userDocumentsDirectory)
        .getChildFile("Solum Player");
  }
  player::Main *main_ = nullptr;  // the content, which the window owns
  static constexpr const char *kPlace = "window";
  juce::PropertiesFile &settings_;
  player::Sound sound_;
  player::CardManager cards_;
};

class App : public juce::JUCEApplication {
 public:
  const juce::String getApplicationName() override { return "solum-player"; }
  const juce::String getApplicationVersion() override { return JUCE_APPLICATION_VERSION_STRING; }
  bool moreThanOneInstanceAllowed() override { return false; }

  void initialise(const juce::String &) override {
    juce::PropertiesFile::Options where;
    where.applicationName = "solum-player";
    where.filenameSuffix = ".settings";
#if JUCE_MAC
    where.osxLibrarySubFolder = "Application Support";
    where.folderName = "solum-player";  // inside that one: a whole path here would replace it
#else
    where.folderName = juce::File::getSpecialLocation(juce::File::userApplicationDataDirectory)
                           .getChildFile("solum-player")
                           .getFullPathName();
#endif
    settings_.setStorageParameters(where);
    using juce::RuntimePermissions;
    // macOS asks the person once; the window opens either way, and says so when there's no input
    RuntimePermissions::request(RuntimePermissions::recordAudio, [this](bool) {
      window_ = std::make_unique<Window>(*settings_.getUserSettings());
    });
  }
  void systemRequestedQuit() override {
    if (window_ == nullptr) return quit();
    window_->leave([] { quit(); });
  }
  void shutdown() override {
    window_.reset();
    settings_.saveIfNeeded();
  }

 private:
  juce::ApplicationProperties settings_;
  std::unique_ptr<Window> window_;
};

}  // namespace

START_JUCE_APPLICATION(App)
