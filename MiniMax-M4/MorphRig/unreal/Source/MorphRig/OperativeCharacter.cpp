// Operative character: setup, tick, polled input, camera, foot IK and root motion.
#include "OperativeCharacter.h"

#include "Animation/AnimSequence.h"
#include "Camera/CameraComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/InputComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpringArmComponent.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "MorphRigAnimInstance.h"
#include "MorphRigHelpText.h"
#include "MorphRigManifest.h"

DEFINE_LOG_CATEGORY_STATIC(LogMorphRigCharacter, Log, All);

AOperativeCharacter::AOperativeCharacter()
{
	PrimaryActorTick.bCanEverTick = true;

	GetCapsuleComponent()->SetCapsuleSize(34.f, 90.f);
	GetCapsuleComponent()->SetCapsuleHalfHeight(90.f);

	OperativeMesh = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("OperativeMesh"));
	OperativeMesh->SetupAttachment(GetCapsuleComponent());
	// The skeleton is authored facing +Y with the ground origin at the root; the
	// mesh is yawed -90 degrees so the actor's +X forward matches the mesh +Y.
	OperativeMesh->SetRelativeRotation(FRotator(0.f, -90.f, 0.f));
	OperativeMesh->SetRelativeLocation(FVector(0.f, 0.f, -90.f));
	OperativeMesh->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
	OperativeMesh->SetCollisionProfileName(TEXT("Pawn"));
	OperativeMesh->SetGenerateOverlapEvents(false);
	OperativeMesh->bReceivesDecals = false;

	CameraBoom = CreateDefaultSubobject<USpringArmComponent>(TEXT("CameraBoom"));
	CameraBoom->SetupAttachment(GetCapsuleComponent());
	CameraBoom->TargetArmLength = 350.f;
	CameraBoom->SetRelativeLocation(FVector(0.f, 0.f, 60.f));
	CameraBoom->bDoCollisionTest = false;
	CameraBoom->bUsePawnControlRotation = false;

	FollowCamera = CreateDefaultSubobject<UCameraComponent>(TEXT("FollowCamera"));
	FollowCamera->SetupAttachment(CameraBoom, USpringArmComponent::SocketName);
	FollowCamera->bUsePawnControlRotation = false;

	CellProp = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("CellProp"));
	CellProp->SetupAttachment(OperativeMesh, TEXT("socket_cell"));
	CellProp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	CellProp->SetCastShadow(false);

	BeaconProp = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("BeaconProp"));
	BeaconProp->SetupAttachment(OperativeMesh, TEXT("socket_beacon_dock"));
	BeaconProp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	BeaconProp->SetCastShadow(false);

	BeamMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("BeamMesh"));
	BeamMesh->SetupAttachment(OperativeMesh, TEXT("socket_fx_core"));
	BeamMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	BeamMesh->SetCastShadow(false);
	BeamMesh->SetVisibility(false);

	ProjectileMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("ProjectileMesh"));
	ProjectileMesh->SetupAttachment(OperativeMesh, TEXT("socket_emitter_muzzle"));
	ProjectileMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	ProjectileMesh->SetCastShadow(false);
	ProjectileMesh->SetVisibility(false);

	bUseControllerRotationYaw = false;
}

