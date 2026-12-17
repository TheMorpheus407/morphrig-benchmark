#include "OperativeCharacter.h"
#include "ShowcaseGameMode.h"
#include "Camera/CameraComponent.h"
#include "Components/AudioComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "DrawDebugHelpers.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/SpringArmComponent.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "Sound/SoundWave.h"
#include "HighResScreenshot.h"

AOperativeCharacter::AOperativeCharacter()
{
	PrimaryActorTick.bCanEverTick = true;

	// Exact 180 cm standing character capsule (HalfHeight = 90 cm, Radius = 36 cm)
	GetCapsuleComponent()->InitCapsuleSize(36.0f, 90.0f);

	// Standard UE5 Character alignment: Mesh Z=-90 rests soles at ground Z=0, Yaw=-90 maps Blender -Y forward to UE +X forward!
	GetMesh()->SetRelativeLocation(FVector(0.0f, 0.0f, -90.0f));
	GetMesh()->SetRelativeRotation(FRotator(0.0f, -90.0f, 0.0f));
	GetMesh()->SetAnimInstanceClass(UOperativeAnimInstance::StaticClass());
	GetMesh()->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;

	// Load Operative SkeletalMesh cleanly
	static ConstructorHelpers::FObjectFinder<USkeletalMesh> MeshAsset(TEXT("/Game/Operative/SK_Operative.SK_Operative"));
	if (MeshAsset.Succeeded())
	{
		GetMesh()->SetSkeletalMesh(MeshAsset.Object);
	}

	bUseControllerRotationYaw = false;
	GetCharacterMovement()->bOrientRotationToMovement = false; // Independent facing & 8-dir strafing!
	GetCharacterMovement()->MaxWalkSpeed = 400.0f;
	GetCharacterMovement()->MaxStepHeight = 26.0f;            // Smoothly traverses 20 cm showcase steps!
	GetCharacterMovement()->SetWalkableFloorAngle(30.0f);     // Smoothly traverses 20 deg showcase ramp!
	GetCharacterMovement()->JumpZVelocity = 560.0f;
	GetCharacterMovement()->AirControl = 0.45f;

	CameraBoom = CreateDefaultSubobject<USpringArmComponent>(TEXT("CameraBoom"));
	CameraBoom->SetupAttachment(RootComponent);
	CameraBoom->TargetArmLength = 240.0f;
	CameraBoom->bDoCollisionTest = false;
	CameraBoom->bUsePawnControlRotation = false;
	CameraBoom->bInheritPitch = false;
	CameraBoom->bInheritYaw = false;
	CameraBoom->bInheritRoll = false;

	FollowCamera = CreateDefaultSubobject<UCameraComponent>(TEXT("FollowCamera"));
	FollowCamera->SetupAttachment(CameraBoom, USpringArmComponent::SocketName);
	FollowCamera->SetFieldOfView(48.0f);

	SpeechAudio = CreateDefaultSubobject<UAudioComponent>(TEXT("SpeechAudio"));
	SpeechAudio->SetupAttachment(GetMesh());
	SpeechAudio->bAutoActivate = false;

	// Overhead geometric Team Emblem indicator (Cone/Chevron vs Cube/Hex — visible distinction beyond color!)
	TeamIconMesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("TeamIconMesh"));
	TeamIconMesh->SetupAttachment(GetMesh());
	TeamIconMesh->SetRelativeLocation(FVector(0.0f, 0.0f, 196.0f));
	TeamIconMesh->SetRelativeScale3D(FVector(0.14f, 0.14f, 0.14f));
	TeamIconMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> ConeAsset(TEXT("/Engine/BasicShapes/Cone.Cone"));
	if (ConeAsset.Succeeded())
	{
		TeamIconMesh->SetStaticMesh(ConeAsset.Object);
	}
}

UOperativeAnimInstance* AOperativeCharacter::GetOperativeAnim() const
{
	return Cast<UOperativeAnimInstance>(GetMesh()->GetAnimInstance());
}

void AOperativeCharacter::BeginPlay()
{
	Super::BeginPlay();

	// Load Team Variant materials, neutral clay override, dialogue SoundWave, and standalone Beacon prop
	MatTeamA = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/MI_Operative_TeamAccent.MI_Operative_TeamAccent"));
	MatTeamB = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/MI_Operative_TeamAccent_B.MI_Operative_TeamAccent_B"));
	MatClay  = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/M_Operative_Clay.M_Operative_Clay"));
	DialogueSound = LoadObject<USoundWave>(nullptr, TEXT("/Game/Operative/Audio/SW_Dialogue.SW_Dialogue"));
	BeaconPropMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Operative/SM_Operative_Beacon.SM_Operative_Beacon"));

	OriginalMaterials.Empty();
	for (int32 i = 0; i < GetMesh()->GetNumMaterials(); ++i)
	{
		OriginalMaterials.Add(GetMesh()->GetMaterial(i));
	}

	if (UOperativeAnimInstance* Anim = GetOperativeAnim())
	{
		Anim->OnMarkerFired = [this](const FOperativeMarkerEvent& Ev) { HandleAnimMarker(Ev); };
	}

	SetTeamVariant(false);
	SetCameraMode(EShowcaseCameraMode::ThirdPersonClose);

	// Check CLI flags for automated headless verification / benchmark (-AutoShowcase, -ExitAfterShowcase, -CaptureScreenshots)
	if (!bIsCrowdPuppet)
	{
		const bool bAuto = FParse::Param(FCommandLine::Get(), TEXT("AutoShowcase"));
		const bool bExit = FParse::Param(FCommandLine::Get(), TEXT("ExitAfterShowcase"));
		const bool bShots = FParse::Param(FCommandLine::Get(), TEXT("CaptureScreenshots"));
		if (bAuto)
		{
			StartDeterministicShowcase(bExit, bShots);
		}
	}
}

void AOperativeCharacter::ConfigureAsCrowdPuppet(int32 Index)
{
	bIsCrowdPuppet = true;
	CrowdPuppetIdx = Index;
	if (CameraBoom) CameraBoom->SetActive(false);
	if (FollowCamera) FollowCamera->SetActive(false);
	SetTeamVariant((Index % 2) == 1);
	if (UOperativeAnimInstance* Anim = GetOperativeAnim())
	{
		// Give each of the 10 operatives a distinct real-time motion/state!
		static const TArray<FName> CrowdClips = {
			FName("walk_f"), FName("run_fl"), FName("run_r"), FName("sprint_f"),
			FName("channel_loop"), FName("charge_hold"), FName("uplink_loop"),
			FName("idle_wounded"), FName("dialogue")
		};
		const FName Clip = CrowdClips[Index % CrowdClips.Num()];
		Anim->PlayBrowserClip(Clip, true);
	}
}

void AOperativeCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	PlayerInputComponent->BindAxis(TEXT("MoveForward"), this, &AOperativeCharacter::OnMoveForward);
	PlayerInputComponent->BindAxis(TEXT("MoveRight"), this, &AOperativeCharacter::OnMoveRight);
}

