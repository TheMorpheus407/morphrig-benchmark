#line 2 "MorphCharacter.cpp" // __FILE__ without the build machine's directories
#include "MorphCharacter.h"

#include "MorphRig.h"
#include "MorphClipLibrary.h"
#include "MorphFx.h"
#include "MorphTargetActor.h"

#include "Animation/AnimSequence.h"
#include "Components/AudioComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/TextRenderComponent.h"
#include "Engine/SkeletalMesh.h"
#include "EngineUtils.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Sound/SoundWave.h"

// ---------------------------------------------------------------- playback
void FMorphPlayback::Start(const FMorphClip* InClip, float InRate, uint32 InSerial)
{
	Clip = InClip;
	Time = 0.f;
	Rate = InRate;
	bStarted = false;
	bFinished = false;
	Serial = InSerial;
}

void FMorphPlayback::Advance(float Dt, TArray<FName>& OutEvents)
{
	if (!Clip)
	{
		return;
	}
	const float Duration = FMath::Max(Clip->Duration, 1.f / 30.f);
	float Previous = bStarted ? Time : -1.f;
	bStarted = true;
	float Next = Time + Dt * Rate;
	const auto Fire = [this, &OutEvents](float After, float UpTo)
	{
		for (const FMorphEvent& Event : Clip->Events)
		{
			if (Event.Time > After && Event.Time <= UpTo)
			{
				OutEvents.Add(Event.Name);
			}
		}
	};
	if (Clip->bLoop)
	{
		while (Next >= Duration)
		{
			Fire(Previous, Duration - 1e-4f);
			Next -= Duration;
			Previous = -1.f;
		}
	}
	else if (Next >= Duration)
	{
		Next = Duration;
		bFinished = true;
	}
	Fire(Previous, Next);
	Time = Next;
}

FMorphSample FMorphPlayback::Sample(float Weight) const
{
	FMorphSample S;
	if (Clip)
	{
		S.Sequence = Clip->Sequence;
		S.Time = Time;
		S.Weight = Weight;
		S.bLoop = Clip->bLoop;
	}
	return S;
}

namespace
{
	const TCHAR* DirSuffix[8] = { TEXT("f"), TEXT("fl"), TEXT("l"), TEXT("bl"), TEXT("b"), TEXT("br"), TEXT("r"), TEXT("fr") };

	UStaticMesh* BasicShape(const TCHAR* Name)
	{
		return LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Engine/BasicShapes/%s.%s"), Name, Name));
	}

	bool InSpan(const TArray<FMorphSpan>& Spans, float Time)
	{
		for (const FMorphSpan& Span : Spans)
		{
			if (Time >= Span.Start && Time <= Span.End)
			{
				return true;
			}
		}
		return false;
	}

	FVector TravelAt(const FMorphClip& Clip, float Time)
	{
		if (Clip.Travel.Num() == 0)
		{
			return FVector::ZeroVector;
		}
		const float Frame = FMath::Clamp(Time * 30.f, 0.f, float(Clip.Travel.Num() - 1));
		const int32 A = FMath::FloorToInt(Frame);
		const int32 B = FMath::Min(A + 1, Clip.Travel.Num() - 1);
		return FMath::Lerp(Clip.Travel[A], Clip.Travel[B], double(Frame - A));
	}
}

// ---------------------------------------------------------------- setup
AMorphCharacter::AMorphCharacter()
{
	PrimaryActorTick.bCanEverTick = true;
	GetCapsuleComponent()->InitCapsuleSize(30.f, 92.f);

	USkeletalMeshComponent* Body = GetMesh();
	Body->SetRelativeLocationAndRotation(FVector(0.f, 0.f, -92.f), FRotator(0.f, -90.f, 0.f));
	Body->SetAnimInstanceClass(UMorphAnimInstance::StaticClass());
	Body->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
	Body->bEnableUpdateRateOptimizations = false;
	Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	OutlineMesh = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Outline"));
	OutlineMesh->SetupAttachment(Body);
	OutlineMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	OutlineMesh->SetCastShadow(false);
	OutlineMesh->SetVisibility(false);

	StatusText = CreateDefaultSubobject<UTextRenderComponent>(TEXT("Status"));
	StatusText->SetupAttachment(RootComponent);
	StatusText->SetRelativeLocation(FVector(0.f, 0.f, 120.f));
	StatusText->SetHorizontalAlignment(EHTA_Center);
	StatusText->SetWorldSize(16.f);
	StatusText->SetTextRenderColor(FColor(255, 210, 90));
	StatusText->SetText(FText::GetEmpty());

	const auto MakeProp = [this](const TCHAR* Name)
	{
		UStaticMeshComponent* Component = CreateDefaultSubobject<UStaticMeshComponent>(Name);
		Component->SetupAttachment(RootComponent);
		Component->SetUsingAbsoluteLocation(true);
		Component->SetUsingAbsoluteRotation(true);
		Component->SetUsingAbsoluteScale(true);
		Component->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Component->SetVisibility(false);
		return Component;
	};
	WorldBeacon = MakeProp(TEXT("Beacon"));
	Beam = MakeProp(TEXT("Beam"));
	Beam->SetCastShadow(false);
	Orb = MakeProp(TEXT("Orb"));
	Orb->SetCastShadow(false);

	Voice = CreateDefaultSubobject<UAudioComponent>(TEXT("Voice"));
	Voice->SetupAttachment(RootComponent);
	Voice->bAutoActivate = false;
	Voice->bAllowSpatialization = false;

	UCharacterMovementComponent* Move = GetCharacterMovement();
	Move->MaxWalkSpeed = 400.f;
	Move->MaxAcceleration = 1400.f;
	Move->BrakingDecelerationWalking = 1400.f;
	Move->GroundFriction = 8.f;
	Move->JumpZVelocity = 520.f;
	Move->AirControl = 0.35f;
	Move->MaxStepHeight = 25.f;
	Move->SetWalkableFloorAngle(35.f);
	Move->bOrientRotationToMovement = false;
	Move->bRunPhysicsWithNoController = true;
	bUseControllerRotationYaw = false;
}

