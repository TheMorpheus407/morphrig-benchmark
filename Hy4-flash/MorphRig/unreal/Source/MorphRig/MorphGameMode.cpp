#include "MorphGameMode.h"
#include "MorphShowcasePawn.h"
AMorphGameMode::AMorphGameMode() {
  DefaultPawnClass = AMorphShowcasePawn::StaticClass();
}
