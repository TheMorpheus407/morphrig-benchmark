#include "OperativeMovementComponent.h"
#include "OperativeCharacter.h"

UOperativeMovementComponent::UOperativeMovementComponent()
{
	MaxStepHeight = 26.f; SetWalkableFloorAngle(46.f); bRunPhysicsWithNoController = true; bOrientRotationToMovement = false; bUseControllerDesiredRotation = false; GravityScale = 1.f; MaxWalkSpeed = 700.f; MaxAcceleration = 4000.f; bMaintainHorizontalGroundVelocity = true; AirControl = 1.f; bCanWalkOffLedges = true; PerchRadiusThreshold = 12.f; MaxSimulationTimeStep = 1.f / 60.f; bUseFlatBaseForFloorChecks = true;
}

void UOperativeMovementComponent::TickComponent(float Dt, enum ELevelTick T, FActorComponentTickFunction* F)
{
	if (AOperativeCharacter* C = Cast<AOperativeCharacter>(CharacterOwner)) if (C->HasActorBegunPlay()) C->StepState(Dt);
	Super::TickComponent(Dt, T, F);
}

void UOperativeMovementComponent::CalcVelocity(float Dt, float, bool, float)
{
	if (Dt < MIN_TICK_TIME) return;
	const float Z = float(Velocity.Z);
	if (bDriven) { Velocity.X = Driven.X; Velocity.Y = Driven.Y; }
	else { const FVector V(Velocity.X, Velocity.Y, 0.0); const FVector N = FMath::VInterpConstantTo(V, FVector(Wanted.X, Wanted.Y, 0.0), Dt, Rate); Velocity.X = N.X; Velocity.Y = N.Y; }
	Velocity.Z = Z;
}