void AMorphCharacter::BeginPlay()
{
	Super::BeginPlay();
	Library = LoadObject<UMorphClipLibrary>(nullptr, TEXT("/Game/MorphRig/Data/DA_Clips.DA_Clips"));
	USkeletalMesh* Asset = LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/MorphRig/Character/SK_Operative.SK_Operative"));
	if (!Library || !Asset)
	{
		UE_LOG(LogMorph, Error, TEXT("Missing clip library or skeletal mesh. Run tools/ue_import.py first."));
		return;
	}
	GetMesh()->SetSkeletalMeshAsset(Asset);
	GetMesh()->SetAnimInstanceClass(UMorphAnimInstance::StaticClass());
	GetMesh()->AddTickPrerequisiteActor(this);
	OutlineMesh->SetSkeletalMeshAsset(Asset);
	OutlineMesh->SetLeaderPoseComponent(GetMesh());

	UMaterialInterface* OutlineBase = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/MorphRig/Materials/M_Outline.M_Outline"));
	OutlineMID = OutlineBase ? UMaterialInstanceDynamic::Create(OutlineBase, this) : nullptr;
	const TArray<FName> Slots = GetMesh()->GetMaterialSlotNames();
	for (int32 i = 0; i < GetMesh()->GetNumMaterials(); ++i)
	{
		BaseMaterials.Add(GetMesh()->GetMaterial(i));
		if (Slots.IsValidIndex(i) && Slots[i] == TEXT("M_Accent") && GetMesh()->GetMaterial(i))
		{
			AccentMID = UMaterialInstanceDynamic::Create(GetMesh()->GetMaterial(i), this);
			BaseMaterials[i] = AccentMID;
			GetMesh()->SetMaterial(i, AccentMID);
		}
		if (OutlineMID)
		{
			OutlineMesh->SetMaterial(i, OutlineMID);
		}
	}
	for (const TCHAR* Name : { TEXT("M_Clay"), TEXT("M_Normals"), TEXT("M_Wireframe") })
	{
		ViewMaterials.Add(LoadObject<UMaterialInterface>(nullptr, *FString::Printf(TEXT("/Game/MorphRig/Materials/%s.%s"), Name, Name)));
	}

	if (UStaticMesh* BeaconMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/MorphRig/Props/SM_Beacon.SM_Beacon")))
	{
		WorldBeacon->SetStaticMesh(BeaconMesh);
		const int32 Accent = WorldBeacon->GetMaterialIndex(TEXT("M_Accent"));
		if (Accent != INDEX_NONE && AccentMID)
		{
			WorldBeacon->SetMaterial(Accent, AccentMID);
		}
	}
	UMaterialInterface* Fx = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/MorphRig/Materials/M_FX.M_FX"));
	Beam->SetStaticMesh(BasicShape(TEXT("Cylinder")));
	Orb->SetStaticMesh(BasicShape(TEXT("Sphere")));
	if (Fx)
	{
		BeamMID = UMaterialInstanceDynamic::Create(Fx, this);
		OrbMID = UMaterialInstanceDynamic::Create(Fx, this);
		Beam->SetMaterial(0, BeamMID);
		Orb->SetMaterial(0, OrbMID);
	}
	if (USoundWave* Line = LoadObject<USoundWave>(nullptr, TEXT("/Game/MorphRig/Audio/SW_Dialogue.SW_Dialogue")))
	{
		Voice->SetSound(Line);
	}

	DesiredYaw = GetActorRotation().Yaw;
	Start(Idle, TEXT("idle_relaxed"));
	SetTeam(Team);
}

const FMorphClip* AMorphCharacter::Clip(FName Id) const
{
	const FMorphClip* Found = Library ? Library->Find(Id) : nullptr;
	if (!Found)
	{
		UE_LOG(LogMorph, Warning, TEXT("Unknown clip %s"), *Id.ToString());
	}
	return Found;
}

void AMorphCharacter::Start(FMorphPlayback& Play, FName Id, float Rate)
{
	Play.Start(Clip(Id), Rate, NextSerial++);
}

void AMorphCharacter::Transition(float Time, bool bUpperOnly)
{
	++TransitionSerial;
	TransitionTime = Time;
	bTransitionUpper = bUpperOnly;
}

void AMorphCharacter::Record(const FString& Text)
{
	const double Now = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0;
	Log.Add({ Now, Text });
	if (Log.Num() > 200)
	{
		Log.RemoveAt(0, Log.Num() - 200);
	}
	if (OnTrace)
	{
		OnTrace(Text);
	}
}

// ---------------------------------------------------------------- rules
bool AMorphCharacter::IsUpperBodyAction() const
{
	return ActionPlay.IsActive() && ActionPlay.Clip->Layer == TEXT("upper_body") && Action != EMorphAction::Preview;
}

bool AMorphCharacter::MovementAllowed() const
{
	if (bRooted || bStasis || Status != EMorphStatus::None)
	{
		return false;
	}
	switch (Action)
	{
	case EMorphAction::Melee:
	case EMorphAction::Deploy:
	case EMorphAction::Channel:
	case EMorphAction::Uplink:
		return false;
	case EMorphAction::Cast:
		return IsUpperBodyAction();
	case EMorphAction::Preview:
		return false;
	default:
		return true;
	}
}

float AMorphCharacter::SpeedLimit() const
{
	float Limit = Gait == 0 ? 150.f : (Gait == 1 ? 400.f : 650.f);
	if (Gait == 2)
	{
		const FVector Local = GetActorRotation().UnrotateVector(GetVelocity().GetSafeNormal2D());
		const FVector Wanted = GetActorRotation().UnrotateVector(MoveInput.GetSafeNormal2D());
		if (FMath::Max(Local.X, Wanted.X) < 0.85f && !bFaceMovement)
		{
			Limit = 400.f; // sprinting is forward only
		}
	}
	if (IdleVariant == EMorphIdle::Wounded)
	{
		Limit = FMath::Min(Limit, 150.f);
	}
	if (Action == EMorphAction::Reload || Action == EMorphAction::Charge)
	{
		Limit = FMath::Min(Limit, 150.f);
	}
	return Limit * MoveInput.Size();
}

bool AMorphCharacter::CanAct(EMorphAction NewAction) const
{
	if (Status != EMorphStatus::None || bStasis || bFeared || bCharmed)
	{
		return false;
	}
	if (bSilenced && (NewAction == EMorphAction::Cast || NewAction == EMorphAction::Channel ||
		NewAction == EMorphAction::Charge || NewAction == EMorphAction::Uplink))
	{
		return false;
	}
	if (bDisarmed && (NewAction == EMorphAction::Melee || NewAction == EMorphAction::Ranged || NewAction == EMorphAction::Reload))
	{
		return false;
	}
	const auto Priority = [](EMorphAction A)
	{
		switch (A)
		{
		case EMorphAction::None: return 0;
		case EMorphAction::Transition: return 5;
		case EMorphAction::Preview: return 6;
		case EMorphAction::Social:
		case EMorphAction::Dialogue: return 10;
		case EMorphAction::Ranged: return 25;
		case EMorphAction::Jump: return 40;
		default: return 30;
		}
	};
	if (Action == EMorphAction::None || Priority(NewAction) > Priority(Action))
	{
		return true;
	}
	// a finished-enough action can be followed by another one of the same class
	if (ActionPlay.IsActive())
	{
		for (const FMorphEvent& Event : ActionPlay.Clip->Events)
		{
			if (Event.Name == TEXT("recovery") && ActionPlay.Time >= Event.Time)
			{
				return Priority(NewAction) >= 25;
			}
		}
	}
	return false;
}

bool AMorphCharacter::BeginAction(EMorphAction NewAction, FName Id, float Blend, float Rate)
{
	if (!CanAct(NewAction))
	{
		Record(FString::Printf(TEXT("refused %s (state %s)"), *Id.ToString(), *DescribeState()));
		return false;
	}
	if (Action != EMorphAction::None)
	{
		EndAction(Blend);
	}
	Action = NewAction;
	Start(ActionPlay, Id, Rate > 0.f ? Rate : ActionRate);
	ActionTimer = 0.f;
	StatusStage = 0;
	bBufferedRelease = false;
	SinceActionStart = 0.f;
	bMoveReleased = MoveInput.IsNearlyZero();
	// a shot fired while already aiming keeps the aim pose and only adds the recoil
	bRecoilOnly = NewAction == EMorphAction::Ranged && AimAlpha > 0.6f;
	Transition(Blend, ActionPlay.IsActive() && ActionPlay.Clip->Layer == TEXT("upper_body"));
	Record(FString::Printf(TEXT("action %s"), *Id.ToString()));
	return true;
}

void AMorphCharacter::EndAction(float Blend)
{
	const bool bUpper = IsUpperBodyAction();
	Action = EMorphAction::None;
	ActionPlay.Stop();
	bHitWindow = false;
	BeamTime = -1.f;
	OrbCharge = -1.f;
	ComboQueued = 0;
	Voice->Stop();
	Transition(Blend, bUpper);
}

void AMorphCharacter::CancelActionForStatus()
{
	if (Action == EMorphAction::Channel)
	{
		Record(TEXT("channel interrupted"));
	}
	if (Action == EMorphAction::Uplink)
	{
		Record(TEXT("uplink cancelled"));
	}
	if (Action != EMorphAction::None)
	{
		EndAction();
	}
}

bool AMorphCharacter::BeginStatus(EMorphStatus NewStatus, FName Id, float Blend)
{
	if (bStasis && NewStatus != EMorphStatus::Death)
	{
		return false;
	}
	// death is terminal; otherwise a status is only replaced by one of equal or higher priority
	if (Status == EMorphStatus::Death)
	{
		return false;
	}
	if (NewStatus != EMorphStatus::Death && static_cast<uint8>(NewStatus) < static_cast<uint8>(Status))
	{
		Record(FString::Printf(TEXT("ignored %s during higher priority state"), *Id.ToString()));
		return false;
	}
	CancelActionForStatus();
	Status = NewStatus;
	Start(StatusPlay, Id, ActionRate);
	StatusStage = 0;
	StatusTimer = 0.f;
	TravelYaw = GetActorRotation().Yaw;
	Transition(Blend);
	Record(FString::Printf(TEXT("status %s"), *Id.ToString()));
	return true;
}

void AMorphCharacter::EndStatus(float Blend)
{
	Status = EMorphStatus::None;
	StatusPlay.Stop();
	SetActorHiddenInGame(false);
	Transition(Blend);
}

// ---------------------------------------------------------------- requests
bool AMorphCharacter::RequestMelee()
{
	if (Action == EMorphAction::Melee)
	{
		ComboQueued = 1; // continue the combo once the current swing reaches recovery
		return true;
	}
	return BeginAction(EMorphAction::Melee, TEXT("melee_1"), 0.1f);
}

bool AMorphCharacter::RequestRanged(bool bBurst)
{
	const int32 Needed = bBurst ? 3 : 1;
	if (Ammo < Needed)
	{
		Record(TEXT("emitter empty - reload"));
		return false;
	}
	return BeginAction(EMorphAction::Ranged, bBurst ? TEXT("ranged_burst") : TEXT("ranged_fire"), 0.08f);
}

bool AMorphCharacter::RequestReload()
{
	return BeginAction(EMorphAction::Reload, TEXT("reload"), 0.18f);
}

bool AMorphCharacter::RequestCast(int32 Kind)
{
	static const FName Names[3] = { TEXT("cast_directional"), TEXT("cast_ground"), TEXT("cast_self") };
	return BeginAction(EMorphAction::Cast, Names[FMath::Clamp(Kind, 0, 2)]);
}

bool AMorphCharacter::RequestChannel()
{
	if (Action == EMorphAction::Channel)
	{
		if (StatusStage == 1)
		{
			StatusStage = 2;
			Start(ActionPlay, TEXT("channel_end"), ActionRate);
			Transition(0.14f);
			Record(TEXT("action channel_end"));
		}
		else if (StatusStage == 0)
		{
			bBufferedRelease = true;
		}
		return true;
	}
	return BeginAction(EMorphAction::Channel, TEXT("channel_start"));
}

bool AMorphCharacter::RequestCharge()
{
	if (Action == EMorphAction::Charge)
	{
		// release is accepted at any time once the charge has begun
		if (StatusStage <= 1)
		{
			bBufferedRelease = true;
		}
		return true;
	}
	return BeginAction(EMorphAction::Charge, TEXT("charge_start"));
}

void AMorphCharacter::InterruptChannelOrCharge()
{
	if (Action == EMorphAction::Channel && StatusStage < 3)
	{
		StatusStage = 3;
		Start(ActionPlay, TEXT("channel_interrupt"), ActionRate);
		BeamTime = -1.f;
		Transition(0.1f);
		Record(TEXT("action channel_interrupt"));
	}
	else if (Action == EMorphAction::Charge && StatusStage < 2)
	{
		StatusStage = 3;
		Start(ActionPlay, TEXT("charge_cancel"), ActionRate);
		OrbCharge = -1.f;
		Transition(0.12f, true);
		Record(TEXT("action charge_cancel"));
	}
	else if (Action == EMorphAction::Uplink && StatusStage < 3)
	{
		StatusStage = 3;
		Start(ActionPlay, TEXT("uplink_cancel"), ActionRate);
		Transition(0.12f);
		Record(TEXT("action uplink_cancel"));
	}
}

bool AMorphCharacter::RequestDeploy()
{
	if (WorldBeacon->IsVisible())
	{
		RecallBeacon(); // back to the belt before deploying it again
	}
	return BeginAction(EMorphAction::Deploy, TEXT("deploy"), 0.18f);
}

bool AMorphCharacter::RequestUplink()
{
	if (Action == EMorphAction::Uplink)
	{
		InterruptChannelOrCharge();
		return true;
	}
	return BeginAction(EMorphAction::Uplink, TEXT("uplink_start"));
}

bool AMorphCharacter::RequestSocial(FName ClipId)
{
	return BeginAction(EMorphAction::Social, ClipId, 0.2f);
}

bool AMorphCharacter::RequestDialogue()
{
	if (Action == EMorphAction::Dialogue)
	{
		EndAction();
		return true;
	}
	return BeginAction(EMorphAction::Dialogue, TEXT("dialogue"), 0.25f, ActionRate);
}

bool AMorphCharacter::RequestTransition(FName ClipId)
{
	if (!BeginAction(EMorphAction::Transition, ClipId, 0.14f))
	{
		return false;
	}
	TravelYaw = GetActorRotation().Yaw;
	return true;
}

void AMorphCharacter::RequestHit(FName Direction)
{
	if (Status == EMorphStatus::Death || bStasis)
	{
		return;
	}
	const FName Id(*FString::Printf(TEXT("hit_%s"), *Direction.ToString()));
	FMorphPlayback Play;
	Start(Play, Id, ActionRate);
	if (!Play.IsActive())
	{
		return;
	}
	Hits.Add(Play);
	if (Hits.Num() > 3)
	{
		Hits.RemoveAt(0);
	}
	Record(FString::Printf(TEXT("%s (additive)"), *Id.ToString()));
	if (Status == EMorphStatus::Sleep && StatusStage == 1)
	{
		StatusTimer = 0.f; // damage wakes a sleeper
	}
	if (Action == EMorphAction::Uplink)
	{
		InterruptChannelOrCharge();
	}
}

bool AMorphCharacter::RequestStun()
{
	return BeginStatus(EMorphStatus::Stun, TEXT("stun_start"));
}

bool AMorphCharacter::RequestSleep()
{
	return BeginStatus(EMorphStatus::Sleep, TEXT("sleep_start"), 0.3f);
}

bool AMorphCharacter::RequestKnockback()
{
	return BeginStatus(EMorphStatus::Knockback, TEXT("knockback"), 0.08f);
}

bool AMorphCharacter::RequestKnockup()
{
	return BeginStatus(EMorphStatus::Knockup, TEXT("knockup_start"), 0.08f);
}

bool AMorphCharacter::RequestKnockdown(bool bFromFront)
{
	// hit from the front: fall backward onto the back; hit from behind: fall forward, face down
	if (!BeginStatus(EMorphStatus::Knockdown, bFromFront ? TEXT("knockdown_back") : TEXT("knockdown_front"), 0.1f))
	{
		return false;
	}
	bHitFromFront = bFromFront;
	return true;
}

bool AMorphCharacter::RequestDeath(bool bFromFront)
{
	const bool bDone = BeginStatus(EMorphStatus::Death, bFromFront ? TEXT("death_front") : TEXT("death_back"), 0.12f);
	if (bDone)
	{
		bHitFromFront = bFromFront;
		Hits.Reset();
	}
	return bDone;
}

bool AMorphCharacter::RequestRespawn()
{
	if (Status != EMorphStatus::Death)
	{
		return false;
	}
	RestoreProps();
	Status = EMorphStatus::None;
	bRooted = bSilenced = bDisarmed = bStasis = bFeared = bCharmed = bTaunted = false;
	bSecondaryReset = true;
	return BeginStatus(EMorphStatus::Respawn, TEXT("respawn"), 0.05f);
}

bool AMorphCharacter::RequestJump()
{
	if (bRooted || !GetCharacterMovement()->IsMovingOnGround() || !BeginAction(EMorphAction::Jump, TEXT("jump_start"), 0.08f, 1.25f))
	{
		return false;
	}
	bAirborneFromJump = true;
	return true;
}

bool AMorphCharacter::RequestDash(int32 Direction)
{
	if (bRooted || bFeared || bCharmed || bTaunted || !GetCharacterMovement()->IsMovingOnGround())
	{
		return false;
	}
	static const FName Names[4] = { TEXT("dash_f"), TEXT("dash_b"), TEXT("dash_l"), TEXT("dash_r") };
	if (!BeginStatus(EMorphStatus::Dash, Names[FMath::Clamp(Direction, 0, 3)], 0.07f))
	{
		return false;
	}
	GetCharacterMovement()->StopMovementImmediately();
	return true;
}

bool AMorphCharacter::RequestBlink()
{
	if (bRooted || bSilenced || bFeared || bCharmed || bTaunted || !GetCharacterMovement()->IsMovingOnGround())
	{
		return false;
	}
	return BeginStatus(EMorphStatus::Blink, TEXT("blink_out"), 0.08f);
}

bool AMorphCharacter::PreviewClip(FName ClipId)
{
	const FMorphClip* Found = Clip(ClipId);
	if (!Found)
	{
		return false;
	}
	ResetCharacter();
	if (Found->Form == TEXT("additive"))
	{
		RequestHit(FName(*ClipId.ToString().RightChop(4)));
		return true;
	}
	Action = EMorphAction::Preview;
	Start(ActionPlay, ClipId, ActionRate);
	TravelYaw = GetActorRotation().Yaw;
	Transition(0.15f);
	Record(FString::Printf(TEXT("preview %s"), *ClipId.ToString()));
	if (ClipId == TEXT("dialogue") && Voice->Sound && !bIsBot)
	{
		Voice->SetPitchMultiplier(ActionRate);
		Voice->Play();
	}
	return true;
}

void AMorphCharacter::StopPreview()
{
	if (Action == EMorphAction::Preview)
	{
		EndAction();
	}
}

void AMorphCharacter::RecallBeacon()
{
	GetMesh()->UnHideBoneByName(TEXT("beacon"));
	OutlineMesh->UnHideBoneByName(TEXT("beacon"));
	WorldBeacon->SetVisibility(false);
	BeaconTimer = 0.f;
}

void AMorphCharacter::RestoreProps()
{
	RecallBeacon();
	Ammo = 6;
	bCellOut = false;
	BeamTime = -1.f;
	OrbCharge = -1.f;
}

void AMorphCharacter::ResetCharacter()
{
	Action = EMorphAction::None;
	Status = EMorphStatus::None;
	ActionPlay.Stop();
	StatusPlay.Stop();
	Hits.Reset();
	Voice->Stop();
	RestoreProps();
	SetActorHiddenInGame(false);
	bRooted = bSilenced = bDisarmed = bStasis = bFeared = bCharmed = bTaunted = false;
	bAimHeld = false;
	bHasAimPoint = false;
	AimYaw = AimPitch = 0.f;
	AimAlpha = 0.f;
	IdleVariant = EMorphIdle::Relaxed;
	FaceOverrides.Reset();
	EyeYawL = EyePitchL = EyeYawR = EyePitchR = 0.f;
	GetCharacterMovement()->StopMovementImmediately();
	bSecondaryReset = true;
	Start(Idle, TEXT("idle_relaxed"));
	Transition(0.2f);
	Record(TEXT("reset"));
}

void AMorphCharacter::SetAimAngles(float YawDeg, float PitchDeg)
{
	bHasAimPoint = false;
	AimYaw = FMath::Clamp(YawDeg, -60.f, 60.f);
	AimPitch = FMath::Clamp(PitchDeg, -35.f, 35.f);
}

// ---------------------------------------------------------------- update
void AMorphCharacter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!Library)
	{
		return;
	}
	const float Scaled = bStasis ? 0.f : DeltaSeconds;
	UpdateControl(DeltaSeconds);
	UpdateStatus(Scaled);
	UpdateAction(Scaled);
	UpdateLocomotion(Scaled);
	UpdateFacing(Scaled);
	UpdateStepSmoothing(DeltaSeconds);
	UpdateAim(DeltaSeconds);
	UpdateFeet(DeltaSeconds);
	for (int32 i = Hits.Num() - 1; i >= 0; --i)
	{
		TArray<FName> Fired;
		Hits[i].Advance(Scaled, Fired);
		for (const FName& Event : Fired)
		{
			HandleEvent(Hits[i], Event);
		}
		if (Hits[i].bFinished)
		{
			Hits.RemoveAt(i);
		}
	}
	BuildRequest(Scaled);
	UpdateFace();
	UpdateEffects(Scaled);
}

