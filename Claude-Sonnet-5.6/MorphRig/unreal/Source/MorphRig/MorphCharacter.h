#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "MorphTypes.h"
#include "MorphAnimInstance.h"
#include "MorphCharacter.generated.h"

class UMorphClipLibrary;
class UStaticMeshComponent;
class UTextRenderComponent;
class UAudioComponent;
class UMaterialInterface;
class UMaterialInstanceDynamic;

/** Body states that override everything else, ordered by priority (see animation_state_contract.md). */
UENUM()
enum class EMorphStatus : uint8
{
	None, Dash, Blink, Stun, Sleep, Knockback, Knockdown, Knockup, Respawn, Death
};

/** Player actions (below every status). */
UENUM()
enum class EMorphAction : uint8
{
	None, Transition, Social, Dialogue, Ranged, Reload, Melee, Cast, Channel, Charge, Deploy, Uplink, Jump, Preview
};

enum class EMorphViewMode : uint8 { Textured, Clay, Normals, Wireframe };
enum class EMorphIdle : uint8 { Relaxed, Combat, Wounded };

/** One running instance of a clip. A new instance gets a new serial, so its markers fire exactly once. */
struct FMorphPlayback
{
	const FMorphClip* Clip = nullptr;
	float Time = 0.f;
	float Rate = 1.f;
	bool bStarted = false;
	bool bFinished = false;
	uint32 Serial = 0;

	bool IsActive() const { return Clip != nullptr; }
	void Start(const FMorphClip* InClip, float InRate, uint32 InSerial);
	void Stop() { Clip = nullptr; }
	/** Advance by Dt seconds of game time, appending every marker crossed. */
	void Advance(float Dt, TArray<FName>& OutEvents);
	FMorphSample Sample(float Weight = 1.f) const;
};

struct FMorphLogEntry
{
	double Time;
	FString Text;
};

UCLASS()
class AMorphCharacter : public ACharacter
{
	GENERATED_BODY()

public:
	AMorphCharacter();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void Landed(const FHitResult& Hit) override;
	virtual void OnMovementModeChanged(EMovementMode PrevMovementMode, uint8 PreviousCustomMode = 0) override;

	// ---------------- input from the player controller / showcase ----------------
	void SetMoveInput(const FVector& WorldDirection) { MoveInput = WorldDirection.GetClampedToMaxSize(1.f); }
	void SetAimPoint(const FVector& Point) { AimPoint = Point; bHasAimPoint = true; }
	void SetAimAngles(float YawDeg, float PitchDeg);
	void SetAimHeld(bool bHeld) { bAimHeld = bHeld; }
	void SetFaceMovement(bool bEnable) { bFaceMovement = bEnable; }
	void SetFacingYaw(float Yaw) { DesiredYaw = Yaw; }
	float GetDesiredYaw() const { return DesiredYaw; }
	void SetGait(int32 NewGait) { Gait = FMath::Clamp(NewGait, 0, 2); }
	void SetIdle(EMorphIdle Variant) { IdleVariant = Variant; }
	void ClearAimPoint() { bHasAimPoint = false; AimYaw = FMath::FInterpTo(AimYaw, 0.f, 1.f / 60.f, 10.f); AimPitch = FMath::FInterpTo(AimPitch, 0.f, 1.f / 60.f, 10.f); }
	/** Teleport straight up to demonstrate the long fall and the heavy landing. */
	void Drop(float Height);
	void ResetSecondary() { bSecondaryReset = true; }
	void SetActionRate(float Rate) { ActionRate = FMath::Clamp(Rate, 0.5f, 1.5f); }
	float GetActionRate() const { return ActionRate; }

	bool RequestJump();
	bool RequestDash(int32 Direction); // 0 f, 1 b, 2 l, 3 r
	bool RequestBlink();
	bool RequestMelee();
	bool RequestRanged(bool bBurst);
	bool RequestReload();
	bool RequestCast(int32 Kind); // 0 directional, 1 ground, 2 self
	bool RequestChannel();        // start, or release when channelling
	void InterruptChannelOrCharge();
	bool RequestCharge();         // start, or release when charging
	bool RequestDeploy();
	bool RequestUplink();
	bool RequestSocial(FName ClipId);
	bool RequestDialogue();
	bool RequestTransition(FName ClipId); // start_f, stop_f, turn_*, pivot_*
	void RequestHit(FName Direction);     // hit_f/b/l/r
	bool RequestStun();
	bool RequestSleep();
	bool RequestKnockback();
	bool RequestKnockup();
	bool RequestKnockdown(bool bFromFront);
	bool RequestDeath(bool bFromFront);
	bool RequestRespawn();
	void ResetCharacter();
	/** Browser preview: plays any clip as is (poses and loops are held). */
	bool PreviewClip(FName ClipId);
	void StopPreview();