void AOperativeCharacter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	// Smooth FPS telemetry
	if (DeltaSeconds > 1e-5f)
	{
		const float InstMs = DeltaSeconds * 1000.0f;
		SmoothedFrameMs = FMath::Lerp(SmoothedFrameMs, InstMs, 0.10f);
		SmoothedFPS = 1000.0f / FMath::Max(0.1f, SmoothedFrameMs);
		if (bCollectingBench1) BenchSamples1OpMs.Add(InstMs);
		if (bCollectingBench10) BenchSamples10OpMs.Add(InstMs);
	}

	if (bIsCrowdPuppet)
	{
		// Keep crowd puppets animating smoothly with zero player input
		return;
	}

	UOperativeAnimInstance* Anim = GetOperativeAnim();
	if (!Anim) return;

	// Poll direct keyboard & mouse orbit controls cleanly (disabled while typing in HUD search box!)
	if (APlayerController* PC = Cast<APlayerController>(GetController()))
	{
		if (!bAutoShowcaseActive && !bSearchInputFocused)
		{
			float Fwd = (PC->IsInputKeyDown(EKeys::W) ? 1.0f : 0.0f) - (PC->IsInputKeyDown(EKeys::S) ? 1.0f : 0.0f);
			float Rgt = (PC->IsInputKeyDown(EKeys::D) ? 1.0f : 0.0f) - (PC->IsInputKeyDown(EKeys::A) ? 1.0f : 0.0f);
			MoveFwdInput = Fwd;
			MoveRightInput = Rgt;
			bSprintHeld = PC->IsInputKeyDown(EKeys::LeftShift);

			if (PC->WasInputKeyJustPressed(EKeys::One)) SetCameraMode(EShowcaseCameraMode::ThirdPersonClose);
			if (PC->WasInputKeyJustPressed(EKeys::Two)) SetCameraMode(EShowcaseCameraMode::FullBodyInspect);
			if (PC->WasInputKeyJustPressed(EKeys::Three)) SetCameraMode(EShowcaseCameraMode::TopDownGameplay);
			if (PC->WasInputKeyJustPressed(EKeys::Four)) SetCameraMode(EShowcaseCameraMode::FacialCloseUp);
			if (PC->WasInputKeyJustPressed(EKeys::SpaceBar)) OnJumpPressed();
			if (PC->WasInputKeyJustPressed(EKeys::LeftAlt)) ToggleWalkSpeed();
			if (PC->WasInputKeyJustPressed(EKeys::E)) TriggerDash();
			if (PC->WasInputKeyJustPressed(EKeys::Q)) TriggerBlink();
			if (PC->WasInputKeyJustPressed(EKeys::J)) TriggerMeleeCombo();
			if (PC->WasInputKeyJustPressed(EKeys::K)) TriggerRangedFire();
			if (PC->WasInputKeyJustPressed(EKeys::L)) TriggerRangedBurst();
			if (PC->WasInputKeyJustPressed(EKeys::R)) TriggerReload();
			if (PC->WasInputKeyJustPressed(EKeys::G)) TriggerDeployBeacon();
			if (PC->WasInputKeyJustPressed(EKeys::U)) TriggerUplinkToggle(false);
			if (PC->WasInputKeyJustPressed(EKeys::V)) TriggerChannelToggle(false);
			if (PC->WasInputKeyJustPressed(EKeys::B)) TriggerChargeToggle(false);
			if (PC->WasInputKeyJustPressed(EKeys::X)) Anim->InterruptCurrentAction();
			if (PC->WasInputKeyJustPressed(EKeys::C)) TriggerCast(0);
			if (PC->WasInputKeyJustPressed(EKeys::T)) SetTeamVariant(!bIsTeamB);
			if (PC->WasInputKeyJustPressed(EKeys::BackSpace)) ResetCharacterAll();
			if (PC->WasInputKeyJustPressed(EKeys::F1)) TriggerHit(FName("hit_f"));
			if (PC->WasInputKeyJustPressed(EKeys::F2)) TriggerHit(FName("hit_b"));
			if (PC->WasInputKeyJustPressed(EKeys::F3)) TriggerHit(FName("hit_l"));
			if (PC->WasInputKeyJustPressed(EKeys::F4)) TriggerHit(FName("hit_r"));
			if (PC->WasInputKeyJustPressed(EKeys::F5)) TriggerDialogueSpeech();
			if (PC->WasInputKeyJustPressed(EKeys::F6)) SetCrowdModeTen(!bCrowdTenActive);
			if (PC->WasInputKeyJustPressed(EKeys::F7)) ToggleSkeletonOverlay();
			if (PC->WasInputKeyJustPressed(EKeys::F9)) StartDeterministicShowcase(false, false);

			// Right-mouse drag orbits camera & mouse wheel zooms smoothly
			if (PC->IsInputKeyDown(EKeys::RightMouseButton))
			{
				float DX = 0.0f, DY = 0.0f;
				PC->GetInputMouseDelta(DX, DY);
				AddCameraOrbit(DX * 2.4f, DY * 2.0f);
			}
			if (PC->WasInputKeyJustPressed(EKeys::MouseScrollUp)) AddCameraZoom(1.0f);
			if (PC->WasInputKeyJustPressed(EKeys::MouseScrollDown)) AddCameraZoom(-1.0f);

			// Arrow keys move the movable aim target orb smoothly in the room!
			FVector TargetDelta = FVector::ZeroVector;
			if (PC->IsInputKeyDown(EKeys::Up)) TargetDelta.Z += 120.0f * DeltaSeconds;
			if (PC->IsInputKeyDown(EKeys::Down)) TargetDelta.Z -= 120.0f * DeltaSeconds;
			if (PC->IsInputKeyDown(EKeys::Right)) TargetDelta.Y += 160.0f * DeltaSeconds;
			if (PC->IsInputKeyDown(EKeys::Left)) TargetDelta.Y -= 160.0f * DeltaSeconds;
			if (!TargetDelta.IsNearlyZero()) MoveAimTarget(TargetDelta);
		}
	}

	// Drive deterministic showcase timeline when active
	if (bAutoShowcaseActive)
	{
		TickDeterministicShowcase(DeltaSeconds);
	}

	// Root-Motion Dash capsule integration (drives real capsule 200 cm across the floor!)
	const FVector RootDeltaLocal = Anim->ConsumeRootMotionDeltaCm();
	if (!RootDeltaLocal.IsNearlyZero(0.01f) && !bIsRooted && !bIsStasis)
	{
		// Mesh has -90 deg Yaw relative to Actor -> transform mesh-local root delta to world!
		const FVector WorldDelta = GetMesh()->GetComponentTransform().TransformVectorNoScale(RootDeltaLocal);
		FHitResult SweepHit;
		AddActorWorldOffset(FVector(WorldDelta.X, WorldDelta.Y, 0.0f), true, &SweepHit);
	}

	// Movement speed policy: Walk 150 cm/s, Run 400 cm/s, Forward Sprint 650 cm/s!
	const bool bCanMove = !bIsRooted && !bIsStasis && (UOperativeAnimInstance::GetStatePriority(Anim->GetState()) < 3)
		&& Anim->GetState() != EOperativeAnimState::Melee
		&& Anim->GetState() != EOperativeAnimState::CastGround
		&& Anim->GetState() != EOperativeAnimState::Deploy
		&& Anim->GetState() != EOperativeAnimState::UplinkStart
		&& Anim->GetState() != EOperativeAnimState::UplinkLoop;

	const FVector2D InVec(MoveFwdInput, MoveRightInput);
	const bool bForwardSprint = bSprintHeld && (MoveFwdInput > 0.5f) && (FMath::Abs(MoveRightInput) < 0.35f) && !bWoundedMode;
	GetCharacterMovement()->MaxWalkSpeed = bForwardSprint ? 650.0f : (bWalkMode || bWoundedMode ? 150.0f : 400.0f);

	if (bCanMove && !InVec.IsNearlyZero(0.05f))
	{
		// Interrupt active channel/charge cleanly if player moves during channel/charge?
		// Keep explicit rule documented in animation_state_contract.md: moving during Channel/Uplink cancels smoothly!
		if (Anim->GetState() == EOperativeAnimState::ChannelLoop || Anim->GetState() == EOperativeAnimState::UplinkLoop)
		{
			Anim->InterruptCurrentAction();
		}
		else if (Anim->GetState() == EOperativeAnimState::Locomotion || Anim->GetState() == EOperativeAnimState::JumpAir || Anim->GetState() == EOperativeAnimState::Fall)
		{
			const FVector FwdDir = GetActorForwardVector();
			const FVector RgtDir = GetActorRightVector();
			const FVector MoveDir = (FwdDir * MoveFwdInput + RgtDir * MoveRightInput).GetSafeNormal();
			AddMovementInput(MoveDir, 1.0f);
		}
	}

	// Compute velocity & direction angle relative to actor facing (for true 8-directional gait blending!)
	const FVector Vel = GetVelocity();
	const float Speed2D = Vel.Size2D();
	float RelAngleDeg = 0.0f;
	if (Speed2D > 5.0f)
	{
		const FVector LocalVel = GetActorTransform().InverseTransformVectorNoScale(Vel);
		RelAngleDeg = FMath::RadiansToDegrees(FMath::Atan2(LocalVel.Y, LocalVel.X)); // 0=F, +90=R, -90=L, +/-180=B
	}
	const bool bFalling = GetCharacterMovement()->IsFalling();
	AirTimeAccum = bFalling ? (AirTimeAccum + DeltaSeconds) : 0.0f;
	Anim->SetLocomotionInput(Speed2D, RelAngleDeg, bFalling, AirTimeAccum);

	// Track movable aim target cleanly into calibrated [-60..+60] yaw x [-35..+35] pitch grid!
	if (bTrackAimTarget)
	{
		const FVector TargetW = GetAimTargetWorldPos();
		const FVector ChestW = GetActorLocation() + FVector(0.0f, 0.0f, 45.0f);
		const FVector LocalDir = GetActorTransform().InverseTransformVectorNoScale((TargetW - ChestW).GetSafeNormal());
		const float TYaw = FMath::Clamp(FMath::RadiansToDegrees(FMath::Atan2(LocalDir.Y, LocalDir.X)), -60.0f, 60.0f);
		const float TPitch = FMath::Clamp(FMath::RadiansToDegrees(FMath::Asin(FMath::Clamp(LocalDir.Z, -1.0f, 1.0f))), -35.0f, 35.0f);
		CurrentAimYaw = FMath::FInterpTo(CurrentAimYaw, TYaw, DeltaSeconds, 9.0f);
		CurrentAimPitch = FMath::FInterpTo(CurrentAimPitch, TPitch, DeltaSeconds, 9.0f);
	}
	Anim->SetAimAngles(CurrentAimYaw, CurrentAimPitch, 0.85f);

	// Update Ground Foot IK (adapts to 20 deg ramp & 20 cm steps!)
	UpdateGroundFootIK(DeltaSeconds);

	// Update Interactive Camera
	UpdateCameraTransform(DeltaSeconds);

	// Optional Team Outline / Badge & Skeleton Overlay
	if (TeamIconMesh)
	{
		TeamIconMesh->SetVisibility(bTeamOutlineEnabled);
		if (bTeamOutlineEnabled)
		{
			// Subtle floating pulse & team color ring around feet (distinct non-color icon shape + outline!)
			const FColor TCol = bIsTeamB ? FColor(255, 110, 24) : FColor(0, 224, 255);
			const FVector FeetC = GetActorLocation() - FVector(0.0f, 0.0f, 88.0f);
			if (bIsTeamB)
			{
				// Team B: Hexagon ground ring
				DrawDebugCircle(GetWorld(), FeetC, 46.0f, 6, TCol, false, -1.0f, 0, 2.5f, FVector(1,0,0), FVector(0,1,0), false);
			}
			else
			{
				// Team A: Diamond / Chevron ground ring
				DrawDebugCircle(GetWorld(), FeetC, 46.0f, 4, TCol, false, -1.0f, 0, 2.5f, FVector(1,0,0), FVector(0,1,0), false);
			}
		}
	}

	if (bShowSkeletonOverlay)
	{
		DrawSkeletonAndSocketOverlay();
	}
}