void AMorphCharacter::UpdateControl(float Dt)
{
	if ((bFeared || bCharmed || bTaunted) && Status == EMorphStatus::None)
	{
		// forced movement reuses the authored travel states with another destination
		FVector To = ControlSource - GetActorLocation();
		To.Z = 0.f;
		const float Distance = To.Size();
		MoveInput = To.GetSafeNormal() * (bFeared ? -1.f : 1.f);
		bFaceMovement = true;
		Gait = bCharmed ? 0 : 1;
		if (!bFeared && Distance < 150.f)
		{
			MoveInput = FVector::ZeroVector;
			DesiredYaw = To.Rotation().Yaw;
			if (bTaunted && !bDisarmed && Action == EMorphAction::None)
			{
				BeginAction(EMorphAction::Melee, TEXT("melee_1"), 0.1f); // taunt forces basic attacks on the source
			}
		}
	}
	UCharacterMovementComponent* Move = GetCharacterMovement();
	if (bStasis)
	{
		Move->StopMovementImmediately();
		return;
	}
	FVector Drive;
	if (TravelDrive(Dt, Drive))
	{
		Move->MaxAcceleration = 100000.f;
		Move->BrakingDecelerationWalking = 100000.f;
		Move->MaxWalkSpeed = FMath::Max(0.1f, float(Drive.Size()));
		if (Drive.SizeSquared() > 4.f)
		{
			AddMovementInput(Drive.GetSafeNormal(), 1.f);
		}
		return;
	}
	Move->MaxAcceleration = 1400.f;
	Move->BrakingDecelerationWalking = 1400.f;
	if (MovementAllowed() && !MoveInput.IsNearlyZero())
	{
		Move->MaxWalkSpeed = FMath::Max(1.f, SpeedLimit());
		AddMovementInput(MoveInput.GetSafeNormal(), 1.f);
	}
}

bool AMorphCharacter::TravelDrive(float Dt, FVector& OutVelocity) const
{
	const FMorphPlayback* Play = nullptr;
	if (Status == EMorphStatus::Knockback && StatusPlay.IsActive())
	{
		Play = &StatusPlay;
	}
	else if (Status == EMorphStatus::None && Action == EMorphAction::Transition && ActionPlay.IsActive())
	{
		Play = &ActionPlay;
	}
	if (!Play || Play->Clip->Travel.Num() < 2 || bRooted || Play->Clip->Id.ToString().StartsWith(TEXT("turn")))
	{
		return false;
	}
	const float Time = Play->Time + Dt * Play->Rate;
	const FVector A = TravelAt(*Play->Clip, Time - 1.f / 60.f);
	const FVector B = TravelAt(*Play->Clip, Time + 1.f / 60.f);
	const FVector Local((B.X - A.X) * 30.0, (B.Y - A.Y) * 30.0, 0.0);
	OutVelocity = FRotator(0.f, TravelYaw, 0.f).RotateVector(Local) * Play->Rate;
	return true;
}