	// flags that restrict without their own locomotion clips
	bool bRooted = false, bSilenced = false, bDisarmed = false, bStasis = false, bFeared = false, bCharmed = false,
		bTaunted = false;
	FVector ControlSource = FVector::ZeroVector;

	// ---------------- presentation ----------------
	void SetTeam(int32 NewTeam);
	int32 GetTeam() const { return Team; }
	void SetOutline(bool bEnable);
	bool GetOutline() const { return bOutline; }
	void SetViewMode(EMorphViewMode Mode);
	EMorphViewMode GetViewMode() const { return ViewMode; }
	void SetForcedLOD(int32 LOD); // -1 auto
	int32 GetForcedLOD() const { return ForcedLOD; }
	int32 GetDisplayedLOD() const;

	// face panel
	TMap<FName, float> FaceOverrides; // morph names, "jawOpen", viseme and expression names
	float EyeYawL = 0.f, EyePitchL = 0.f, EyeYawR = 0.f, EyePitchR = 0.f;
	float LookAtWeight = 1.f;
	bool bPonytail = true;
	bool bFootIK = true;
	bool bIsBot = false;

	// ---------------- state for UI, traces and tests ----------------
	UMorphClipLibrary* GetLibrary() const { return Library; }
	FString DescribeState() const;
	FName GetPrimaryClipId() const;
	float GetPrimaryClipTime() const;
	float GetPrimaryClipDuration() const;
	float GetPrimaryPlayRate() const;
	EMorphStatus GetStatus() const { return Status; }
	EMorphAction GetAction() const { return Action; }
	bool IsDead() const { return Status == EMorphStatus::Death; }
	bool IsChannelling() const { return Action == EMorphAction::Channel; }
	const TArray<FMorphLogEntry>& GetLog() const { return Log; }
	int32 GetAmmo() const { return Ammo; }
	float GetAimYaw() const { return AimYaw; }
	float GetAimPitch() const { return AimPitch; }
	FVector GetBoneLocation(FName Bone) const;
	FName GetLocomotionName() const { return LocoName; }
	bool IsPlanted(int32 Side) const { return bPlanted[Side & 1]; }
	bool IsBeaconDeployed() const;
	bool IsAiming() const { return bAimHeld && AimAlpha > 0.5f; }
	/** Angle between the emitter and the aim direction when the last muzzle marker fired. */
	float GetLastMuzzleError() const { return LastMuzzleError; }
	FName GetAdditiveClipId() const { return Hits.Num() && Hits.Last().IsActive() ? Hits.Last().Clip->Id : FName(); }
	int32 CountMorphTargets() const;
	float GetMouthActivity() const { return MouthActivity; }
	/** True once after a speech clip fired its audio marker (used to sync recordings). */
	bool ConsumeAudioStarted() { const bool b = bAudioStarted; bAudioStarted = false; return b; }
	TFunction<void(const FString&)> OnTrace;

private:
	UPROPERTY() TObjectPtr<UMorphClipLibrary> Library;
	UPROPERTY() TObjectPtr<USkeletalMeshComponent> OutlineMesh;
	UPROPERTY() TObjectPtr<UTextRenderComponent> StatusText;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> WorldBeacon;
	UPROPERTY() TObjectPtr<UAudioComponent> Voice;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Beam;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Orb;
	UPROPERTY() TArray<TObjectPtr<UMaterialInterface>> BaseMaterials;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> AccentMID;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> OutlineMID;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> BeamMID;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> OrbMID;
	UPROPERTY() TArray<TObjectPtr<UMaterialInterface>> ViewMaterials; // clay, normals, wireframe

	// ---- locomotion
	FVector MoveInput = FVector::ZeroVector;
	int32 Gait = 1;
	EMorphIdle IdleVariant = EMorphIdle::Relaxed;
	FMorphPlayback Idle;
	float Phase = 0.f;
	TArray<FMorphSample> LocoSamples;
	FName LocoName = TEXT("idle_relaxed");
	float LocoRate = 1.f;
	bool bMoving = false;
	bool bWasRunningForward = false;
	float StillTime = 0.f;

