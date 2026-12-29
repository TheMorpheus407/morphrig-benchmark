// MORPHRIG - showcase client: game mode, player controller with cameras and input, overlay HUD, deterministic sequence, capture, timing and self test.
#pragma once
#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/HUD.h"
#include "GameFramework/PlayerController.h"
#include "OperativeCharacter.h"
#include "OperativeShowcase.generated.h"

class AOperativeRoom; class AOperativeFx; class ACameraActor; class SOperativePanel;
DECLARE_LOG_CATEGORY_EXTERN(LogMorphRig, Log, All);

UENUM() enum class EOpCamera : uint8 { Close, Side, Front, TopDown, Face, Turntable };

/** one scripted action of the deterministic sequence */
struct FOpStep { float Delay = 0.f; FString Label; TFunction<void()> Do; TFunction<bool()> Until; float Timeout = 0.f; };

/** Runs a list of steps on game time; the same fixed step gives the same trace. */
struct FOpDirector
{
	TArray<FOpStep> Steps; int32 Index = 0; float Clock = 0.f, Total = 0.f; bool bRun = false; FString Caption; float CaptionAge = 0.f;
	void Start(TArray<FOpStep>&& S) { Steps = MoveTemp(S); Index = 0; Clock = 0.f; Total = 0.f; bRun = Steps.Num() > 0; Caption.Reset(); }
	void Stop() { bRun = false; Caption.Reset(); }
	void Tick(float Dt);
};

UCLASS()
class MORPHRIG_API AOperativeGameMode : public AGameModeBase
{
	GENERATED_BODY()
public:
	AOperativeGameMode();
};

/** skeleton, contact and aim overlays plus status tags; drawn on the canvas so that it also works in packaged builds */
UCLASS()
class MORPHRIG_API AOperativeHud : public AHUD
{
	GENERATED_BODY()
public:
	virtual void DrawHUD() override;
	bool bSkeleton = false, bBoneNames = false, bContacts = false;
private:
	void Skeleton(AOperativeCharacter* C);
};

UCLASS()
class MORPHRIG_API AOperativeController : public APlayerController
{
	GENERATED_BODY()
public:
	AOperativeController();
	virtual void BeginPlay() override; virtual void EndPlay(const EEndPlayReason::Type R) override; virtual void PlayerTick(float Dt) override; virtual void SetupInputComponent() override;

	UPROPERTY() TObjectPtr<AOperativeCharacter> Hero; UPROPERTY() TObjectPtr<AOperativeFx> Fx; UPROPERTY() TObjectPtr<AOperativeRoom> Room; UPROPERTY() TArray<TObjectPtr<AOperativeCharacter>> Crowd; UPROPERTY() TArray<TObjectPtr<AOperativeFx>> CrowdFx; UPROPERTY() TObjectPtr<ACameraActor> Cam;
	// ---- everything the panel offers
	void SetCamera(EOpCamera M); EOpCamera GetCamera() const { return CamMode; } void SetLod(int32 L); int32 GetLod() const { return Lod; } int32 ShownLod() const;
	void SetInstances(int32 N); int32 GetInstances() const { return 1 + Crowd.Num(); }
	void SelectTarget(int32 I); int32 GetTarget() const { return Target; } void ToggleAim(); void SetManualAim(bool b, float Y, float P);
	void Effect(FName E, float Seconds, float FromDegrees); void HitFrom(float Degrees); void KillFrom(float Degrees); void ResetAll(); void DropTest(); void RampTest(); void GoTo(const FVector& P, float Yaw);
	void StartShowcase(bool bFixed = true); void StopShowcase(); bool IsShowcase() const { return Director.bRun; } void PlaySpeech(); void OpenViewer(FName Clip);
	void SetTraveling(int32 Direction, bool bStrafe); int32 PadDirection = -1; bool bPadStrafe = true;
	AOperativeHud* Hud() const { return ::Cast<AOperativeHud>(GetHUD()); }
	TArray<FOpTraceLine> Lines; void Log(const TCHAR* Kind, const FString& Text); FString TracePath; FOpDirector Director; float OrbitYaw = 0.f; bool bPanel = true; void TogglePanel(); bool bHelp = false; float FovOverride = 0.f, TurnSpeed = 30.f; FString Mode; bool bScripted = false; bool bCaptions = true; float FrameMs = 0.f;
	void SnapCamera() { bSnap = true; } FVector CamFocusOffset = FVector::ZeroVector; float CamDistScale = 1.f; float CamYaw = 0.f, CamPitch = -12.f; bool bCamLockToWorld = false; float WorldCamYaw = 0.f; float Sway = 0.f;
	TSharedPtr<SOperativePanel> Panel; FVector DescribeCamera() const { return FVector(CamYaw, CamPitch, Zoom); }

private:
	EOpCamera CamMode = EOpCamera::Close; int32 Lod = 0, Target = 0; bool bSnap = true; FVector CamPos = FVector::ZeroVector, Focus = FVector::ZeroVector; float Zoom = 1.f; bool bOrbit = false; bool bFire = false; float CrowdClock = 0.f; TArray<float> CrowdPhase; double StartTime = 0.0; TUniquePtr<class FArchive> TraceFile; float GameClock = 0.f; bool KeyDown[8] = { false }; float ManualYaw = 0.f, ManualPitch = 0.f; bool bWalk = false, bSprint = false;
	void TickCamera(float Dt); void TickInput(float Dt); void TickCrowd(float Dt); void BuildSequence(TArray<FOpStep>& S); void OnTrace(AOperativeCharacter* C, const TCHAR* Kind, const FString& Text); void BindActions();
	TSharedPtr<class FOpTool> Tool; friend class FOpTool; friend class FOpTest;
};

/** optional automation started from the command line: capture, frame timing, self test, screenshots */
class FOpTool
{
public:
	virtual ~FOpTool() {} virtual void Begin(AOperativeController* C) = 0; virtual void Tick(float Dt) = 0; virtual void End() {}
	static TSharedPtr<FOpTool> FromCommandLine();
};