void AMorphCharacter::UpdateStatus(float Dt)
{
	if (Status == EMorphStatus::None || !StatusPlay.IsActive())
	{
		return;
	}
	const float Previous = StatusPlay.Time;
	TArray<FName> Fired;
	StatusPlay.Advance(Dt, Fired);
	for (const FName& Event : Fired)
	{
		HandleEvent(StatusPlay, Event);
	}
	if (Status == EMorphStatus::None || !StatusPlay.IsActive())
	{
		return;
	}
	const bool bDone = StatusPlay.bFinished;
	const auto Next = [this](FName Id, float Blend)
	{
		Start(StatusPlay, Id, ActionRate);
		TravelYaw = GetActorRotation().Yaw;
		Transition(Blend);
		Record(FString::Printf(TEXT("status %s"), *Id.ToString()));
	};
	switch (Status)
	{
	case EMorphStatus::Dash:
		UpdateRootMotion(StatusPlay, Previous);
		if (bDone)
		{
			EndStatus(0.12f);
		}
		break;
	case EMorphStatus::Blink:
		if (bDone && StatusStage == 0)
		{
			StatusStage = 1;
			Next(TEXT("blink_in"), 0.02f);
		}
		else if (bDone)
		{
			EndStatus(0.15f);
		}
		break;
	case EMorphStatus::Stun:
		if (StatusStage == 0 && bDone)
		{
			StatusStage = 1;
			StatusTimer = 2.4f;
			Next(TEXT("stun_loop"), 0.1f);
		}
		else if (StatusStage == 1 && (StatusTimer -= Dt) <= 0.f)
		{
			StatusStage = 2;
			Next(TEXT("stun_end"), 0.15f);
		}
		else if (StatusStage == 2 && bDone)
		{
			EndStatus();
		}
		break;
	case EMorphStatus::Sleep:
		if (StatusStage == 0 && bDone)
		{
			StatusStage = 1;
			StatusTimer = 6.f;
			Next(TEXT("sleep_loop"), 0.1f);
		}
		else if (StatusStage == 1 && (StatusTimer -= Dt) <= 0.f)
		{
			StatusStage = 2;
			Next(TEXT("sleep_end"), 0.2f);
		}
		else if (StatusStage == 2 && bDone)
		{
			EndStatus();
		}
		break;
	case EMorphStatus::Knockback:
		if (bDone)
		{
			EndStatus();
		}
		break;
	case EMorphStatus::Knockup:
		if (StatusStage == 0 && bDone)
		{
			StatusStage = 1;
			AirTime = 0.f;
			Next(TEXT("knockup_air"), 0.1f);
		}
		else if (StatusStage == 1)
		{
			AirTime += Dt;
			if (AirTime > 0.1f && GetCharacterMovement()->IsMovingOnGround())
			{
				StatusStage = 2;
				Next(TEXT("land_heavy"), 0.1f);
			}
		}
		else if (StatusStage == 2 && bDone)
		{
			EndStatus();
		}
		break;
	case EMorphStatus::Knockdown:
		if (StatusStage == 0 && bDone)
		{
			StatusStage = 1;
			StatusTimer = 1.6f;
			Next(bHitFromFront ? TEXT("prone_back") : TEXT("prone_front"), 0.12f);
		}
		else if (StatusStage == 1 && (StatusTimer -= Dt) <= 0.f)
		{
			StatusStage = 2;
			Next(bHitFromFront ? TEXT("getup_back") : TEXT("getup_front"), 0.12f);
		}
		else if (StatusStage == 2 && bDone)
		{
			EndStatus();
		}
		break;
	case EMorphStatus::Death:
		if (StatusStage == 0 && bDone)
		{
			StatusStage = 1;
			Next(bHitFromFront ? TEXT("dead_front") : TEXT("dead_back"), 0.05f);
		}
		break;
	case EMorphStatus::Respawn:
		if (bDone)
		{
			EndStatus(0.2f);
		}
		break;
	default:
		break;
	}
}

void AMorphCharacter::UpdateAction(float Dt)
{
	if (Action == EMorphAction::None || !ActionPlay.IsActive())
	{
		return;
	}
	TArray<FName> Fired;
	ActionPlay.Advance(Dt, Fired);
	const uint32 Serial = ActionPlay.Serial;
	for (const FName& Event : Fired)
	{
		HandleEvent(ActionPlay, Event);
		if (Action == EMorphAction::None || ActionPlay.Serial != Serial)
		{
			return;
		}
	}
	const bool bDone = ActionPlay.bFinished;
	const bool bWantsMove = !MoveInput.IsNearlyZero() && !bRooted;
	SinceActionStart += Dt;
	if (MoveInput.IsNearlyZero())
	{
		bMoveReleased = true;
	}
	// a new move order (or holding one past the first moment) breaks a stationary action
	const bool bMoveOrder = bWantsMove && (bMoveReleased || SinceActionStart > 0.35f);
	const auto Next = [this](FName Id, float Blend, bool bUpper)
	{
		Start(ActionPlay, Id, ActionRate);
		Transition(Blend, bUpper);
		Record(FString::Printf(TEXT("action %s"), *Id.ToString()));
	};
	switch (Action)
	{
	case EMorphAction::Melee:
		if (ComboQueued > 0)
		{
			for (const FMorphEvent& Event : ActionPlay.Clip->Events)
			{
				if (Event.Name == TEXT("recovery") && ActionPlay.Time >= Event.Time && ActionPlay.Clip->Id != TEXT("melee_3"))
				{
					ComboQueued = 0;
					bHitWindow = false;
					Next(ActionPlay.Clip->Id == TEXT("melee_1") ? TEXT("melee_2") : TEXT("melee_3"), 0.12f, false);
					return;
				}
			}
		}
		if (bDone)
		{
			EndAction();
		}
		break;
	case EMorphAction::Channel:
		if (bMoveOrder && StatusStage < 2)
		{
			InterruptChannelOrCharge(); // moving breaks a channel
		}
		else if (StatusStage == 3 && bWantsMove && ActionPlay.Time > 0.2f)
		{
			EndAction(0.2f);
		}
		else if (StatusStage == 0 && bDone)
		{
			StatusStage = 1;
			Next(TEXT("channel_loop"), 0.05f, false);
			if (bBufferedRelease)
			{
				bBufferedRelease = false;
				RequestChannel();
			}
		}
		else if (StatusStage >= 2 && bDone)
		{
			EndAction();
		}
		break;
	case EMorphAction::Charge:
		if (bBufferedRelease && StatusStage <= 1 && (StatusStage == 1 || ActionPlay.Time >= 0.2f))
		{
			bBufferedRelease = false;
			StatusStage = 2;
			Next(TEXT("charge_release"), 0.12f, true);
		}
		else if (StatusStage == 0 && bDone)
		{
			StatusStage = 1;
			Next(TEXT("charge_hold"), 0.05f, true);
		}
		else if (StatusStage >= 2 && bDone)
		{
			EndAction();
		}
		break;
	case EMorphAction::Uplink:
		if (bMoveOrder && StatusStage < 2)
		{
			InterruptChannelOrCharge();
		}
		else if (StatusStage == 3 && bWantsMove && ActionPlay.Time > 0.2f)
		{
			EndAction(0.2f);
		}
		else if (StatusStage == 0 && bDone)
		{
			StatusStage = 1;
			ActionTimer = 3.2f;
			Next(TEXT("uplink_loop"), 0.05f, false);
		}
		else if (StatusStage == 1 && (ActionTimer -= Dt) <= 0.f)
		{
			StatusStage = 2;
			Next(TEXT("uplink_end"), 0.12f, false);
		}
		else if (StatusStage >= 2 && bDone)
		{
			EndAction();
		}
		break;
	case EMorphAction::Jump:
		AirTime = GetCharacterMovement()->IsFalling() ? AirTime + Dt : 0.f;
		if (StatusStage == 0 && bDone)
		{
			StatusStage = 1;
			Next(TEXT("jump_air"), 0.1f, false);
		}
		else if (StatusStage == 1 && AirTime > 0.85f)
		{
			StatusStage = 2;
			Next(TEXT("fall"), 0.25f, false);
		}
		else if (StatusStage == 3 && (bDone || (bWantsMove && ActionPlay.Time > 0.25f)))
		{
			EndAction(0.2f);
		}
		else if (StatusStage >= 1 && StatusStage < 3 && GetCharacterMovement()->IsMovingOnGround() && ActionPlay.Time > 0.3f)
		{
			StatusStage = 3; // already grounded (the landing callback did not apply)
			Next(TEXT("jump_land"), 0.1f, false);
		}
		break;
	case EMorphAction::Social:
	case EMorphAction::Dialogue:
		if (bDone || bWantsMove)
		{
			EndAction(0.25f);
		}
		break;
	case EMorphAction::Transition:
	{
		const FName Id = ActionPlay.Clip->Id;
		const FString Name = Id.ToString();
		const bool bResumed = (Id == TEXT("stop_f") && bWantsMove && ActionPlay.Time > 0.08f)
			|| (Id == TEXT("start_f") && !bWantsMove)
			|| (Name.StartsWith(TEXT("turn")) && bWantsMove);
		UpdateTravel(ActionPlay);
		if (bDone || bResumed)
		{
			if (bDone)
			{
				Phase = 0.5f; // start and pivot clips end on a right foot strike: continue the gait there
			}
			EndAction(0.18f);
		}
		break;
	}
	case EMorphAction::Preview:
		UpdateTravel(ActionPlay);
		if (ActionPlay.Clip->bRootMotion)
		{
			UpdateRootMotion(ActionPlay, FMath::Max(0.f, ActionPlay.Time - Dt * ActionPlay.Rate));
		}
		break;
	default:
		if (bDone)
		{
			EndAction();
		}
		break;
	}
}

void AMorphCharacter::UpdateTravel(const FMorphPlayback& Play)
{
	if (!Play.IsActive() || Play.Clip->Travel.Num() == 0)
	{
		return;
	}
	const FString Id = Play.Clip->Id.ToString();
	if (Id.StartsWith(TEXT("turn")) || Id.StartsWith(TEXT("pivot")))
	{
		// the host applies the nominal rotation of turns and pivots
		const float Yaw = TravelYaw + TravelAt(*Play.Clip, Play.Time).Z;
		SetActorRotation(FRotator(0.f, Yaw, 0.f));
		if (Action == EMorphAction::Transition)
		{
			DesiredYaw = Yaw;
		}
	}
}

void AMorphCharacter::UpdateRootMotion(const FMorphPlayback& Play, float PreviousTime)
{
	const UAnimSequence* Sequence = Play.Clip ? Play.Clip->Sequence.Get() : nullptr;
	if (!Sequence || Play.Time <= PreviousTime)
	{
		return;
	}
	const FAnimExtractContext From(static_cast<double>(PreviousTime));
	const FAnimExtractContext To(static_cast<double>(Play.Time));
	const FVector A = Sequence->ExtractRootTrackTransform(From, nullptr).GetTranslation();
	const FVector B = Sequence->ExtractRootTrackTransform(To, nullptr).GetTranslation();
	const FVector World = GetMesh()->GetComponentTransform().TransformVectorNoScale(B - A);
	FHitResult Hit;
	AddActorWorldOffset(FVector(World.X, World.Y, 0.f), true, &Hit);
	if (Hit.bBlockingHit && Hit.ImpactNormal.Z > 0.7f)
	{
		const FVector Slide = FVector::VectorPlaneProject(FVector(World.X, World.Y, 0.f), Hit.ImpactNormal);
		AddActorWorldOffset(Slide * (1.f - Hit.Time), true);
	}
}

