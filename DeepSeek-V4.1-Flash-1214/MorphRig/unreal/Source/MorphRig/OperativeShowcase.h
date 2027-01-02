#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "OperativeShowcase.generated.h"

class UCapsuleComponent;
class USkeletalMeshComponent;
class UCameraComponent;
class UStaticMeshComponent;
class UDirectionalLightComponent;
class UPointLightComponent;
class UPostProcessComponent;
class UMaterialInterface;
class UStaticMesh;
class USoundWave;
class USkeletalMesh;
class UAudioComponent;
class UAnimSequence;
class UOperativeAnimInstance;

struct FOperativeEventEntry
{
	FString Text;
	float Time = 0.f;
};

struct FOperativeSequenceStep
{
	int32 Action = 0;
	float Param1 = 0.f;
	float Param2 = 0.f;
};

UCLASS()
class MORPHRIG_API AOperativeShowcase : public AActor
{
	GENERATED_BODY()
public:
	AOperativeShowcase();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	virtual void CalcCamera(float DeltaTime, FMinimalViewInfo& OutResult) override;

	// ----- input / control API (called by PlayerController) -----
	void SetMovementInput(const FVector2D& Input, bool bRun, bool bSprint, float RotateDir);
	void SetCameraMode(int32 Mode);
	void CycleCamera();
	void ToggleTeam();
	void CycleLOD();
	void ToggleOutline();
	void ToggleInstances();
	void TogglePause();
	void ChangePlayRate(float Delta);
	void ResetAll();
	void ToggleAim();
	void AdjustAim(int32 YawDelta, int32 PitchDelta);
	void TriggerRanged(bool bBurst);
	void TriggerMelee(int32 Index);
	void ToggleReload();
	void ToggleChannel();
	void InterruptChannel();
	void StartCharge();
	void ReleaseCharge();
	void CancelCharge();
	void ToggleUplink();
	void CancelUplink();
	void TriggerCast(int32 Mode);
	void TriggerDeploy();
	void TriggerDialogue();
	void TriggerBlink();
	void TriggerJump();
	void TriggerDash(int32 Dir);
	void TriggerHitCycle();
	void ToggleStun();
	void ToggleSleep();
	void TriggerKnockup();
	void ToggleKnockdown(bool bBack);
	void TriggerDeath(bool bBack);
	void TriggerRespawn();
	void ToggleSequence();
	void PlayClipById(const FString& Id);

	// browser
	void OpenBrowser();
	void CloseBrowser();
	void ToggleBrowser();
	void BrowserAppendChar(const TCHAR Ch);
	void BrowserBackspace();
	void BrowserMove(int32 Delta);
	void BrowserConfirm();
	bool IsBrowserOpen() const { return bBrowserOpen; }
	const FString& GetBrowserSearch() const { return BrowserSearch; }
	const TArray<FString>& GetBrowserMatches() const { return BrowserMatches; }
	int32 GetBrowserSelection() const { return BrowserSelection; }
	FString GetBrowserSelectedId() const;

	// face controls
	void CycleFacePreset(int32 Dir);
	void SetManualBlink(bool bLeft, bool bDown);
	void CycleViseme(int32 Dir);
	void ToggleVisemeHold();
	void ClearFaceManual();

