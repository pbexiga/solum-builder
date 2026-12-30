// What a chain would cost before it's played (D-1036).
#pragma once
#include "chain.h"

namespace player {

// The busiest buffer of `n` samples of a hard-picked note played through a chain nobody hears, as a
// share of the time it lasts, were so many cores to work it out. Only this thread works: what several
// would take is reckoned from what each block did with each piece of the sound.
double busiest(Chain &chain, const Chain::Slots &slots, int n, int cores);

}  // namespace player