void AOperativeCharacter::BeginPlay()
{
	Super::BeginPlay();

	// --- assets ---------------------------------------------------------
	const FString MeshPath = TEXT("/Game/Operative/Operative.Operative");
	USkeletalMesh* MeshAsset = Cast<USkeletalMesh>(StaticLoadObject(USkeletalMesh::StaticClass(), nullptr, *MeshPath));
	if (MeshAsset)
	{
		OperativeMesh->SetSkeletalMeshAsset(MeshAsset);
		UE_LOG(LogMorphRigCharacter, Log, TEXT("Operative: skeletal mesh %s loaded"), *MeshPath);
	}
	else
	{
		UE_LOG(LogMorphRigCharacter, Error, TEXT("Operative: skeletal mesh %s missing"), *MeshPath);
	}

	OperativeMesh->SetAnimInstanceClass(UOperativeAnimInstance::StaticClass());
	AnimInstance = Cast<UOperativeAnimInstance>(OperativeMesh->GetAnimInstance());
	if (AnimInstance)
	{
		AnimInstance->OnAnimationEvent.AddDynamic(this, &AOperativeCharacter::HandleAnimationEvent);
	}

	// Props.
	const FString CellPath = TEXT("/Game/Operative/Props/SM_Cell.SM_Cell");
	UStaticMesh* CellMesh = Cast<UStaticMesh>(StaticLoadObject(UStaticMesh::StaticClass(), nullptr, *CellPath));
	if (CellMesh) { CellProp->SetStaticMesh(CellMesh); }
	else { UE_LOG(LogMorphRigCharacter, Warning, TEXT("Operative: %s missing"), *CellPath); }

	const FString BeaconPath = TEXT("/Game/Operative/Props/SM_Beacon.SM_Beacon");
	UStaticMesh* BeaconMesh = Cast<UStaticMesh>(StaticLoadObject(UStaticMesh::StaticClass(), nullptr, *BeaconPath));
	if (BeaconMesh) { BeaconProp->SetStaticMesh(BeaconMesh); }
	else { UE_LOG(LogMorphRigCharacter, Warning, TEXT("Operative: %s missing"), *BeaconPath); }

	// --- team accent ----------------------------------------------------
	UMaterialInterface* BaseMaterial = OperativeMesh->GetMaterial(0);
	if (BaseMaterial)
	{
		TeamMaterial = UMaterialInstanceDynamic::Create(BaseMaterial, this);
		OperativeMesh->SetMaterial(0, TeamMaterial);
	}
	SetTeam(Team);

	// --- aim targets ----------------------------------------------------
	for (TActorIterator<AActor> It(GetWorld()); It; ++It)
	{
		if (It->ActorHasTag(TEXT("AimTarget")))
		{
			AimTargets.Add(*It);
		}
	}

	// The operative owns the camera when there is no player controller yet.
	UpdateCamera(0.f);
}

void AOperativeCharacter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	if (!AnimInstance)
	{
		AnimInstance = Cast<UOperativeAnimInstance>(OperativeMesh->GetAnimInstance());
	}

	if (bInShowcaseSequence)
	{
		ApplyScriptedMove(DeltaSeconds);
	}
	else
	{
		PollInput(DeltaSeconds);
	}

	ApplyRootMotion(DeltaSeconds);
	UpdateCamera(DeltaSeconds);
	UpdateFootIK(DeltaSeconds);
	UpdateVisuals(DeltaSeconds);
}

void AOperativeCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	// Intentionally empty: every input is polled in Tick so that no input
	// assets are required (spec 10: "do not require changing source code").
}

void AOperativeCharacter::ApplyScriptedMove(float DeltaSeconds)
{
	if (!AnimInstance)
	{
		return;
	}

	AnimInstance->MoveDirection = ScriptedMoveDirection;
	AnimInstance->SpeedCmS = ScriptedSpeedCmS;

	if (!ScriptedMoveDirection.IsNearlyZero() && ScriptedSpeedCmS > 0.f)
	{
		const FVector WorldDir = (GetActorForwardVector() * ScriptedMoveDirection.X + GetActorRightVector() * ScriptedMoveDirection.Y).GetSafeNormal();
		AddActorWorldOffset(WorldDir * ScriptedSpeedCmS * DeltaSeconds, false);
	}
}