	// ----- HUD queries -----
	float GetFPS() const { return SmoothedFPS; }
	int32 GetInstanceCount() const { return Extras.Num() + 1; }
	int32 GetCameraMode() const { return CameraMode; }
	int32 GetLODIndex() const { return LODIndex; }
	bool IsOutlineOn() const { return bOutlineOn; }
	FString GetTeamName() const { return bTeamAmber ? TEXT("AMBER / CHEVRON") : TEXT("CYAN / DIAMOND"); }
	bool IsTeamAmber() const { return bTeamAmber; }
	bool IsAimActive() const { return bAimActive; }
	int32 GetAimYawIndex() const { return AimYawIdx; }
	int32 GetAimPitchIndex() const { return AimPitchIdx; }
	FString GetAimYawName() const;
	FString GetAimPitchName() const;
	FString GetStateLabel() const;
	FString GetActiveClipId() const;
	FString GetBaseClipId() const;
	float GetActiveClipTime() const;
	float GetActiveClipDuration() const;
	bool IsPaused() const;
	float GetEffectivePlayRate() const;
	const TArray<FOperativeEventEntry>& GetEventLog() const { return EventLog; }
	const FString& GetLastEventText() const { return LastEventText; }
	const TArray<FString>& GetSequenceTrace() const { return SequenceTrace; }
	bool IsSequenceRunning() const { return bSequenceRunning; }
	int32 GetSequenceStepIndex() const { return SequenceStep; }
	int32 GetSequenceStepCount() const { return 23; }
	FString GetFacePresetName() const;
	FString GetSelectedVisemeName() const;
	float GetManualBlinkL() const { return ManualBlinkL; }
	float GetManualBlinkR() const { return ManualBlinkR; }
	bool IsVisemeHeld() const { return bVisemeHold; }
	const TArray<FString>& GetFacePresetList() const { return FacePresetNames; }
	const TArray<FString>& GetVisemeNames() const { return VisemeNames; }
	int32 GetFacePresetIndex() const { return FacePresetIdx; }
	int32 GetVisemeIndex() const { return VisemeIdx; }
	TArray<FString> GetCurrentClipMarkerLines() const;
	FString GetPerfInfo() const { return PerfInfo; }
	FString GetTimelineInfo() const;

	UPROPERTY() TObjectPtr<USkeletalMeshComponent> MeshComp;
	UPROPERTY() TObjectPtr<UOperativeAnimInstance> Anim;

private:
	enum class EMode : uint8 { Normal, Stun, Prone, Dead, Channel, Charge, Uplink, Dialogue, Sleep, Knockup };

	UPROPERTY() TObjectPtr<UCapsuleComponent> Capsule;
	UPROPERTY() TObjectPtr<USceneComponent> RootScene;
	UPROPERTY() TObjectPtr<UCameraComponent> Camera;
	UPROPERTY() TObjectPtr<UDirectionalLightComponent> SunLight;
	UPROPERTY() TObjectPtr<UPointLightComponent> KeyLight;
	UPROPERTY() TObjectPtr<UPointLightComponent> FillLight;
	UPROPERTY() TObjectPtr<UPointLightComponent> RimLight;
	UPROPERTY() TObjectPtr<UPostProcessComponent> PostProcess;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> RoomComponents;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> TargetComponents;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> StationComponents;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> DeployedBeacons;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> FxComponents;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> TeamIconComps;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Tracer;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> FlashComp;
	UPROPERTY() TArray<TObjectPtr<USceneComponent>> TargetRoots;
	UPROPERTY() TArray<TObjectPtr<UMaterialInterface>> ExtraSlotMats;
	UPROPERTY() TObjectPtr<USoundWave> DialogueSound;
	UPROPERTY() TObjectPtr<UAudioComponent> DialogueAudio;
	UPROPERTY() TArray<TObjectPtr<UMaterialInterface>> MatSlots;
	UPROPERTY() TObjectPtr<UMaterialInterface> CyanMat;
	UPROPERTY() TObjectPtr<UMaterialInterface> AmberMat;
	UPROPERTY() TObjectPtr<UMaterialInterface> RoomFloorMat;
	UPROPERTY() TObjectPtr<UMaterialInterface> RoomWallMat;
	UPROPERTY() TObjectPtr<UMaterialInterface> TargetMat;
	UPROPERTY() TObjectPtr<UMaterialInterface> AccentMatBase;
	UPROPERTY() TArray<TObjectPtr<UAnimSequence>> ClipSeqs;
	UPROPERTY() TObjectPtr<UStaticMesh> CubeMesh;
	UPROPERTY() TObjectPtr<UStaticMesh> SphereMesh;
	UPROPERTY() TObjectPtr<UStaticMesh> CylinderMesh;
	UPROPERTY() TObjectPtr<UStaticMesh> PlaneMesh;
	UPROPERTY() TObjectPtr<UStaticMesh> PowerCellMesh;
	UPROPERTY() TObjectPtr<UStaticMesh> BeaconMesh;
	TArray<TObjectPtr<UAnimSequence>> ExtraAnims;
	UPROPERTY() TArray<TObjectPtr<AActor>> Extras;

