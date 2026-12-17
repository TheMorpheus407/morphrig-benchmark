// The MorphRig Operative character: movement, states, props, camera and input.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "MorphRigTypes.h"
#include "OperativeCharacter.generated.h"

class UOperativeAnimInstance;
class USpringArmComponent;
class UCameraComponent;
class UStaticMeshComponent;
class UMaterialInterface;
class UMaterialInstanceDynamic;
class UPrimitiveComponent;

/**
 * The showcase Operative.
 *
 * All input is polled in Tick (no input assets): the player controller is asked
 * whether a key is down / was just pressed.  The animation state machine lives
 * in UOperativeAnimInstance; this actor feeds it and reacts to its events.
 */
UCLASS()
class MORPHRIG_API AOperativeCharacter : public ACharacter
{
	GENERATED_BODY()

public:
	AOperativeCharacter();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void SetupPlayerInputComponent(class UInputComponent* PlayerInputComponent) override;

	// ------------------------------------------------------------------
	// Components
	// ------------------------------------------------------------------

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "MorphRig")
	TObjectPtr<USkeletalMeshComponent> OperativeMesh;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "MorphRig")
	TObjectPtr<USpringArmComponent> CameraBoom;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "MorphRig")
	TObjectPtr<UCameraComponent> FollowCamera;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "MorphRig")
	TObjectPtr<UStaticMeshComponent> CellProp;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "MorphRig")
	TObjectPtr<UStaticMeshComponent> BeaconProp;

	/** Emissive beam used for the channel / ranged visuals. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "MorphRig")
	TObjectPtr<UStaticMeshComponent> BeamMesh;

	/** Emissive projectile used for the ranged attack. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "MorphRig")
	TObjectPtr<UStaticMeshComponent> ProjectileMesh;

	// ------------------------------------------------------------------
	// State
	// ------------------------------------------------------------------

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	EOperativeViewMode ViewMode = EOperativeViewMode::ThirdPerson;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	EOperativeTeam Team = EOperativeTeam::TeamA;

	/** 0 = auto, 1..3 = forced LOD. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	int32 ForcedLOD = 0;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	int32 InstanceCount = 1;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	bool bOutlineEnabled = false;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float AimYawDeg = 0.f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float AimPitchDeg = 0.f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	float PlaybackRate = 1.f;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	bool bDead = false;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	bool bInShowcaseSequence = false;

	/** Set while a committed action owns the body (movement is locked down). */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	bool bCommitted = false;

	/** UI toggles driven by the polled keys and the control panel. */
	UPROPERTY(BlueprintReadWrite, Category = "MorphRig|UI")
	bool bShowControlPanel = true;

	UPROPERTY(BlueprintReadWrite, Category = "MorphRig|UI")
	bool bShowHelpOverlay = true;

	UPROPERTY(BlueprintReadWrite, Category = "MorphRig|UI")
	bool bShowSkeletonOverlay = false;

	UPROPERTY(BlueprintReadWrite, Category = "MorphRig|UI")
	bool bShowControlOverlay = false;

	/** The in-app help text (every documented key). */
	static int32 GetHelpLineCount();

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TObjectPtr<UOperativeAnimInstance> AnimInstance;

	// ------------------------------------------------------------------
	// Commands (also used by the control panel and the director)
	// ------------------------------------------------------------------

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void PlayAction(const FString& ClipId, int32 Priority);

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void PlayUpperAction(const FString& ClipId);

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void PlayHit(const FString& ClipId);

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void InterruptCommitted();

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void SetViewMode(EOperativeViewMode NewMode);

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void CycleViewMode();

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void SetTeam(EOperativeTeam NewTeam);

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void ToggleOutline();

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void SetForcedLOD(int32 NewLOD);

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void SetInstanceCount(int32 NewCount);

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void SetPlaybackRate(float NewRate);

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void ResetOperative();

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void KillOperative(bool bFromFront);

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void RespawnOperative();

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void PlaySpeechSample();

	/** The world position the eyes should track (an aim target). */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void SetLookAtTarget(const FVector& Target, bool bEnabled);

	/** Scripted movement used by the deterministic showcase sequence. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void ApplyScriptedMove(float DeltaSeconds);

	/** Scripted movement used by the deterministic showcase sequence. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void SetScriptedMove(const FVector2D& Direction, float SpeedCmS);

	// ------------------------------------------------------------------

	/** Called by the animation controller whenever an event marker fires. */
	UFUNCTION()
	void HandleAnimationEvent(const FString& EventName, const FString& ClipId, float TimeS);

	/** Extra operatives spawned for the instance count demo. */
	UPROPERTY()
	TArray<TObjectPtr<AOperativeCharacter>> ExtraOperatives;

private:
	void PollInput(float DeltaSeconds);
	void UpdateCamera(float DeltaSeconds);
	void UpdateFootIK(float DeltaSeconds);
	void ApplyRootMotion(float DeltaSeconds);
	void UpdateVisuals(float DeltaSeconds);
	void SpawnExtraOperatives(int32 Count);

	FVector PendingLookAtTarget = FVector::ZeroVector;
	bool bHasPendingLookAt = false;

	/** Camera orbit around the operative. */
	float CameraYaw = 0.f;
	float CameraPitch = -12.f;

	/** Smoothed foot IK targets, index 0 = left, 1 = right. */
	FVector SmoothedFootLocation[2];
	FVector SmoothedFootNormal[2];
	bool bFootTargetInitialised = false;

	float LastMouseX = 0.f;
	float LastMouseY = 0.f;
	bool bHasMouse = false;

	float BeamLifeTime = 0.f;
	float ProjectileLifeTime = 0.f;

	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> TeamMaterial;

	/** Aim targets that the operative can look at / shoot. */
	UPROPERTY()
	TArray<TObjectPtr<AActor>> AimTargets;

	/** Scripted movement (forward, right) and speed used by the showcase director. */
	UPROPERTY()
	FVector2D ScriptedMoveDirection = FVector2D::ZeroVector;

	UPROPERTY()
	float ScriptedSpeedCmS = 0.f;
};
