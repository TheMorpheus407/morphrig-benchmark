#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "OperativeAnimInstance.h"
#include "OperativeCharacter.generated.h"

class USpringArmComponent;
class UCameraComponent;
class UAudioComponent;
class USoundWave;
class UStaticMesh;
class UMaterialInterface;
class UStaticMeshComponent;

UENUM(BlueprintType)
enum class EShowcaseCameraMode : uint8
{
	ThirdPersonClose,
	FullBodyInspect,
	TopDownGameplay,
	FacialCloseUp
};

UENUM(BlueprintType)
enum class EShowcaseRenderMode : uint8
{
	Textured,
	ClayNeutral
};

UCLASS()
class MORPHRIG_API AOperativeCharacter : public ACharacter
{
	GENERATED_BODY()

public:
	AOperativeCharacter();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void SetupPlayerInputComponent(class UInputComponent* PlayerInputComponent) override;

	UOperativeAnimInstance* GetOperativeAnim() const;

	// Camera & Visual Modes
	void SetCameraMode(EShowcaseCameraMode Mode);
	EShowcaseCameraMode GetCameraMode() const { return CameraMode; }
	FString GetCameraModeName() const;
	void AddCameraOrbit(float YawDelta, float PitchDelta);
	void AddCameraZoom(float WheelDelta);

	void SetTeamVariant(bool bTeamB);
	bool IsTeamB() const { return bIsTeamB; }
	void ToggleTeamOutline();
	bool IsTeamOutlineEnabled() const { return bTeamOutlineEnabled; }

	void SetForcedLODMode(int32 Mode); // -1 = Auto, 0 = LOD0, 1 = LOD1, 2 = LOD2
	int32 GetForcedLODMode() const { return ForcedLODMode; }
	int32 GetActiveLODIndex() const;
	int32 GetActiveTriangleCount() const;

	void ToggleSkeletonOverlay() { bShowSkeletonOverlay = !bShowSkeletonOverlay; }
	bool IsSkeletonOverlayShown() const { return bShowSkeletonOverlay; }

	void SetRenderMode(EShowcaseRenderMode Mode);
	EShowcaseRenderMode GetRenderMode() const { return RenderMode; }

	// Combat, Abilities, Crowd Control & Social Triggers
	void TriggerMeleeCombo();
	void TriggerRangedFire();
	void TriggerRangedBurst();
	void TriggerReload();
	void TriggerCast(int32 Kind); // 0=directional, 1=ground, 2=self
	void TriggerChannelToggle(bool bInterrupt = false);
	void TriggerChargeToggle(bool bCancel = false);
	void TriggerDeployBeacon();
	void TriggerUplinkToggle(bool bCancel = false);
	void TriggerDash();
	void TriggerBlink();
	void TriggerHit(FName HitId);
	void TriggerStunToggle();
	void TriggerSleepToggle();
	void TriggerKnockback();
	void TriggerKnockup();
	void TriggerKnockdown(bool bFront);
	void TriggerGetup();
	void TriggerDeath(bool bFront);
	void TriggerRespawn();
	void TriggerSocial(FName ClipId);
	void TriggerDialogueSpeech();
	void TriggerTurnOrPivot(FName ClipId);
	void ResetCharacterAll();

	// Status Modifiers (Section 8 Clarifications)
	void ToggleRooted() { bIsRooted = !bIsRooted; }
	void ToggleSilenced() { bIsSilenced = !bIsSilenced; }
	void ToggleDisarmed() { bIsDisarmed = !bIsDisarmed; }
	void ToggleStasis();
	void ToggleWounded();
	void ToggleWalkSpeed() { bWalkMode = !bWalkMode; }
	bool IsRooted() const { return bIsRooted; }
	bool IsSilenced() const { return bIsSilenced; }
	bool IsDisarmed() const { return bIsDisarmed; }
	bool IsStasis() const { return bIsStasis; }
	bool IsWounded() const { return bWoundedMode; }
	bool IsWalkMode() const { return bWalkMode; }

	// Aiming & Movable Target Tracking
	void SetManualAim(float YawDeg, float PitchDeg);
	void SetTrackTargetEnabled(bool bTrack) { bTrackAimTarget = bTrack; }
	bool IsTrackingAimTarget() const { return bTrackAimTarget; }
	float GetCurrentAimYaw() const { return CurrentAimYaw; }
	float GetCurrentAimPitch() const { return CurrentAimPitch; }

	// 1 vs 10 Simultaneous Animated Operatives Benchmark Toggle
	void SetCrowdModeTen(bool bTen);
	bool IsCrowdModeTen() const { return bCrowdTenActive; }
	int32 GetActiveOperativeCount() const { return 1 + CrowdOperatives.Num(); }

	// Deterministic Automated Showcase & Benchmark Sequence
	void StartDeterministicShowcase(bool bExitOnComplete = false, bool bCaptureShots = false);
	bool IsAutoShowcaseRunning() const { return bAutoShowcaseActive; }
	FString GetAutoShowcaseStepLabel() const { return AutoShowcaseLabel; }

	// Crowd puppet helper (marks secondary operatives in 10x mode)
	void ConfigureAsCrowdPuppet(int32 Index);