void AOperativeCharacter::UpdateGroundFootIK(float DeltaSeconds)
{
	UOperativeAnimInstance* Anim = GetOperativeAnim();
	if (!Anim || GetCharacterMovement()->IsFalling())
	{
		SmoothedPelvisZ = FMath::FInterpTo(SmoothedPelvisZ, 0.0f, DeltaSeconds, 12.0f);
		SmoothedLeftFootZ = FMath::FInterpTo(SmoothedLeftFootZ, 0.0f, DeltaSeconds, 12.0f);
		SmoothedRightFootZ = FMath::FInterpTo(SmoothedRightFootZ, 0.0f, DeltaSeconds, 12.0f);
		if (Anim) Anim->SetFootIKData(false, 0.0f, 0.0f, 0.0f, FRotator::ZeroRotator, FRotator::ZeroRotator);
		return;
	}

	const float BaseGroundZ = GetActorLocation().Z - 90.0f;
	auto TraceFoot = [&](FName FootBone, float& OutZOff, FRotator& OutRot)
	{
		OutZOff = 0.0f;
		OutRot = FRotator::ZeroRotator;
		const FVector FootW = GetMesh()->GetSocketLocation(FootBone);
		const FVector Start(FootW.X, FootW.Y, BaseGroundZ + 45.0f);
		const FVector End(FootW.X, FootW.Y, BaseGroundZ - 45.0f);
		FHitResult Hit;
		FCollisionQueryParams Q(SCENE_QUERY_STAT(FootIK), false, this);
		if (GetWorld()->LineTraceSingleByChannel(Hit, Start, End, ECC_Visibility, Q))
		{
			OutZOff = FMath::Clamp(Hit.ImpactPoint.Z - BaseGroundZ, -24.0f, 24.0f);
			// Compute clean slope normal pitch/roll in mesh local frame (clamped <= 22 deg!)
			const FVector LocalN = GetMesh()->GetComponentTransform().InverseTransformVectorNoScale(Hit.ImpactNormal).GetSafeNormal();
			const float Pitch = FMath::Clamp(FMath::RadiansToDegrees(FMath::Atan2(LocalN.Y, LocalN.Z)), -22.0f, 22.0f);
			const float Roll  = FMath::Clamp(-FMath::RadiansToDegrees(FMath::Atan2(LocalN.X, LocalN.Z)), -20.0f, 20.0f);
			OutRot = FRotator(Pitch, 0.0f, Roll);
		}
	};

	float Lz = 0.0f, Rz = 0.0f;
	FRotator Lr, Rr;
	TraceFoot(FName("foot_l"), Lz, Lr);
	TraceFoot(FName("foot_r"), Rz, Rr);

	// Drop pelvis to lower foot so legs never overstretch on 20 cm steps or 20 deg ramps!
	const float TargetPelvisZ = FMath::Min(0.0f, FMath::Min(Lz, Rz));
	const float TargetLZ = Lz - TargetPelvisZ;
	const float TargetRZ = Rz - TargetPelvisZ;

	SmoothedPelvisZ = FMath::FInterpTo(SmoothedPelvisZ, TargetPelvisZ, DeltaSeconds, 14.0f);
	SmoothedLeftFootZ = FMath::FInterpTo(SmoothedLeftFootZ, TargetLZ, DeltaSeconds, 14.0f);
	SmoothedRightFootZ = FMath::FInterpTo(SmoothedRightFootZ, TargetRZ, DeltaSeconds, 14.0f);
	SmoothedLeftFootRot = FMath::RInterpTo(SmoothedLeftFootRot, Lr, DeltaSeconds, 14.0f);
	SmoothedRightFootRot = FMath::RInterpTo(SmoothedRightFootRot, Rr, DeltaSeconds, 14.0f);

	Anim->SetFootIKData(true, SmoothedPelvisZ, SmoothedLeftFootZ, SmoothedRightFootZ, SmoothedLeftFootRot, SmoothedRightFootRot);
}

