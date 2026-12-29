#line 2 "MorphRig.cpp" // __FILE__ without the build machine's directories
#include "MorphRig.h"
#include "Modules/ModuleManager.h"

DEFINE_LOG_CATEGORY(LogMorph);

// The build tool passes the engine's location relative to this build, which names the build machine's folders. The
// package always uses the Engine folder beside it, so compile in the ordinary relative path instead.
#ifdef UE_ENGINE_DIRECTORY
#undef UE_ENGINE_DIRECTORY
#define UE_ENGINE_DIRECTORY "../../../Engine/"
#endif

IMPLEMENT_PRIMARY_GAME_MODULE(FDefaultGameModuleImpl, MorphRig, "MorphRig");
