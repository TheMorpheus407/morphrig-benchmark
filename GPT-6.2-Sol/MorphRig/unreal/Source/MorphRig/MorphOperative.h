#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "GameFramework/Character.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/HUD.h"
#include "GameFramework/PlayerController.h"
#include "MorphOperative.generated.h"

class UAnimSequence;
class UAudioComponent;
class UCameraComponent;
class UMaterialInstanceDynamic;
class USoundWave;
class UStaticMeshComponent;
struct FInputKeyEventArgs;
struct FMorphPoseProxy;

struct FMorphMarker
{
    FName Name;
    double Time = 0;
};

struct FMorphClip
{
    FName Id;
    FName Layer;
    FName Exit;
    FString Path;
    TArray<FMorphMarker> Markers;
    double Duration = 0;
    float Speed = 0;
    bool Loop = false;
    bool Pose = false;
    bool RootMotion = false;
};

struct FMorphSample
{
    UAnimSequence* Asset = nullptr;
    double Time = 0;
    bool RootMotion = false;
};

struct FMorphClock
{
    const FMorphClip* Clip = nullptr;
    FMorphSample Sample;
};

struct FMorphGround
{
    FVector Normal = FVector::UpVector;
    FVector Lock = FVector::ZeroVector;
    double Offset = 0;
    double Weight = 0;
    bool Locked = false;
};

struct FMorphFrame
{
    FMorphSample Body;
    FMorphSample NearbyTravel;
    FMorphSample Overlay;
    FMorphSample Hit;
    FMorphSample Face;
    UAnimSequence* Aim[4] = {};
    float TravelWeight = 0;
    float OverlayWeight = 0;
    float AimWeight = 0;
    FVector2D AimBlend = FVector2D::ZeroVector;
    float FaceWeight = 0;
    float FaceYaw = 0;
    float FacePitch = 0;
    float Transition = 1;
    uint32 Serial = 0;
    FMorphGround Ground[2];
};

UCLASS(Transient)
class MORPHRIG_API UMorphAnimInstance : public UAnimInstance
{
    GENERATED_BODY()
    virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
    virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* Proxy) override;
};

UCLASS()
class MORPHRIG_API AMorphOperative : public ACharacter
{
    GENERATED_BODY()

public:
    AMorphOperative();
    virtual void BeginPlay() override;
    virtual void Tick(float DeltaSeconds) override;
    virtual void Landed(const FHitResult& Hit) override;

    const FMorphFrame& GetFrame() const { return Frame; }
    void Command(FName Id, bool Preview = false);
    bool HandleKey(const FInputKeyEventArgs& Params);
    void SetAimTarget(FVector GroundPoint);
    void SetExtraCount(bool Enabled);

    const TArray<FName>& GetInventory() const { return Inventory; }
    const TArray<FName>& GetFaceIds() const { return FaceIds; }
    const FMorphClip* CurrentClip() const;
    TArray<FString> Filtered() const;
    FString Search;
    int32 Selection = 0;
    int32 View = 0;
    int32 LOD = 0;
    int32 MoveMode = 1;
    float Rate = 1;
    float AimYaw = 0;
    float AimPitch = 0;
    bool Aiming = false;
    bool Browser = false;
    bool FacePanel = false;
    bool Help = false;
    bool ShowSkeleton = false;
    bool NormalView = false;
    bool Team = false;
    bool Wounded = false;
    bool Stasis = false;
    bool Rooted = false;
    bool Silenced = false;
    bool Disarmed = false;
    bool Ten = false;
    bool Demo = false;
    FName Terminal;
    FName LastMarker;
    FName LastMarkerClip;
    float LastMarkerTime = 0;
    FString StateText() const;
    FString DialogueTranscript;
    FName FaceId;
    float FaceStrength = 1;
    bool IsExtra = false;

private:
    void ReadLibrary();
    void ConfigureMesh();
    void BuildCamera(float Delta);
    void UpdateMovement(float Delta);
    void UpdateGround(float Delta);
    void UpdateFrame(float Delta);
    void Start(FMorphClock& Clock, FName Id, bool NewBody);
    bool Advance(FMorphClock& Clock, float Delta);
    void Publish(const FMorphClip& Clip, const FMorphMarker& Marker);
    void FinishBody();
    void ResetOperative();
    void UpdateStyle();
    void UpdateProps(float Delta);
    void StartDemo();
    void RunDemo(float Delta);
    void RunBenchmark(float Delta);
    FName Directional(FString Prefix) const;
    UAnimSequence* Asset(FName Id);
    bool IsFullLocked() const;
    bool IsTravelLoop(FName Id) const;
    FName MatchBone(FName Name) const;