void AOperativeCharacter::UpdateCameraTransform(float DeltaSeconds)
{
	if (!CameraBoom || !FollowCamera) return;

	FVector TargetOffset = FVector(0.0f, 0.0f, 18.0f);
	float TargetArm = 260.0f;
	float TargetPitch = OrbitPitchDeg;
	float TargetYaw = OrbitYawDeg;
	float TargetFOV = 46.0f;

	switch (CameraMode)
	{
	case EShowcaseCameraMode::ThirdPersonClose:
		TargetOffset = FVector(0.0f, 0.0f, 22.0f);
		TargetArm = 250.0f * OrbitZoom;
		TargetPitch = FMath::Clamp(OrbitPitchDeg, -70.0f, 25.0f);
		TargetYaw = OrbitYawDeg;
		TargetFOV = 46.0f;
		break;
	case EShowcaseCameraMode::FullBodyInspect:
		TargetOffset = FVector(0.0f, 0.0f, 6.0f);
		TargetArm = 330.0f * OrbitZoom;
		TargetPitch = FMath::Clamp(OrbitPitchDeg, -35.0f, 20.0f);
		TargetYaw = OrbitYawDeg;
		TargetFOV = 42.0f;
		break;
	case EShowcaseCameraMode::TopDownGameplay:
		// 52-degree top-down gameplay angle at ~120px projected character height at 1080p!
		TargetOffset = FVector(0.0f, 0.0f, 0.0f);
		TargetArm = 1650.0f * OrbitZoom;
		TargetPitch = -52.0f;
		TargetYaw = -90.0f;
		TargetFOV = 48.0f;
		break;
	case EShowcaseCameraMode::FacialCloseUp:
		{
			// Smoothly track the live animated head bone position for speech & facial inspection!
			const FVector HeadW = GetMesh()->GetSocketLocation(FName("head"));
			const FVector RelHead = HeadW - GetActorLocation();
			TargetOffset = RelHead + FVector(0.0f, 0.0f, 3.0f);
			TargetArm = 102.0f * FMath::Clamp(OrbitZoom, 0.65f, 1.8f);
			TargetPitch = -3.0f;
			TargetYaw = GetActorRotation().Yaw + 180.0f; // Looking straight at face!
			TargetFOV = 36.0f;
		}
		break;
	}

	CameraBoom->TargetOffset = FMath::VInterpTo(CameraBoom->TargetOffset, TargetOffset, DeltaSeconds, 10.0f);
	CameraBoom->TargetArmLength = FMath::FInterpTo(CameraBoom->TargetArmLength, TargetArm, DeltaSeconds, 10.0f);
	CameraBoom->SetWorldRotation(FMath::RInterpTo(CameraBoom->GetComponentRotation(), FRotator(TargetPitch, TargetYaw, 0.0f), DeltaSeconds, 10.0f));
	FollowCamera->SetFieldOfView(FMath::FInterpTo(FollowCamera->FieldOfView, TargetFOV, DeltaSeconds, 10.0f));
}

void AOperativeCharacter::DrawSkeletonAndSocketOverlay()
{
	USkeletalMeshComponent* SKM = GetMesh();
	if (!SKM || !SKM->GetSkeletalMeshAsset()) return;
	const FReferenceSkeleton& RefSkel = SKM->GetSkeletalMeshAsset()->GetRefSkeleton();
	const int32 NumBones = RefSkel.GetNum();
	for (int32 i = 1; i < NumBones; ++i)
	{
		const int32 ParentIdx = RefSkel.GetParentIndex(i);
		if (ParentIdx < 0) continue;
		const FVector P0 = SKM->GetBoneLocation(RefSkel.GetBoneName(ParentIdx));
		const FVector P1 = SKM->GetBoneLocation(RefSkel.GetBoneName(i));
		DrawDebugLine(GetWorld(), P0, P1, FColor(40, 240, 180), false, -1.0f, 0, 1.2f);
		DrawDebugPoint(GetWorld(), P1, 4.0f, FColor(255, 220, 60), false, -1.0f);
	}
	// Highlight key sockets (muzzle, blade tip, hands, feet)
	for (const TCHAR* SName : { TEXT("socket_emitter_muzzle"), TEXT("socket_blade_tip"), TEXT("socket_hand_l"), TEXT("socket_hand_r") })
	{
		if (SKM->DoesSocketExist(FName(SName)))
		{
			DrawDebugSphere(GetWorld(), SKM->GetSocketLocation(FName(SName)), 3.2f, 8, FColor(255, 80, 220), false, -1.0f, 0, 1.5f);
		}
	}
}

void AOperativeCharacter::HandleAnimMarker(const FOperativeMarkerEvent& Ev)
{
	LogTrace(FString::Printf(TEXT("[%.2fs] MARKER %s :: %s (t=%.2fs)"), Ev.WorldTime, *Ev.ClipId.ToString(), *Ev.MarkerName.ToString(), Ev.ClipTime));

	// Execute real showcase side effects on specific animation markers!
	if (Ev.MarkerName == FName("deploy_place_release"))
	{
		SpawnWorldBeacon();
	}
	else if (Ev.MarkerName == FName("blink_teleport") && bBlinkTeleportPending)
	{
		bBlinkTeleportPending = false;
		SetActorLocation(PendingBlinkDest, true);
		LogTrace(TEXT("EVENT blink_teleport executed -> capsule teleported 400 cm forward"));
	}
	else if (Ev.MarkerName == FName("muzzle_fire") || Ev.MarkerName == FName("muzzle_fire_1") ||
		Ev.MarkerName == FName("muzzle_fire_2") || Ev.MarkerName == FName("muzzle_fire_3"))
	{
		const FVector MuzzleW = GetMesh()->DoesSocketExist(FName("socket_emitter_muzzle"))
			? GetMesh()->GetSocketLocation(FName("socket_emitter_muzzle"))
			: (GetActorLocation() + GetActorForwardVector() * 55.0f + FVector(0, 0, 35));
		const FVector TargetW = GetAimTargetWorldPos();
		DrawDebugLine(GetWorld(), MuzzleW, TargetW, bIsTeamB ? FColor(255, 130, 30) : FColor(0, 235, 255), false, 0.20f, 0, 3.0f);
		DrawDebugSphere(GetWorld(), MuzzleW, 7.0f, 8, FColor::White, false, 0.14f);
	}
	else if (Ev.MarkerName == FName("melee_hit_start"))
	{
		const FVector TipW = GetMesh()->DoesSocketExist(FName("socket_blade_tip"))
			? GetMesh()->GetSocketLocation(FName("socket_blade_tip"))
			: (GetActorLocation() + GetActorForwardVector() * 80.0f);
		DrawDebugSphere(GetWorld(), TipW, 18.0f, 10, bIsTeamB ? FColor(255, 110, 20) : FColor(0, 224, 255), false, 0.25f, 0, 2.0f);
	}
}

void AOperativeCharacter::SpawnWorldBeacon()
{
	if (!BeaconPropMesh) return;
	// Clear oldest if > 4 beacons
	if (DeployedBeacons.Num() >= 4)
	{
		if (DeployedBeacons[0]) DeployedBeacons[0]->Destroy();
		DeployedBeacons.RemoveAt(0);
	}
	const FVector SpawnPos = GetActorLocation() + GetActorForwardVector() * 44.0f - GetActorRightVector() * 10.0f;
	FHitResult Hit;
	FVector GroundPos(SpawnPos.X, SpawnPos.Y, GetActorLocation().Z - 90.0f);
	if (GetWorld()->LineTraceSingleByChannel(Hit, SpawnPos + FVector(0,0,50), SpawnPos - FVector(0,0,160), ECC_Visibility))
	{
		GroundPos = Hit.ImpactPoint;
	}
	FActorSpawnParameters SP;
	SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	AActor* BeaconActor = GetWorld()->SpawnActor<AActor>(AActor::StaticClass(), GroundPos, GetActorRotation(), SP);
	if (BeaconActor)
	{
		UStaticMeshComponent* SMC = NewObject<UStaticMeshComponent>(BeaconActor);
		SMC->RegisterComponent();
		SMC->SetStaticMesh(BeaconPropMesh);
		SMC->SetWorldLocation(GroundPos);
		if (bIsTeamB && MatTeamB && SMC->GetNumMaterials() >= 7)
		{
			SMC->SetMaterial(6, MatTeamB);
		}
		BeaconActor->SetRootComponent(SMC);
		DeployedBeacons.Add(BeaconActor);
		LogTrace(FString::Printf(TEXT("PROP spawned world SM_Operative_Beacon at (%.0f, %.0f, %.0f)"), GroundPos.X, GroundPos.Y, GroundPos.Z));
	}
}

void AOperativeCharacter::SetCameraMode(EShowcaseCameraMode Mode)
{
	CameraMode = Mode;
	OrbitZoom = 1.0f;
	if (Mode == EShowcaseCameraMode::ThirdPersonClose) { OrbitYawDeg = 148.0f; OrbitPitchDeg = -12.0f; }
	else if (Mode == EShowcaseCameraMode::FullBodyInspect) { OrbitYawDeg = 180.0f; OrbitPitchDeg = -6.0f; }
	else if (Mode == EShowcaseCameraMode::TopDownGameplay) { OrbitYawDeg = -90.0f; OrbitPitchDeg = -52.0f; }
}

