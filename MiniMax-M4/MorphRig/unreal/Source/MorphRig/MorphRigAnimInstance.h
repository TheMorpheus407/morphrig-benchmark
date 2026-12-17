// Native animation controller for the MorphRig Operative.
//
// Design note (spec 9): an editor AnimBlueprint graph is not buildable from
// scripts, so the whole controller is implemented in C++ as a UAnimInstance
// subclass with a custom FAnimInstanceProxy that evaluates the clip set
// itself.  See MorphRigAnimProxy.cpp for the blend graph.
#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "MorphRigTypes.h"
#include "MorphRigAnimInstance.generated.h"

class UAnimSequence;
struct FMorphRigClipMeta;

/** One playing layer inside the controller (committed / upper / hit / manual / transition). */
USTRUCT(BlueprintType)
struct MORPHRIG_API FMorphRigLayerPlayer
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString ClipId;

	/** Playback position inside the clip, seconds. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float Time = 0.f;

	/** Position at the previous update, used for event range tests. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float PrevTime = 0.f;

	/** Current blend weight 0..1. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float Weight = 0.f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float TargetWeight = 0.f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	bool bActive = false;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	bool bFinished = false;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	bool bLoop = false;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	int32 Priority = 0;

	/** Incremented every time the clip wraps; events may re-fire once per pass. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	int32 PassId = 0;

	/** Indices of manifest events already fired during the current pass. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TSet<int32> FiredEvents;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float BlendIn = 0.15f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float BlendOut = 0.2f;
};

/** Per-foot ground adaptation target, produced by the character on the game thread. */
USTRUCT(BlueprintType)
struct MORPHRIG_API FMorphRigFootTarget
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	bool bValid = false;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FVector WorldLocation = FVector::ZeroVector;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FVector WorldNormal = FVector::UpVector;

	/** Extra pelvis offset requested by the IK solver, centimetres. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float PelvisOffsetZ = 0.f;
};

DECLARE_DYNAMIC_MULTICAST_DELEGATE_ThreeParams(FMorphRigEventSignature, const FString&, EventName, const FString&, ClipId, float, TimeS);

/**
 * Native animation controller for the Operative.
 *
 * Game thread: NativeUpdateAnimation advances the layer players, fires manifest
 * events exactly once per playback pass, drives the secondary motion springs and
 * builds the per-frame input snapshot.
 * Worker thread: the proxy evaluates the pose from that snapshot.
 */
