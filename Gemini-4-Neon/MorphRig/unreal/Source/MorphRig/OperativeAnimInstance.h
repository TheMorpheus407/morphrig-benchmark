#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimInstanceProxy.h"
#include "Animation/AnimSequence.h"
#include "OperativeAnimInstance.generated.h"

UENUM(BlueprintType)
enum class EOperativeAnimState : uint8
{
	Locomotion,
	JumpStart,
	JumpAir,
	Fall,
	JumpLand,
	LandHeavy,
	Dash,
	BlinkOut,
	BlinkIn,
	Melee,
	CastGround,
	ChannelStart,
	ChannelLoop,
	ChannelEnd,
	ChannelInterrupt,
	ChargeStart,
	ChargeHold,
	ChargeRelease,
	ChargeCancel,
	Deploy,
	UplinkStart,
	UplinkLoop,
	UplinkEnd,
	UplinkCancel,
	StunStart,
	StunLoop,
	StunEnd,
	Knockback,
	KnockupStart,
	KnockupAir,
	KnockdownFront,
	KnockdownBack,
	ProneFront,
	ProneBack,
	GetupFront,
	GetupBack,
	SleepStart,
	SleepLoop,
	SleepEnd,
	DeathFront,
	DeathBack,
	DeadFront,
	DeadBack,
	Respawn,
	Social,
	Dialogue,
	BrowserPreview
};

struct FOperativeMarkerEvent
{
	FName ClipId;
	FName MarkerName;
	float ClipTime = 0.0f;
	double WorldTime = 0.0;
};

struct FAnimClipMarkerDef
{
	float Time = 0.0f;
	FName Name;
};

struct FOperativeAnimProxy : public FAnimInstanceProxy
{
	FOperativeAnimProxy() = default;
	explicit FOperativeAnimProxy(UAnimInstance* InInstance) : FAnimInstanceProxy(InInstance) {}

	virtual void PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds) override;
	virtual bool Evaluate(FPoseContext& Output) override;

	// Evaluated snapshot copied safely on game thread during PreUpdate
	TMap<FName, TObjectPtr<UAnimSequence>> Clips;

	// Primary state clip + cross-fade previous clip
	FName ActiveClip = FName("idle_combat");
	float ActiveTime = 0.0f;
	bool bActiveLoop = true;

	FName PrevClip = NAME_None;
	float PrevTime = 0.0f;
	bool bPrevLoop = false;
	float CrossFadeAlpha = 1.0f; // 0 = Prev, 1 = Active

	// Locomotion blending params
	bool bUseLocomotionBlend = true;
	bool bWoundedIdle = false;
	bool bRelaxedIdle = false;
	float SpeedCmS = 0.0f;
	float MoveAngleDeg = 0.0f; // 0 = Forward, -90 = Left, +90 = Right, +/-180 = Backward
	float LocoPhase = 0.0f;    // Normalized [0, 1) foot-sync phase!

	// Upper-body overlay (moving ranged_fire / ranged_burst / reload / cast_directional / cast_self)
	FName UpperClip = NAME_None;
	float UpperTime = 0.0f;
	float UpperWeight = 0.0f;

	// 3x3 AimOffset layer (yaw -60..+60, pitch -35..+35)
	bool bEnableAimOffset = true;
	float AimYawDeg = 0.0f;
	float AimPitchDeg = 0.0f;
	float AimWeight = 0.85f;

	// Directional additive hit layer
	FName AdditiveHitClip = NAME_None;
	float AdditiveHitTime = 0.0f;
	float AdditiveHitWeight = 0.0f;

	// Ground Foot IK (slope <= 20 deg, steps <= 20 cm)
	bool bEnableFootIK = true;
	float PelvisZOffsetCm = 0.0f;
	float LeftFootZOffsetCm = 0.0f;
	float RightFootZOffsetCm = 0.0f;
	FRotator LeftFootRotOffset = FRotator::ZeroRotator;
	FRotator RightFootRotOffset = FRotator::ZeroRotator;

	// Damped-spring secondary motion angles (degrees)
	FVector2D CableSpringDeg = FVector2D::ZeroVector;
	FVector2D HairSpringDeg = FVector2D::ZeroVector;

	// Live facial rig overrides (individual L/R, visemes, eye look!)
	bool bFacialOverrideActive = false;
	TMap<FName, float> FacialMorphOverrides;
	float EyeLookYawDeg = 0.0f;
	float EyeLookPitchDeg = 0.0f;

	// Stasis freeze
	bool bStasisFrozen = false;