FString AOperativeCharacter::GetCameraModeName() const
{
	switch (CameraMode)
	{
	case EShowcaseCameraMode::ThirdPersonClose: return TEXT("1: Close 3rd-Person");
	case EShowcaseCameraMode::FullBodyInspect:  return TEXT("2: Full-Body Front/Side");
	case EShowcaseCameraMode::TopDownGameplay:  return TEXT("3: Top-Down 52deg (~120px)");
	case EShowcaseCameraMode::FacialCloseUp:    return TEXT("4: Facial Close-Up");
	default: return TEXT("Camera");
	}
}

void AOperativeCharacter::AddCameraOrbit(float YawDelta, float PitchDelta)
{
	OrbitYawDeg += YawDelta;
	OrbitPitchDeg = FMath::Clamp(OrbitPitchDeg + PitchDelta, -75.0f, 30.0f);
}

void AOperativeCharacter::AddCameraZoom(float WheelDelta)
{
	OrbitZoom = FMath::Clamp(OrbitZoom - WheelDelta * 0.12f, 0.45f, 2.2f);
}

void AOperativeCharacter::SetTeamVariant(bool bTeamB)
{
	bIsTeamB = bTeamB;
	if (RenderMode == EShowcaseRenderMode::Textured && GetMesh()->GetNumMaterials() >= 7)
	{
		if (UMaterialInterface* M = bIsTeamB ? MatTeamB : MatTeamA)
		{
			GetMesh()->SetMaterial(6, M);
		}
	}
	// Swap overhead non-color geometric emblem: Cone (Chevron) for Team A vs Cube (Hex/Block) for Team B!
	if (TeamIconMesh)
	{
		const TCHAR* ShapePath = bIsTeamB ? TEXT("/Engine/BasicShapes/Cube.Cube") : TEXT("/Engine/BasicShapes/Cone.Cone");
		if (UStaticMesh* SM = LoadObject<UStaticMesh>(nullptr, ShapePath))
		{
			TeamIconMesh->SetStaticMesh(SM);
		}
		if (UMaterialInterface* M = bIsTeamB ? MatTeamB : MatTeamA)
		{
			TeamIconMesh->SetMaterial(0, M);
		}
	}
}

void AOperativeCharacter::ToggleTeamOutline()
{
	bTeamOutlineEnabled = !bTeamOutlineEnabled;
}

void AOperativeCharacter::SetForcedLODMode(int32 Mode)
{
	ForcedLODMode = FMath::Clamp(Mode, -1, 2);
	// UE SetForcedLOD: 0 = Auto, 1 = LOD0, 2 = LOD1, 3 = LOD2
	GetMesh()->SetForcedLOD(ForcedLODMode < 0 ? 0 : (ForcedLODMode + 1));
}

int32 AOperativeCharacter::GetActiveLODIndex() const
{
	if (ForcedLODMode >= 0) return ForcedLODMode;
	return FMath::Clamp(GetMesh()->GetPredictedLODLevel(), 0, 2);
}

int32 AOperativeCharacter::GetActiveTriangleCount() const
{
	if (USkeletalMesh* SK = GetMesh()->GetSkeletalMeshAsset())
	{
		if (const FSkeletalMeshRenderData* RD = SK->GetResourceForRendering())
		{
			const int32 L = FMath::Clamp(GetActiveLODIndex(), 0, RD->LODRenderData.Num() - 1);
			return RD->LODRenderData[L].GetTotalFaces();
		}
	}
	return 0;
}

void AOperativeCharacter::SetRenderMode(EShowcaseRenderMode Mode)
{
	RenderMode = Mode;
	if (Mode == EShowcaseRenderMode::ClayNeutral && MatClay)
	{
		for (int32 i = 0; i < GetMesh()->GetNumMaterials(); ++i)
		{
			GetMesh()->SetMaterial(i, MatClay);
		}
	}
	else
	{
		for (int32 i = 0; i < OriginalMaterials.Num(); ++i)
		{
			if (OriginalMaterials[i]) GetMesh()->SetMaterial(i, OriginalMaterials[i]);
		}
		SetTeamVariant(bIsTeamB);
	}
}

// =============================================================================
// Gameplay / Showcase Action Triggers
// =============================================================================

void AOperativeCharacter::OnJumpPressed()
{
	if (bIsRooted || bIsStasis) return;
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		if (UOperativeAnimInstance::GetStatePriority(A->GetState()) < 3)
		{
			Jump();
			A->TriggerFullBodyState(EOperativeAnimState::JumpStart, FName("jump_start"), false, 0.08f, 2);
			LogTrace(TEXT("STATE -> jump_start"));
		}
	}
}

void AOperativeCharacter::TriggerMeleeCombo()
{
	if (bIsDisarmed || bIsStasis) { LogTrace(TEXT("BLOCKED melee (Disarmed/Stasis)")); return; }
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		const double Now = GetWorld()->GetTimeSeconds();
		if (Now - LastMeleeTime > 1.35) MeleeComboIndex = 0;
		LastMeleeTime = Now;
		static const FName Clips[3] = { FName("melee_1"), FName("melee_2"), FName("melee_3") };
		const FName Clip = Clips[MeleeComboIndex % 3];
		MeleeComboIndex = (MeleeComboIndex + 1) % 3;
		if (A->TriggerFullBodyState(EOperativeAnimState::Melee, Clip, false, 0.10f, 2))
		{
			LogTrace(FString::Printf(TEXT("STATE -> %s"), *Clip.ToString()));
		}
	}
}

void AOperativeCharacter::TriggerRangedFire()
{
	if (bIsDisarmed || bIsStasis) { LogTrace(TEXT("BLOCKED ranged_fire (Disarmed/Stasis)")); return; }
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		A->TriggerUpperBodyAction(FName("ranged_fire"));
		LogTrace(TEXT("UPPER -> ranged_fire (moving layered)"));
	}
}

void AOperativeCharacter::TriggerRangedBurst()
{
	if (bIsDisarmed || bIsStasis) { LogTrace(TEXT("BLOCKED ranged_burst (Disarmed/Stasis)")); return; }
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		A->TriggerUpperBodyAction(FName("ranged_burst"));
		LogTrace(TEXT("UPPER -> ranged_burst (3 muzzle markers)"));
	}
}

void AOperativeCharacter::TriggerReload()
{
	if (bIsStasis) return;
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		A->TriggerUpperBodyAction(FName("reload"));
		LogTrace(TEXT("UPPER -> reload (physical cell handoff)"));
	}
}

void AOperativeCharacter::TriggerCast(int32 Kind)
{
	if (bIsSilenced || bIsStasis) { LogTrace(TEXT("BLOCKED cast (Silenced/Stasis)")); return; }
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		if (Kind == 0) { A->TriggerUpperBodyAction(FName("cast_directional")); LogTrace(TEXT("UPPER -> cast_directional")); }
		else if (Kind == 1) { A->TriggerFullBodyState(EOperativeAnimState::CastGround, FName("cast_ground"), false, 0.12f, 2); LogTrace(TEXT("STATE -> cast_ground")); }
		else { A->TriggerUpperBodyAction(FName("cast_self")); LogTrace(TEXT("UPPER -> cast_self")); }
	}
}

void AOperativeCharacter::TriggerChannelToggle(bool bInterrupt)
{
	if (bIsSilenced || bIsStasis) return;
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		if (A->GetState() == EOperativeAnimState::ChannelStart || A->GetState() == EOperativeAnimState::ChannelLoop)
		{
			if (bInterrupt)
			{
				A->TriggerFullBodyState(EOperativeAnimState::ChannelInterrupt, FName("channel_interrupt"), false, 0.08f, 3);
				LogTrace(TEXT("STATE -> channel_interrupt (midway)"));
			}
			else
			{
				A->TriggerFullBodyState(EOperativeAnimState::ChannelEnd, FName("channel_end"), false, 0.10f, 3);
				LogTrace(TEXT("STATE -> channel_end"));
			}
		}
		else
		{
			A->TriggerFullBodyState(EOperativeAnimState::ChannelStart, FName("channel_start"), false, 0.12f, 2);
			LogTrace(TEXT("STATE -> channel_start -> channel_loop"));
		}
	}
}

