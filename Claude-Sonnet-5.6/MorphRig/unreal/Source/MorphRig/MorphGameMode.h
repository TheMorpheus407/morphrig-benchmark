#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "MorphGameMode.generated.h"

class AMorphCharacter;
class AMorphTargetActor;
class AMorphDirector;

/** Spawns the Operative, the movable aim targets and the demonstration director in the showroom. */
UCLASS()
class AMorphGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AMorphGameMode();
	virtual void StartPlay() override;

	AMorphCharacter* GetOperative() const { return Operative; }
	AMorphDirector* GetDirector() const { return Director; }
	const TArray<TObjectPtr<AMorphTargetActor>>& GetTargets() const { return Targets; }
	const TArray<TObjectPtr<AMorphCharacter>>& GetExtras() const { return Extras; }
	/** One or ten simultaneous animated Operatives. */
	void SetInstanceCount(int32 Count);
	int32 GetInstanceCount() const { return 1 + Extras.Num(); }
	void ResetRoom();

private:
	UPROPERTY() TObjectPtr<AMorphCharacter> Operative;
	UPROPERTY() TArray<TObjectPtr<AMorphCharacter>> Extras;
	UPROPERTY() TArray<TObjectPtr<AMorphTargetActor>> Targets;
	UPROPERTY() TObjectPtr<AMorphDirector> Director;
};