private:
	void SampleClip(FName ClipId, float TimeSec, bool bLoop, FCompactPose& OutPose, FBlendedCurve& OutCurve, UE::Anim::FStackAttributeContainer& OutAttr) const;
	void EvaluateLocomotion8Dir(FCompactPose& OutPose, FBlendedCurve& OutCurve, UE::Anim::FStackAttributeContainer& OutAttr) const;
	void EvaluateAimGrid3x3(FCompactPose& OutPose, FBlendedCurve& OutCurve, UE::Anim::FStackAttributeContainer& OutAttr) const;
	void ApplyUpperBodyBlend(FCompactPose& BasePose, FBlendedCurve& BaseCurve, const FCompactPose& UpperPose, const FBlendedCurve& UpperCurve, float Weight) const;
	void ApplyGroundFootIK(FCompactPose& InOutPose) const;
	void ApplySecondarySpringsAndEyes(FCompactPose& InOutPose) const;
};

UCLASS()
class MORPHRIG_API UOperativeAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	virtual void NativeInitializeAnimation() override;
	virtual void NativeUpdateAnimation(float DeltaSeconds) override;
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
	virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy) override;

	// Load all 96 AnimSequences and register manifest markers
	void LoadAll96Animations();

	// State queries & telemetry
	EOperativeAnimState GetState() const { return CurrentState; }
	FString GetStateName() const;
	FName GetCurrentClipId() const { return CurrentClipId; }
	float GetCurrentClipTime() const { return CurrentClipTime; }
	float GetCurrentClipDuration() const;
	float GetPlaybackRate() const { return PlaybackRate; }
	void SetPlaybackRate(float Rate) { PlaybackRate = FMath::Clamp(Rate, 0.5f, 1.5f); }
	const TArray<FName>& GetAll96ClipIds() const { return AllClipIds; }
	const TArray<FOperativeMarkerEvent>& GetRecentMarkers() const { return RecentMarkers; }

	// High-level state & layer triggers (enforces priority hierarchy & smooth mid-clip interrupts!)
	bool TriggerFullBodyState(EOperativeAnimState NewState, FName ClipId, bool bLoop, float BlendSec = 0.14f, int32 OverridePriority = -1);
	void TriggerUpperBodyAction(FName ClipId);
	void TriggerAdditiveHit(FName HitClipId);
	void PlayBrowserClip(FName ClipId, bool bLoop);
	void StopBrowserPreview();
	void InterruptCurrentAction();
	void TriggerDeath(bool bFront);
	void TriggerRespawn();
	void ResetToIdle();

	// Interactive locomotion / status / aim / IK inputs set by AOperativeCharacter
	void SetLocomotionInput(float InSpeedCmS, float InMoveAngleDeg, bool bInAir, float InFallTime);
	void SetAimAngles(float InYawDeg, float InPitchDeg, float InWeight = 0.85f);
	void SetFootIKData(bool bEnable, float InPelvisZ, float InLeftZ, float InRightZ, FRotator InLeftRot, FRotator InRightRot);
	void SetWoundedIdle(bool bWounded) { bWoundedIdle = bWounded; }
	void SetRelaxedIdle(bool bRelaxed) { bRelaxedIdle = bRelaxed; }
	void SetStasis(bool bFrozen) { bStasisFrozen = bFrozen; }

	// Facial rig controls (all 7 presets + individual L/R morphs + all 11 visemes + eye look!)
	void ApplyFacialPreset(FName PresetName);
	void SetFacialMorph(FName MorphName, float Value);
	float GetFacialMorph(FName MorphName) const;
	void SetEyeLook(float YawDeg, float PitchDeg);
	void ClearFacialOverrides();
	bool IsFacialOverrideActive() const { return bFacialOverrideActive; }

	// Root motion delta extracted on this frame (only non-zero during dash_f/b/l/r!)
	FVector ConsumeRootMotionDeltaCm();

	// Delegate callback for gameplay/showcase events (deploy spawn, blink teleport, trace logging)
	TFunction<void(const FOperativeMarkerEvent&)> OnMarkerFired;

	static int32 GetStatePriority(EOperativeAnimState State);