void AMorphCharacter::UpdateLocomotion(float Dt)
{
	LocoSamples.Reset();
	const FVector Velocity = GetVelocity();
	const float Speed = Velocity.Size2D();
	const bool bIntent = !MoveInput.IsNearlyZero() && MovementAllowed();
	const bool bNowMoving = GetCharacterMovement()->IsMovingOnGround() && (Speed > 12.f || (bIntent && Speed > 0.5f));
	if (bNowMoving != bMoving)
	{
		bMoving = bNowMoving;
		const bool bFree = Status == EMorphStatus::None && (Action == EMorphAction::None || IsUpperBodyAction());
		if (bFree)
		{
			Transition(0.2f);
		}
		if (bMoving)
		{
			Phase = 0.25f; // begin in mid-stance: the first pose is close to standing
			const FVector Local = GetActorRotation().UnrotateVector(MoveInput);
			if (Action == EMorphAction::None && Status == EMorphStatus::None && Gait > 0 && Local.X > 0.85f && Speed < 120.f && !bIsBot)
			{
				RequestTransition(TEXT("start_f"));
			}
		}
		else if (Action == EMorphAction::None && bWasRunningForward && !bIsBot)
		{
			RequestTransition(TEXT("stop_f"));
		}
	}
	// releasing the input while running forward plays the braking clip
	if (bMoving && MoveInput.IsNearlyZero() && bWasRunningForward && Action == EMorphAction::None && !bIsBot)
	{
		RequestTransition(TEXT("stop_f"));
		bWasRunningForward = false;
	}
	if (!bMoving)
	{
		bWasRunningForward = false;
		const FName Wanted = IdleVariant == EMorphIdle::Relaxed ? TEXT("idle_relaxed")
			: (IdleVariant == EMorphIdle::Combat ? TEXT("idle_combat") : TEXT("idle_wounded"));
		if (!Idle.IsActive() || Idle.Clip->Id != Wanted)
		{
			Start(Idle, Wanted);
			Transition(0.3f);
		}
		TArray<FName> Unused;
		Idle.Advance(Dt, Unused);
		LocoSamples.Add(Idle.Sample());
		LocoName = Wanted;
		LocoRate = 1.f;
		return;
	}
	const FVector Local = GetActorRotation().UnrotateVector(Velocity);
	const float Angle = -FMath::RadiansToDegrees(FMath::Atan2(Local.Y, Local.X)); // + = toward the left
	const float Wrapped = FMath::Fmod(Angle + 360.f, 360.f);
	const int32 D0 = FMath::FloorToInt(Wrapped / 45.f) % 8;
	const int32 D1 = (D0 + 1) % 8;
	const float DirAlpha = (Wrapped - 45.f * FMath::FloorToInt(Wrapped / 45.f)) / 45.f;
	float Walk = 0.f, Run = 0.f, Sprint = 0.f;
	if (Speed <= 170.f)
	{
		Walk = 1.f;
	}
	else if (Speed <= 380.f)
	{
		Run = (Speed - 170.f) / 210.f;
		Walk = 1.f - Run;
	}
	else if (Speed > 420.f && FMath::Abs(Angle) < 30.f)
	{
		Sprint = FMath::Clamp((Speed - 420.f) / 180.f, 0.f, 1.f);
		Run = 1.f - Sprint;
	}
	else
	{
		Run = 1.f;
	}
	bWasRunningForward = Speed > 300.f && FMath::Abs(Angle) < 30.f && !MoveInput.IsNearlyZero() ? true : bWasRunningForward && Speed > 200.f;

	struct FEntry { const FMorphClip* Clip; float Weight; };
	TArray<FEntry, TInlineAllocator<6>> Entries;
	const auto Add = [this, &Entries](const TCHAR* Prefix, int32 Direction, float Weight)
	{
		if (Weight > 0.001f)
		{
			if (const FMorphClip* Found = Clip(FName(*FString::Printf(TEXT("%s_%s"), Prefix, DirSuffix[Direction]))))
			{
				Entries.Add({ Found, Weight });
			}
		}
	};
	Add(TEXT("walk"), D0, Walk * (1.f - DirAlpha));
	Add(TEXT("walk"), D1, Walk * DirAlpha);
	Add(TEXT("run"), D0, Run * (1.f - DirAlpha));
	Add(TEXT("run"), D1, Run * DirAlpha);
	if (Sprint > 0.001f)
	{
		if (const FMorphClip* Found = Clip(TEXT("sprint_f")))
		{
			Entries.Add({ Found, Sprint });
		}
	}
	float Duration = 0.f, Nominal = 0.f, Total = 0.f, Best = 0.f;
	for (const FEntry& E : Entries)
	{
		Duration += E.Clip->Duration * E.Weight;
		Nominal += E.Clip->SpeedCmS * E.Weight;
		Total += E.Weight;
		if (E.Weight > Best)
		{
			Best = E.Weight;
			LocoName = E.Clip->Id;
		}
	}
	if (Total <= 0.f)
	{
		return;
	}
	Duration /= Total;
	Nominal /= Total;
	// blending two directions shortens the stride by cos(half angle)
	Nominal *= FMath::Lerp(1.f, 0.924f, 1.f - FMath::Abs(DirAlpha - 0.5f) * 2.f);
	LocoRate = FMath::Clamp(Speed / FMath::Max(1.f, Nominal), 0.35f, 1.8f);
	const float Previous = Phase;
	Phase = FMath::Frac(Phase + Dt * LocoRate / FMath::Max(0.1f, Duration));
	if (Status == EMorphStatus::None && (Action == EMorphAction::None || IsUpperBodyAction()))
	{
		if (Phase < Previous)
		{
			Record(FString::Printf(TEXT("%s: foot_l"), *LocoName.ToString()));
		}
		else if (Previous < 0.5f && Phase >= 0.5f)
		{
			Record(FString::Printf(TEXT("%s: foot_r"), *LocoName.ToString()));
		}
	}
	for (const FEntry& E : Entries)
	{
		FMorphSample S;
		S.Sequence = E.Clip->Sequence;
		S.Time = Phase * E.Clip->Duration;
		S.Weight = E.Weight;
		S.bLoop = true;
		LocoSamples.Add(S);
	}
}

void AMorphCharacter::UpdateFacing(float Dt)
{
	if (Status != EMorphStatus::None || Action == EMorphAction::Preview)
	{
		return;
	}
	if (Action == EMorphAction::Transition && ActionPlay.IsActive())
	{
		const FString Id = ActionPlay.Clip->Id.ToString();
		if (Id.StartsWith(TEXT("turn")) || Id.StartsWith(TEXT("pivot")))
		{
			return;
		}
	}
	const float Current = GetActorRotation().Yaw;
	float Target = DesiredYaw;
	if (bFaceMovement)
	{
		const FVector Wanted = MoveInput.IsNearlyZero() ? GetVelocity() : MoveInput;
		if (Wanted.Size2D() > 0.1f)
		{
			Target = Wanted.Rotation().Yaw;
			const float Delta = FMath::FindDeltaAngleDegrees(Current, Target);
			if (FMath::Abs(Delta) > 150.f && GetVelocity().Size2D() > 250.f && Action == EMorphAction::None)
			{
				RequestTransition(Delta < 0.f ? TEXT("pivot_l180") : TEXT("pivot_r180"));
				return;
			}
		}
		else
		{
			return;
		}
	}
	const float Delta = FMath::FindDeltaAngleDegrees(Current, Target);
	if (!bMoving && !bFaceMovement && MoveInput.IsNearlyZero())
	{
		// standing: the aim offset covers +-60 degrees, beyond that the feet turn in place
		if (FMath::Abs(Delta) > 70.f && Action == EMorphAction::None && !bRooted && !bIsBot)
		{
			RequestTransition(Delta < 0.f ? TEXT("turn_l90") : TEXT("turn_r90"));
		}
		return;
	}
	const float Step = FMath::Clamp(Delta, -540.f * Dt, 540.f * Dt);
	SetActorRotation(FRotator(0.f, Current + Step, 0.f));
}

void AMorphCharacter::UpdateAim(float Dt)
{
	if (bHasAimPoint)
	{
		const FVector Chest = GetActorLocation() + FVector(0.f, 0.f, 45.f);
		const FVector Local = GetActorRotation().UnrotateVector(AimPoint - Chest);
		const float Yaw = FMath::RadiansToDegrees(FMath::Atan2(Local.Y, Local.X));
		const float Pitch = FMath::RadiansToDegrees(FMath::Atan2(Local.Z, FVector2D(Local.X, Local.Y).Size()));
		AimYaw = FMath::FInterpTo(AimYaw, FMath::Clamp(Yaw, -60.f, 60.f), Dt, 12.f);
		AimPitch = FMath::FInterpTo(AimPitch, FMath::Clamp(Pitch, -35.f, 35.f), Dt, 12.f);
	}
	const bool bNeedsAim = bAimHeld || Action == EMorphAction::Ranged || Action == EMorphAction::Channel ||
		Action == EMorphAction::Charge || (Action == EMorphAction::Cast && IsUpperBodyAction());
	const bool bCan = Status == EMorphStatus::None && Action != EMorphAction::Melee && Action != EMorphAction::Reload &&
		Action != EMorphAction::Preview && Action != EMorphAction::Dialogue && Action != EMorphAction::Social;
	AimAlpha = FMath::FInterpTo(AimAlpha, bNeedsAim && bCan ? 1.f : 0.f, Dt, 10.f);
}

void AMorphCharacter::UpdateStepSmoothing(float Dt)
{
	// the capsule climbs a step in one frame: keep the mesh where it was and let it follow smoothly
	const FVector Now = GetActorLocation();
	const float Height = Now.Z - PreviousLocation.Z;
	const float Travelled = FVector::Dist2D(Now, PreviousLocation);
	if (GetCharacterMovement()->IsMovingOnGround() && Travelled < 40.f && FMath::Abs(Height) < 30.f
		&& FMath::Abs(Height) > Travelled * 0.45f + 2.5f)
	{
		StepSmooth = FMath::Clamp(StepSmooth - Height, -30.f, 30.f);
	}
	PreviousLocation = Now;
	StepSmooth = FMath::FInterpTo(StepSmooth, 0.f, Dt, 9.f);
	GetMesh()->SetRelativeLocation(FVector(0.f, 0.f, -GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight() + StepSmooth));
}

