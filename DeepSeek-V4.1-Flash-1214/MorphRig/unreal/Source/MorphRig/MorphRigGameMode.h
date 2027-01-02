#pragma once
#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "MorphRigGameMode.generated.h"

class AOperativeShowcase;

UCLASS()
class MORPHRIG_API AMorphRigGameMode : public AGameModeBase
{
	GENERATED_BODY()
public:
	AMorphRigGameMode();
	virtual void StartPlay() override;
	UPROPERTY() TObjectPtr<AOperativeShowcase> Showcase;
};