UCLASS(Blueprintable, transient, hidecategories = (Object, AnimInstance))
class MORPHRIG_API UOperativeAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	UOperativeAnimInstance();

	//~ Begin UAnimInstance
	virtual void NativeInitializeAnimation() override;
	virtual void NativeUpdateAnimation(float DeltaSeconds) override;
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
	//~ End UAnimInstance

	// ------------------------------------------------------------------
	// Inputs written by the owning character (game thread).
	// ------------------------------------------------------------------

	/** Movement direction relative to the body: X = forward (-1..1), Y = right (-1..1). */
	UPROPERTY(BlueprintReadWrite, Category = "MorphRig")
	FVector2D MoveDirection = FVector2D::ZeroVector;

	/** Ground speed in cm/s. */
	UPROPERTY(BlueprintReadWrite, Category = "MorphRig")
	float SpeedCmS = 0.f;

	/** Aim yaw in degrees relative to the body (-60..60). */
	UPROPERTY(BlueprintReadWrite, Category = "MorphRig")
	float AimYawDeg = 0.f;

	/** Aim pitch in degrees relative to the body (-35..35). */
	UPROPERTY(BlueprintReadWrite, Category = "MorphRig")
	float AimPitchDeg = 0.f;

	/** 0 = no aim layer, 1 = full aim grid. */
	UPROPERTY(BlueprintReadWrite, Category = "MorphRig")
	float AimWeight = 0.f;

	/** Use the combat idle instead of the relaxed idle. */
	UPROPERTY(BlueprintReadWrite, Category = "MorphRig")
	bool bCombatStance = false;

	/** Injured presentation (wounded idle). */
	UPROPERTY(BlueprintReadWrite, Category = "MorphRig")
	bool bWounded = false;

	/** Action rate 0.5x .. 1.5x. */
	UPROPERTY(BlueprintReadWrite, Category = "MorphRig")
	float PlaybackRate = 1.f;

	/** World space point the eyes should look at (invalid => no look at). */
	UPROPERTY(BlueprintReadWrite, Category = "MorphRig")
	bool bHasLookAtTarget = false;

	UPROPERTY(BlueprintReadWrite, Category = "MorphRig")
	FVector LookAtTarget = FVector::ZeroVector;

	// ------------------------------------------------------------------
	// Public state, read by the HUD and the control panel.
	// ------------------------------------------------------------------

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	EOperativeAnimState AnimState = EOperativeAnimState::Idle;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString StateLabel = TEXT("Idle");

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString ActiveClipId;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float ActiveClipTime = 0.f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float ActiveClipDuration = 0.f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float ActiveClipPlaybackRate = 1.f;

	/** Most recent events (newest last), capped at 12 entries. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TArray<FMorphRigEventLogEntry> EventLog;

	/** Fired during the current frame; drained by the character every frame. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TArray<FMorphRigEventLogEntry> FrameEvents;

	/** Current expression preset id ("" = none). */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString ExpressionPreset;

	/** Current viseme id ("" = none). */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString ActiveViseme;

	/** Fired whenever the controller dispatches an event marker. */
	UPROPERTY(BlueprintAssignable, Category = "MorphRig")
	FMorphRigEventSignature OnAnimationEvent;

	// ------------------------------------------------------------------
	// Requests
	// ------------------------------------------------------------------

	/** Start a full body committed action.  Returns false when the current priority is higher. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	bool RequestCommittedAction(const FString& ClipId, int32 Priority, bool bForce = false);

	/** Start an upper body layered action. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	bool RequestUpperBodyAction(const FString& ClipId);

	/** Play an additive hit reaction. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	bool RequestHitReaction(const FString& ClipId);

	/** Play a short full body transition (start / stop / turn / land). */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	bool RequestTransition(const FString& ClipId);

	/** Play any manifest clip directly (browser).  bLoop drives the loop mode. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	bool PlayDirect(const FString& ClipId, bool bLoop);

	/** Stop the browser clip and fall back to locomotion. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void StopDirect();

	/** Cancel the committed action (used by interrupt rules). */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void CancelCommittedAction();

	/** Reset the controller to the idle state. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void ResetController();

	/** True while a committed action is running. */
	UFUNCTION(BlueprintPure, Category = "MorphRig")
	bool IsCommittedActionActive() const { return Committed.bActive; }

	UFUNCTION(BlueprintPure, Category = "MorphRig")
	FString GetCommittedClipId() const { return Committed.ClipId; }

	// ------------------------------------------------------------------
	// Face control
	// ------------------------------------------------------------------

	/** Set one face channel value (0..1 or -1..1 depending on the channel). */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Face")
	void SetFaceChannel(const FString& Channel, float Value);

	UFUNCTION(BlueprintCallable, Category = "MorphRig|Face")
	float GetFaceChannel(const FString& Channel) const;

	/** Apply an expression preset ("expr_neutral", "expr_joy", ...). */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Face")
	void SetExpressionPreset(const FString& PresetId);

	/** Apply a viseme ("vis_AA", ...). */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Face")
	void SetViseme(const FString& VisemeId);

	UFUNCTION(BlueprintPure, Category = "MorphRig|Face")
	FString GetExpressionPreset() const { return ExpressionPreset; }

	UFUNCTION(BlueprintPure, Category = "MorphRig|Face")
	FString GetViseme() const { return ActiveViseme; }

	/** All face channel names, in manifest order. */
	UFUNCTION(BlueprintPure, Category = "MorphRig|Face")
	TArray<FString> GetFaceChannelNames() const;

	UFUNCTION(BlueprintPure, Category = "MorphRig|Face")
	TArray<FString> GetExpressionPresetNames() const;

	UFUNCTION(BlueprintPure, Category = "MorphRig|Face")
	TArray<FString> GetVisemeNames() const;

	// ------------------------------------------------------------------
	// Data handed to the proxy (worker thread).
	// ------------------------------------------------------------------

	/** Per frame snapshot consumed by the animation proxy. */
	UPROPERTY()
	FMorphRigAnimFrame Frame;

	/** Foot IK ground targets, left then right. */
	UPROPERTY()
	FMorphRigFootTarget FootTargets[2];

	/** Secondary motion local rotation offsets, radians (x = pitch, y = yaw, z = roll). */
	UPROPERTY()
	TArray<FVector> SecondaryOffsets;

	/** Face channel values in manifest order. */
	UPROPERTY()
	TArray<float> FaceChannelValues;

	/** Set by the game thread when the committed layer is replaced (interrupt blend). */
	UPROPERTY()
	bool bCommittedInterrupted = false;

	/** Set by the game thread when the whole controller should snap (teleport). */
	UPROPERTY()
	bool bTeleportRequested = false;

	/** The forearm blade is extended (blade_01 translated along its local +Y). */
	UPROPERTY()
	bool bBladeExtended = false;

	// ------------------------------------------------------------------
	// Internal
	// ------------------------------------------------------------------

	UPROPERTY()
	FMorphRigLayerPlayer Committed;

	UPROPERTY()
	FMorphRigLayerPlayer Upper;

	UPROPERTY()
	FMorphRigLayerPlayer Hit;

	UPROPERTY()
	FMorphRigLayerPlayer Manual;

	UPROPERTY()
	FMorphRigLayerPlayer Transition;

	/** User authored face channel values. */
	UPROPERTY()
	TMap<FString, float> FaceUserValues;

private:
	void AdvanceLayer(FMorphRigLayerPlayer& Layer, float DeltaSeconds, float Rate);
	void FireEventsInRange(FMorphRigLayerPlayer& Layer, const FMorphRigClipMeta& Clip, float From, float To);
	void DispatchEvent(const FString& EventName, const FString& ClipId, float TimeS);
	void UpdateSecondaryMotion(float DeltaSeconds);
	void RebuildFaceChannels();
	void UpdatePublicState();
	void AccumulateFaceChannel(const FString& ChannelName, float Value);

	/** Last known world rotation of the parents of the secondary chains. */
	UPROPERTY()
	TMap<FString, FQuat> SecondaryParentRotation;

	UPROPERTY()
	TMap<FString, FVector> SecondarySpringOffset;

	UPROPERTY()
	TMap<FString, FVector> SecondarySpringVelocity;

	double EventClockS = 0.0;
};
