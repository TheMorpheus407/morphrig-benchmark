#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "MorphTargetActor.generated.h"

class UStaticMeshComponent;
class UMaterialInstanceDynamic;

/** Movable aim target of the showcase room. */
UCLASS()
class AMorphTargetActor : public AActor
{
	GENERATED_BODY()

public:
	AMorphTargetActor();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	void Flash() { FlashTime = 0.35f; ++HitCount; }
	void SetSelected(bool bValue) { bSelected = bValue; }
	int32 GetHitCount() const { return HitCount; }

private:
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Ball;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Post;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> Material;
	float FlashTime = 0.f;
	int32 HitCount = 0;
	bool bSelected = false;
};
