// Runtime module for the MorphRig showcase.
#pragma once

#include "CoreMinimal.h"
#include "Modules/ModuleManager.h"

class FMorphRigModule : public IModuleInterface
{
public:
	virtual void StartupModule() override;
	virtual void ShutdownModule() override;
};