	// ---- status and actions
	EMorphStatus Status = EMorphStatus::None;
	EMorphAction Action = EMorphAction::None;
	FMorphPlayback StatusPlay;
	FMorphPlayback ActionPlay;
	TArray<FMorphPlayback> Hits;
	float StatusTimer = 0.f;
	int32 StatusStage = 0;
	float ActionTimer = 0.f;
	float SinceActionStart = 0.f;
	bool bMoveReleased = true;
	bool bRecoilOnly = false;
	float LastMuzzleError = 0.f;
	bool bHitFromFront = true;
	bool bBufferedRelease = false;
	bool bAirborneFromJump = false;
	float AirTime = 0.f;
	int32 ComboQueued = 0;
	int32 Ammo = 6;
	bool bCellOut = false;
	bool bHitWindow = false;
	TSet<TWeakObjectPtr<AActor>> HitThisSwing;

	// ---- nominal travel of the running clip
	float TravelYaw = 0.f;

	// ---- aim and facing
	FVector AimPoint = FVector::ZeroVector;
	bool bHasAimPoint = false;
	bool bAimHeld = false;
	bool bFaceMovement = false;
	float DesiredYaw = 0.f;
	float AimYaw = 0.f, AimPitch = 0.f;
	float AimAlpha = 0.f;
	float ActionRate = 1.f;

	// ---- ground adaptation
	float FootOffsetZ[2] = { 0.f, 0.f };
	float FootGroundZ[2] = { 0.f, 0.f }; // world height of the support under each foot
	FVector FootNormals[2] = { FVector::UpVector, FVector::UpVector };
	float PelvisOffsetZ = 0.f;
	bool bLocked[2] = { false, false };
	float LockWeight[2] = { 0.f, 0.f };
	FVector LockWorld[2];

	// ---- appearance / events
	int32 Team = 0;
	bool bOutline = false;
	int32 ForcedLOD = -1;
	float BeaconTimer = 0.f;
	EMorphViewMode ViewMode = EMorphViewMode::Textured;
	bool bAudioStarted = false;
	float MouthActivity = 0.f;
	float LidPitch = 0.f;
	bool bPlanted[2] = { false, false };
	FVector LastBladeTip = FVector::ZeroVector;
	FVector LastBladeBase = FVector::ZeroVector;
	float StepSmooth = 0.f;
	FVector PreviousLocation = FVector::ZeroVector;
	float TeleportHide = 0.f;
	float BeamTime = -1.f;
	float OrbCharge = -1.f;
	TArray<FMorphLogEntry> Log;
	uint32 NextSerial = 1;
	int32 TransitionSerial = 0;
	float TransitionTime = 0.18f;
	bool bTransitionUpper = false;
	uint32 LastSignature = 0;
	bool bSecondaryReset = true;

	const FMorphClip* Clip(FName Id) const;
	void Start(FMorphPlayback& Play, FName Id, float Rate = 1.f);
	bool CanAct(EMorphAction NewAction) const;
	bool BeginAction(EMorphAction NewAction, FName Id, float Blend = 0.14f, float Rate = -1.f);
	void EndAction(float Blend = 0.2f);
	bool BeginStatus(EMorphStatus NewStatus, FName Id, float Blend = 0.12f);
	void EndStatus(float Blend = 0.25f);
	void CancelActionForStatus();
	void Transition(float Time, bool bUpperOnly = false);
	bool IsUpperBodyAction() const;
	bool MovementAllowed() const;
	float SpeedLimit() const;

	void UpdateControl(float Dt);
	void UpdateStatus(float Dt);
	void UpdateAction(float Dt);
	void UpdateLocomotion(float Dt);
	void UpdateFacing(float Dt);
	void UpdateTravel(const FMorphPlayback& Play);
	bool TravelDrive(float Dt, FVector& OutVelocity) const;
	void UpdateStepSmoothing(float Dt);
	void UpdateRootMotion(const FMorphPlayback& Play, float PreviousTime);
	void UpdateAim(float Dt);
	void UpdateFeet(float Dt);
	void UpdateFace();
	void UpdateEffects(float Dt);
	void BuildRequest(float Dt);
	void HandleEvent(const FMorphPlayback& Play, FName Event);
	void Record(const FString& Text);
	void RestoreProps();
	void RecallBeacon();
	FVector MuzzleLocation() const;
	FVector AimDirection() const;
};
