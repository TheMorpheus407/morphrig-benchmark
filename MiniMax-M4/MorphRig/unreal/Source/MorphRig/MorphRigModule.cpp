// Runtime module for the MorphRig showcase.
#include "MorphRigModule.h"

#include "Modules/ModuleManager.h"

DEFINE_LOG_CATEGORY_STATIC(LogMorphRigModule, Log, All);

void FMorphRigModule::StartupModule()
{
	UE_LOG(LogMorphRigModule, Log, TEXT("MorphRig module started"));
}

void FMorphRigModule::ShutdownModule()
{
}

IMPLEMENT_PRIMARY_GAME_MODULE(FMorphRigModule, MorphRig, "MorphRig");
