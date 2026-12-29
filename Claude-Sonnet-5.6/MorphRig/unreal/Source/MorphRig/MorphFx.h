#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "MorphFx.generated.h"

class UStaticMeshComponent;
class UMaterialInstanceDynamic;

/** Short lived presentation effects (muzzle flash, tracer, ground ring, blade streak). */
UCLASS()
class AMorphFx : public AActor
{
	GENERATED_BODY()

public:
	AMorphFx();
	virtual void Tick(float DeltaSeconds) override;

	static void Flash(UWorld* World, const FVector& At, const FLinearColor& Color, float Radius);
	static void Projectile(UWorld* World, const FVector& From, const FVector& Direction, const FLinearColor& Color, float Speed, float Radius);
	static void Ring(UWorld* World, const FVector& At, const FLinearColor& Color, float StartRadius, float EndRadius, float Duration);
	static void Streak(UWorld* World, const FVector& A, const FVector& B, const FLinearColor& Color, float Duration,
		float Intensity = 2.5f, float Width = 0.012f);

private:
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Mesh;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> Material;
	FLinearColor Color;
	FVector Velocity = FVector::ZeroVector;
	FVector StartScale = FVector::OneVector;
	FVector EndScale = FVector::OneVector;
	float Age = 0.f;
	float Life = 0.2f;
	float Intensity = 4.f;
	bool bHitsTargets = false;

	static AMorphFx* Spawn(UWorld* World, const TCHAR* Shape, const FVector& At, const FRotator& Rotation, const FLinearColor& Color, float Ring);
};