void AMorphCharacter::UpdateFeet(float Dt)
{
	const bool bGrounded = GetCharacterMovement()->IsMovingOnGround();
	const bool bUse = bFootIK && bGrounded && Status == EMorphStatus::None && Action != EMorphAction::Preview &&
		Action != EMorphAction::Jump;
	UMorphAnimInstance* Anim = Cast<UMorphAnimInstance>(GetMesh()->GetAnimInstance());
	if (!Anim)
	{
		return;
	}
	const FTransform MeshWorld = GetMesh()->GetComponentTransform();
	const float Base = GetActorLocation().Z - GetCapsuleComponent()->GetScaledCapsuleHalfHeight() + StepSmooth;
	float Ground[2] = { Base, Base };
	FVector Normals[2] = { FVector::UpVector, FVector::UpVector };
	// contacts of the dominant clip drive the foot lock
	const FMorphClip* Dominant = nullptr;
	float ContactTime = 0.f;
	if (Action != EMorphAction::None && ActionPlay.IsActive() && !IsUpperBodyAction())
	{
		Dominant = ActionPlay.Clip;
		ContactTime = ActionPlay.Time;
	}
	else if (bMoving && Library)
	{
		Dominant = Library->Find(LocoName);
		ContactTime = Dominant ? Phase * Dominant->Duration : 0.f;
	}
	for (int32 S = 0; S < 2; ++S)
	{
		const FVector Ball = MeshWorld.TransformPosition(Anim->GetAnimatedFoot(S));
		const FVector Ankle = MeshWorld.TransformPosition(Anim->GetAnimatedAnkle(S));
		if (bUse)
		{
			// heel, ball and toe: the foot rests on the highest ground under its sole
			const FVector Along = (Ball - Ankle).GetSafeNormal2D();
			const FVector Points[3] = { Ankle - Along * 4.f, Ball, Ball + Along * 7.f };
			FCollisionQueryParams Params(SCENE_QUERY_STAT(MorphFoot), false, this);
			float Highest = -1.e8f;
			for (const FVector& Point : Points)
			{
				FHitResult Hit;
				if (GetWorld()->LineTraceSingleByChannel(Hit, FVector(Point.X, Point.Y, Base + 45.f), FVector(Point.X, Point.Y, Base - 55.f),
					ECC_Visibility, Params) && Hit.ImpactNormal.Z > 0.7f)
				{
					// height of that surface under the ankle: on a ramp the foot is tilted to the slope afterwards
					const FVector N = Hit.ImpactNormal;
					const float AtAnkle = Hit.ImpactPoint.Z - (N.X * (Ankle.X - Hit.ImpactPoint.X) + N.Y * (Ankle.Y - Hit.ImpactPoint.Y)) / N.Z;
					if (AtAnkle > Highest)
					{
						Highest = AtAnkle;
						Normals[S] = MeshWorld.InverseTransformVectorNoScale(N);
					}
				}
			}
			if (Highest > -1.e7f)
			{
				Ground[S] = Highest;
			}
		}
		const bool bContact = bUse && bMoving && Dominant &&
			InSpan(S == 0 ? Dominant->ContactsL : Dominant->ContactsR, ContactTime);
		bPlanted[S] = bContact;
		if (bContact && !bLocked[S])
		{
			bLocked[S] = true;
			LockWorld[S] = Ball;
		}
		else if (!bContact)
		{
			bLocked[S] = false;
		}
		if (bLocked[S] && FVector::Dist2D(LockWorld[S], Ball) > 22.f)
		{
			bLocked[S] = false; // never stretch the leg to keep an outdated lock
		}
		LockWeight[S] = FMath::FInterpTo(LockWeight[S], bLocked[S] ? 1.f : 0.f, Dt, bLocked[S] ? 40.f : 14.f);
		// smooth the support height in world space, so that the lagging mesh does not add its own error
		if (FMath::Abs(FootGroundZ[S] - Ground[S]) > 45.f)
		{
			FootGroundZ[S] = Ground[S];
		}
		// a lower tread is taken on already during the swing, so that the pelvis starts down before the touchdown
		FootGroundZ[S] = FMath::FInterpTo(FootGroundZ[S], Ground[S], Dt, bContact || Ground[S] < FootGroundZ[S] ? 30.f : 16.f);
		FootOffsetZ[S] = FMath::Clamp(FootGroundZ[S] - Base, -30.f, 30.f);
		FootNormals[S] = FMath::VInterpTo(FootNormals[S], Normals[S], Dt, 12.f).GetSafeNormal();
	}
	const float WantedPelvis = bUse ? FMath::Min3(0.f, FootOffsetZ[0], FootOffsetZ[1]) : 0.f;
	// drop quicker than rise: a foot reaching for a lower tread floats until the pelvis has come down
	PelvisOffsetZ = FMath::FInterpTo(PelvisOffsetZ, WantedPelvis, Dt, WantedPelvis < PelvisOffsetZ ? 26.f : 12.f);
}

void AMorphCharacter::BuildRequest(float Dt)
{
	UMorphAnimInstance* Anim = Cast<UMorphAnimInstance>(GetMesh()->GetAnimInstance());
	if (!Anim)
	{
		return;
	}
	FMorphPoseRequest R;
	if (Status != EMorphStatus::None && StatusPlay.IsActive())
	{
		R.Base.Add(StatusPlay.Sample());
	}
	else
	{
		R.Base.Append(LocoSamples);
	}
	if (Status == EMorphStatus::None && Action != EMorphAction::None && ActionPlay.IsActive())
	{
		if (Action == EMorphAction::Ranged && bRecoilOnly)
		{
			// recoil window around the muzzle markers of the clip
			float First = -1.f, Last = -1.f;
			for (const FMorphEvent& Event : ActionPlay.Clip->Events)
			{
				if (Event.Name == TEXT("muzzle"))
				{
					First = First < 0.f ? Event.Time : First;
					Last = Event.Time;
				}
			}
			const float T = ActionPlay.Time;
			R.Recoil = ActionPlay.Clip->Sequence;
			R.RecoilTime = T;
			R.RecoilReference = FMath::Max(0.f, First);
			// nothing before the first muzzle marker: the arm is already on target
			R.RecoilWeight = T < First ? 0.f : FMath::Clamp(1.f - (T - (Last + 0.07f)) / 0.13f, 0.f, 1.f);
		}
		else if (IsUpperBodyAction())
		{
			R.Upper.Add(ActionPlay.Sample());
			R.UpperWeight = 1.f;
		}
		else
		{
			R.Full.Add(ActionPlay.Sample());
			R.FullWeight = 1.f;
		}
	}
	for (const FMorphPlayback& Hit : Hits)
	{
		R.Additive.Add(Hit.Sample(1.f));
	}
	static const TCHAR* Rows[3] = { TEXT("down"), TEXT("level"), TEXT("up") };
	static const TCHAR* Columns[3] = { TEXT("left"), TEXT("center"), TEXT("right") };
	for (int32 P = 0; P < 3; ++P)
	{
		for (int32 Y = 0; Y < 3; ++Y)
		{
			const FMorphClip* Found = Library->Find(FName(*FString::Printf(TEXT("aim_%s_%s"), Rows[P], Columns[Y])));
			R.Aim[P * 3 + Y] = Found ? Found->Sequence.Get() : nullptr;
		}
	}
	R.AimYaw = AimYaw;
	R.AimPitch = AimPitch;
	R.AimWeight = AimAlpha;
	// actions that raise the arm themselves only take the offset from the centre pose
	const bool bArmAction = Action == EMorphAction::Channel || Action == EMorphAction::Charge ||
		(Action == EMorphAction::Cast && IsUpperBodyAction()) || (Action == EMorphAction::Ranged && !bRecoilOnly);
	R.bAimOverride = !bArmAction;
	R.TransitionSerial = TransitionSerial;
	R.TransitionTime = TransitionTime;
	R.bTransitionUpperOnly = bTransitionUpper;

	const FTransform MeshWorld = GetMesh()->GetComponentTransform();
	R.bFootIK = bFootIK;
	R.PelvisOffset = PelvisOffsetZ;
	for (int32 S = 0; S < 2; ++S)
	{
		R.FootOffset[S] = FVector(0.f, 0.f, FootOffsetZ[S]);
		R.FootNormal[S] = FootNormals[S];
		R.bFootLock[S] = LockWeight[S] > 0.001f;
		R.FootLockWeight[S] = LockWeight[S];
		R.FootLockPosition[S] = MeshWorld.InverseTransformPosition(LockWorld[S]);
	}
	const bool bFree = Status == EMorphStatus::None && (Action == EMorphAction::None || IsUpperBodyAction());
	if (bFree && bHasAimPoint)
	{
		R.LookTarget = MeshWorld.InverseTransformPosition(AimPoint);
		const float Facing = FMath::Abs(FMath::FindDeltaAngleDegrees(GetActorRotation().Yaw, (AimPoint - GetActorLocation()).Rotation().Yaw));
		const float Want = Facing < 100.f ? LookAtWeight : 0.f;
		R.LookWeight = Want * (1.f - AimAlpha);
		R.EyeLookWeight = Want;
		// the head takes most of the rotation; the lids follow what is left for the eyes
		const FVector To = AimPoint - (GetBoneLocation(TEXT("head")) + FVector(0.f, 0.f, 8.f));
		const float Down = -FMath::RadiansToDegrees(FMath::Atan2(To.Z, FVector2D(To.X, To.Y).Size()));
		LidPitch = FMath::Clamp(Down * 0.35f, -15.f, 20.f) * Want;
	}
	if (!(bFree && bHasAimPoint))
	{
		LidPitch = 0.f;
	}
	R.ExtraJawDegrees = 0.f;
	if (const float* Jaw = FaceOverrides.Find(TEXT("jawOpen")))
	{
		R.ExtraJawDegrees += *Jaw * Library->JawDegrees;
	}
	for (const TPair<FName, float>& Override : FaceOverrides)
	{
		const FMorphWeights* Table = Library->Visemes.Find(Override.Key);
		Table = Table ? Table : Library->Expressions.Find(Override.Key);
		if (Table)
		{
			if (const float* Jaw = Table->Weights.Find(TEXT("jawOpen")))
			{
				R.ExtraJawDegrees += *Jaw * Override.Value * Library->JawDegrees;
			}
		}
	}
	R.ExtraJawDegrees = FMath::Min(R.ExtraJawDegrees, Library->JawDegrees);
	R.EyeOffsetL = FVector2D(EyeYawL, EyePitchL);
	R.EyeOffsetR = FVector2D(EyeYawR, EyePitchR);
	R.ComponentTransform = MeshWorld;
	R.DeltaSeconds = Dt;
	R.bSimulatePonytail = bPonytail;
	R.bResetSecondary = bSecondaryReset;
	bSecondaryReset = false;
	Anim->Request = MoveTemp(R);
}

void AMorphCharacter::UpdateFace()
{
	TMap<FName, float> Face;
	const auto Evaluate = [](const UAnimSequence* Sequence, float Time, const TArray<FName>& Names, TMap<FName, float>& Out, float Weight)
	{
		if (!Sequence || Names.Num() == 0)
		{
			return;
		}
		FBlendedCurve Curve;
		Sequence->EvaluateCurveData(Curve, FAnimExtractContext(static_cast<double>(Time)));
		for (const FName& Name : Names)
		{
			Out.FindOrAdd(Name) += Curve.Get(Name) * Weight;
		}
	};
	const auto Layer = [this, &Evaluate](const FMorphPlayback& Play, TMap<FName, float>& Out)
	{
		if (Play.IsActive())
		{
			Evaluate(Play.Clip->Sequence, Play.Time, Play.Clip->Curves, Out, 1.f);
		}
	};
	if (Status != EMorphStatus::None)
	{
		Layer(StatusPlay, Face);
	}
	else if (Action != EMorphAction::None && ActionPlay.IsActive())
	{
		Layer(ActionPlay, Face);
	}
	else if (bMoving)
	{
		for (const FMorphSample& S : LocoSamples)
		{
			if (const UAnimSequence* Sequence = S.Sequence)
			{
				Evaluate(Sequence, S.Time, Library->Morphs, Face, S.Weight);
			}
		}
	}
	else
	{
		Layer(Idle, Face);
	}
	for (const FMorphPlayback& Hit : Hits)
	{
		TMap<FName, float> Extra;
		Layer(Hit, Extra);
		for (const TPair<FName, float>& Pair : Extra)
		{
			float& Value = Face.FindOrAdd(Pair.Key);
			Value = FMath::Max(Value, Pair.Value);
		}
	}
	for (const TPair<FName, float>& Override : FaceOverrides)
	{
		const FMorphWeights* Table = Library->Visemes.Find(Override.Key);
		Table = Table ? Table : Library->Expressions.Find(Override.Key);
		if (Table)
		{
			for (const TPair<FName, float>& Weight : Table->Weights)
			{
				float& Value = Face.FindOrAdd(Weight.Key);
				Value = FMath::Max(Value, Weight.Value * Override.Value);
			}
		}
		else
		{
			float& Value = Face.FindOrAdd(Override.Key);
			Value = FMath::Max(Value, Override.Value);
		}
	}
	// eyelids follow eye rotations made at runtime (clips carry their own lid curves): + pitch = looking down
	for (int32 Side = 0; Side < 2; ++Side)
	{
		const float Pitch = (Side == 0 ? EyePitchL : EyePitchR) + LidPitch;
		float& Lower = Face.FindOrAdd(Side == 0 ? TEXT("lidDown_L") : TEXT("lidDown_R"));
		Lower = FMath::Max(Lower, FMath::Max(0.f, Pitch) * 0.034f);
		float& Raise = Face.FindOrAdd(Side == 0 ? TEXT("lidUp_L") : TEXT("lidUp_R"));
		Raise = FMath::Max(Raise, FMath::Max(0.f, -Pitch) * 0.040f);
	}
	MouthActivity = 0.f;
	for (const FName& Morph : Library->Morphs)
	{
		const float* Found = Face.Find(Morph);
		const float Value = Found ? FMath::Clamp(*Found, 0.f, 1.f) : 0.f;
		if (Morph.ToString().StartsWith(TEXT("mouth")))
		{
			MouthActivity = FMath::Max(MouthActivity, Value);
		}
		GetMesh()->SetMorphTarget(Morph, Value, false);
		if (bOutline)
		{
			OutlineMesh->SetMorphTarget(Morph, Value, false);
		}
	}
}