void AOperativeCharacter::UpdateCamera(float DeltaSeconds)
{
	if (!CameraBoom || !FollowCamera)
	{
		return;
	}

	const float BodyYaw = GetActorRotation().Yaw;

	switch (ViewMode)
	{
	case EOperativeViewMode::ThirdPerson:
	{
		CameraBoom->TargetArmLength = 350.f;
		CameraBoom->SetRelativeLocation(FVector(0.f, 0.f, 60.f));
		CameraBoom->SetRelativeRotation(FRotator(CameraPitch, CameraYaw - BodyYaw, 0.f));
		break;
	}
	case EOperativeViewMode::FrontFullBody:
	{
		CameraBoom->TargetArmLength = 420.f;
		CameraBoom->SetRelativeLocation(FVector(0.f, 0.f, 95.f));
		CameraBoom->SetRelativeRotation(FRotator(-4.f, 180.f, 0.f));
		break;
	}
	case EOperativeViewMode::SideFullBody:
	{
		CameraBoom->TargetArmLength = 420.f;
		CameraBoom->SetRelativeLocation(FVector(0.f, 0.f, 95.f));
		CameraBoom->SetRelativeRotation(FRotator(-4.f, 90.f, 0.f));
		break;
	}
	case EOperativeViewMode::TopDown:
	{
		CameraBoom->TargetArmLength = 620.f;
		CameraBoom->SetRelativeLocation(FVector(0.f, 0.f, 0.f));
		CameraBoom->SetRelativeRotation(FRotator(-55.f, CameraYaw - BodyYaw, 0.f));
		break;
	}
	case EOperativeViewMode::FaceCloseUp:
	{
		CameraBoom->TargetArmLength = 75.f;
		CameraBoom->SetRelativeLocation(FVector(0.f, 0.f, 168.f));
		CameraBoom->SetRelativeRotation(FRotator(0.f, 180.f, 0.f));
		break;
	}
	default:
		break;
	}
}

void AOperativeCharacter::UpdateFootIK(float DeltaSeconds)
{
	if (!AnimInstance || !OperativeMesh)
	{
		return;
	}

	static const FName FootBones[2] = { TEXT("foot_l"), TEXT("foot_r") };

	if (!bFootTargetInitialised)
	{
		for (int32 Side = 0; Side < 2; ++Side)
		{
			SmoothedFootLocation[Side] = OperativeMesh->GetBoneTransform(FootBones[Side], RTS_World).GetLocation();
			SmoothedFootNormal[Side] = FVector::UpVector;
		}
		bFootTargetInitialised = true;
	}

	for (int32 Side = 0; Side < 2; ++Side)
	{
		const FVector FootWorld = OperativeMesh->GetBoneTransform(FootBones[Side], RTS_World).GetLocation();

		// Trace down from 30 cm above the foot to 45 cm below it: that covers a
		// 20 cm step up as well as small drops.
		const FVector Start = FootWorld + FVector::UpVector * 30.f;
		const FVector End = FootWorld - FVector::UpVector * 45.f;

		FCollisionQueryParams QueryParams(SCENE_QUERY_STAT(MorphRigFootIK), false, this);
		FHitResult Hit;
		bool bValid = false;
		FVector TargetLocation = FootWorld;
		FVector TargetNormal = FVector::UpVector;

		if (GetWorld() && GetWorld()->LineTraceSingleByChannel(Hit, Start, End, ECC_Visibility, QueryParams))
		{
			const FVector Normal = Hit.ImpactNormal.GetSafeNormal();
			const float SlopeDeg = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(FVector::DotProduct(Normal, FVector::UpVector), -1.f, 1.f)));
			if (SlopeDeg <= 20.f)
			{
				bValid = true;
				TargetLocation = Hit.ImpactPoint;
				TargetNormal = Normal;
			}
		}

		if (bValid)
		{
			// Smooth the target so the foot does not jitter on rough ground.
			SmoothedFootLocation[Side] = FMath::VInterpTo(SmoothedFootLocation[Side], TargetLocation, DeltaSeconds, 20.f);
			SmoothedFootNormal[Side] = FMath::VInterpTo(SmoothedFootNormal[Side], TargetNormal, DeltaSeconds, 20.f);
		}

		AnimInstance->FootTargets[Side].bValid = bValid;
		AnimInstance->FootTargets[Side].WorldLocation = SmoothedFootLocation[Side];
		AnimInstance->FootTargets[Side].WorldNormal = SmoothedFootNormal[Side].GetSafeNormal();
	}
}