void AOperativeCharacter::TriggerChargeToggle(bool bCancel)
{
	if (bIsSilenced || bIsStasis) return;
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		if (A->GetState() == EOperativeAnimState::ChargeStart || A->GetState() == EOperativeAnimState::ChargeHold)
		{
			if (bCancel)
			{
				A->TriggerFullBodyState(EOperativeAnimState::ChargeCancel, FName("charge_cancel"), false, 0.10f, 3);
				LogTrace(TEXT("STATE -> charge_cancel"));
			}
			else
			{
				A->TriggerFullBodyState(EOperativeAnimState::ChargeRelease, FName("charge_release"), false, 0.08f, 3);
				LogTrace(TEXT("STATE -> charge_release"));
			}
		}
		else
		{
			A->TriggerFullBodyState(EOperativeAnimState::ChargeStart, FName("charge_start"), false, 0.12f, 2);
			LogTrace(TEXT("STATE -> charge_start -> charge_hold"));
		}
	}
}

void AOperativeCharacter::TriggerDeployBeacon()
{
	if (bIsSilenced || bIsStasis) return;
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		if (A->TriggerFullBodyState(EOperativeAnimState::Deploy, FName("deploy"), false, 0.12f, 2))
		{
			LogTrace(TEXT("STATE -> deploy (beacon placement)"));
		}
	}
}

void AOperativeCharacter::TriggerUplinkToggle(bool bCancel)
{
	if (bIsSilenced || bIsStasis) return;
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		if (A->GetState() == EOperativeAnimState::UplinkStart || A->GetState() == EOperativeAnimState::UplinkLoop)
		{
			if (bCancel)
			{
				A->TriggerFullBodyState(EOperativeAnimState::UplinkCancel, FName("uplink_cancel"), false, 0.10f, 3);
				LogTrace(TEXT("STATE -> uplink_cancel"));
			}
			else
			{
				A->TriggerFullBodyState(EOperativeAnimState::UplinkEnd, FName("uplink_end"), false, 0.10f, 3);
				LogTrace(TEXT("STATE -> uplink_end"));
			}
		}
		else
		{
			A->TriggerFullBodyState(EOperativeAnimState::UplinkStart, FName("uplink_start"), false, 0.12f, 2);
			LogTrace(TEXT("STATE -> uplink_start -> uplink_loop"));
		}
	}
}

void AOperativeCharacter::TriggerDash()
{
	if (bIsRooted || bIsStasis) return;
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		FName DashClip = FName("dash_f");
		if (MoveFwdInput < -0.5f) DashClip = FName("dash_b");
		else if (MoveRightInput < -0.5f) DashClip = FName("dash_l");
		else if (MoveRightInput > 0.5f) DashClip = FName("dash_r");
		if (A->TriggerFullBodyState(EOperativeAnimState::Dash, DashClip, false, 0.06f, 3))
		{
			LogTrace(FString::Printf(TEXT("STATE -> %s (200 cm root motion)"), *DashClip.ToString()));
		}
	}
}

void AOperativeCharacter::TriggerBlink()
{
	if (bIsRooted || bIsStasis) return;
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		PendingBlinkDest = GetActorLocation() + GetActorForwardVector() * 380.0f;
		bBlinkTeleportPending = true;
		if (A->TriggerFullBodyState(EOperativeAnimState::BlinkOut, FName("blink_out"), false, 0.08f, 3))
		{
			LogTrace(TEXT("STATE -> blink_out (event teleport) -> blink_in"));
		}
	}
}

void AOperativeCharacter::TriggerHit(FName HitId)
{
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		A->TriggerAdditiveHit(HitId);
		LogTrace(FString::Printf(TEXT("ADDITIVE -> %s"), *HitId.ToString()));
	}
}

void AOperativeCharacter::TriggerStunToggle()
{
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		if (A->GetState() == EOperativeAnimState::StunStart || A->GetState() == EOperativeAnimState::StunLoop)
		{
			A->TriggerFullBodyState(EOperativeAnimState::StunEnd, FName("stun_end"), false, 0.10f, 4);
			LogTrace(TEXT("STATE -> stun_end"));
		}
		else
		{
			A->TriggerFullBodyState(EOperativeAnimState::StunStart, FName("stun_start"), false, 0.10f, 4);
			LogTrace(TEXT("STATE -> stun_start -> stun_loop"));
		}
	}
}

void AOperativeCharacter::TriggerSleepToggle()
{
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		if (A->GetState() == EOperativeAnimState::SleepStart || A->GetState() == EOperativeAnimState::SleepLoop)
		{
			A->TriggerFullBodyState(EOperativeAnimState::SleepEnd, FName("sleep_end"), false, 0.12f, 4);
			LogTrace(TEXT("STATE -> sleep_end"));
		}
		else
		{
			A->TriggerFullBodyState(EOperativeAnimState::SleepStart, FName("sleep_start"), false, 0.12f, 4);
			LogTrace(TEXT("STATE -> sleep_start -> sleep_loop"));
		}
	}
}

void AOperativeCharacter::TriggerKnockback()
{
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		if (A->TriggerFullBodyState(EOperativeAnimState::Knockback, FName("knockback"), false, 0.08f, 4))
		{
			LaunchCharacter(-GetActorForwardVector() * 480.0f + FVector(0, 0, 120.0f), true, false);
			LogTrace(TEXT("STATE -> knockback"));
		}
	}
}

void AOperativeCharacter::TriggerKnockup()
{
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		if (A->TriggerFullBodyState(EOperativeAnimState::KnockupStart, FName("knockup_start"), false, 0.08f, 4))
		{
			LaunchCharacter(FVector(0, 0, 560.0f), false, true);
			LogTrace(TEXT("STATE -> knockup_start -> knockup_air"));
		}
	}
}

void AOperativeCharacter::TriggerKnockdown(bool bFront)
{
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		A->TriggerFullBodyState(
			bFront ? EOperativeAnimState::KnockdownFront : EOperativeAnimState::KnockdownBack,
			bFront ? FName("knockdown_front") : FName("knockdown_back"),
			false, 0.10f, 4);
		LogTrace(bFront ? TEXT("STATE -> knockdown_front -> prone_front") : TEXT("STATE -> knockdown_back -> prone_back"));
	}
}

void AOperativeCharacter::TriggerGetup()
{
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		// Automatically chooses matching front or back getup from current prone orientation!
		const bool bFront = (A->GetState() == EOperativeAnimState::ProneFront || A->GetState() == EOperativeAnimState::KnockdownFront);
		A->TriggerFullBodyState(
			bFront ? EOperativeAnimState::GetupFront : EOperativeAnimState::GetupBack,
			bFront ? FName("getup_front") : FName("getup_back"),
			false, 0.12f, 4);
		LogTrace(bFront ? TEXT("STATE -> getup_front") : TEXT("STATE -> getup_back"));
	}
}

void AOperativeCharacter::TriggerDeath(bool bFront)
{
	if (SpeechAudio && SpeechAudio->IsPlaying()) SpeechAudio->Stop();
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		A->TriggerDeath(bFront);
		LogTrace(bFront ? TEXT("STATE -> death_front -> dead_front (PRIORITY OVERRIDE)") : TEXT("STATE -> death_back -> dead_back (PRIORITY OVERRIDE)"));
	}
}

void AOperativeCharacter::TriggerRespawn()
{
	bIsRooted = bIsSilenced = bIsDisarmed = bIsStasis = false;
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		A->TriggerRespawn();
		LogTrace(TEXT("STATE -> respawn -> idle_combat"));
	}
}

void AOperativeCharacter::TriggerSocial(FName ClipId)
{
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		if (A->TriggerFullBodyState(EOperativeAnimState::Social, ClipId, false, 0.15f, 1))
		{
			LogTrace(FString::Printf(TEXT("STATE -> social %s"), *ClipId.ToString()));
		}
	}
}

void AOperativeCharacter::TriggerDialogueSpeech()
{
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		A->ClearFacialOverrides();
		if (A->TriggerFullBodyState(EOperativeAnimState::Dialogue, FName("dialogue"), false, 0.15f, 2))
		{
			if (SpeechAudio && DialogueSound)
			{
				SpeechAudio->SetSound(DialogueSound);
				SpeechAudio->Play(0.0f);
			}
			LogTrace(TEXT("STATE -> dialogue (16.41s synchronized speech performance + WAV audio)"));
		}
	}
}