// ---------------------------------------------------------------- events and effects
FVector AMorphCharacter::GetBoneLocation(FName Bone) const
{
	return GetMesh()->GetSocketLocation(Bone);
}

FVector AMorphCharacter::MuzzleLocation() const
{
	const FName Socket(TEXT("socket_muzzle"));
	return GetMesh()->DoesSocketExist(Socket) ? GetMesh()->GetSocketLocation(Socket) : GetBoneLocation(TEXT("hand_r"));
}

FVector AMorphCharacter::AimDirection() const
{
	if (bHasAimPoint)
	{
		return (AimPoint - MuzzleLocation()).GetSafeNormal();
	}
	const FRotator Aim(AimPitch, GetActorRotation().Yaw + AimYaw, 0.f);
	return Aim.Vector();
}

void AMorphCharacter::HandleEvent(const FMorphPlayback& Play, FName Event)
{
	const FString Id = Play.Clip->Id.ToString();
	Record(FString::Printf(TEXT("%s: %s @%.2fs"), *Id, *Event.ToString(), Play.Time));
	if (Action == EMorphAction::Preview && (Event == TEXT("takeoff") || Event == TEXT("forced_launch") || Event == TEXT("blink_teleport")))
	{
		return;
	}
	UWorld* World = GetWorld();
	const FLinearColor TeamColor = Team == 0 ? FLinearColor(0.02f, 0.65f, 0.75f) : FLinearColor(1.f, 0.30f, 0.01f);
	const FVector Feet = GetActorLocation() - FVector(0.f, 0.f, GetCapsuleComponent()->GetScaledCapsuleHalfHeight() - 2.f);
	if (Event == TEXT("muzzle"))
	{
		Ammo = FMath::Max(0, Ammo - (Action == EMorphAction::Preview ? 0 : 1));
		const FVector From = MuzzleLocation();
		const FVector Direction = AimDirection();
		const FVector Barrel = GetMesh()->GetSocketTransform(TEXT("socket_muzzle")).GetRotation().GetForwardVector();
		LastMuzzleError = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(float(Barrel | Direction), -1.f, 1.f)));
		AMorphFx::Flash(World, From, TeamColor, 9.f);
		AMorphFx::Projectile(World, From, Direction, TeamColor, 2600.f, 3.f);
	}
	else if (Event == TEXT("hit_start"))
	{
		bHitWindow = true;
		HitThisSwing.Reset();
	}
	else if (Event == TEXT("hit_end"))
	{
		bHitWindow = false;
	}
	else if (Event == TEXT("cell_out"))
	{
		bCellOut = true;
	}
	else if (Event == TEXT("cell_in"))
	{
		bCellOut = false;
		Ammo = 6;
	}
	else if (Event == TEXT("beacon_release"))
	{
		const FVector Where = GetBoneLocation(TEXT("beacon"));
		FHitResult Hit;
		FCollisionQueryParams Params(SCENE_QUERY_STAT(MorphBeacon), false, this);
		FVector Ground(Where.X, Where.Y, Feet.Z - 2.f);
		if (World->LineTraceSingleByChannel(Hit, Where + FVector(0, 0, 30), Where - FVector(0, 0, 80), ECC_Visibility, Params))
		{
			Ground = Hit.ImpactPoint;
		}
		WorldBeacon->SetWorldLocationAndRotation(Ground, FRotator(0.f, GetActorRotation().Yaw, 0.f));
		WorldBeacon->SetVisibility(true);
		GetMesh()->HideBoneByName(TEXT("beacon"), PBO_None);
		OutlineMesh->HideBoneByName(TEXT("beacon"), PBO_None);
		BeaconTimer = 25.f;
		const FVector Offset = GetActorRotation().UnrotateVector(Ground - GetActorLocation());
		Record(FString::Printf(TEXT("beacon set down %.0f cm ahead, %.0f cm right, floor %+.0f cm"), Offset.X, Offset.Y, Ground.Z - Feet.Z + 2.f));
		AMorphFx::Ring(World, Ground + FVector(0, 0, 3), TeamColor, 10.f, 90.f, 0.6f);
	}
	else if (Event == TEXT("cast_release"))
	{
		if (Id == TEXT("cast_directional"))
		{
			AMorphFx::Projectile(World, GetBoneLocation(TEXT("hand_r")), AimDirection(), TeamColor, 1400.f, 16.f);
			AMorphFx::Flash(World, GetBoneLocation(TEXT("hand_r")), TeamColor, 22.f);
		}
		else if (Id == TEXT("cast_ground"))
		{
			const FVector Spot = Feet + GetActorForwardVector() * 220.f;
			AMorphFx::Ring(World, Spot, TeamColor, 20.f, 150.f, 1.2f);
			AMorphFx::Ring(World, Spot + FVector(0, 0, 2), TeamColor, 150.f, 40.f, 1.2f);
		}
		else
		{
			AMorphFx::Ring(World, GetActorLocation(), TeamColor, 20.f, 180.f, 0.7f);
			AMorphFx::Flash(World, GetActorLocation() + FVector(0, 0, 40), TeamColor, 60.f);
		}
	}
	else if (Event == TEXT("channel_begin"))
	{
		BeamTime = 0.f;
	}
	else if (Event == TEXT("channel_release") || Event == TEXT("channel_interrupted"))
	{
		BeamTime = -1.f;
		AMorphFx::Flash(World, MuzzleLocation(), Event == TEXT("channel_release") ? TeamColor : FLinearColor(1.f, 0.05f, 0.02f), 18.f);
	}
	else if (Event == TEXT("charge_begin"))
	{
		OrbCharge = 0.f;
	}
	else if (Event == TEXT("charge_release"))
	{
		AMorphFx::Projectile(World, MuzzleLocation(), AimDirection(), TeamColor, 1900.f, 8.f + 26.f * FMath::Clamp(OrbCharge, 0.f, 1.f));
		AMorphFx::Flash(World, MuzzleLocation(), TeamColor, 30.f);
		OrbCharge = -1.f;
	}
	else if (Event == TEXT("charge_cancelled"))
	{
		OrbCharge = -1.f;
	}
	else if (Event == TEXT("uplink_complete"))
	{
		AMorphFx::Ring(World, Feet, TeamColor, 120.f, 10.f, 0.8f);
	}
	else if (Event == TEXT("takeoff"))
	{
		LaunchCharacter(FVector(0.f, 0.f, 520.f), false, true);
	}
	else if (Event == TEXT("forced_launch"))
	{
		LaunchCharacter(FVector(0.f, 0.f, 640.f), false, true);
	}
	else if (Event == TEXT("blink_teleport"))
	{
		AMorphFx::Flash(World, GetActorLocation(), TeamColor, 70.f);
		const FVector Direction = MoveInput.IsNearlyZero() ? GetActorForwardVector() : MoveInput.GetSafeNormal2D();
		const FVector Target = GetActorLocation() + Direction * 400.f;
		if (!SetActorLocation(Target, true))
		{
			Record(TEXT("blink shortened by an obstacle"));
		}
		TeleportHide = 0.09f;
		SetActorHiddenInGame(true);
		bSecondaryReset = true;
		AMorphFx::Flash(World, GetActorLocation(), TeamColor, 70.f);
	}
	else if (Event == TEXT("audio_start"))
	{
		bAudioStarted = true;
		if (Voice->Sound && !bIsBot) // the extra instances stay silent
		{
			Voice->SetPitchMultiplier(Play.Rate);
			Voice->Play();
		}
	}
}