void AOperativeCharacter::ApplyRootMotion(float DeltaSeconds)
{
	if (!AnimInstance || !AnimInstance->Committed.bActive || !AnimInstance->Committed.ClipId.Equals(TEXT("dash_f"), ESearchCase::IgnoreCase))
	{
		// Only dash clips carry root motion at the moment; the generic case is
		// handled by the manifest root_motion flag below.
	}

	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	const FMorphRigClipMeta* Clip = Manifest->FindClip(AnimInstance ? AnimInstance->Committed.ClipId : FString());
	if (!Clip || Clip->RootMotion != TEXT("root_motion") || !Clip->Sequence)
	{
		return;
	}

	const float PrevTime = AnimInstance->Committed.PrevTime;
	const float CurTime = AnimInstance->Committed.Time;
	if (CurTime <= PrevTime + KINDA_SMALL_NUMBER)
	{
		return;
	}

	FDeltaTimeRecord DeltaRecord;
	DeltaRecord.Set(PrevTime, CurTime - PrevTime);

	FAnimExtractContext ExtractContext(static_cast<double>(PrevTime), true, DeltaRecord, false);
	const FTransform RootDelta = Clip->Sequence->ExtractRootMotion(ExtractContext);

	const FVector WorldDelta = OperativeMesh->GetComponentTransform().TransformVector(RootDelta.GetTranslation());
	if (!WorldDelta.IsNearlyZero())
	{
		AddActorWorldOffset(WorldDelta, false);
		UE_LOG(LogMorphRigCharacter, Verbose, TEXT("Operative: root motion moved the capsule by %s"), *WorldDelta.ToCompactString());
	}
}
void AOperativeCharacter::PollInput(float DeltaSeconds)
{
	APlayerController* PC = Cast<APlayerController>(GetController());
	if (!PC || !AnimInstance)
	{
		return;
	}

	auto Down = [&PC](const FKey& Key) { return PC->IsInputKeyDown(Key); };
	auto Pressed = [&PC](const FKey& Key) { return PC->WasInputKeyJustPressed(Key); };

	// --- mouse: camera orbit or aim -------------------------------------
	float MouseX = 0.f;
	float MouseY = 0.f;
	if (PC->GetMousePosition(MouseX, MouseY))
	{
		if (bHasMouse)
		{
			const float DeltaX = MouseX - LastMouseX;
			const float DeltaY = MouseY - LastMouseY;
			if (Down(EKeys::RightMouseButton))
			{
				AimYawDeg = FMath::Clamp(AimYawDeg + DeltaX * 0.25f, -60.f, 60.f);
				AimPitchDeg = FMath::Clamp(AimPitchDeg - DeltaY * 0.25f, -35.f, 35.f);
			}
			else
			{
				CameraYaw += DeltaX * 0.25f;
				CameraPitch = FMath::Clamp(CameraPitch - DeltaY * 0.25f, -80.f, 60.f);
			}
		}
		LastMouseX = MouseX;
		LastMouseY = MouseY;
		bHasMouse = true;
	}

	const bool bAiming = Down(EKeys::RightMouseButton);
	AnimInstance->AimWeight = FMath::FInterpTo(AnimInstance->AimWeight, bAiming ? 1.f : 0.f, DeltaSeconds, 8.f);
	AnimInstance->AimYawDeg = AimYawDeg;
	AnimInstance->AimPitchDeg = AimPitchDeg;

	// --- movement --------------------------------------------------------
	const float ForwardInput = (Down(EKeys::W) ? 1.f : 0.f) - (Down(EKeys::S) ? 1.f : 0.f);
	const float RightInput = (Down(EKeys::D) ? 1.f : 0.f) - (Down(EKeys::A) ? 1.f : 0.f);

	const bool bSprint = Down(EKeys::LeftShift) || Down(EKeys::RightShift);
	float MaxSpeed = 150.f;
	if (bSprint) { MaxSpeed = 650.f; }
	else if (AnimInstance->SpeedCmS > 220.f) { MaxSpeed = 400.f; }

	// Committed actions own the body, except for the upper body layered ones.
	const bool bCanMove = !bCommitted && !bDead;
	if (bCanMove)
	{
		GetCharacterMovement()->MaxWalkSpeed = MaxSpeed;
		GetCharacterMovement()->MaxAcceleration = 6000.f;
		GetCharacterMovement()->BrakingDecelerationWalking = 6000.f;
		AddMovementInput(GetActorForwardVector(), ForwardInput);
		AddMovementInput(GetActorRightVector(), RightInput);
	}
	else
	{
		GetCharacterMovement()->MaxWalkSpeed = 0.f;
	}

	// The body always faces the camera direction (independent of movement).
	if (!bDead)
	{
		const float TargetYaw = CameraYaw;
		const float NewYaw = FMath::RadiansToDegrees(FMath::FInterpTo(FMath::DegreesToRadians(GetActorRotation().Yaw), FMath::DegreesToRadians(TargetYaw), DeltaSeconds, 8.f));
		SetActorRotation(FRotator(0.f, NewYaw, 0.f));
	}

	// --- feed the animation controller -----------------------------------
	const FVector Velocity = GetVelocity();
	const float ForwardComponent = FVector::DotProduct(Velocity, GetActorForwardVector());
	const float RightComponent = FVector::DotProduct(Velocity, GetActorRightVector());
	const FVector2D Local(ForwardComponent, RightComponent);
	const float Speed = Local.Size();
	AnimInstance->SpeedCmS = Speed;
	AnimInstance->MoveDirection = (Speed > 1.f) ? Local / Speed : FVector2D::ZeroVector;
	AnimInstance->PlaybackRate = PlaybackRate;
	AnimInstance->bHasLookAtTarget = bHasPendingLookAt;
	AnimInstance->LookAtTarget = PendingLookAtTarget;

	// --- actions ---------------------------------------------------------
	if (Pressed(EKeys::SpaceBar) && bCanMove)
	{
		Jump();
		AnimInstance->RequestTransition(TEXT("jump_start"));
	}
	if (Pressed(EKeys::One)) { PlayAction(TEXT("melee_1"), 60); }
	if (Pressed(EKeys::Two)) { PlayAction(TEXT("melee_2"), 60); }
	if (Pressed(EKeys::Three)) { PlayAction(TEXT("melee_3"), 60); }
	if (Pressed(EKeys::Four)) { PlayUpperAction(TEXT("ranged_fire")); }
	if (Pressed(EKeys::Five)) { PlayUpperAction(TEXT("ranged_burst")); }
	if (Pressed(EKeys::Six)) { PlayUpperAction(TEXT("cast_directional")); }
	if (Pressed(EKeys::Seven)) { PlayUpperAction(TEXT("cast_ground")); }
	if (Pressed(EKeys::Eight)) { PlayUpperAction(TEXT("cast_self")); }
	if (Pressed(EKeys::R)) { PlayUpperAction(TEXT("reload")); }
	if (Pressed(EKeys::C)) { PlayAction(TEXT("channel_start"), 60); }
	if (Pressed(EKeys::X)) { PlayAction(TEXT("channel_end"), 60); }
	if (Pressed(EKeys::V)) { PlayAction(TEXT("channel_interrupt"), 60); }
	if (Pressed(EKeys::Z)) { PlayAction(TEXT("charge_start"), 60); }
	if (Pressed(EKeys::B)) { PlayAction(TEXT("charge_release"), 60); }
	if (Pressed(EKeys::N)) { PlayAction(TEXT("charge_cancel"), 60); }
	if (Pressed(EKeys::E)) { PlayAction(TEXT("deploy"), 60); }
	if (Pressed(EKeys::F)) { PlayAction(TEXT("uplink_start"), 60); }
	if (Pressed(EKeys::G)) { PlayAction(TEXT("uplink_end"), 60); }
	if (Pressed(EKeys::H)) { PlayAction(TEXT("uplink_cancel"), 60); }
	if (Pressed(EKeys::T)) { PlayAction(TEXT("blink_out"), 60); }
	if (Pressed(EKeys::Y)) { PlayAction(TEXT("blink_in"), 60); }
	if (Pressed(EKeys::J)) { PlayHit(TEXT("hit_f")); }
	if (Pressed(EKeys::K)) { PlayHit(TEXT("hit_b")); }
	if (Pressed(EKeys::U)) { PlayHit(TEXT("hit_l")); }
	if (Pressed(EKeys::I)) { PlayHit(TEXT("hit_r")); }
	if (Pressed(EKeys::O)) { PlayAction(TEXT("stun_start"), 80); }
	if (Pressed(EKeys::P)) { PlayAction(TEXT("stun_end"), 80); }
	if (Pressed(EKeys::LeftBracket)) { PlayAction(TEXT("sleep_start"), 80); }
	if (Pressed(EKeys::RightBracket)) { PlayAction(TEXT("sleep_end"), 80); }
	if (Pressed(EKeys::Semicolon)) { PlayAction(TEXT("knockup_start"), 80); }
	if (Pressed(EKeys::Quote)) { PlayAction(TEXT("knockdown_front"), 80); }
	if (Pressed(EKeys::Backslash)) { PlayAction(TEXT("knockdown_back"), 80); }
	if (Pressed(EKeys::Comma)) { PlayAction(TEXT("getup_front"), 80); }
	if (Pressed(EKeys::Period)) { PlayAction(TEXT("getup_back"), 80); }
	if (Pressed(EKeys::Slash)) { KillOperative(true); }
	if (Pressed(EKeys::Hyphen)) { RespawnOperative(); }
	if (Pressed(EKeys::Q) && bCanMove)
	{
		// Dash in the current movement direction (falls back to forward).
		static const TCHAR* DashIds[8] = { TEXT("dash_f"), TEXT("dash_fl"), TEXT("dash_l"), TEXT("dash_bl"), TEXT("dash_b"), TEXT("dash_br"), TEXT("dash_r"), TEXT("dash_fr") };
		int32 Index = 0;
		if (Speed > 10.f)
		{
			const float Angle = FMath::RadiansToDegrees(FMath::Atan2(-AnimInstance->MoveDirection.Y, AnimInstance->MoveDirection.X));
			float Best = TNumericLimits<float>::Max();
			for (int32 Candidate = 0; Candidate < 8; ++Candidate)
			{
				const float Ref = Candidate * 45.f;
				float Diff = FMath::Abs(FMath::Fmod(Angle - Ref + 540.f, 360.f) - 180.f);
				Diff = FMath::Abs(Diff);
				if (Diff < Best) { Best = Diff; Index = Candidate; }
			}
		}
		PlayAction(DashIds[Index], 60);
	}

	// --- display / panel keys --------------------------------------------
	if (Pressed(EKeys::Tab)) { bShowControlPanel = !bShowControlPanel; }
	if (Pressed(EKeys::F1)) { bShowHelpOverlay = !bShowHelpOverlay; }
	if (Pressed(EKeys::F2)) { bShowSkeletonOverlay = !bShowSkeletonOverlay; }
	if (Pressed(EKeys::F3)) { bShowControlOverlay = !bShowControlOverlay; }
	if (Pressed(EKeys::F4)) { SetTeam(Team == EOperativeTeam::TeamA ? EOperativeTeam::TeamB : EOperativeTeam::TeamA); }
	if (Pressed(EKeys::F5)) { SetForcedLOD(ForcedLOD <= 0 ? 3 : ForcedLOD - 1); }
	if (Pressed(EKeys::F6)) { SetForcedLOD(ForcedLOD >= 3 ? 0 : ForcedLOD + 1); }
	if (Pressed(EKeys::F7)) { SetInstanceCount(InstanceCount == 1 ? 10 : 1); }
	if (Pressed(EKeys::F8)) { ResetOperative(); }
	if (Pressed(EKeys::F9)) { SetPlaybackRate(PlaybackRate - 0.05f); }
	if (Pressed(EKeys::F10)) { SetPlaybackRate(PlaybackRate + 0.05f); }
	if (Pressed(EKeys::F11)) { CycleViewMode(); }
	if (Pressed(EKeys::F12)) { PlaySpeechSample(); }
}
