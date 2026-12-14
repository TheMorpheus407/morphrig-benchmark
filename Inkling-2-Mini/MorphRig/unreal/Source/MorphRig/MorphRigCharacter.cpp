// Copyright Morpheus. All Rights Reserved.

#include "MorphRigCharacter.h"
#include "Components/SkeletalMeshComponent.h"
#include "Animation/AnimationAsset.h"
#include "Components/CapsuleComponent.h"
#include "MorphRig.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "UObject/ConstructorHelpers.h"

AMorphRigCharacter::AMorphRigCharacter()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bStartWithTickEnabled = true;

	UCapsuleComponent* Capsule = CreateDefaultSubobject<UCapsuleComponent>(TEXT("Capsule"));
	Capsule->InitCapsuleSize(30.0f, 90.0f); // 180 cm standing height
	Capsule->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	Capsule->SetCollisionObjectType(ECC_Pawn);
	Capsule->SetCollisionResponseToChannel(ECC_WorldStatic, ECR_Block);
	Capsule->SetCollisionResponseToChannel(ECC_WorldDynamic, ECR_Block);
	Capsule->SetCollisionResponseToChannel(ECC_Pawn, ECR_Block);
	Capsule->SetCollisionResponseToChannel(ECC_PhysicsBody, ECR_Block);
	RootComponent = Capsule;

	SkeletalMesh = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("SkeletalMesh"));
	SkeletalMesh->SetupAttachment(RootComponent);
	SkeletalMesh->SetRelativeLocation(FVector(0.0f, 0.0f, -80.0f)); // root at feet
	SkeletalMesh->bCastDynamicShadow = true;
	SkeletalMesh->bReceivesDecals = true;
	SkeletalMesh->CastShadow = true;
	SkeletalMesh->SetGenerateOverlapEvents(false);
	SkeletalMesh->SetRelativeScale3D(FVector(1.0f));

	GetCharacterMovement()->MaxWalkSpeed = 650.0f;
	GetCharacterMovement()->MaxStepHeight = 20.0f; // 20 cm steps
	GetCharacterMovement()->AirControl = 0.3f;
	GetCharacterMovement()->bUseControllerDesiredRotation = true;
}

void AMorphRigCharacter::SwitchLOD(int32 LODIndex)
{
	if (LODIndex >= 0 && LODIndex < LODMeshes.Num())
	{
		CurrentLOD = LODIndex;
		USkeletalMesh* NewMesh = LODMeshes[LODIndex];
		if (NewMesh == SkeletalMesh->GetSkeletalMeshAsset())
		{
			return;
		}
		SkeletalMesh->SetSkeletalMeshAsset(NewMesh);
	}
}

void AMorphRigCharacter::SetEyeLookTarget(FVector Target)
{
	EyeLookTarget = Target;
}

void AMorphRigCharacter::StopAnimation()
{
	SkeletalMesh->Stop();
	CurrentClipName = TEXT("");
}

void AMorphRigCharacter::PlayAnimation(const FName& ClipName, bool bLoop)
{
	UAnimationAsset* Sequence = AnimationMap.FindRef(ClipName);
	if (!Sequence)
	{
		UE_LOG(LogTemp, Warning, TEXT("PlayAnimation: unknown clip %s"), *ClipName.ToString());
		return;
	}
	CurrentClipName = ClipName.ToString();
	SkeletalMesh->PlayAnimation(Sequence, bLoop);
	ApplyAnimationSpeed();
}

void AMorphRigCharacter::ApplyAnimationSpeed()
{
	// apply action rate to the currently playing animation by re-playing
	SkeletalMesh->SetPlayRate(ActionRate);
}

void AMorphRigCharacter::PlayLocomotion(FVector2D InputDirection, float InputMagnitude)
{
	const float MaxSpeed = 650.0f; // cm/s sprint
	const float Speed = (InputMagnitude / 255.0f) * MaxSpeed;
	MoveSpeed = Speed;

	// Convert input (world/camera space) to the character's facing-relative frame
	float Facing = FacingYaw;
	FRotator FacingRot(0.0f, Facing, 0.0f);

	// more reliable: compute angle
	float InputAngle = FMath::Atan2(InputDirection.Y, InputDirection.X);
	float AngleRelative = FMath::RadiansToDegrees(InputAngle) - Facing;
	AngleRelative = FMath::Fmod(AngleRelative + 180.0f, 360.0f) - 180.0f;

	FString Direction = ClassificationOfDirection(AngleRelative);

	FString ClipName;
	if (Speed < 5.0f)
	{
		ClipName = TEXT("idle_combat");
	}
	else if (Speed < 150.0f)
	{
		ClipName = FString::Printf(TEXT("walk_%s"), *Direction);
	}
	else if (Speed < 550.0f)
	{
		ClipName = FString::Printf(TEXT("run_%s"), *Direction);
	}
	else
	{
		ClipName = TEXT("sprint_f");
	}

	PlayAnimation(FName(*ClipName), true);
}

FString AMorphRigCharacter::ClassificationOfDirection(float AngleRelativeDeg)
{
	float A = FMath::Fmod(AngleRelativeDeg + 180.0f, 360.0f) - 180.0f;
	A = FMath::Fmod(A + 360.0f, 360.0f);
	if (A < 22.5f) return TEXT("f");
	if (A < 67.5f) return TEXT("fr");
	if (A < 112.5f) return TEXT("r");
	if (A < 157.5f) return TEXT("br");
	if (A < 202.5f) return TEXT("b");
	if (A < 247.5f) return TEXT("bl");
	if (A < 292.5f) return TEXT("l");
	return TEXT("fl");
}

void AMorphRigCharacter::UpdateAnimation(float DeltaTime)
{
	// Idle handling if not in a one-shot animation
	float Speed = GetVelocity().Size();
	FVector2D InputDir = FVector2D(GetVelocity().X, -GetVelocity().Y);
	if (Speed < 5.0f)
	{
		PlayAnimation(FName("idle_combat"), true);
		return;
	}
	PlayLocomotion(InputDir, FMath::Clamp(Speed * 0.4f, 0.0f, 255.0f));
}

void AMorphRigCharacter::BeginPlay()
{
	Super::BeginPlay();
}

void AMorphRigCharacter::Tick(float DeltaTime)
{
	Super::Tick(DeltaTime);
	UpdateAnimation(DeltaTime);
}