	// Telemetry getters for HUD
	float GetSmoothedFPS() const { return SmoothedFPS; }
	float GetSmoothedFrameMs() const { return SmoothedFrameMs; }
	const TArray<FString>& GetTraceLog() const { return TraceLog; }
	FVector GetAimTargetWorldPos() const;
	void MoveAimTarget(const FVector& Delta);

	// Prevent hotkeys while typing in HUD search box
	void SetSearchInputFocused(bool bFocused) { bSearchInputFocused = bFocused; }
	bool IsSearchInputFocused() const { return bSearchInputFocused; }

protected:
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<USpringArmComponent> CameraBoom;

	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UCameraComponent> FollowCamera;

	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UAudioComponent> SpeechAudio;

	// Overhead geometric Team Emblem indicator (Chevron for Team A, Hex/Bar for Team B — readable without color alone!)
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UStaticMeshComponent> TeamIconMesh;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInterface> MatTeamA;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInterface> MatTeamB;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInterface> MatClay;

	UPROPERTY(Transient)
	TArray<TObjectPtr<UMaterialInterface>> OriginalMaterials;

	UPROPERTY(Transient)
	TObjectPtr<USoundWave> DialogueSound;

	UPROPERTY(Transient)
	TObjectPtr<UStaticMesh> BeaconPropMesh;

	// Input movement state
	float MoveFwdInput = 0.0f;
	float MoveRightInput = 0.0f;
	bool bSprintHeld = false;
	bool bWalkMode = false;
	bool bWoundedMode = false;
	bool bIsRooted = false;
	bool bIsSilenced = false;
	bool bIsDisarmed = false;
	bool bIsStasis = false;
	float AirTimeAccum = 0.0f;
	int32 MeleeComboIndex = 0;
	double LastMeleeTime = -10.0;
	FVector PendingBlinkDest = FVector::ZeroVector;
	bool bBlinkTeleportPending = false;

	// Camera orbit state
	EShowcaseCameraMode CameraMode = EShowcaseCameraMode::ThirdPersonClose;
	float OrbitYawDeg = -25.0f;
	float OrbitPitchDeg = -14.0f;
	float OrbitZoom = 1.0f;

	// Visual & Debug toggles
	bool bIsTeamB = false;
	bool bTeamOutlineEnabled = true;
	int32 ForcedLODMode = -1;
	bool bSearchInputFocused = false;
	bool bShowSkeletonOverlay = false;
	EShowcaseRenderMode RenderMode = EShowcaseRenderMode::Textured;

	// Aiming
	bool bTrackAimTarget = true;
	float CurrentAimYaw = 0.0f;
	float CurrentAimPitch = 0.0f;

	// Foot IK smoothed offsets
	float SmoothedPelvisZ = 0.0f;
	float SmoothedLeftFootZ = 0.0f;
	float SmoothedRightFootZ = 0.0f;
	FRotator SmoothedLeftFootRot = FRotator::ZeroRotator;
	FRotator SmoothedRightFootRot = FRotator::ZeroRotator;

	// Deployed world beacons & 10x crowd operatives
	UPROPERTY(Transient)
	TArray<TObjectPtr<AActor>> DeployedBeacons;

	UPROPERTY(Transient)
	TArray<TObjectPtr<AOperativeCharacter>> CrowdOperatives;
	bool bCrowdTenActive = false;
	bool bIsCrowdPuppet = false;
	int32 CrowdPuppetIdx = 0;

	// FPS / Frame-Time telemetry
	float SmoothedFPS = 60.0f;
	float SmoothedFrameMs = 16.6f;

	// Deterministic Showcase State
	bool bAutoShowcaseActive = false;
	bool bAutoExitOnComplete = false;
	bool bAutoCaptureScreenshots = false;
	int32 AutoStepIndex = 0;
	float AutoStepTimer = 0.0f;
	FString AutoShowcaseLabel;
	TArray<FString> TraceLog;
	TArray<float> BenchSamples1OpMs;
	TArray<float> BenchSamples10OpMs;
	bool bCollectingBench1 = false;
	bool bCollectingBench10 = false;

	void UpdateCameraTransform(float DeltaSeconds);
	void UpdateGroundFootIK(float DeltaSeconds);
	void DrawSkeletonAndSocketOverlay();
	void HandleAnimMarker(const FOperativeMarkerEvent& Ev);
	void SpawnWorldBeacon();
	void LogTrace(const FString& Line);
	void TickDeterministicShowcase(float DeltaSeconds);
	void WriteShowcaseReports();

	// Input axis/action bindings
	void OnMoveForward(float Val) { MoveFwdInput = Val; }
	void OnMoveRight(float Val) { MoveRightInput = Val; }
	void OnSprintPressed() { bSprintHeld = true; }
	void OnSprintReleased() { bSprintHeld = false; }
	void OnJumpPressed();
	void OnCam1() { SetCameraMode(EShowcaseCameraMode::ThirdPersonClose); }
	void OnCam2() { SetCameraMode(EShowcaseCameraMode::FullBodyInspect); }
	void OnCam3() { SetCameraMode(EShowcaseCameraMode::TopDownGameplay); }
	void OnCam4() { SetCameraMode(EShowcaseCameraMode::FacialCloseUp); }
};