protected:
	friend struct FOperativeAnimProxy;

	FOperativeAnimProxy* AnimProxy = nullptr;

	UPROPERTY(Transient)
	TMap<FName, TObjectPtr<UAnimSequence>> ClipMap;

	TArray<FName> AllClipIds;
	TMap<FName, TArray<FAnimClipMarkerDef>> MarkerMap;
	TMap<FName, bool> LoopClipMap;

	EOperativeAnimState CurrentState = EOperativeAnimState::Locomotion;
	FName CurrentClipId = FName("idle_combat");
	float CurrentClipTime = 0.0f;
	bool bCurrentLoop = true;
	uint64 PlayInstanceCounter = 1;
	uint64 ActiveInstanceId = 1;
	TSet<int32> FiredMarkersThisLoop;

	// Cross-fade state
	FName PrevClipId = NAME_None;
	float PrevClipTime = 0.0f;
	bool bPrevLoop = false;
	float BlendDuration = 0.14f;
	float BlendElapsed = 0.14f;

	// Locomotion state
	float SpeedCmS = 0.0f;
	float MoveAngleDeg = 0.0f;
	float LocoPhase = 0.0f;
	float PrevLocoPhase = 0.0f;
	bool bInAir = false;
	float AirTime = 0.0f;
	bool bWoundedIdle = false;
	bool bRelaxedIdle = false;
	bool bStasisFrozen = false;
	bool bBrowserMode = false;
	float PlaybackRate = 1.0f;

	// Upper-body overlay (moving fire / burst / reload / cast_directional / cast_self)
	FName UpperClipId = NAME_None;
	float UpperClipTime = 0.0f;
	float UpperWeight = 0.0f;
	uint64 UpperInstanceId = 0;
	TSet<int32> FiredUpperMarkers;

	// AimOffset
	float AimYawDeg = 0.0f;
	float AimPitchDeg = 0.0f;
	float AimWeight = 0.85f;

	// Additive hit layer
	FName AdditiveClipId = NAME_None;
	float AdditiveTime = 0.0f;
	float AdditiveWeight = 0.0f;

	// Foot IK state
	bool bEnableFootIK = true;
	float PelvisZOffsetCm = 0.0f;
	float LeftFootZOffsetCm = 0.0f;
	float RightFootZOffsetCm = 0.0f;
	FRotator LeftFootRotOffset = FRotator::ZeroRotator;
	FRotator RightFootRotOffset = FRotator::ZeroRotator;

	// Damped-spring secondary motion state
	FVector PrevOwnerVel = FVector::ZeroVector;
	FVector2D CableAngleDeg = FVector2D::ZeroVector;
	FVector2D CableVelDeg = FVector2D::ZeroVector;
	FVector2D HairAngleDeg = FVector2D::ZeroVector;
	FVector2D HairVelDeg = FVector2D::ZeroVector;

	// Facial rig overrides
	bool bFacialOverrideActive = false;
	TMap<FName, float> FacialMorphOverrides;
	float EyeLookYawDeg = 0.0f;
	float EyeLookPitchDeg = 0.0f;

	// Root motion accumulator
	FVector PendingRootMotionCm = FVector::ZeroVector;

	// Rolling event marker log for HUD & trace
	TArray<FOperativeMarkerEvent> RecentMarkers;

	void BuildMarkerTable();
	void CheckAndFireMarkers(FName ClipId, float PrevTime, float NewTime, TSet<int32>& FiredSet);
	void EmitMarker(FName ClipId, FName MarkerName, float ClipTime);
	void AdvanceStateMachineCompletion();
};
