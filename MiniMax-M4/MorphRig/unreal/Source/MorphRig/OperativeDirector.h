// Deterministic showcase sequence: drives the Operative through the major states.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "OperativeDirector.generated.h"

class AOperativeCharacter;

/** One scripted step of the showcase. */
USTRUCT()
struct MORPHRIG_API FMorphRigShowcaseStep
{
	GENERATED_BODY()

	/** Human readable step name (written into the trace). */
	UPROPERTY()
	FString Name;

	/** How long the step lasts, seconds. */
	UPROPERTY()
	float Duration = 1.f;

	/** Committed clip to play (empty = none). */
	UPROPERTY()
	FString CommittedClip;

	/** Upper body clip to play (empty = none). */
	UPROPERTY()
	FString UpperClip;

	/** Additive hit clip (empty = none). */
	UPROPERTY()
	FString HitClip;

	/** Scripted movement direction (forward, right). */
	UPROPERTY()
	FVector2D Move = FVector2D::ZeroVector;

	/** Scripted speed in cm/s. */
	UPROPERTY()
	float Speed = 0.f;

	/** Aim weight for this step. */
	UPROPERTY()
	float AimWeight = 0.f;

	/** Aim yaw / pitch in degrees. */
	UPROPERTY()
	float AimYaw = 0.f;

	UPROPERTY()
	float AimPitch = 0.f;

	/** Priority of the committed clip. */
	UPROPERTY()
	int32 Priority = 60;
};

/**
 * Runs a fixed, deterministic sequence and writes a state / event trace to
 * Saved/Logs/showcase_trace.txt.
 */
UCLASS()
class MORPHRIG_API AOperativeDirector : public AActor
{
	GENERATED_BODY()

public:
	AOperativeDirector();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

	/** Start the scripted sequence. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void StartSequence();

	/** True while the sequence is running. */
	UFUNCTION(BlueprintPure, Category = "MorphRig")
	bool IsRunning() const { return bRunning; }

	/** Quit the game when the sequence finishes (command line switch). */
	UPROPERTY()
	bool bQuitWhenDone = false;

	UPROPERTY()
	TObjectPtr<AOperativeCharacter> Operative;

protected:
	void BuildSteps();
	void ApplyStep(const FMorphRigShowcaseStep& Step);
	void WriteTrace(const FString& Line);
	void FlushTrace();

	TArray<FMorphRigShowcaseStep> Steps;
	int32 StepIndex = INDEX_NONE;
	float StepTime = 0.f;
	bool bRunning = false;
	double SequenceStartSeconds = 0.f;
	FString TracePath;
	FString TraceBuffer;
	int32 EventCursor = 0;
};