void AOperativeCharacter::TriggerTurnOrPivot(FName ClipId)
{
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		A->TriggerFullBodyState(EOperativeAnimState::Social, ClipId, false, 0.10f, 2);
		LogTrace(FString::Printf(TEXT("STATE -> %s"), *ClipId.ToString()));
	}
}

void AOperativeCharacter::ToggleStasis()
{
	bIsStasis = !bIsStasis;
	if (UOperativeAnimInstance* A = GetOperativeAnim()) A->SetStasis(bIsStasis);
	LogTrace(bIsStasis ? TEXT("STATUS -> STASIS ON (pose held)") : TEXT("STATUS -> STASIS OFF"));
}

void AOperativeCharacter::ToggleWounded()
{
	bWoundedMode = !bWoundedMode;
	if (UOperativeAnimInstance* A = GetOperativeAnim()) A->SetWoundedIdle(bWoundedMode);
}

void AOperativeCharacter::SetManualAim(float YawDeg, float PitchDeg)
{
	bTrackAimTarget = false;
	CurrentAimYaw = FMath::Clamp(YawDeg, -60.0f, 60.0f);
	CurrentAimPitch = FMath::Clamp(PitchDeg, -35.0f, 35.0f);
}

void AOperativeCharacter::ResetCharacterAll()
{
	bAutoShowcaseActive = false;
	bIsRooted = bIsSilenced = bIsDisarmed = bIsStasis = bWoundedMode = bWalkMode = false;
	MoveFwdInput = MoveRightInput = 0.0f;
	bSprintHeld = false;
	if (SpeechAudio && SpeechAudio->IsPlaying()) SpeechAudio->Stop();
	SetActorLocationAndRotation(FVector(0.0f, 0.0f, 92.0f), FRotator::ZeroRotator);
	GetCharacterMovement()->StopMovementImmediately();
	for (AActor* B : DeployedBeacons) { if (B) B->Destroy(); }
	DeployedBeacons.Empty();
	if (UOperativeAnimInstance* A = GetOperativeAnim())
	{
		A->SetPlaybackRate(1.0f);
		A->ResetToIdle();
	}
	SetTrackTargetEnabled(true);
	CurrentAimYaw = CurrentAimPitch = 0.0f;
	LogTrace(TEXT("RESET -> Neutral spawn & idle_combat"));
}

FVector AOperativeCharacter::GetAimTargetWorldPos() const
{
	if (AShowcaseGameMode* GM = Cast<AShowcaseGameMode>(GetWorld()->GetAuthGameMode()))
	{
		return GM->GetMovableAimTargetLocation();
	}
	return GetActorLocation() + GetActorForwardVector() * 350.0f + FVector(0, 0, 45.0f);
}

void AOperativeCharacter::MoveAimTarget(const FVector& Delta)
{
	if (AShowcaseGameMode* GM = Cast<AShowcaseGameMode>(GetWorld()->GetAuthGameMode()))
	{
		GM->MoveAimTargetBy(Delta);
	}
}

void AOperativeCharacter::SetCrowdModeTen(bool bTen)
{
	bCrowdTenActive = bTen;
	for (AOperativeCharacter* P : CrowdOperatives)
	{
		if (P) P->Destroy();
	}
	CrowdOperatives.Empty();

	if (bTen)
	{
		// Spawn 9 additional animated Operatives in a clean 2-row semi-circle gallery behind/around main Operative (= 10 total!)
		// Using SpawnActorDeferred so bIsCrowdPuppet=true BEFORE BeginPlay() (preventing AutoShowcase from firing on puppets!).
		static const FVector Offsets[9] = {
			FVector(-120.0f, -155.0f, 0.0f),
			FVector(-120.0f,  155.0f, 0.0f),
			FVector(-210.0f, -260.0f, 0.0f),
			FVector(-210.0f,  -85.0f, 0.0f),
			FVector(-210.0f,   85.0f, 0.0f),
			FVector(-210.0f,  260.0f, 0.0f),
			FVector(-320.0f, -180.0f, 0.0f),
			FVector(-320.0f,    0.0f, 0.0f),
			FVector(-320.0f,  180.0f, 0.0f)
		};
		for (int32 i = 0; i < 9; ++i)
		{
			const FVector Pos = FVector(Offsets[i].X, Offsets[i].Y, 92.0f);
			const FRotator Rot(0.0f, 0.0f, 0.0f); // Facing forward (+X) cleanly toward inspection camera!
			const FTransform SpawnTM(Rot, Pos);
			if (AOperativeCharacter* Puppet = GetWorld()->SpawnActorDeferred<AOperativeCharacter>(
				AOperativeCharacter::StaticClass(), SpawnTM, this, nullptr, ESpawnActorCollisionHandlingMethod::AlwaysSpawn))
			{
				Puppet->bIsCrowdPuppet = true;
				UGameplayStatics::FinishSpawningActor(Puppet, SpawnTM);
				Puppet->ConfigureAsCrowdPuppet(i);
				CrowdOperatives.Add(Puppet);
			}
		}
		LogTrace(TEXT("INSTANCES -> 10 Simultaneous Animated Operatives active"));
	}
	else
	{
		LogTrace(TEXT("INSTANCES -> 1 Operative active"));
	}
}

void AOperativeCharacter::LogTrace(const FString& Line)
{
	UE_LOG(LogTemp, Log, TEXT("MORPHRIG_TRACE: %s"), *Line);
	TraceLog.Add(Line);
	if (TraceLog.Num() > 200) TraceLog.RemoveAt(0);
}

// =============================================================================
// Deterministic Automated Showcase & 1-vs-10 Real-Time Benchmark Sequence
// =============================================================================

void AOperativeCharacter::StartDeterministicShowcase(bool bExitOnComplete, bool bCaptureShots)
{
	ResetCharacterAll();
	bAutoShowcaseActive = true;
	bAutoExitOnComplete = bExitOnComplete;
	bAutoCaptureScreenshots = bCaptureShots;
	AutoStepIndex = 0;
	AutoStepTimer = 0.0f;
	BenchSamples1OpMs.Empty();
	BenchSamples10OpMs.Empty();
	bCollectingBench1 = false;
	bCollectingBench10 = false;
	LogTrace(TEXT("=== DETERMINISTIC SHOWCASE SEQUENCE START ==="));
}

