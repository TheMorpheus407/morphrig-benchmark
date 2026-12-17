// MorphRig shared types: manifest records, face rig records and runtime state enums.
#pragma once

#include "CoreMinimal.h"
#include "MorphRigTypes.generated.h"

class UAnimSequence;

/** High level animation state of the Operative.  Mirrors the documented priority ladder. */
UENUM(BlueprintType)
enum class EOperativeAnimState : uint8
{
	Idle				UMETA(DisplayName = "Idle"),
	Locomotion			UMETA(DisplayName = "Locomotion"),
	Aim				UMETA(DisplayName = "Aim"),
	UpperBodyAction		UMETA(DisplayName = "Upper Body Action"),
	CommittedAction		UMETA(DisplayName = "Committed Action"),
	Stunned			UMETA(DisplayName = "Stunned"),
	Sleeping			UMETA(DisplayName = "Sleeping"),
	Knockup			UMETA(DisplayName = "Knockup"),
	Knockdown			UMETA(DisplayName = "Knockdown"),
	Prone				UMETA(DisplayName = "Prone"),
	GettingUp			UMETA(DisplayName = "Getting Up"),
	Dead				UMETA(DisplayName = "Dead"),
	Respawning			UMETA(DisplayName = "Respawning"),
	Dashing			UMETA(DisplayName = "Dashing"),
	Blinking			UMETA(DisplayName = "Blinking"),
	Airborne			UMETA(DisplayName = "Airborne")
};

/**
 * Priority of a requested state.  Higher wins; equal priority does not interrupt.
 * Plain enum (not reflected): the controller compares plain integers.
 */
enum class EOperativeStatePriority : int32
{
	Locomotion		= 10,
	Transition		= 20,	// start / stop / turn / land
	UpperBody		= 40,	// ranged, casts, reload, dialogue, emotes
	Committed		= 60,	// melee, charge, deploy, uplink, channel
	Disabled		= 80,	// stun, sleep, knockup, knockdown, prone
	Terminal		= 100	// death
};

/** Which body region a clip drives. */
UENUM(BlueprintType)
enum class EOperativeClipLayer : uint8
{
	FullBody,
	UpperBody,
	Additive
};

/** Camera inspection modes exposed by the showcase. */
UENUM(BlueprintType)
enum class EOperativeViewMode : uint8
{
	ThirdPerson		UMETA(DisplayName = "Third Person"),
	FrontFullBody	UMETA(DisplayName = "Front Full Body"),
	SideFullBody	UMETA(DisplayName = "Side Full Body"),
	TopDown			UMETA(DisplayName = "Top Down"),
	FaceCloseUp		UMETA(DisplayName = "Face Close Up")
};

/** Team accent variants. */
UENUM(BlueprintType)
enum class EOperativeTeam : uint8
{
	TeamA,
	TeamB
};

/** A single event marker declared by the animation manifest. */
USTRUCT(BlueprintType)
struct MORPHRIG_API FMorphRigEvent
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString Name;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float TimeS = 0.f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TMap<FString, FString> Data;
};

/** Manifest record for one named animation entry. */
USTRUCT(BlueprintType)
struct MORPHRIG_API FMorphRigClipMeta
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString Id;

	/** loop | one_shot | additive | pose */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString Form;

	/** in_place | root_motion */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString RootMotion;

	/** full_body | upper_body | additive */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString Layer;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString UnrealAsset;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString ExportFile;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float DurationS = 0.f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float BlendInS = 0.15f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float BlendOutS = 0.2f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float NominalSpeedCmS = 0.f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	bool bLoop = false;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	bool bPlaceholder = false;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TArray<FMorphRigEvent> Events;

	/** Resolved asset; null when the manifest entry could not be found in the project. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TObjectPtr<UAnimSequence> Sequence = nullptr;
};

/** A map of face channel name to weight (used for presets and visemes). */
USTRUCT(BlueprintType)
struct MORPHRIG_API FMorphRigFaceWeightMap
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TMap<FString, float> Weights;
};

/** One face control channel. */
USTRUCT(BlueprintType)
struct MORPHRIG_API FMorphRigFaceChannel
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString Name;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float Min = 0.f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float Max = 1.f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString Description;
};


/** Per frame snapshot handed from the anim instance (game thread) to the proxy (worker thread). */
USTRUCT()
struct MORPHRIG_API FMorphRigAnimFrame
{
	GENERATED_BODY()

	UPROPERTY() FVector2D MoveDirection = FVector2D::ZeroVector;
	UPROPERTY() float SpeedCmS = 0.f;
	UPROPERTY() float AimYawDeg = 0.f;
	UPROPERTY() float AimPitchDeg = 0.f;
	UPROPERTY() float AimWeight = 0.f;
	UPROPERTY() bool bCombatStance = false;
	UPROPERTY() bool bWounded = false;
	UPROPERTY() float PlaybackRate = 1.f;
	UPROPERTY() bool bHasLookAtTarget = false;
	UPROPERTY() FVector LookAtTarget = FVector::ZeroVector;

	UPROPERTY() FString CommittedClip;
	UPROPERTY() float CommittedTime = 0.f;
	UPROPERTY() float CommittedWeight = 0.f;

	UPROPERTY() FString UpperClip;
	UPROPERTY() float UpperTime = 0.f;
	UPROPERTY() float UpperWeight = 0.f;

	UPROPERTY() FString HitClip;
	UPROPERTY() float HitTime = 0.f;
	UPROPERTY() float HitWeight = 0.f;

	UPROPERTY() FString ManualClip;
	UPROPERTY() float ManualTime = 0.f;
	UPROPERTY() float ManualWeight = 0.f;
	UPROPERTY() bool bManualLoop = false;

	UPROPERTY() FString TransitionClip;
	UPROPERTY() float TransitionTime = 0.f;
	UPROPERTY() float TransitionWeight = 0.f;

	UPROPERTY() TArray<float> FaceChannelValues;

	UPROPERTY() bool bCommittedInterrupted = false;
	UPROPERTY() bool bTeleportRequested = false;

	/** The forearm blade is extended. */
	UPROPERTY() bool bBladeExtended = false;
};

/** One fired event, kept for the HUD event log. */
USTRUCT(BlueprintType)
struct MORPHRIG_API FMorphRigEventLogEntry
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString EventName;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString ClipId;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float TimeS = 0.f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float WorldTimeS = 0.f;
};
