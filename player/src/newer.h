// A file made with a newer version than this one, which would play it wrong or lose some of it:
// it's refused whole (D-1087).
#pragma once
#include <stdexcept>
#include <string>

namespace player {

struct Newer : std::runtime_error {
  explicit Newer(const std::string &what)
      : runtime_error(what + " was made with a newer version. Update Solum Player to open it.") {}
};

}  // namespace player
