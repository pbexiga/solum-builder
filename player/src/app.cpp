// solum-player: guitar in, a pedal drawn in Solum Builder, an amp, a cab, out.
#include <juce_audio_utils/juce_audio_utils.h>

#include <memory>

#include "window.h"

namespace {

class Window : public juce::DocumentWindow {
 public:
  explicit Window(juce::PropertiesFile &settings)
      : DocumentWindow("solum-player",
                       juce::LookAndFeel::getDefaultLookAndFeel().findColour(backgroundColourId),
                       minimiseButton | closeButton) {
    setUsingNativeTitleBar(true);
    setContentOwned(new player::Main(settings), true);
    centreWithSize(getWidth(), getHeight());
    setVisible(true);
  }
  void closeButtonPressed() override { juce::JUCEApplication::getInstance()->systemRequestedQuit(); }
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
    where.folderName = juce::File::getSpecialLocation(juce::File::userApplicationDataDirectory)
                           .getChildFile("solum-player")
                           .getFullPathName();
    where.osxLibrarySubFolder = "Application Support";
    settings_.setStorageParameters(where);
    using juce::RuntimePermissions;
    // macOS asks the person once; the window opens either way, and says so when there's no input
    RuntimePermissions::request(RuntimePermissions::recordAudio, [this](bool) {
      window_ = std::make_unique<Window>(*settings_.getUserSettings());
    });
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
