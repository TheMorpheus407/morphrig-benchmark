// MORPHRIG - character movement with an explicit velocity source: either the locomotion request or the motion of the playing clip.
#pragma once
#include "CoreMinimal.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "OperativeMovementComponent.generated.h"

UCLASS()
class MORPHRIG_API UOperativeMovementComponent : public UCharacterMovementComponent
{
	GENERATED_BODY()
public:
	UOperativeMovementComponent();
	/** requested planar velocity and how fast it may be approached */
	FVector Wanted = FVector::ZeroVector; float Rate = 1500.f;
	/** when set, the capsule moves with exactly this planar velocity (root motion, authored speed curves, forced travel) */
	bool bDriven = false; FVector Driven = FVector::ZeroVector;
	virtual void TickComponent(float DeltaTime, enum ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;
	virtual void CalcVelocity(float DeltaTime, float Friction, bool bFluid, float BrakingDeceleration) override;
};