void AOperativeCharacter::TickDeterministicShowcase(float DeltaSeconds)
{
	AutoStepTimer += DeltaSeconds;
	UOperativeAnimInstance* A = GetOperativeAnim();
	if (!A) return;

	auto CaptureShot = [&](const TCHAR* Name)
	{
		if (bAutoCaptureScreenshots)
		{
			const FString ShotPath = FPaths::ProjectSavedDir() / TEXT("Screenshots") / FString::Printf(TEXT("%s.png"), Name);
			FScreenshotRequest::RequestScreenshot(ShotPath, false, false);
		}
	};

	struct FStepDef
	{
		float Duration;
		const TCHAR* Label;
	};
	static const FStepDef Steps[] = {
		{ 2.0f, TEXT("00: Vulkan Pipeline & Shader Warmup") },
		{ 2.5f, TEXT("01: Warmed-Up 1-Op Idle Benchmark (Team A Cyan)") },
		{ 1.8f, TEXT("02: Moving 8-Dir Run + Aim + Ranged Burst") },
		{ 1.4f, TEXT("03: Forward Sprint + Additive Hit_L While Moving") },
		{ 1.2f, TEXT("04: Root-Motion Dash Forward (200 cm Capsule Move)") },
		{ 1.6f, TEXT("05: Melee Combo (1->2->3) + Blade Markers") },
		{ 2.0f, TEXT("06: Physical Reload (Power Cell Handoff)") },
		{ 1.8f, TEXT("07: Deploy Recon Beacon (Prop World Contact)") },
		{ 1.6f, TEXT("08: Channel Start -> Loop -> Midway Interrupt") },
		{ 1.6f, TEXT("09: Charge Hold -> Arbitrary Release + Slow 0.65x") },
		{ 1.6f, TEXT("10: Knockdown Back -> Prone -> Matching Getup Back") },
		{ 3.3f, TEXT("11: Cast Interrupted by Death Front -> Dead -> Respawn") },
		{ 2.8f, TEXT("12: Facial Close-Up + Synchronized Speech Sample") },
		{ 1.4f, TEXT("13: Team B (Amber/Hex) + Top-Down 52deg Gameplay View") },
		{ 3.0f, TEXT("14: 10 Simultaneous Operatives Benchmark (1920x1080)") }
	};
	constexpr int32 NumSteps = UE_ARRAY_COUNT(Steps);

	if (AutoStepIndex >= NumSteps)
	{
		bCollectingBench1 = false;
		bCollectingBench10 = false;
		SetCrowdModeTen(false);
		bAutoShowcaseActive = false;
		AutoShowcaseLabel = TEXT("Showcase Complete");
		WriteShowcaseReports();
		if (bAutoExitOnComplete)
		{
			UKismetSystemLibrary::QuitGame(GetWorld(), nullptr, EQuitPreference::Quit, true);
		}
		return;
	}

	const bool bStepJustStarted = (AutoStepTimer <= DeltaSeconds + 1e-4f);
	AutoShowcaseLabel = Steps[AutoStepIndex].Label;

	if (bStepJustStarted)
	{
		LogTrace(FString::Printf(TEXT("STEP %s"), Steps[AutoStepIndex].Label));
		MoveFwdInput = MoveRightInput = 0.0f;
		bSprintHeld = false;
		A->SetPlaybackRate(1.0f);
		bCollectingBench1 = false;
		bCollectingBench10 = false;

		switch (AutoStepIndex)
		{
		case 0:
			SetCameraMode(EShowcaseCameraMode::ThirdPersonClose);
			SetTeamVariant(false);
			break;
		case 1:
			SetCameraMode(EShowcaseCameraMode::ThirdPersonClose);
			SetTeamVariant(false);
			bCollectingBench1 = true;
			break;
		case 2:
			MoveFwdInput = 0.7f; MoveRightInput = -0.7f; // Forward-left run!
			SetManualAim(35.0f, 12.0f);
			TriggerRangedBurst();
			break;
		case 3:
			MoveFwdInput = 1.0f; bSprintHeld = true;
			break;
		case 4:
			MoveFwdInput = 1.0f;
			TriggerDash();
			break;
		case 5:
			SetActorLocation(FVector(0.0f, 0.0f, 92.0f));
			TriggerMeleeCombo();
			break;
		case 6:
			TriggerReload();
			break;
		case 7:
			TriggerDeployBeacon();
			break;
		case 8:
			TriggerChannelToggle(false);
			break;
		case 9:
			A->SetPlaybackRate(0.65f);
			TriggerChargeToggle(false);
			break;
		case 10:
			TriggerKnockdown(false);
			break;
		case 11:
			TriggerCast(1); // Start ground cast -> immediately overridden by Death!
			break;
		case 12:
			SetCameraMode(EShowcaseCameraMode::FacialCloseUp);
			TriggerDialogueSpeech();
			break;
		case 13:
			if (SpeechAudio && SpeechAudio->IsPlaying()) SpeechAudio->Stop();
			SetTeamVariant(true);
			SetCameraMode(EShowcaseCameraMode::TopDownGameplay);
			A->ResetToIdle();
			break;
		case 14:
			SetCameraMode(EShowcaseCameraMode::FullBodyInspect);
			OrbitZoom = 2.05f;
			OrbitPitchDeg = -14.0f;
			SetCrowdModeTen(true);
			bCollectingBench10 = true;
			break;
		}
	}

	// Mid-step scripted triggers (interruptions, combo chains, hits while moving, screenshots!)
	if (AutoStepIndex == 1 && AutoStepTimer > 1.2f && AutoStepTimer - DeltaSeconds <= 1.2f) CaptureShot(TEXT("ue_01_close_teama"));
	if (AutoStepIndex == 3 && AutoStepTimer > 0.45f && AutoStepTimer - DeltaSeconds <= 0.45f) TriggerHit(FName("hit_l"));
	if (AutoStepIndex == 5 && AutoStepTimer > 0.50f && AutoStepTimer - DeltaSeconds <= 0.50f) TriggerMeleeCombo();
	if (AutoStepIndex == 6 && AutoStepTimer > 0.65f && AutoStepTimer - DeltaSeconds <= 0.65f) CaptureShot(TEXT("ue_02_reload_cell"));
	if (AutoStepIndex == 8 && AutoStepTimer > 0.85f && AutoStepTimer - DeltaSeconds <= 0.85f) TriggerChannelToggle(true); // Interrupt midway!
	if (AutoStepIndex == 9 && AutoStepTimer > 0.85f && AutoStepTimer - DeltaSeconds <= 0.85f) TriggerChargeToggle(false); // Release!
	if (AutoStepIndex == 10 && AutoStepTimer > 1.05f && AutoStepTimer - DeltaSeconds <= 1.05f) TriggerGetup();
	if (AutoStepIndex == 11 && AutoStepTimer > 0.35f && AutoStepTimer - DeltaSeconds <= 0.35f) TriggerDeath(true); // Death overrides cast!
	if (AutoStepIndex == 11 && AutoStepTimer > 1.15f && AutoStepTimer - DeltaSeconds <= 1.15f) TriggerRespawn();
	if (AutoStepIndex == 12 && AutoStepTimer > 1.65f && AutoStepTimer - DeltaSeconds <= 1.65f) CaptureShot(TEXT("ue_03_face_dialogue"));
	if (AutoStepIndex == 13 && AutoStepTimer > 0.70f && AutoStepTimer - DeltaSeconds <= 0.70f) CaptureShot(TEXT("ue_04_topdown_teamb"));
	if (AutoStepIndex == 14 && AutoStepTimer > 1.50f && AutoStepTimer - DeltaSeconds <= 1.50f) CaptureShot(TEXT("ue_05_crowd_10ops"));

	if (AutoStepTimer >= Steps[AutoStepIndex].Duration)
	{
		AutoStepIndex++;
		AutoStepTimer = 0.0f;
	}
}

void AOperativeCharacter::WriteShowcaseReports()
{
	auto Summarize = [](TArray<float> Samples) -> FString
	{
		if (Samples.Num() == 0) return TEXT("{\"samples\":0}");
		// Discard initial 10 frames for warmed-up measurement!
		if (Samples.Num() > 15) Samples.RemoveAt(0, 10);
		Samples.Sort();
		double Sum = 0.0;
		for (float V : Samples) Sum += V;
		const double AvgMs = Sum / Samples.Num();
		const float P95Ms = Samples[FMath::Clamp((int32)(Samples.Num() * 0.95f), 0, Samples.Num() - 1)];
		const float P99Ms = Samples[FMath::Clamp((int32)(Samples.Num() * 0.99f), 0, Samples.Num() - 1)];
		return FString::Printf(
			TEXT("{\"samples\":%d,\"avg_ms\":%.3f,\"avg_fps\":%.2f,\"p95_ms\":%.3f,\"p99_ms\":%.3f,\"min_ms\":%.3f,\"max_ms\":%.3f}"),
			Samples.Num(), AvgMs, 1000.0 / FMath::Max(0.01, AvgMs), P95Ms, P99Ms, Samples[0], Samples.Last());
	};

	const FString LogDir = FPaths::ProjectSavedDir() / TEXT("Logs");
	IFileManager::Get().MakeDirectory(*LogDir, true);

	// 1) State & Event Trace Log
	FFileHelper::SaveStringArrayToFile(TraceLog, *(LogDir / TEXT("showcase_trace.log")));

	// 2) Warmed-up Frame-Time Benchmark JSON
	const FString BenchJson = FString::Printf(
		TEXT("{\n  \"resolution\": \"1920x1080\",\n  \"rhi\": \"Vulkan SM6\",\n  \"generated_frames\": false,\n  \"one_operative\": %s,\n  \"ten_operatives\": %s\n}\n"),
		*Summarize(BenchSamples1OpMs),
		*Summarize(BenchSamples10OpMs));
	FFileHelper::SaveStringToFile(BenchJson, *(LogDir / TEXT("benchmark_frametimes.json")));
	LogTrace(TEXT("=== SHOWCASE COMPLETE — Reports written to Saved/Logs/ ==="));
}