    UPROPERTY() TObjectPtr<UCameraComponent> Camera;
    UPROPERTY() TObjectPtr<UAudioComponent> Voice;
    UPROPERTY() TObjectPtr<USoundWave> Dialogue;
    UPROPERTY() TObjectPtr<UStaticMeshComponent> Target;
    UPROPERTY() TObjectPtr<UStaticMeshComponent> TargetCenter;
    UPROPERTY() TObjectPtr<UStaticMeshComponent> TeamGlyphA;
    UPROPERTY() TObjectPtr<UStaticMeshComponent> TeamGlyphB;
    UPROPERTY() TObjectPtr<UStaticMeshComponent> ReleasedBeacon;
    UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> Accent;
    UPROPERTY() TArray<TObjectPtr<UMaterialInterface>> SurfaceMaterials;
    UPROPERTY() TMap<FName, TObjectPtr<UAnimSequence>> Loaded;
    UPROPERTY() TArray<TObjectPtr<AMorphOperative>> Extras;

    TMap<FName, FMorphClip> Library;
    TArray<FName> Inventory;
    TArray<FName> FaceIds;
    FMorphClock Body, Overlay, Hit;
    FMorphFrame Frame;
    FName PreviewId;
    FVector SpawnLocation = FVector::ZeroVector;
    FVector TargetGround = FVector(270, 140, 0);
    FVector2D Move = FVector2D::ZeroVector;
    float BlendElapsed = 0;
    float OverlayFade = 0;
    float AimFade = 0;
    float SmoothAimYaw = 0;
    float SmoothAimPitch = 0;
    float PeakFallSpeed = 0;
    double NextTurn = 0;
    double TargetTurnYaw = 0;
    float DemoTime = 0;
    int32 DemoStep = 0;
    float BenchTime = 0;
    int32 BenchPhase = 0;
    bool AutoQuit = false;
    bool Benchmark = false;
    bool HadMove = false;
    bool PendingJump = false;
    bool SyncFirstCamera = true;
    bool FollowTarget = false;
    bool Beam = false;
    bool MeleeWindow = false;
    FVector GroundLocks[2] = {};
    FVector DashOrigin = FVector::ZeroVector;
    bool CaptureShots = false;
    float CaptureTime = 0;
    int32 ShotIndex = 0;
    int32 Attention = 0;
    float AttentionUntil = 0;
    bool Planted[2] = {false, false};
    bool ForceTravel = false;
    FVector ForcedVelocity = FVector::ZeroVector;
    float SignalLife = 0;
    TArray<float> FrameMs;
    FString Trace;
};

UCLASS()
class MORPHRIG_API AMorphHUD : public AHUD
{
    GENERATED_BODY()
    virtual void DrawHUD() override;
};

UCLASS()
class MORPHRIG_API AMorphPlayerController : public APlayerController
{
    GENERATED_BODY()
    virtual void BeginPlay() override;
    virtual bool InputKey(const FInputKeyEventArgs& Params) override;
};

UCLASS()
class MORPHRIG_API AMorphMode : public AGameModeBase
{
    GENERATED_BODY()
public:
    AMorphMode();
    virtual void InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage) override;
    virtual AActor* ChoosePlayerStart_Implementation(AController* Controller) override;
private:
    void BuildRange();
    UPROPERTY() TObjectPtr<AActor> Spawn;
};
