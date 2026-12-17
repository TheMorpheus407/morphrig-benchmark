#pragma once
#include "StudioMode.h"
#include "Animation/AnimSequence.h"
#include "Components/PoseableMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Camera/CameraActor.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Components/AudioComponent.h"
#include "Sound/SoundWave.h"

using FPoseBuffer = TArray<FTransform>;

struct FStudioMark
{
    FString Name;
    double Time;
};
struct FStudioClip
{
    FString Id;
    UAnimSequence *Sequence = nullptr;
    double Length = 0, Speed = 0;
    bool Loop = false, Static = false;
    TArray<FStudioMark> Marks;
};
struct FLayer
{
    FString Id;
    double Time = 0;
    int Marker = 0;
    void Begin(FString Name)
    {
        Id = Name;
        Time = 0;
        Marker = 0;
    }
    bool Active() const { return !Id.IsEmpty(); }
};
struct FFootLock
{
    int Hip = -1, Knee = -1, Ankle = -1;
    FVector Lock = FVector::ZeroVector;
    double GroundOffset = 0, Height = 0;
    bool bPlanted = false;
};
enum class EPanel
{
    None,
    Help,
    Browser,
    Face
};
enum class ERestriction
{
    None,
    Root,
    Silence,
    Disarm,
    Stasis,
    Fear,
    Charm,
    Taunt
};

struct FStudio
{
    explicit FStudio(AStudioMode *InMode) : Mode(InMode) {}
    AStudioMode *Mode;
    APlayerController *PC = nullptr;
    ACameraActor *Camera = nullptr;
    AActor *Unit = nullptr;
    USkeletalMesh *Mesh = nullptr;
    USoundWave *Voice = nullptr;
    TWeakObjectPtr<UAudioComponent> VoicePlayer;
    TArray<UPoseableMeshComponent *> Actors;
    TArray<UMaterialInstanceDynamic *> TeamMaterials;
    TArray<UStaticMeshComponent *> TargetComponents;
    UStaticMeshComponent *Beam = nullptr, *Burst = nullptr, *Beacon = nullptr;
    TArray<FStudioClip> Clips;
    TMap<FString, int> Index;
    TArray<FString> Controls;
    TMap<FString, FPoseBuffer> Stills;
    TArray<int> UpperMask, FaceMask;
    TArray<int> Parent;
    TArray<FString> Names;
    int Pelvis = -1, Head = -1, Muzzle = -1, BeaconBone = -1;
    double ImportYaw = 0;
    FFootLock Feet[2];
    FPoseBuffer Previous, FromPose, WorldPose;
    FLayer Base, Shot, Impact;
    FString LastEvent, LastSource;
    double LastTime = 0, EventAge = 10, Pulse = 0;
    double Fade = 0, FadeTime = 0.135;
    bool bPause = false, bSolo = false, bRepeat = false, bReady = false;
    bool bCombat = false, bWounded = false, bAim = false, bTarget = false, bGroundIK = true;
    double AimYaw = 0, AimPitch = 0, GoalYaw = 0, GoalPitch = 0, AimWeight = 0;
    double Speed = 0, Rate = 1, Yaw = 0, Ground = 0, Height = 0, AirTime = 0, Pitch = 0, Orbit = 0, Zoom = 1;
    double ActiveTime = 0, Clock = 0, FrameMs = 0, WallTime = 0, InputSpeed = 0;
    FVector Move = FVector::ZeroVector, PrevMove = FVector::ForwardVector, Pos = FVector::ZeroVector,
            Target = FVector(460, -160, 154);
    int View = 0, Lod = 0, Debug = 0, Team = 0, MeleeIndex = 0, HitIndex = 0, FaceSelection = -1, ControlPage = 0;
    double FaceWeight = 1;
    bool bXray = false, bHud = true, bGroup = false, bClick = false;
    EPanel Panel = EPanel::None;
    ERestriction Condition = ERestriction::None;
    FString Query;
    TArray<int> Results;
    int Selection = 0;
    bool bDemo = false, bBench = false, bTest = false, bCapture = false, bExitAfterDemo = false, bTestStart = false;
    double Remainder = 0, DemoTime = 0, BenchStart = 0, LastTickTime = 0;
    int DemoStep = 0, BenchStep = 0, TestStep = 0;
    FString FrameLog;
    TArray<double> Times;
    void Initialize();
    void Room();
    void Load();
    void Spawn();
    void Configure();
    void SetCamera();
    void SetView(int Id);
    void Frame(float Dt);
    void Rig(double Dt);
    void AdaptFeet(FPoseBuffer &Pose, double Dt);
    void UpdateFX();
    void Sample(const FString &Name, double Time, FPoseBuffer &Out);
    void Globals(const FPoseBuffer &Pose, FPoseBuffer &Out);
    void AddDelta(FPoseBuffer &Pose, const FLayer &Layer);
    void AimPose(FPoseBuffer &Pose);
    void Reset();
    void ApplyRate(double NewRate);
    void Pause();
    void Audio();
    void SetRestriction();
    void Input(double Dt);
    void Browser();
    void Search();
    void Select(int Item);
    void Open(EPanel Value);
    void ToggleDemo();
    void TickDemo(double Dt);
    void Benchmark();
    void CheckAll();
    void Show(const FString &Name);
    void Action(const FString &Id);
    void EndAction(bool bCancel);
    void Change(const FString &Id, double Duration = 0.135);
    void Emit(const FStudioClip &Clip, const FStudioMark &Mark);
    bool Advance(FLayer &Layer, double Dt);
    void Update(double Dt);
    void AdvanceState();
    int Priority() const;
    FString Travel() const;
    FString Idle() const;
    FString Status() const;
    FString ViewName() const;
    FVector Bone(int IndexIn) const;
    FStudioClip &Clip(const FString &Name) { return Clips[Index.FindRef(Name)]; }
    FStudioClip &Current() { return Clip(Base.Id); }
    bool Press(const FKey &Key) const { return PC && PC->WasInputKeyJustPressed(Key); }
    bool Held(const FKey &Key) const { return PC && PC->IsInputKeyDown(Key); }
    bool Walkable() const
    {
        return Base.Id.StartsWith("idle_") || Moving() || Base.Id == "start_f" || Base.Id == "stop_f";
    }
    bool Moving() const { return Base.Id.StartsWith("walk_") || Base.Id.StartsWith("run_") || Base.Id == "sprint_f"; }
    bool Frozen() const { return bPause || Condition == ERestriction::Stasis; }
    FLinearColor Accent() const
    {
        return FLinearColor::FromSRGBColor(Team ? FColor(255, 118, 53) : FColor(43, 255, 220));
    }
};
double StudioFloor(FVector Point);
