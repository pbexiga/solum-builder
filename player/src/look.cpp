// solum-player-look: a picture of the window with a rig in it, and what's written and pressed in it
// as JSON. No sound card and nothing remembered: for the tests and the guide.
#include <iostream>

#include "window.h"

namespace {

// Every part that's showing: what it is, its name and where it is in the window.
void list(juce::Component &window, juce::Component &of, juce::Array<juce::var> &out) {
  for (juce::Component *each : of.getChildren()) {
    if (!each->isVisible()) continue;
    const auto *button = dynamic_cast<juce::Button *>(each);
    const auto *slider = dynamic_cast<juce::Slider *>(each);
    const auto *label = dynamic_cast<juce::Label *>(each);
    if (button != nullptr || slider != nullptr || label != nullptr) {
      auto *part = new juce::DynamicObject();
      part->setProperty("is", button != nullptr ? "button" : slider != nullptr ? "knob" : "text");
      part->setProperty("name", label != nullptr ? label->getText()
                                                 : each->getTitle().isNotEmpty() ? each->getTitle() : each->getName());
      if (const auto *text = dynamic_cast<const juce::TextButton *>(button)) part->setProperty("name", text->getButtonText());
      if (slider != nullptr) part->setProperty("at", slider->getValue());
      part->setProperty("enabled", each->isEnabled());
      const juce::Rectangle<int> area = window.getLocalArea(each, each->getLocalBounds());
      part->setProperty("area", juce::Array<juce::var>{area.getX(), area.getY(), area.getRight(), area.getBottom()});
      out.add(part);
    }
    list(window, *each, out);
  }
}

template <class Part> Part *called(juce::Component &in, const juce::String &name) {
  for (juce::Component *each : in.getChildren()) {
    if (!each->isVisible()) continue;
    if (auto *part = dynamic_cast<Part *>(each)) {
      const auto *text = dynamic_cast<const juce::TextButton *>(each);
      if (each->getTitle() == name || each->getName() == name || (text != nullptr && text->getButtonText() == name)) return part;
    }
    if (Part *found = called<Part>(*each, name)) return found;
  }
  return nullptr;
}

void wait(int ms = 150) { juce::MessageManager::getInstance()->runDispatchLoopUntil(ms); }

int run(const juce::ArgumentList &args) {
  juce::TemporaryFile where(".settings");
  juce::PropertiesFile settings(where.getFile(), {});
  settings.setValue("rig", juce::File::getCurrentWorkingDirectory().getChildFile(args[0].text).loadFileAsString());
  player::Sound sound;
  player::Main window(settings, sound, nullptr);
  const juce::StringArray size = juce::StringArray::fromTokens(args.getValueForOption("--size"), "x", "");
  if (size.size() == 2) window.setSize(size[0].getIntValue(), size[1].getIntValue());
  wait();
  // in the order they're given
  for (const juce::ArgumentList::Argument &arg : args.arguments) {
    const juce::String what = arg.getLongOptionValue();
    if (arg.isLongOption("press")) {
      auto *button = called<juce::Button>(window, what);
      if (button == nullptr) throw std::runtime_error("There's no button called " + what.toStdString());
      if (button->isEnabled()) button->triggerClick();
      wait();
    } else if (arg.isLongOption("turn")) {
      const juce::String name = what.upToLastOccurrenceOf(":", false, false);
      auto *slider = called<juce::Slider>(window, name);
      if (slider == nullptr) throw std::runtime_error("There's no knob called " + name.toStdString());
      slider->setValue(what.fromLastOccurrenceOf(":", false, false).getDoubleValue(), juce::sendNotificationSync);
      wait();
    }
  }
  const float scale = args.containsOption("--sharp") ? 2.0f : 1.0f;
  juce::File picture = juce::File::getCurrentWorkingDirectory().getChildFile(args[1].text);
  picture.deleteFile();
  juce::FileOutputStream out(picture);
  if (!out.openedOk() ||
      !juce::PNGImageFormat().writeImageToStream(window.createComponentSnapshot(window.getLocalBounds(), true, scale), out))
    throw std::runtime_error("The picture can't be written.");
  juce::Array<juce::var> parts;
  list(window, window, parts);
  auto *said = new juce::DynamicObject();
  said->setProperty("parts", parts);
  said->setProperty("rig", sound.rig.state().state);
  std::cout << juce::JSON::toString(juce::var(said)) << "\n";
  return 0;
}

}  // namespace

int main(int argc, char **argv) {
  const juce::ScopedJuceInitialiser_GUI gui;
  const juce::ArgumentList args(argc, argv);
  try {
    if (args.size() < 2) throw std::runtime_error(
        "usage: solum-player-look RIG.json OUT.png [--size=WxH] [--sharp] [--press=NAME] [--turn=NAME:PLACE]");
    return run(args);
  } catch (const std::exception &why) {
    std::cerr << "solum-player-look: " << why.what() << "\n";
    return 1;
  }
}