void AMorphCharacter::UpdateEffects(float Dt)
{
	if (TeleportHide > 0.f && (TeleportHide -= Dt) <= 0.f)
	{
		SetActorHiddenInGame(false);
	}
	if (BeaconTimer > 0.f && (BeaconTimer -= Dt) <= 0.f)
	{
		RecallBeacon();
		Record(TEXT("beacon recalled to the belt"));
	}
	const FLinearColor TeamColor = Team == 0 ? FLinearColor(0.02f, 0.65f, 0.75f) : FLinearColor(1.f, 0.30f, 0.01f);
	const bool bBeam = BeamTime >= 0.f && Action == EMorphAction::Channel;
	Beam->SetVisibility(bBeam);
	if (bBeam)
	{
		BeamTime += Dt;
		const FVector From = MuzzleLocation();
		FVector To = From + AimDirection() * 900.f;
		FHitResult Hit;
		FCollisionQueryParams Params(SCENE_QUERY_STAT(MorphBeam), false, this);
		if (GetWorld()->LineTraceSingleByChannel(Hit, From, To, ECC_Visibility, Params))
		{
			To = Hit.ImpactPoint;
			if (AMorphTargetActor* Target = Cast<AMorphTargetActor>(Hit.GetActor()))
			{
				Target->Flash();
			}
		}
		const FVector Mid = (From + To) * 0.5f;
		const FRotator Rot = FRotationMatrix::MakeFromZ(To - From).Rotator();
		const float Width = 0.035f + 0.006f * FMath::Sin(BeamTime * 40.f);
		Beam->SetWorldLocationAndRotation(Mid, Rot);
		Beam->SetWorldScale3D(FVector(Width, Width, FVector::Distance(From, To) / 100.f));
		if (BeamMID)
		{
			BeamMID->SetVectorParameterValue(TEXT("Color"), TeamColor * 4.f);
		}
	}
	const bool bOrb = OrbCharge >= 0.f && Action == EMorphAction::Charge;
	Orb->SetVisibility(bOrb);
	if (bOrb)
	{
		OrbCharge = FMath::Min(1.f, OrbCharge + Dt / 1.2f);
		Orb->SetWorldLocation(MuzzleLocation() + AimDirection() * 6.f);
		Orb->SetWorldScale3D(FVector(0.04f + 0.14f * OrbCharge + 0.01f * FMath::Sin(GetWorld()->GetTimeSeconds() * 35.f)));
		if (OrbMID)
		{
			OrbMID->SetVectorParameterValue(TEXT("Color"), TeamColor * (2.f + 3.f * OrbCharge));
		}
	}
	if (bHitWindow && Action == EMorphAction::Melee)
	{
		// blade trail and hit test against the aim targets inside reach
		const FVector Base = GetMesh()->GetSocketLocation(TEXT("socket_blade_base"));
		const FVector Tip = GetMesh()->GetSocketLocation(TEXT("socket_blade_tip"));
		AMorphFx::Streak(GetWorld(), Base, Tip, TeamColor, 0.08f, 1.8f, 0.01f);
		if (!LastBladeTip.IsZero() && FVector::DistSquared(LastBladeTip, Tip) < FMath::Square(150.f))
		{
			// fill the swept area between the two blade positions so that it reads as a swoosh
			for (int32 Step = 1; Step <= 9; ++Step)
			{
				const float T = Step / 10.f;
				const FVector Root = FMath::Lerp(LastBladeBase, Base, T);
				const FVector End = FMath::Lerp(LastBladeTip, Tip, T);
				AMorphFx::Streak(GetWorld(), FMath::Lerp(Root, End, 0.45f), End, TeamColor, 0.05f + 0.09f * T, 0.35f + 0.5f * T, 0.045f);
			}
		}
		LastBladeBase = Base;
		LastBladeTip = Tip;
		for (TActorIterator<AMorphTargetActor> It(GetWorld()); It; ++It)
		{
			const FVector To = It->GetActorLocation() - GetActorLocation();
			if (!HitThisSwing.Contains(*It) && To.Size2D() < 220.f && (To.GetSafeNormal2D() | GetActorForwardVector()) > 0.35f)
			{
				HitThisSwing.Add(*It);
				It->Flash();
				Record(TEXT("melee hit target"));
			}
		}
	}
	else
	{
		LastBladeTip = FVector::ZeroVector;
	}
	// state indicator above the head
	FString Text;
	switch (Status)
	{
	case EMorphStatus::Stun: Text = TEXT("STUNNED"); break;
	case EMorphStatus::Sleep: Text = TEXT("ASLEEP"); break;
	case EMorphStatus::Knockback: Text = TEXT("KNOCKBACK"); break;
	case EMorphStatus::Knockup: Text = TEXT("AIRBORNE"); break;
	case EMorphStatus::Knockdown: Text = TEXT("KNOCKED DOWN"); break;
	case EMorphStatus::Death: Text = TEXT("DEAD"); break;
	case EMorphStatus::Respawn: Text = TEXT("RESPAWNING"); break;
	default: break;
	}
	TArray<FString> Flags;
	if (bRooted) Flags.Add(TEXT("ROOTED"));
	if (bSilenced) Flags.Add(TEXT("SILENCED"));
	if (bDisarmed) Flags.Add(TEXT("DISARMED"));
	if (bStasis) Flags.Add(TEXT("STASIS"));
	if (bFeared) Flags.Add(TEXT("FEARED"));
	if (bCharmed) Flags.Add(TEXT("CHARMED"));
	if (bTaunted) Flags.Add(TEXT("TAUNTED"));
	if (Flags.Num())
	{
		Text += (Text.IsEmpty() ? TEXT("") : TEXT("  ")) + FString::Join(Flags, TEXT(" "));
	}
	StatusText->SetText(FText::FromString(Text));
	if (APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		if (PC->PlayerCameraManager)
		{
			const FRotator Face = (PC->PlayerCameraManager->GetCameraLocation() - StatusText->GetComponentLocation()).Rotation();
			StatusText->SetWorldRotation(FRotator(0.f, Face.Yaw, 0.f));
		}
	}
}

void AMorphCharacter::Landed(const FHitResult& Hit)
{
	Super::Landed(Hit);
	if (Status != EMorphStatus::None)
	{
		return;
	}
	const bool bHeavy = GetCharacterMovement()->Velocity.Z < -820.f;
	if (Action == EMorphAction::Jump || (Action == EMorphAction::None && AirTime > 0.3f))
	{
		Action = EMorphAction::Jump;
		StatusStage = 3;
		Start(ActionPlay, bHeavy ? TEXT("land_heavy") : TEXT("jump_land"), 1.f);
		Transition(0.06f);
		Record(FString::Printf(TEXT("action %s"), bHeavy ? TEXT("land_heavy") : TEXT("jump_land")));
	}
	bAirborneFromJump = false;
	AirTime = 0.f;
}

void AMorphCharacter::OnMovementModeChanged(EMovementMode PrevMovementMode, uint8 PreviousCustomMode)
{
	Super::OnMovementModeChanged(PrevMovementMode, PreviousCustomMode);
	// walking off a ledge without jumping
	if (GetCharacterMovement()->IsFalling() && Status == EMorphStatus::None && Action != EMorphAction::Jump && !bAirborneFromJump
		&& Library && GetVelocity().Z <= 0.f)
	{
		FHitResult Floor;
		FCollisionQueryParams Params(SCENE_QUERY_STAT(MorphLedge), false, this);
		const FVector From = GetActorLocation();
		if (!GetWorld()->LineTraceSingleByChannel(Floor, From, From - FVector(0, 0, 92.f + 45.f), ECC_Visibility, Params))
		{
			CancelActionForStatus();
			Action = EMorphAction::Jump;
			StatusStage = 2;
			AirTime = 0.5f;
			Start(ActionPlay, TEXT("fall"), 1.f);
			Transition(0.2f);
			Record(TEXT("action fall"));
		}
	}
}

// ---------------------------------------------------------------- presentation
void AMorphCharacter::SetTeam(int32 NewTeam)
{
	Team = NewTeam & 1;
	const FLinearColor Color = FLinearColor(FColor(Team == 0 ? FColor(22, 210, 224) : FColor(255, 148, 23)));
	if (AccentMID)
	{
		AccentMID->SetVectorParameterValue(TEXT("TeamColor"), Color);
		AccentMID->SetScalarParameterValue(TEXT("IconSelect"), float(Team));
	}
	if (OutlineMID)
	{
		OutlineMID->SetVectorParameterValue(TEXT("Color"), Color);
		// the outline also differs in pattern: solid for team A, dashed for team B
		OutlineMID->SetScalarParameterValue(TEXT("Dashed"), float(Team));
	}
}

void AMorphCharacter::SetOutline(bool bEnable)
{
	bOutline = bEnable;
	OutlineMesh->SetVisibility(bEnable);
}

void AMorphCharacter::Drop(float Height)
{
	if (Status != EMorphStatus::None)
	{
		return;
	}
	CancelActionForStatus();
	SetActorLocation(GetActorLocation() + FVector(0.f, 0.f, Height), false, nullptr, ETeleportType::TeleportPhysics);
	GetCharacterMovement()->SetMovementMode(MOVE_Falling);
	bSecondaryReset = true;
}

bool AMorphCharacter::IsBeaconDeployed() const
{
	return WorldBeacon && WorldBeacon->IsVisible();
}

int32 AMorphCharacter::CountMorphTargets() const
{
	const USkeletalMesh* Asset = GetMesh() ? GetMesh()->GetSkeletalMeshAsset() : nullptr;
	return Asset ? Asset->GetMorphTargets().Num() : 0;
}

void AMorphCharacter::SetViewMode(EMorphViewMode Mode)
{
	ViewMode = Mode;
	for (int32 i = 0; i < BaseMaterials.Num(); ++i)
	{
		UMaterialInterface* Material = BaseMaterials[i];
		if (Mode != EMorphViewMode::Textured && ViewMaterials.IsValidIndex(int32(Mode) - 1) && ViewMaterials[int32(Mode) - 1])
		{
			Material = ViewMaterials[int32(Mode) - 1];
		}
		GetMesh()->SetMaterial(i, Material);
	}
}

void AMorphCharacter::SetForcedLOD(int32 LOD)
{
	ForcedLOD = FMath::Clamp(LOD, -1, 2);
	GetMesh()->SetForcedLOD(ForcedLOD + 1);
	OutlineMesh->SetForcedLOD(ForcedLOD + 1);
}

int32 AMorphCharacter::GetDisplayedLOD() const
{
	return GetMesh()->GetPredictedLODLevel();
}

// ---------------------------------------------------------------- description
FName AMorphCharacter::GetPrimaryClipId() const
{
	if (Status != EMorphStatus::None && StatusPlay.IsActive())
	{
		return StatusPlay.Clip->Id;
	}
	if (Action != EMorphAction::None && ActionPlay.IsActive())
	{
		return ActionPlay.Clip->Id;
	}
	return LocoName;
}

float AMorphCharacter::GetPrimaryClipTime() const
{
	if (Status != EMorphStatus::None && StatusPlay.IsActive())
	{
		return StatusPlay.Time;
	}
	if (Action != EMorphAction::None && ActionPlay.IsActive())
	{
		return ActionPlay.Time;
	}
	return bMoving ? Phase * GetPrimaryClipDuration() : Idle.Time;
}

float AMorphCharacter::GetPrimaryClipDuration() const
{
	const FMorphClip* Found = Library ? Library->Find(GetPrimaryClipId()) : nullptr;
	return Found ? Found->Duration : 0.f;
}

float AMorphCharacter::GetPrimaryPlayRate() const
{
	if (bStasis)
	{
		return 0.f;
	}
	if (Status != EMorphStatus::None)
	{
		return StatusPlay.Rate;
	}
	return Action != EMorphAction::None ? ActionPlay.Rate : LocoRate;
}

FString AMorphCharacter::DescribeState() const
{
	static const TCHAR* Statuses[] = { TEXT("none"), TEXT("dash"), TEXT("blink"), TEXT("stun"), TEXT("sleep"), TEXT("knockback"),
		TEXT("knockdown"), TEXT("knockup"), TEXT("respawn"), TEXT("death") };
	static const TCHAR* Actions[] = { TEXT("none"), TEXT("transition"), TEXT("social"), TEXT("dialogue"), TEXT("ranged"), TEXT("reload"),
		TEXT("melee"), TEXT("cast"), TEXT("channel"), TEXT("charge"), TEXT("deploy"), TEXT("uplink"), TEXT("jump"), TEXT("preview") };
	return FString::Printf(TEXT("status=%s action=%s locomotion=%s"), Statuses[int32(Status)], Actions[int32(Action)], *LocoName.ToString());
}