	// runtime state
	int32 CameraMode = 0;
	int32 LODIndex = 0;
	bool bTeamAmber = false;
	bool bOutlineOn = false;
	bool bPaused = false;
	float PlayRate = 1.f;
	float SmoothedFPS = 60.f;
	float PerfAccumTime = 0.f;
	int32 PerfFrames = 0;
	float FPSLastUpdate = 0.f;

	// input state
	FVector2D MoveInput = FVector2D::ZeroVector;
	bool bRunHeld = false;
	bool bSprintHeld = false;
	float FacingRotateInput = 0.f;
	bool bMoving = false;
	float GroundZ = 0.f;
	float MeshPitch = 0.f;
	float MeshRoll = 0.f;
	FVector SpawnLocation = FVector::ZeroVector;
	float SpawnYaw = 0.f;

	// aim
	bool bAimActive = false;
	int32 AimYawIdx = 1;   // 0 left (+60), 1 center (0), 2 right (-60)
	int32 AimPitchIdx = 1; // 0 down (-35), 1 level (0), 2 up (+35)
	FString CurrentAimPoseId;

	// action / state machine
	EMode Mode = EMode::Normal;
	FString ActiveClip;
	bool bActiveOverlay = false;
	bool bActiveLoop = false;
	bool bActionLockMove = false;
	float ActionPhaseTimer = 0.f;
	float JumpOffsetZ = 0.f;
	float JumpTime = 0.f;
	bool bJumpActive = false;
	FString PendingReturnClip;
	bool bDashActive = false;
	FVector DashTotalDelta = FVector::ZeroVector;
	float DashDuration = 0.5f;
	float DashTimePrev = 0.f;
	bool bBlinkTeleported = false;
	int32 HitDirIdx = 0;
	FString IdleClipId = TEXT("idle_combat");
	FString AimOverrideId;
	bool bProneBack = false;

	// marker tracking
	int32 TrackedBaseClip = -1;
	int32 TrackedOverlayClip = -1;
	float TrackedBasePrev = -1.f;
	float TrackedOverlayPrev = -1.f;
	TSet<int32> FiredBaseMarkers;
	TSet<int32> FiredOverlayMarkers;

	// logs / hud
	TArray<FOperativeEventEntry> EventLog;
	FString LastEventText;
	FString LastEventClip;
	float CurrentTimeSec = 0.f;
	FString PerfInfo;
	bool bPerfMode = false;
	int32 PerfPhase = 0; // 0 warmup, 1 measure
	float PerfPhaseTime = 0.f;
	TArray<float> PerfFrameMs;
	bool bAutoSequence = false;
	bool bAutoQuit = false;
	bool bAutoShot = false;
	bool bDiagLogged = false;
	FString AutoShotPath;

	// browser
	bool bBrowserOpen = false;
	FString BrowserSearch;
	TArray<FString> BrowserMatches;
	int32 BrowserSelection = 0;

	// face panel
	TArray<FString> FacePresetNames;
	TArray<FString> VisemeNames;
	int32 FacePresetIdx = -1; // -1 = use clip curves
	float ManualBlinkL = 0.f;
	float ManualBlinkR = 0.f;
	int32 VisemeIdx = 0;
	bool bVisemeHold = false;
	float HitFaceTimer = 0.f;

	// sequence
	bool bSequenceRunning = false;
	int32 SequenceStep = 0;
	float SequenceStepTime = 0.f;
	TArray<FString> SequenceTrace;
	bool bSequenceMove = false;
	bool bSequenceAim = false;
	float SequenceMoveTime = 0.f;

	// instances
	int32 SpawnedExtraCount = 0;

