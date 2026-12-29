#line 2 "MorphFx.cpp" // __FILE__ without the build machine's directories
#include "MorphFx.h"

#include "MorphTargetActor.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "Materials/MaterialInstanceDynamic.h"

AMorphFx::AMorphFx()
{
	PrimaryActorTick.bCanEverTick = true;
	Mesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Mesh"));
	Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Mesh->SetCastShadow(false);
	Mesh->SetMobility(EComponentMobility::Movable);
	RootComponent = Mesh;
}

AMorphFx* AMorphFx::Spawn(UWorld* World, const TCHAR* Shape, const FVector& At, const FRotator& Rotation, const FLinearColor& InColor, float Ring)
{
	if (!World)
	{
		return nullptr;
	}
	AMorphFx* Fx = World->SpawnActor<AMorphFx>(At, Rotation);
	if (!Fx)
	{
		return nullptr;
	}
	Fx->Mesh->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Engine/BasicShapes/%s.%s"), Shape, Shape)));
	if (UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/MorphRig/Materials/M_FX.M_FX")))
	{
		Fx->Material = UMaterialInstanceDynamic::Create(Base, Fx);
		Fx->Material->SetScalarParameterValue(TEXT("Ring"), Ring);
		Fx->Mesh->SetMaterial(0, Fx->Material);
	}
	Fx->Color = InColor;
	return Fx;
}

void AMorphFx::Flash(UWorld* World, const FVector& At, const FLinearColor& Color, float Radius)
{
	if (AMorphFx* Fx = Spawn(World, TEXT("Sphere"), At, FRotator::ZeroRotator, Color, 0.f))
	{
		Fx->Life = 0.16f;
		Fx->StartScale = FVector(Radius / 100.f);
		Fx->EndScale = FVector(Radius / 40.f);
		Fx->Intensity = 6.f;
		Fx->SetActorScale3D(Fx->StartScale);
	}
}

void AMorphFx::Projectile(UWorld* World, const FVector& From, const FVector& Direction, const FLinearColor& Color, float Speed, float Radius)
{
	const FRotator Rotation = FRotationMatrix::MakeFromZ(Direction).Rotator();
	if (AMorphFx* Fx = Spawn(World, TEXT("Sphere"), From, Rotation, Color, 0.f))
	{
		Fx->Life = 0.9f;
		Fx->Velocity = Direction.GetSafeNormal() * Speed;
		Fx->StartScale = FVector(Radius / 100.f, Radius / 100.f, Radius / 25.f);
		Fx->EndScale = Fx->StartScale;
		Fx->Intensity = 8.f;
		Fx->bHitsTargets = true;
		Fx->SetActorScale3D(Fx->StartScale);
	}
}

void AMorphFx::Ring(UWorld* World, const FVector& At, const FLinearColor& Color, float StartRadius, float EndRadius, float Duration)
{
	if (AMorphFx* Fx = Spawn(World, TEXT("Plane"), At, FRotator::ZeroRotator, Color, 1.f))
	{
		Fx->Life = Duration;
		Fx->StartScale = FVector(StartRadius / 50.f, StartRadius / 50.f, 1.f);
		Fx->EndScale = FVector(EndRadius / 50.f, EndRadius / 50.f, 1.f);
		Fx->Intensity = 4.f;
		Fx->SetActorScale3D(Fx->StartScale);
	}
}

void AMorphFx::Streak(UWorld* World, const FVector& A, const FVector& B, const FLinearColor& Color, float Duration,
	float Intensity, float Width)
{
	const FVector Delta = B - A;
	const FRotator Rotation = FRotationMatrix::MakeFromZ(Delta).Rotator();
	if (AMorphFx* Fx = Spawn(World, TEXT("Cube"), (A + B) * 0.5f, Rotation, Color, 0.f))
	{
		Fx->Life = Duration;
		Fx->StartScale = FVector(0.004f, Width, Delta.Size() / 100.f);
		Fx->EndScale = FVector(0.001f, Width * 0.3f, Delta.Size() / 100.f);
		Fx->Intensity = Intensity;
		Fx->SetActorScale3D(Fx->StartScale);
	}
}

void AMorphFx::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	Age += DeltaSeconds;
	const float T = FMath::Clamp(Age / FMath::Max(0.01f, Life), 0.f, 1.f);
	if (!Velocity.IsNearlyZero())
	{
		const FVector From = GetActorLocation();
		const FVector To = From + Velocity * DeltaSeconds;
		FHitResult Hit;
		if (bHitsTargets && GetWorld()->LineTraceSingleByChannel(Hit, From, To, ECC_Visibility))
		{
			if (AMorphTargetActor* Target = Cast<AMorphTargetActor>(Hit.GetActor()))
			{
				Target->Flash();
				Flash(GetWorld(), Hit.ImpactPoint, Color, 25.f);
				Destroy();
				return;
			}
		}
		SetActorLocation(To);
	}
	SetActorScale3D(FMath::Lerp(StartScale, EndScale, T));
	if (Material)
	{
		Material->SetVectorParameterValue(TEXT("Color"), Color * Intensity);
		Material->SetScalarParameterValue(TEXT("Opacity"), 1.f - T * T);
	}
	if (Age >= Life)
	{
		Destroy();
	}
}
