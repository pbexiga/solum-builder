#import <AppKit/AppKit.h>

#include "calm.h"

namespace player {

bool calm() {
  static const bool asked = NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion;
  return asked;
}

}  // namespace player