	// target/effect state
	TArray<FVector> TargetBase;
	TArray<FVector> TargetPath;
	TArray<float> TargetPhase;
	float TargetFlash[3] = {0.f, 0.f, 0.f};
	bool bTracerActive = false;
	int32 TracerTargetIdx = 0;
	float TracerTime = 0.f;
	FVector TracerStart = FVector::ZeroVector;
	FVector TracerEnd = FVector::ZeroVector;
	bool bFlashActive = false;
	float FlashTime = 0.f;
	float ActiveTime = 0.f;
	TArray<FName> AllMorphNames;
	TMap<FName, float> LastMorphValues;

	// internal helpers
	void RebuildBrowserMatches();
	void ResetCharacterInternal();
	FString StateLabelFromMode() const;
	void BuildRoom();
	void BuildTeamIcon();
	void UpdateTeamIcon();
	void BuildCharacter();
	void SpawnExtraOperatives(int32 Count);
	void DestroyExtraOperatives();
	void ApplyMaterialSet();
	void ApplyTeamAccent();
	void ApplyLOD();
	void UpdateCamera(float Dt);
	void UpdateMovement(float Dt);
	void UpdateGroundAdaptation(float Dt);
	void UpdateStateMachine(float Dt);
	void UpdateAnimLayers();
	void UpdateFaceMorphs(float Dt);
	void UpdateTargetsAndFx(float Dt);
	void UpdateMarkers();
	void ProcessMarkersForClip(int32 ClipIdx, bool bLoop, float PrevT, float CurT, TSet<int32>& Fired, bool bOverlay);
	void OnMarker(const FString& ClipId, const FString& MarkerName, float MarkerTime);
	void AppendEvent(const FString& Line);
	void AppendTrace(const FString& Line);
	void StartBaseAction(const FString& ClipId, bool bLoop, bool bLockMove, EMode NewMode = EMode::Normal);
	void StartOverlayAction(const FString& ClipId, bool bLoop);
	void ClearAction();
	void FinishBaseAction();
	void FinishOverlayAction();
	void TriggerOneShot(const FString& ClipId, bool bLockMove);
	void EnterChannel();
	void EnterCharge();
	void EnterUplink();
	void HandleDeath(bool bBack);
	void SpawnDeployedBeacon();
	void SpawnTracerAtEmitter();
	void TeleportForwardBlink();
	float SampleMorphFromClip(int32 ClipIdx, const FString& Morph, float Time) const;
	void BuildFaceMorphMap(TMap<FName, float>& OutMap, float Dt);
	void StartDialogueAudio();
	void StopDialogueAudio();
	void StartPerfMode();
	void FinishPerfMode();
	void UpdateSequence(float Dt);
	void BuildClipTables();
	int32 FindClipIndex(const FString& Id) const;
		UStaticMeshComponent* AddBox(const FString& Name, const FVector& Loc, const FVector& SizeCm, const FRotator& Rot, UMaterialInterface* Mat, bool bCollide = false, TArray<TObjectPtr<UStaticMeshComponent>>* OutList = nullptr);
	void SpawnTarget(const FVector& BaseLoc, const FVector& Path, float Phase, float Scale);
};

UCLASS()
class MORPHRIG_API AOperativeExtra : public AActor
{
	GENERATED_BODY()
public:
	AOperativeExtra();
	virtual void Tick(float DeltaSeconds) override;
	void Setup(USkeletalMesh* InMesh, FString ClipId, const TArray<TObjectPtr<UMaterialInterface>>& Mats, float InPhase, int32 InLod, bool bAmber, TObjectPtr<UMaterialInterface> InCyan, TObjectPtr<UMaterialInterface> InAmber, TObjectPtr<UStaticMesh> InCube, TObjectPtr<UMaterialInterface> InAccent);
	UPROPERTY() TObjectPtr<USkeletalMeshComponent> MeshComp;
	UPROPERTY() TObjectPtr<UOperativeAnimInstance> Anim;
	float Phase = 0.f;
	int32 PhaseMode = 0;
};
