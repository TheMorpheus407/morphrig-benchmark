#include "MorphOperative.h"
#include "Animation/AnimSequence.h"
#include "Camera/CameraComponent.h"
#include "Components/AudioComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/InputComponent.h"
#include "Dom/JsonObject.h"
#include "DrawDebugHelpers.h"
#include "Engine/Engine.h"
#include "UnrealClient.h"
#include "Engine/SkeletalMesh.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "InputKeyEventArgs.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/Parse.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Sound/SoundWave.h"

DEFINE_LOG_CATEGORY_STATIC(LogMorphRig, Log, All);

namespace
{
template<class T> T* GameAsset(const FString& Name)
{
    return LoadObject<T>(nullptr, *FString::Printf(TEXT("/Game/Operative/%s"), *Name));
}

UMaterialInterface* Surface(const TCHAR* Name)
{
    return GameAsset<UMaterialInterface>(FString::Printf(TEXT("Materials/M_%s.M_%s"), Name, Name));
}

FName Named(const TSharedPtr<FJsonObject>& Item, const TCHAR* Key)
{
    FString Value;
    Item->TryGetStringField(Key, Value);
    return FName(*Value);
}

bool HasPrefix(FName Id, const TCHAR* Word)
{
    return Id.ToString().StartsWith(Word);
}

FString DataFile(const TCHAR* Name)
{
    return FPaths::Combine(FPaths::ProjectContentDir(), TEXT("MorphRigData"), Name);
}
}

AMorphOperative::AMorphOperative()
{
    PrimaryActorTick.bCanEverTick = true;
    GetCapsuleComponent()->InitCapsuleSize(31, 90);
    GetCharacterMovement()->MaxWalkSpeed = 150;
    GetCharacterMovement()->MaxStepHeight = 23;
    GetCharacterMovement()->SetWalkableFloorAngle(45);
    GetCharacterMovement()->MaxAcceleration = 2000;
    GetCharacterMovement()->BrakingDecelerationWalking = 1600;
    GetCharacterMovement()->GroundFriction = 7;
    GetCharacterMovement()->JumpZVelocity = 370;
    GetCharacterMovement()->AirControl = 0.36f;
    GetCharacterMovement()->bOrientRotationToMovement = false;
    bUseControllerRotationYaw = false;

    GetMesh()->SetRelativeLocation(FVector(0, 0, -90));
    GetMesh()->SetAnimationMode(EAnimationMode::AnimationBlueprint);
    GetMesh()->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
    GetMesh()->AddTickPrerequisiteActor(this);

    Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Inspection camera"));
    Camera->SetupAttachment(RootComponent);
    Camera->SetAbsolute(true, true, false);
    Camera->SetFieldOfView(47);

    Voice = CreateDefaultSubobject<UAudioComponent>(TEXT("Dialogue"));
    Voice->SetupAttachment(RootComponent);
    Voice->bAutoActivate = false;
    Voice->bAllowSpatialization = false;

    Target = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Aim target perimeter"));
    TargetCenter = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Aim target core"));
    TeamGlyphA = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Team glyph first stroke"));
    TeamGlyphB = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Team glyph second stroke"));
    ReleasedBeacon = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Released beacon"));
    for (auto* Component : {Target.Get(), TargetCenter.Get(), TeamGlyphA.Get(), TeamGlyphB.Get(), ReleasedBeacon.Get()})
    {
        Component->SetupAttachment(RootComponent);
        Component->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Component->SetCastShadow(false);
    }
    Target->SetAbsolute(true, true, false);
    TargetCenter->SetAbsolute(true, true, false);
    ReleasedBeacon->SetAbsolute(true, true, false);
}

void AMorphOperative::BeginPlay()
{
    Super::BeginPlay();
    SpawnLocation = GetActorLocation();
    ReadLibrary();
    ConfigureMesh();
    Start(Body, TEXT("idle_relaxed"), true);

    if (IsExtra) return;
    Dialogue = GameAsset<USoundWave>(TEXT("Audio/dialogue.dialogue"));
    FFileHelper::LoadFileToString(DialogueTranscript, *DataFile(TEXT("dialogue.txt")));
    DialogueTranscript.TrimStartAndEndInline();
    BuildCamera(1);

    AutoQuit = FParse::Param(FCommandLine::Get(), TEXT("MorphSmoke"));
    CaptureShots = FParse::Param(FCommandLine::Get(), TEXT("MorphShots"));
    Benchmark = FParse::Param(FCommandLine::Get(), TEXT("MorphBench"));
    if (Benchmark)
    {
        View = 1;
        SyncFirstCamera = true;
    }
    if (AutoQuit || FParse::Param(FCommandLine::Get(), TEXT("MorphDemo"))) StartDemo();
}

void AMorphOperative::ReadLibrary()
{
    FString Json;
    TSharedPtr<FJsonObject> Data;
    if (!FFileHelper::LoadFileToString(Json, *DataFile(TEXT("animation_manifest.json"))) ||
        !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Json), Data) || !Data)
    {
        UE_LOG(LogMorphRig, Error, TEXT("Motion manifest missing from cooked content."));
        return;
    }

    for (const auto& Value : Data->GetArrayField(TEXT("animations")))
    {
        const auto Item = Value->AsObject();
        FMorphClip Clip;
        Clip.Id = Named(Item, TEXT("id"));
        Clip.Layer = Named(Item, TEXT("intended_layer"));
        Clip.Exit = Named(Item, TEXT("exit_state"));
        Clip.Path = Item->GetStringField(TEXT("unreal_asset"));
        Clip.Duration = Item->GetNumberField(TEXT("duration_seconds"));
        Clip.Loop = Item->GetBoolField(TEXT("loop"));
        Clip.Pose = Named(Item, TEXT("form")) == TEXT("pose");
        Clip.RootMotion = Named(Item, TEXT("root_motion_policy")) == TEXT("root_motion");
        double Speed = 0;
        Item->TryGetNumberField(TEXT("nominal_speed_cm_s"), Speed);
        Clip.Speed = Speed;
        for (const auto& Marker : Item->GetArrayField(TEXT("event_markers")))
        {
            const auto Entry = Marker->AsObject();
            Clip.Markers.Add({Named(Entry, TEXT("name")), Entry->GetNumberField(TEXT("time_seconds"))});
        }
        Clip.Markers.Sort([](const auto& A, const auto& B) { return A.Time < B.Time; });
        Inventory.Add(Clip.Id);
        Library.Add(Clip.Id, MoveTemp(Clip));
    }
    if (IsExtra) return;

    FString List;
    if (FFileHelper::LoadFileToString(List, *DataFile(TEXT("face_controls.txt"))))
    {
        TArray<FString> Lines;
        List.ParseIntoArrayLines(Lines);
        for (FString Line : Lines)
        {
            Line.TrimStartAndEndInline();
            if (!Line.IsEmpty()) FaceIds.Add(FName(*Line));
        }
    }
    UE_LOG(LogMorphRig, Display, TEXT("MORPHRIG_LIBRARY %d clips %d facial poses"), Inventory.Num(), FaceIds.Num());
    if (FParse::Param(FCommandLine::Get(), TEXT("MorphSmoke")))
    {
        int32 Count = 0;
        for (FName Id : Inventory) Count += Asset(Id) != nullptr;
        UE_LOG(LogMorphRig, Display, TEXT("MORPHRIG_VALIDATED_ASSETS %d/%d"), Count, Inventory.Num());
    }
}

void AMorphOperative::ConfigureMesh()
{
    auto* Mesh = GameAsset<USkeletalMesh>(TEXT("Operative.Operative"));
    if (Mesh)
    {
        GetMesh()->SetSkeletalMesh(Mesh);
        GetMesh()->SetAnimInstanceClass(UMorphAnimInstance::StaticClass());
        for (int32 Index = 0; Index < GetMesh()->GetNumMaterials(); ++Index)
        {
            SurfaceMaterials.Add(GetMesh()->GetMaterial(Index));
        }
        const auto& Bounds = Mesh->GetBounds();
        if (!IsExtra)
        {
            UE_LOG(LogMorphRig, Display, TEXT("MORPHRIG_MESH %.2f %.2f %.2f cm; %d bones, %d LODs, root %s"),
                Bounds.BoxExtent.X * 2, Bounds.BoxExtent.Y * 2, Bounds.BoxExtent.Z * 2,
                Mesh->GetRefSkeleton().GetNum(), Mesh->GetLODNum(),
                *Mesh->GetRefSkeleton().GetBoneName(0).ToString());
            const FVector Forward = GetMesh()->GetSocketLocation(MatchBone(TEXT("lip_upper"))) -
                GetMesh()->GetSocketLocation(MatchBone(TEXT("head")));
            UE_LOG(LogMorphRig, Display, TEXT("MORPHRIG_FORWARD head-to-lip %s"), *Forward.ToCompactString());
        }
    }
    else if (!IsExtra)
    {
        UE_LOG(LogMorphRig, Error, TEXT("MORPHRIG_MESH missing /Game/Operative/Operative"));
    }

    auto* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
    auto* Cylinder = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
    for (auto* Component : {Target.Get(), TargetCenter.Get(), ReleasedBeacon.Get()})
    {
        Component->SetStaticMesh(Cylinder);
    }
    Target->SetWorldScale3D(FVector(0.62, 0.62, 0.05));
    TargetCenter->SetWorldScale3D(FVector(0.43, 0.43, 0.057));
    Target->SetMaterial(0, Surface(TEXT("signal_teal")));
    TargetCenter->SetMaterial(0, Surface(TEXT("panel")));
    Target->SetVisibility(!IsExtra);
    TargetCenter->SetVisibility(!IsExtra);
    if (auto* Beacon = GameAsset<UStaticMesh>(TEXT("Props/Beacon.Beacon")))
    {
        ReleasedBeacon->SetStaticMesh(Beacon);
    }
    else
    {
        ReleasedBeacon->SetWorldScale3D(FVector(0.12, 0.12, 0.09));
        ReleasedBeacon->SetMaterial(0, Surface(TEXT("signal_teal")));
    }
    ReleasedBeacon->SetVisibility(false);

    for (auto* Component : {TeamGlyphA.Get(), TeamGlyphB.Get()})
    {
        Component->SetStaticMesh(Cube);
        Component->SetMaterial(0, Surface(TEXT("signal_white")));
    }
    UpdateStyle();
}

UAnimSequence* AMorphOperative::Asset(FName Id)
{
    if (const auto* Existing = Loaded.Find(Id)) return Existing->Get();
    FString Path;
    if (const auto* Clip = Library.Find(Id)) Path = Clip->Path;
    else if (HasPrefix(Id, TEXT("face_")))
        Path = FString::Printf(TEXT("/Game/Operative/Face/%s.%s"), *Id.ToString(), *Id.ToString());
    if (Path.IsEmpty()) return nullptr;
    auto* Result = LoadObject<UAnimSequence>(nullptr, *Path);
    Loaded.Add(Id, Result);
    return Result;
}

void AMorphOperative::Start(FMorphClock& Clock, FName Id, bool NewBody)
{
    const auto* Clip = Library.Find(Id);
    auto* Sequence = Asset(Id);
    if (!Clip || !Sequence)
    {
        if (!IsExtra) UE_LOG(LogMorphRig, Warning, TEXT("MORPHRIG_MISSING %s"), *Id.ToString());
        return;
    }
    Clock.Clip = Clip;
    Clock.Sample = {Sequence, 0, Clip->RootMotion};
    if (NewBody)
    {
        ++Frame.Serial;
        BlendElapsed = 0;
        if (!IsTravelLoop(Id))
        {
            ForceTravel = false;
            Planted[0] = Planted[1] = false;
        }
    }
    if (!IsExtra && (!IsTravelLoop(Id) || NewBody))
    {
        const FString Line = FString::Printf(TEXT("state,%.3f,%s,0.000,"), GetWorld()->GetTimeSeconds(), *Id.ToString());
        UE_LOG(LogMorphRig, Display, TEXT("MORPHRIG_TRACE %s"), *Line);
        Trace += Line + TEXT("\n");
    }
    for (const FMorphMarker& Marker : Clip->Markers)
    {
        if (Marker.Time <= 0.000001) Publish(*Clip, Marker);
    }
}

bool AMorphOperative::Advance(FMorphClock& Clock, float Delta)
{
    const auto* Clip = Clock.Clip;
    if (!Clip || !Clock.Sample.Asset || Clip->Pose || Stasis) return false;
    const double Length = FMath::Min(Clock.Sample.Asset->GetPlayLength(), Clip->Duration);
    if (Length <= 0) return true;
    const double Was = Clock.Sample.Time;
    const float Speed = (IsTravelLoop(Clip->Id) && Clip->Speed > 0 && !IsExtra && PreviewId.IsNone())
        ? FMath::Clamp(GetVelocity().Size2D() / Clip->Speed, 0.22, 1.45) : Rate;
    const double Wanted = Was + Delta * Speed;
    const double End = FMath::Min(Wanted, Length);
    Clock.Sample.Time = End;
    if (Clip->RootMotion && End > Was && !Rooted)
    {
        const FTransform Offset = Clock.Sample.Asset->ExtractRootMotionFromRange(
            Was, End, FAnimExtractContext(End, true));
        const FVector World = GetMesh()->GetComponentTransform().TransformVectorNoScale(Offset.GetTranslation());
        FHitResult HitResult;
        AddActorWorldOffset(World, true, &HitResult);
    }
    for (const auto& Marker : Clip->Markers)
    {
        if (Marker.Time > Was + 0.000001 && Marker.Time <= End + 0.000001) Publish(*Clip, Marker);
    }
    if (Wanted < Length) return false;
    if (!Clip->Loop) return true;

    // Consume every authored interval once, including a frame crossing a wrap.
    double Remainder = Wanted - Length;
    do
    {
        const double Span = FMath::Min(Remainder, Length);
        for (const auto& Marker : Clip->Markers)
        {
            if (Marker.Time <= Span + 0.000001) Publish(*Clip, Marker);
        }
        Remainder -= Length;
    }
    while (Remainder >= 0);
    Clock.Sample.Time = FMath::Fmod(Wanted, Length);
    return false;
}

void AMorphOperative::Publish(const FMorphClip& Clip, const FMorphMarker& Marker)
{
    if (Marker.Name == TEXT("foot_L")) Planted[0] = true;
    if (Marker.Name == TEXT("foot_R")) Planted[1] = true;
    if (Marker.Name == TEXT("toe_off_L")) Planted[0] = false;
    if (Marker.Name == TEXT("toe_off_R")) Planted[1] = false;
    if (IsExtra) return;

    LastMarker = Marker.Name;
    LastMarkerClip = Clip.Id;
    LastMarkerTime = Marker.Time;
    const FString Line = FString::Printf(TEXT("event,%.3f,%s,%.3f,%s"), GetWorld()->GetTimeSeconds(),
        *Clip.Id.ToString(), Marker.Time, *Marker.Name.ToString());
    if (!IsTravelLoop(Clip.Id) || Demo)
    {
        UE_LOG(LogMorphRig, Display, TEXT("MORPHRIG_TRACE %s"), *Line);
        Trace += Line + TEXT("\n");
    }

    if (Marker.Name == TEXT("blink_teleport") && !Rooted)
    {
        const FVector Ground = GetActorLocation() + GetActorForwardVector() * 260;
        FHitResult TraceHit;
        const FCollisionQueryParams Params(SCENE_QUERY_STAT(MorphBlink), false, this);
        const FVector Rise(0, 0, 105);
        const FVector Drop(0, 0, 250);
        if (GetWorld()->LineTraceSingleByChannel(TraceHit, Ground + Rise, Ground - Drop, ECC_Visibility, Params))
        {
            TeleportTo(TraceHit.ImpactPoint + FVector(0, 0, GetCapsuleComponent()->GetScaledCapsuleHalfHeight() + 2),
                GetActorRotation(), false, false);
        }
    }
    else if (Marker.Name == TEXT("muzzle_fire") || Marker.Name == TEXT("cast_release") ||
        Marker.Name == TEXT("charge_release") || Marker.Name == TEXT("channel_release"))
    {
        SignalLife = 0.13f;
    }
    else if (Marker.Name == TEXT("channel_active")) Beam = true;
    else if (Marker.Name == TEXT("melee_hit_open")) MeleeWindow = true;
    else if (Marker.Name == TEXT("melee_hit_close")) MeleeWindow = false;
    else if (Marker.Name == TEXT("forced_travel_begin")) ForceTravel = true;
    else if (Marker.Name == TEXT("forced_travel_end")) ForceTravel = false;
    else if (Marker.Name == TEXT("deploy_release"))
    {
        FVector Spot = GetMesh()->GetSocketLocation(MatchBone(TEXT("prop_beacon")));
        FHitResult TraceHit;
        const FCollisionQueryParams Params(SCENE_QUERY_STAT(MorphBeacon), false, this);
        if (GetWorld()->LineTraceSingleByChannel(TraceHit, Spot + FVector(0, 0, 40),
            Spot - FVector(0, 0, 70), ECC_Visibility, Params))
        {
            Spot = TraceHit.ImpactPoint + FVector(0, 0, 6);
        }
        ReleasedBeacon->SetWorldLocationAndRotation(Spot, GetActorRotation());
        ReleasedBeacon->SetVisibility(true);
        GetMesh()->HideBoneByName(MatchBone(TEXT("prop_beacon")), PBO_None);
    }
    else if (Marker.Name == TEXT("dialogue_audio") && Dialogue)
    {
        Voice->SetSound(Dialogue);
        Voice->SetPitchMultiplier(Rate);
        Voice->Play();
    }
}

void AMorphOperative::Command(FName Id, bool Preview)
{
    if (Id == TEXT("reset"))
    {
        ResetOperative();
        return;
    }
    if (Id == TEXT("stasis"))
    {
        Stasis = !Stasis;
        if (Body.Clip && Body.Clip->Id == TEXT("dialogue")) Voice->SetPaused(Stasis);
        if (Stasis) GetCharacterMovement()->StopMovementImmediately();
        return;
    }
    if (Id == TEXT("root"))
    {
        Rooted = !Rooted;
        if (Rooted) GetCharacterMovement()->StopMovementImmediately();
        return;
    }
    if (Id == TEXT("silence")) { Silenced = !Silenced; return; }
    if (Id == TEXT("disarm")) { Disarmed = !Disarmed; return; }

    const FName Current = Body.Clip ? Body.Clip->Id : NAME_None;
    if (!Preview && !Terminal.IsNone() && Id != TEXT("respawn")) return;

    if (Id == TEXT("respawn"))
    {
        Terminal = NAME_None;
        ResetOperative();
    }
    if (HasPrefix(Id, TEXT("death_")) && Terminal.IsNone())
    {
        Stasis = PendingJump = false;
        Terminal = Id == TEXT("death_front") ? FName(TEXT("dead_front")) : FName(TEXT("dead_back"));
        GetCharacterMovement()->StopMovementImmediately();
        if (GetCharacterMovement()->IsFalling()) GetCharacterMovement()->SetMovementMode(MOVE_Falling);
    }
    else if (!Preview && (Id == TEXT("getup_front") || Id == TEXT("getup_back")))
    {
        if (Current == TEXT("prone_front")) Id = TEXT("getup_front");
        else if (Current == TEXT("prone_back")) Id = TEXT("getup_back");
        else return;
    }
    bool SameGroup = false;
    if (!Preview && (HasPrefix(Id, TEXT("channel_")) || HasPrefix(Id, TEXT("charge_")) ||
        HasPrefix(Id, TEXT("uplink_"))))
    {
        FString Family, Phase;
        Id.ToString().Split(TEXT("_"), &Family, &Phase);
        SameGroup = HasPrefix(Current, *(Family + TEXT("_")));
        if (!SameGroup && Phase != TEXT("start")) return;
    }

    const bool Disabled = HasPrefix(Current, TEXT("stun_")) || HasPrefix(Current, TEXT("sleep_")) ||
        HasPrefix(Current, TEXT("prone_")) || HasPrefix(Current, TEXT("knock"));
    const bool Stopping = HasPrefix(Id, TEXT("death_")) || HasPrefix(Id, TEXT("stun_")) ||
        HasPrefix(Id, TEXT("sleep_")) || HasPrefix(Id, TEXT("knock")) ||
        HasPrefix(Id, TEXT("getup_")) || Id == TEXT("respawn");
    if (!Preview && (Stasis || (Disabled && !Stopping))) return;
    if (!Preview && Rooted && (HasPrefix(Id, TEXT("dash_")) || HasPrefix(Id, TEXT("blink_")) ||
        HasPrefix(Id, TEXT("jump_")))) return;
    if (!Preview && Silenced && (HasPrefix(Id, TEXT("cast_")) || HasPrefix(Id, TEXT("charge_")) ||
        HasPrefix(Id, TEXT("channel_"))) && !HasPrefix(Id, TEXT("channel_interrupt")) &&
        Id != TEXT("charge_cancel")) return;
    if (!Preview && Disarmed && (HasPrefix(Id, TEXT("ranged_")) || HasPrefix(Id, TEXT("melee_")))) return;

    const FMorphClip* Clip = Library.Find(Id);
    if (!Clip || !Asset(Id)) return;
    if (!Preview && Clip->Layer == TEXT("upper_body"))
    {
        if (IsFullLocked()) return;
        Start(Overlay, Id, false);
        return;
    }
    if (!Preview && Clip->Layer.ToString().Contains(TEXT("additive")))
    {
        if (!Terminal.IsNone()) return;
        Start(Hit, Id, false);
        return;
    }

    if (!Preview && IsFullLocked() && !Stopping && !SameGroup) return;

    PreviewId = Preview ? Id : NAME_None;
    Overlay = {};
    Hit = {};
    OverlayFade = 0;
    if (Id != TEXT("dialogue")) Voice->Stop();
    if (Id != TEXT("channel_loop")) Beam = false;
    MeleeWindow = false;
    if (Id == TEXT("deploy"))
    {
        ReleasedBeacon->SetVisibility(false);
        GetMesh()->UnHideBoneByName(MatchBone(TEXT("prop_beacon")));
    }
    if (Id == TEXT("dialogue"))
    {
        View = 3;
        FaceId = NAME_None;
    }
    if (Clip->RootMotion)
    {
        DashOrigin = GetActorLocation();
        GetCharacterMovement()->StopMovementImmediately();
    }
    if (!Preview && Id == TEXT("jump_start")) PendingJump = true;
    if (!Preview && Id == TEXT("knockup_start")) LaunchCharacter(FVector(-95, 0, 475), true, true);

    if (!Preview && (HasPrefix(Id, TEXT("turn_")) || HasPrefix(Id, TEXT("pivot_"))))
    {
        const float Angle = HasPrefix(Id, TEXT("pivot_")) ? 180 : 90;
        TargetTurnYaw = GetActorRotation().Yaw + (Id.ToString().Contains(TEXT("_l")) ? -Angle : Angle);
        NextTurn = GetWorld()->GetTimeSeconds() + Clip->Duration / Rate;
    }
    Start(Body, Id, true);
}

bool AMorphOperative::IsTravelLoop(FName Id) const
{
    return HasPrefix(Id, TEXT("walk_")) || HasPrefix(Id, TEXT("run_")) || Id == TEXT("sprint_f");
}

bool AMorphOperative::IsFullLocked() const
{
    if (!Body.Clip) return false;
    const FName Id = Body.Clip->Id;
    return !(IsTravelLoop(Id) || HasPrefix(Id, TEXT("idle_")) || Id == TEXT("start_f") ||
        Id == TEXT("stop_f") || Id == TEXT("jump_air") || Id == TEXT("fall") || Id == TEXT("jump_land"));
}

const FMorphClip* AMorphOperative::CurrentClip() const
{
    return Overlay.Clip ? Overlay.Clip : Body.Clip;
}

void AMorphOperative::FinishBody()
{
    if (!Body.Clip) return;
    const FName Id = Body.Clip->Id;
    if (!PreviewId.IsNone()) return;
    if (Body.Clip->RootMotion && !IsExtra)
    {
        const FVector Delta = GetActorLocation() - DashOrigin;
        UE_LOG(LogMorphRig, Display, TEXT("MORPHRIG_DASH %s displacement %.2f cm %s"),
            *Id.ToString(), Delta.Size2D(), *Delta.ToCompactString());
    }
    if (Id == TEXT("jump_start") && PendingJump)
    {
        PendingJump = false;
        Jump();
        Start(Body, TEXT("jump_air"), true);
        return;
    }
    if (Id == TEXT("death_front") || Id == TEXT("death_back"))
    {
        Start(Body, Terminal, true);
        return;
    }
    const FName Next = Body.Clip->Exit;
    if (Library.Contains(Next) && Next != Id && !HasPrefix(Next, TEXT("idle_")))
    {
        Start(Body, Next, true);
        return;
    }
    if (Id == TEXT("knockdown_front")) Start(Body, TEXT("prone_front"), true);
    else if (Id == TEXT("knockdown_back")) Start(Body, TEXT("prone_back"), true);
    else if (Id == TEXT("stun_start")) Start(Body, TEXT("stun_loop"), true);
    else if (Id == TEXT("sleep_start")) Start(Body, TEXT("sleep_loop"), true);
    else if (Id == TEXT("channel_start")) Start(Body, TEXT("channel_loop"), true);
    else if (Id == TEXT("charge_start")) Start(Body, TEXT("charge_hold"), true);
    else if (Id == TEXT("uplink_start")) Start(Body, TEXT("uplink_loop"), true);
    else if (Id == TEXT("blink_out")) Start(Body, TEXT("blink_in"), true);
    else if (Id == TEXT("knockup_start")) Start(Body, TEXT("knockup_air"), true);
    else
    {
        if (HasPrefix(Id, TEXT("turn_")) || HasPrefix(Id, TEXT("pivot_")))
        {
            SetActorRotation(FRotator(0, TargetTurnYaw, 0));
            NextTurn = 0;
        }
        Start(Body, Wounded ? FName(TEXT("idle_wounded")) : FName(TEXT("idle_relaxed")), true);
    }
}

void AMorphOperative::ResetOperative()
{
    Voice->Stop();
    Terminal = NAME_None;
    PreviewId = NAME_None;
    FaceId = NAME_None;
    Stasis = Rooted = Silenced = Disarmed = Wounded = false;
    Beam = MeleeWindow = ForceTravel = Aiming = PendingJump = false;
    Rate = 1.0;
    MoveMode = 1;
    Move = FVector2D::ZeroVector;
    AimYaw = AimPitch = 0;
    FollowTarget = false;
    NextTurn = 0;
    Frame.Ground[0] = Frame.Ground[1] = {};
    Planted[0] = Planted[1] = false;
    LastMarker = LastMarkerClip = NAME_None;
    Overlay = Hit = {};
    OverlayFade = AimFade = 0;
    GetCharacterMovement()->StopMovementImmediately();
    GetCharacterMovement()->SetMovementMode(MOVE_Walking);
    TeleportTo(SpawnLocation, FRotator::ZeroRotator, false, true);
    ReleasedBeacon->SetVisibility(false);
    GetMesh()->UnHideBoneByName(MatchBone(TEXT("prop_beacon")));
    Attention = 0;
    Start(Body, TEXT("idle_relaxed"), true);
}

void AMorphOperative::Landed(const FHitResult& HitResult)
{
    Super::Landed(HitResult);
    const FName Id = Body.Clip ? Body.Clip->Id : NAME_None;
    if (!Terminal.IsNone() || !PreviewId.IsNone()) return;
    if (Id == TEXT("knockup_start") || Id == TEXT("knockup_air")) Command(TEXT("knockdown_back"));
    else if (!IsFullLocked())
        Start(Body, PeakFallSpeed > 750 ? FName(TEXT("land_heavy")) : FName(TEXT("jump_land")), true);
    PeakFallSpeed = 0;
}

FName AMorphOperative::Directional(FString Prefix) const
{
    const FVector Local = GetActorTransform().InverseTransformVectorNoScale(FVector(Move.X, Move.Y, 0));
    const float Degrees = FMath::RadiansToDegrees(FMath::Atan2(Local.Y, Local.X));
    const int32 Octant = (FMath::RoundToInt(Degrees / 45) + 8) % 8;
    static const TCHAR* Directions[] = {TEXT("f"), TEXT("fr"), TEXT("r"), TEXT("br"),
        TEXT("b"), TEXT("bl"), TEXT("l"), TEXT("fl")};
    return FName(*(Prefix + Directions[Octant]));
}

void AMorphOperative::UpdateMovement(float Delta)
{
    if (IsExtra) return;
    if (NextTurn > 0)
    {
        const float NewYaw = FMath::FixedTurn(GetActorRotation().Yaw, TargetTurnYaw, Delta * 280);
        SetActorRotation(FRotator(0, NewYaw, 0));
    }
    if (GetCharacterMovement()->IsFalling())
    {
        PeakFallSpeed = FMath::Max(PeakFallSpeed, -GetVelocity().Z);
        if (!IsFullLocked() && PeakFallSpeed > 480 && PreviewId.IsNone() && Body.Clip &&
            Body.Clip->Id != TEXT("fall")) Start(Body, TEXT("fall"), true);
    }

    if (!Terminal.IsNone() || Stasis || Rooted || IsFullLocked() || !PreviewId.IsNone())
    {
        if (ForceTravel && !Rooted && !Stasis)
        {
            FHitResult HitResult;
            AddActorWorldOffset(-GetActorForwardVector() * (170 * Delta), true, &HitResult);
        }
        return;
    }
    const auto* PC = Cast<APlayerController>(GetController());
    if (!PC) return;
    if (!Demo)
    {
        Move = FVector2D::ZeroVector;
        if (AttentionUntil <= GetWorld()->GetTimeSeconds() && Attention != 0)
        {
            Attention = 0;
            Aiming = false;
            FaceId = NAME_None;
        }
        if (!Browser && !FacePanel)
        {
            Move.X = PC->IsInputKeyDown(EKeys::W) - PC->IsInputKeyDown(EKeys::S);
            Move.Y = PC->IsInputKeyDown(EKeys::D) - PC->IsInputKeyDown(EKeys::A);
        }
        if (Attention != 0)
        {
            const FVector2D Direction = FVector2D(TargetGround - GetActorLocation()).GetSafeNormal();
            if (Attention == 1) Move = -Direction;
            else if (Attention == 2) Move = Direction;
            else SetAimTarget(TargetGround);
        }
    }

    const bool Moving = Move.SizeSquared() > 0.03;
    const float Speed = MoveMode == 0 ? 150 : (MoveMode == 1 ? 400 : 650);
    GetCharacterMovement()->MaxWalkSpeed = Wounded ? Speed * 0.75f : Speed;
    if (Moving)
    {
        AddMovementInput(FVector(Move.X, Move.Y, 0).GetSafeNormal(), 1);
        if (!GetCharacterMovement()->IsFalling())
        {
            FName Desired = Directional(MoveMode == 0 ? TEXT("walk_") : TEXT("run_"));
            if (MoveMode == 2 && Desired == TEXT("run_f")) Desired = TEXT("sprint_f");
            if (!HadMove && Desired.ToString().EndsWith(TEXT("_f")) && !Demo)
                Start(Body, TEXT("start_f"), true);
            else if (!Body.Clip || (Body.Clip->Id != Desired && Body.Clip->Id != TEXT("start_f")))
            {
                const double PreviousPhase = Body.Clip && IsTravelLoop(Body.Clip->Id)
                    ? Body.Sample.Time / FMath::Max(Body.Clip->Duration, 0.01) : 0;
                Start(Body, Desired, true);
                if (Body.Clip && PreviousPhase > 0)
                    Body.Sample.Time = PreviousPhase * Body.Clip->Duration;
            }
        }
    }
    else if (HadMove && !GetCharacterMovement()->IsFalling()) Start(Body, TEXT("stop_f"), true);
    else if (Body.Clip && HasPrefix(Body.Clip->Id, TEXT("idle_")))
    {
        const FName Idle = Wounded ? FName(TEXT("idle_wounded")) :
            (Aiming ? FName(TEXT("idle_combat")) : FName(TEXT("idle_relaxed")));
        if (Body.Clip->Id != Idle) Start(Body, Idle, true);
    }
    HadMove = Moving;
}

FName AMorphOperative::MatchBone(FName Name) const
{
    if (GetMesh()->GetBoneIndex(Name) != INDEX_NONE) return Name;
    return FName(*Name.ToString().Replace(TEXT("."), TEXT("_")));
}

void AMorphOperative::UpdateGround(float Delta)
{
    if (Stasis) return;
    const bool CanGround = GetMesh()->GetSkeletalMeshAsset() && !GetCharacterMovement()->IsFalling() &&
        !IsFullLocked() && Terminal.IsNone() && PreviewId.IsNone();
    for (int32 Side = 0; Side < 2; ++Side)
    {
        FMorphGround& Ground = Frame.Ground[Side];
        const FName FootName = MatchBone(Side == 0 ? FName(TEXT("foot.L")) : FName(TEXT("foot.R")));
        if (!CanGround || GetMesh()->GetBoneIndex(FootName) == INDEX_NONE)
        {
            Ground.Weight = FMath::FInterpTo(Ground.Weight, 0.0, Delta, 15);
            Ground.Locked = false;
            continue;
        }
        const FTransform Mesh = GetMesh()->GetComponentTransform();
        const FVector Foot = GetMesh()->GetSocketLocation(FootName);
        const double BaselineZ = Mesh.GetLocation().Z;
        const FVector FloorQuery(Foot.X, Foot.Y, BaselineZ);
        FHitResult HitResult;
        const FCollisionQueryParams Params(SCENE_QUERY_STAT(MorphFoot), false, this);
        const bool Found = GetWorld()->LineTraceSingleByChannel(HitResult,
            FloorQuery + FVector(0, 0, 46), FloorQuery - FVector(0, 0, 48), ECC_Visibility, Params);
        const bool Travelling = Body.Clip && IsTravelLoop(Body.Clip->Id);
        const double Wanted = Found ? FMath::Clamp(HitResult.ImpactPoint.Z - BaselineZ, -18.0, 20.0) : 0;
        const bool Contact = Travelling ? Planted[Side] : GetVelocity().SizeSquared2D() < 25;
        Ground.Offset = FMath::FInterpTo(Ground.Offset, Wanted, Delta, 23);
        Ground.Weight = FMath::FInterpTo(Ground.Weight, Found && Contact ? 1.0 : 0.0, Delta, 15);
        const FVector SurfaceNormal = Found ? Mesh.InverseTransformVectorNoScale(HitResult.ImpactNormal)
            : FVector::UpVector;
        Ground.Normal = FMath::VInterpTo(Ground.Normal, SurfaceNormal, Delta, 17).GetSafeNormal();
        // Preserve planted world contact during moving slopes and short steps.
        if (Contact && !Ground.Locked)
        {
            GroundLocks[Side] = Foot;
            Ground.Locked = true;
        }
        if (Contact && Ground.Locked)
            Ground.Lock = Mesh.InverseTransformPosition(GroundLocks[Side]);
        else Ground.Locked = false;
    }
}

void AMorphOperative::BuildCamera(float Delta)
{
    const FVector Forward = GetActorForwardVector();
    const FVector Right = GetActorRightVector();
    FVector At = GetActorLocation() + FVector(0, 0, 2);
    FVector Offset;
    float FOV = 43;
    if (View == 1)
    {
        Offset = Forward * 300 - Right * 260 + FVector(0, 0, 570);
        FOV = 52;
    }
    else if (View == 2)
    {
        Offset = -Right * 470 + FVector(0, 0, 39);
        FOV = 42;
    }
    else if (View == 3)
    {
        const FName Head = MatchBone(TEXT("head"));
        if (GetMesh()->GetBoneIndex(Head) != INDEX_NONE)
            At = GetMesh()->GetSocketLocation(Head) + FVector(0, 0, 10);
        else At += FVector(0, 0, 70);
        Offset = Forward * 121 + Right * 12 + FVector(0, 0, 4);
        FOV = 32;
    }
    else if (View == 4)
    {
        Offset = -Forward * 230 + Right * 95 + FVector(0, 0, 168);
        At += Forward * 56;
        FOV = 52;
    }
    else
    {
        Offset = Forward * 470 + Right * 65 + FVector(0, 0, 46);
        FOV = 43;
    }
    if (Ten && View != 3)
    {
        At -= FVector(110, 0, 0);
        Offset *= 1.45;
    }
    const FVector Wanted = At + Offset;
    const FVector Location = SyncFirstCamera ? Wanted :
        FMath::VInterpTo(Camera->GetComponentLocation(), Wanted, Delta, 8);
    const FRotator Rotation = (At - Location).Rotation();
    Camera->SetWorldLocationAndRotation(Location, Rotation);
    Camera->SetFieldOfView(FOV);
    SyncFirstCamera = false;
}

void AMorphOperative::SetAimTarget(FVector GroundPoint)
{
    TargetGround = GroundPoint;
    const FVector Ray = TargetGround + FVector(0, 0, 105) - GetActorLocation() - FVector(0, 0, 39);
    const FVector Local = GetActorTransform().InverseTransformVectorNoScale(Ray);
    const FRotator Look = Local.Rotation();
    AimYaw = FMath::Clamp(-Look.Yaw, -60.0, 60.0);
    AimPitch = FMath::Clamp(Look.Pitch, -35.0, 35.0);
    Aiming = FollowTarget = true;
}

void AMorphOperative::UpdateProps(float Delta)
{
    if (IsExtra) return;
    const FVector Center = TargetGround + FVector(0, 0, 103);
    const FRotator TargetRotation = (GetActorLocation() - Center).Rotation() + FRotator(90, 0, 0);
    Target->SetWorldLocationAndRotation(Center, TargetRotation);
    TargetCenter->SetWorldLocationAndRotation(Center, TargetRotation);
    SignalLife = FMath::Max(0.0f, SignalLife - Delta);
    const FVector Emitter = GetMesh()->GetSocketLocation(MatchBone(TEXT("emitter_muzzle")));
    if (SignalLife > 0 || Beam)
    {
        DrawDebugLine(GetWorld(), Emitter, Center, Beam ? FColor(39, 255, 167) : FColor(255, 189, 86),
            false, -1, 0, Beam ? 3.6 : 2.8);
        DrawDebugPoint(GetWorld(), Center, 14, FColor(100, 255, 192));
    }
    if (MeleeWindow)
    {
        DrawDebugLine(GetWorld(), GetMesh()->GetSocketLocation(MatchBone(TEXT("blade_base"))),
            GetMesh()->GetSocketLocation(MatchBone(TEXT("blade_tip"))), FColor(255, 170, 68),
            false, -1, 0, 4);
    }
    if (ShowSkeleton)
    {
        for (int32 Index = 0; Index < GetMesh()->GetNumBones(); ++Index)
        {
            const FName Bone = GetMesh()->GetBoneName(Index);
            const FName Parent = GetMesh()->GetParentBone(Bone);
            if (Parent.IsNone()) continue;
            const FVector Pos = GetMesh()->GetSocketLocation(Bone);
            DrawDebugLine(GetWorld(), GetMesh()->GetSocketLocation(Parent), Pos, FColor(32, 242, 192),
                false, -1, 0, 0.9f);
            DrawDebugPoint(GetWorld(), Pos, 3, FColor(248, 198, 97));
        }
    }
}

void AMorphOperative::UpdateStyle()
{
    const int32 Slot = GetMesh()->GetMaterialIndex(TEXT("accent"));
    if (Slot != INDEX_NONE && !Accent) Accent = GetMesh()->CreateDynamicMaterialInstance(Slot);
    if (Accent)
    {
        const FLinearColor Color = Team ? FLinearColor(0.869, 0.175, 0.030) : FLinearColor(0.017, 0.557, 0.436);
        Accent->SetVectorParameterValue(TEXT("Tint"), Color);
    }
    if (Slot != INDEX_NONE && !NormalView && Accent) GetMesh()->SetMaterial(Slot, Accent);
    for (int32 Index = 0; Index < SurfaceMaterials.Num(); ++Index)
    {
        if (NormalView) GetMesh()->SetMaterial(Index, Surface(TEXT("normal_view")));
        else if (Index != Slot) GetMesh()->SetMaterial(Index, SurfaceMaterials[Index]);
    }
    TeamGlyphA->SetRelativeLocation(FVector(0, 0, -87.0));
    TeamGlyphB->SetRelativeLocation(FVector(0, 0, -86.5));
    TeamGlyphA->SetRelativeScale3D(FVector(0.62, 0.034, 0.013));
    TeamGlyphB->SetRelativeScale3D(FVector(0.62, 0.034, 0.013));
    TeamGlyphA->SetRelativeRotation(FRotator(0, Team ? 45 : 0, 0));
    TeamGlyphB->SetRelativeRotation(FRotator(0, -45, 0));
    TeamGlyphB->SetVisibility(Team);
    GetMesh()->SetForcedLOD(LOD + 1);
}

void AMorphOperative::UpdateFrame(float Delta)
{
    if (Aiming && FollowTarget && !Stasis) SetAimTarget(TargetGround);
    Frame.Body = Body.Sample;
    Frame.Overlay = Overlay.Sample;
    Frame.Hit = Hit.Sample;
    Frame.Face = {Asset(FaceId)};
    Frame.FaceWeight = FaceStrength;
    Frame.TravelWeight = 0;
    if (Body.Clip && IsTravelLoop(Body.Clip->Id) && Body.Clip->Id != TEXT("sprint_f") && Move.SizeSquared() > 0.1)
    {
        const FVector Local = GetActorTransform().InverseTransformVectorNoScale(FVector(Move.X, Move.Y, 0));
        const float Relative = FMath::RadiansToDegrees(FMath::Atan2(Local.Y, Local.X)) / 45;
        const int32 Closest = FMath::RoundToInt(Relative);
        const float Offset = Relative - Closest;
        if (FMath::Abs(Offset) > 0.01f)
        {
            static const TCHAR* Directions[] = {TEXT("f"), TEXT("fr"), TEXT("r"), TEXT("br"),
                TEXT("b"), TEXT("bl"), TEXT("l"), TEXT("fl")};
            const int32 Adj = (Closest + (Offset < 0 ? -1 : 1) + 8) % 8;
            const FString Prefix = MoveMode == 0 ? TEXT("walk_") : TEXT("run_");
            const FName Neighbor(*(Prefix + Directions[Adj]));
            Frame.NearbyTravel = {Asset(Neighbor), Body.Sample.Time};
            Frame.TravelWeight = FMath::Abs(Offset);
        }
    }

    const float WantedAim = Aiming && !IsFullLocked() && !Browser && PreviewId.IsNone() ? 1.f : 0.f;
    if (!Stasis)
    {
        OverlayFade = FMath::FInterpTo(OverlayFade, Overlay.Clip ? 1.f : 0.f, Delta, 24);
        AimFade = FMath::FInterpTo(AimFade, WantedAim, Delta, 13);
        SmoothAimYaw = FMath::FInterpTo(SmoothAimYaw, AimYaw, Delta, 10);
        SmoothAimPitch = FMath::FInterpTo(SmoothAimPitch, AimPitch, Delta, 10);
        BlendElapsed += Delta;
    }
    Frame.OverlayWeight = OverlayFade;
    Frame.AimWeight = AimFade;
    Frame.Transition = FMath::Min(1.f, BlendElapsed / 0.14f);

    if (AimFade > 0.001f)
    {
        const int32 LowX = SmoothAimYaw >= 0 ? 1 : 0;
        const int32 LowY = SmoothAimPitch >= 0 ? 1 : 0;
        static const TCHAR* Ys[] = {TEXT("down"), TEXT("level"), TEXT("up")};
        // Positive yaw is labeled left in the Blender-authored aim grid.
        static const TCHAR* Xs[] = {TEXT("right"), TEXT("center"), TEXT("left")};
        for (int32 Index = 0; Index < 4; ++Index)
        {
            const FString Id = FString::Printf(TEXT("aim_%s_%s"),
                Ys[LowY + Index / 2], Xs[LowX + Index % 2]);
            Frame.Aim[Index] = Asset(FName(*Id));
        }
        Frame.AimBlend = FVector2D(SmoothAimYaw / 60 + 1 - LowX, SmoothAimPitch / 35 + 1 - LowY);
    }
}

void AMorphOperative::Tick(float Delta)
{
    Super::Tick(Delta);
    if (!IsExtra && Demo) RunDemo(Delta);
    UpdateMovement(Delta);
    if (!Stasis)
    {
        if (Advance(Body, Delta)) FinishBody();
        if (Advance(Overlay, Delta))
        {
            Overlay.Clip = nullptr;
        }
        if (!Overlay.Clip && OverlayFade < 0.001f) Overlay.Sample = {};
        if (Advance(Hit, Delta)) Hit = {};
    }
    UpdateGround(Delta);
    UpdateFrame(Delta);
    if (!IsExtra)
    {
        BuildCamera(Delta);
        UpdateProps(Delta);
        if (Benchmark) RunBenchmark(Delta);
        if (CaptureShots)
        {
            CaptureTime += Delta;
            const float At[] = {1.4f, Demo ? 6.6f : 3.3f, Demo ? 20.2f : 5.8f};
            if (ShotIndex < UE_ARRAY_COUNT(At) && CaptureTime >= At[ShotIndex])
            {
                const FString Directory = FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("Screenshots"));
                IFileManager::Get().MakeDirectory(*Directory, true);
                const FString File = FPaths::Combine(Directory, FString::Printf(TEXT("MorphRigView%d.png"), ShotIndex));
                const auto* Mesh = GetMesh();
                const FTransform Head = Mesh->GetSocketTransform(MatchBone(TEXT("head")));
                UE_LOG(LogMorphRig, Display, TEXT("MORPHRIG_SHOT %d head=%s scale=%s mesh=%s visible=%d bounds=%s"),
                    ShotIndex, *Head.GetLocation().ToCompactString(), *Head.GetScale3D().ToCompactString(),
                    *Mesh->GetComponentLocation().ToCompactString(), Mesh->IsVisible(),
                    *Mesh->Bounds.BoxExtent.ToCompactString());
                const FVector Lip = Mesh->GetSocketLocation(MatchBone(TEXT("lip_upper")));
                const FVector FaceDirection = Lip - Head.GetLocation();
                const FQuat RootRotation = Mesh->GetSocketTransform(MatchBone(TEXT("root")), RTS_Component).GetRotation();
                UE_LOG(LogMorphRig, Display, TEXT("MORPHRIG_SHOT_AXIS %d lip=%s root=%s actor=%s"),
                    ShotIndex, *FaceDirection.ToCompactString(), *RootRotation.Rotator().ToCompactString(),
                    *GetActorRotation().ToCompactString());
                FScreenshotRequest::RequestScreenshot(File, false, false);
                ++ShotIndex;
                if (!Demo && ShotIndex == 1) View = 1;
                else if (!Demo && ShotIndex == 2)
                {
                    View = 3;
                    Command(TEXT("dialogue"));
                }
            }
        }
    }
}

void AMorphOperative::SetExtraCount(bool Enabled)
{
    Ten = Enabled;
    if (!Enabled)
    {
        for (AMorphOperative* Extra : Extras) if (IsValid(Extra)) Extra->Destroy();
        Extras.Reset();
        return;
    }
    if (!Extras.IsEmpty()) return;

    for (int32 Index = 0; Index < 9; ++Index)
    {
        const FVector Spot = SpawnLocation + FVector(-190.0 - Index % 3 * 140, (Index / 3 - 1) * 145.0, 0);
        const FTransform Transform(FRotator(0, 20 - Index * 4, 0), Spot);
        auto* Extra = GetWorld()->SpawnActorDeferred<AMorphOperative>(GetClass(), Transform, this, nullptr,
            ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
        if (!Extra) continue;
        Extra->IsExtra = true;
        Extra->Team = Index % 2 == 1;
        Extra->GetCapsuleComponent()->SetCollisionResponseToChannel(ECC_Pawn, ECR_Ignore);
        Extra->FinishSpawning(Transform);
        Extra->Command(FName(Index % 3 == 0 ? TEXT("idle_combat") :
            Index % 3 == 1 ? TEXT("channel_loop") : TEXT("walk_f")), true);
        Extras.Add(Extra);
    }
}

TArray<FString> AMorphOperative::Filtered() const
{
    TArray<FString> Entries;
    for (FName Id : FacePanel ? FaceIds : Inventory)
    {
        FString Label = Id.ToString();
        if (FacePanel) Label.RemoveFromStart(TEXT("face_"));
        if (Label.Contains(Search, ESearchCase::IgnoreCase)) Entries.Add(Label);
    }
    return Entries;
}

FString AMorphOperative::StateText() const
{
    if (Stasis) return TEXT("STASIS");
    if (Attention == 1) return TEXT("FEAR · RETREAT");
    if (Attention == 2) return TEXT("CHARM · APPROACH");
    if (Attention == 3) return TEXT("TAUNT · TRACK");
    if (!Terminal.IsNone()) return TEXT("TERMINAL");
    if (Rooted) return TEXT("ROOTED");
    if (Silenced) return TEXT("SILENCED");
    if (Disarmed) return TEXT("DISARMED");
    if (Aiming) return TEXT("AIM TRACKING");
    if (!PreviewId.IsNone()) return TEXT("CLIP PREVIEW");
    if (!Body.Clip) return TEXT("ASSET UNAVAILABLE");
    return TEXT("LIVE");
}

namespace
{
FString KeyCharacter(const FKey& Key)
{
    FString S = Key.GetFName().ToString();
    if (S.Len() == 1 && FChar::IsAlnum(S[0])) return S.ToLower();
    if (Key == EKeys::SpaceBar) return TEXT(" ");
    if (Key == EKeys::Underscore || Key == EKeys::Hyphen) return TEXT("_");
    if (Key == EKeys::Zero) return TEXT("0");
    if (Key == EKeys::One) return TEXT("1");
    if (Key == EKeys::Two) return TEXT("2");
    if (Key == EKeys::Three) return TEXT("3");
    if (Key == EKeys::Four) return TEXT("4");
    if (Key == EKeys::Five) return TEXT("5");
    if (Key == EKeys::Six) return TEXT("6");
    if (Key == EKeys::Seven) return TEXT("7");
    if (Key == EKeys::Eight) return TEXT("8");
    if (Key == EKeys::Nine) return TEXT("9");
    return {};
}
}

bool AMorphOperative::HandleKey(const FInputKeyEventArgs& Params)
{
    const FKey Key = Params.Key;
    if (Params.Event != IE_Pressed && Params.Event != IE_Repeat) return false;
    if (Params.Event == IE_Repeat && !Browser && !FacePanel &&
        Key != EKeys::J && Key != EKeys::L && Key != EKeys::I && Key != EKeys::K) return false;
    if (Key == EKeys::F1) { Help = !Help; return true; }
    if (Key == EKeys::F2) { View = (View + 1) % 5; SyncFirstCamera = true; return true; }
    if (Key == EKeys::F3) { Team = !Team; UpdateStyle(); return true; }
    if (Key == EKeys::F4) { LOD = (LOD + 1) % 3; UpdateStyle(); return true; }
    if (Key == EKeys::F5) { SetExtraCount(!Ten); return true; }
    if (Key == EKeys::F6) { ShowSkeleton = !ShowSkeleton; return true; }
    if (Key == EKeys::F7) { NormalView = !NormalView; UpdateStyle(); return true; }
    if (Key == EKeys::F8 || Key == EKeys::Tab)
    {
        if (Key == EKeys::F8) { FacePanel = !FacePanel; Browser = false; View = 3; }
        else { Browser = !Browser; FacePanel = false; }
        Search.Reset();
        Selection = 0;
        return true;
    }
    if (Key == EKeys::F9) { StartDemo(); return true; }
    if (Key == EKeys::F10) { Demo = false; Command(TEXT("reset")); return true; }
    if (Key == EKeys::F11) { Command(TEXT("dialogue")); return true; }
    if (Key == EKeys::F12)
    {
        Attention = (Attention + 1) % 4;
        AttentionUntil = GetWorld()->GetTimeSeconds() + 2.3;
        FaceId = FName(Attention == 1 ? TEXT("face_concern") :
            Attention == 2 ? TEXT("face_confidence") : Attention == 3 ? TEXT("face_focus") : TEXT(""));
        return true;
    }
    if (Browser || FacePanel)
    {
        auto Options = Filtered();
        if (Key == EKeys::Escape)
        {
            Browser = FacePanel = false;
            FaceId = NAME_None;
            if (!PreviewId.IsNone()) Command(TEXT("reset"));
        }
        else if (Key == EKeys::Up) Selection = FMath::Max(0, Selection - 1);
        else if (Key == EKeys::Down) Selection = FMath::Clamp(Selection + 1, 0, FMath::Max(Options.Num() - 1, 0));
        else if (FacePanel && (Key == EKeys::Left || Key == EKeys::Right))
            FaceStrength = FMath::Clamp(FaceStrength + (Key == EKeys::Right ? 0.1f : -0.1f), 0.f, 1.f);
        else if (Key == EKeys::Enter && Options.IsValidIndex(Selection))
        {
            if (FacePanel) FaceId = FName(*(FString(TEXT("face_")) + Options[Selection]));
            else Command(FName(*Options[Selection]), true);
        }
        else if (Key == EKeys::BackSpace)
        {
            Search.LeftChopInline(1);
            Selection = 0;
        }
        else
        {
            const FString C = KeyCharacter(Key);
            if (!C.IsEmpty()) { Search += C; Selection = 0; }
        }
        return true;
    }
    if (Key == EKeys::LeftMouseButton)
    {
        if (auto* PC = Cast<APlayerController>(GetController()))
        {
            FHitResult HitResult;
            if (PC->GetHitResultUnderCursor(ECC_Visibility, false, HitResult)) SetAimTarget(HitResult.ImpactPoint);
        }
        return true;
    }
    if (Key == EKeys::Escape) { Command(TEXT("reset")); return true; }
    if (Key == EKeys::M) { MoveMode = (MoveMode + 1) % 3; return true; }
    if (Key == EKeys::Equals || Key == EKeys::Hyphen)
    {
        Rate = FMath::Clamp(Rate + (Key == EKeys::Equals ? 0.25f : -0.25f), 0.5f, 1.5f);
        if (Body.Clip && Body.Clip->Id == TEXT("dialogue")) Voice->SetPitchMultiplier(Rate);
        return true;
    }
    if (Key == EKeys::J || Key == EKeys::L || Key == EKeys::I || Key == EKeys::K || Key == EKeys::U)
    {
        if (Key == EKeys::U) Aiming = !Aiming;
        else
        {
            Aiming = true;
            FollowTarget = false;
            AimYaw = FMath::Clamp(AimYaw + (Key == EKeys::J ? 15 : Key == EKeys::L ? -15 : 0), -60.f, 60.f);
            AimPitch = FMath::Clamp(AimPitch + (Key == EKeys::I ? 10 : Key == EKeys::K ? -10 : 0), -35.f, 35.f);
        }
        return true;
    }

    const bool Shift = GetController<APlayerController>() &&
        (GetController<APlayerController>()->IsInputKeyDown(EKeys::LeftShift) ||
         GetController<APlayerController>()->IsInputKeyDown(EKeys::RightShift));
    const FName Current = Body.Clip ? Body.Clip->Id : NAME_None;
    if (Key == EKeys::SpaceBar) Command(TEXT("jump_start"));
    else if (Key == EKeys::Q) Command(Directional(TEXT("dash_")).ToString().Len() == 6 ?
        Directional(TEXT("dash_")) : FName(TEXT("dash_f")));
    else if (Key == EKeys::B) Command(TEXT("blink_out"));
    else if (Key == EKeys::F) Command(Shift ? TEXT("ranged_burst") : TEXT("ranged_fire"));
    else if (Key == EKeys::R) Command(TEXT("reload"));
    else if (Key == EKeys::One) Command(TEXT("melee_1"));
    else if (Key == EKeys::Two) Command(TEXT("melee_2"));
    else if (Key == EKeys::Three) Command(TEXT("melee_3"));
    else if (Key == EKeys::Four) Command(TEXT("cast_directional"));
    else if (Key == EKeys::Five) Command(TEXT("cast_ground"));
    else if (Key == EKeys::Six) Command(TEXT("cast_self"));
    else if (Key == EKeys::Seven) Command(TEXT("deploy"));
    else if (Key == EKeys::Eight) Command(HasPrefix(Current, TEXT("uplink_")) ? TEXT("uplink_end") : TEXT("uplink_start"));
    else if (Key == EKeys::E) Command(HasPrefix(Current, TEXT("channel_")) ? TEXT("channel_end") : TEXT("channel_start"));
    else if (Key == EKeys::C) Command(HasPrefix(Current, TEXT("charge_")) ? TEXT("charge_release") : TEXT("charge_start"));
    else if (Key == EKeys::X)
    {
        if (HasPrefix(Current, TEXT("channel_"))) Command(TEXT("channel_interrupt"));
        if (HasPrefix(Current, TEXT("charge_"))) Command(TEXT("charge_cancel"));
        if (HasPrefix(Current, TEXT("uplink_"))) Command(TEXT("uplink_cancel"));
    }
    else if (Key == EKeys::H) Command(Shift ? TEXT("hit_l") : TEXT("hit_f"));
    else if (Key == EKeys::N) Command(HasPrefix(Current, TEXT("stun_")) ? TEXT("stun_end") : TEXT("stun_start"));
    else if (Key == EKeys::P) Command(HasPrefix(Current, TEXT("sleep_")) ? TEXT("sleep_end") : TEXT("sleep_start"));
    else if (Key == EKeys::T) Command(HasPrefix(Current, TEXT("prone_")) ? TEXT("getup_front") :
        (Shift ? TEXT("knockdown_back") : TEXT("knockdown_front")));
    else if (Key == EKeys::Y) Command(Shift ? TEXT("knockback") : TEXT("knockup_start"));
    else if (Key == EKeys::G) Command(Terminal.IsNone() ? (Shift ? TEXT("death_back") : TEXT("death_front")) : TEXT("respawn"));
    else if (Key == EKeys::V) Wounded = !Wounded;
    else if (Key == EKeys::Z) Command(Shift ? TEXT("pivot_l180") : TEXT("turn_l90"));
    else if (Key == EKeys::O) Command(Shift ? TEXT("pivot_r180") : TEXT("turn_r90"));
    else if (Key == EKeys::Nine) Command(TEXT("root"));
    else if (Key == EKeys::Zero) Command(TEXT("stasis"));
    else if (Key == EKeys::LeftBracket) Command(TEXT("silence"));
    else if (Key == EKeys::RightBracket) Command(TEXT("disarm"));
    else return false;
    return true;
}

void AMorphOperative::StartDemo()
{
    ResetOperative();
    Demo = true;
    DemoTime = 0;
    DemoStep = 0;
    Trace = TEXT("type,world_seconds,clip,clip_seconds,event\n");
    View = 1;
    UE_LOG(LogMorphRig, Display, TEXT("MORPHRIG_DEMO begin"));
}

void AMorphOperative::RunDemo(float Delta)
{
    DemoTime += Delta;
    struct FBeat { float Time; const TCHAR* Action; };
    static const FBeat Beats[] = {
        {0.60f, TEXT("travel")}, {0.95f, TEXT("ranged_burst")}, {1.15f, TEXT("hit_l")},
        {1.65f, TEXT("stop")}, {2.00f, TEXT("channel_start")}, {2.95f, TEXT("channel_interrupt")},
        {3.45f, TEXT("slow")}, {3.46f, TEXT("charge_start")}, {4.75f, TEXT("charge_release")},
        {5.80f, TEXT("fast")}, {6.05f, TEXT("reload")}, {7.52f, TEXT("dash_f")},
        {7.92f, TEXT("normal")}, {7.96f, TEXT("deploy")}, {9.30f, TEXT("knockdown_front")},
        {10.70f, TEXT("getup_front")}, {12.95f, TEXT("jump_start")}, {13.50f, TEXT("death_back")},
        {16.05f, TEXT("respawn")}, {18.15f, TEXT("dialogue")}
    };
    while (DemoStep < UE_ARRAY_COUNT(Beats) && DemoTime >= Beats[DemoStep].Time)
    {
        const FName Id(Beats[DemoStep++].Action);
        if (Id == TEXT("travel"))
        {
            MoveMode = 0;
            Move = FVector2D(1, -1);
            SetAimTarget(TargetGround);
        }
        else if (Id == TEXT("stop")) { Move = FVector2D::ZeroVector; View = 0; }
        else if (Id == TEXT("slow")) Rate = 0.5f;
        else if (Id == TEXT("fast")) Rate = 1.5f;
        else if (Id == TEXT("normal")) Rate = 1.0f;
        else Command(Id);
    }
    if (DemoTime < 35.0f) return;
    Demo = false;
    const FString Filename = FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("Profiling"), TEXT("MorphRigTrace.csv"));
    IFileManager::Get().MakeDirectory(*FPaths::GetPath(Filename), true);
    FFileHelper::SaveStringToFile(Trace, *Filename);
    UE_LOG(LogMorphRig, Display, TEXT("MORPHRIG_DEMO end (%s)"), *Filename);
    if (AutoQuit && !Benchmark) FGenericPlatformMisc::RequestExit(false);
}

void AMorphOperative::RunBenchmark(float Delta)
{
    static double Previous = FPlatformTime::Seconds();
    const double Now = FPlatformTime::Seconds();
    const float FrameTime = (Now - Previous) * 1000;
    Previous = Now;
    BenchTime += FrameTime / 1000;
    if (BenchTime >= 3 && BenchPhase == 0)
    {
        BenchPhase = 1;
        FrameMs.Reset();
        UE_LOG(LogMorphRig, Display, TEXT("MORPHRIG_BENCH 1 capture begins"));
    }
    if (BenchTime >= 11 && BenchPhase == 2)
    {
        BenchPhase = 3;
        FrameMs.Reset();
        UE_LOG(LogMorphRig, Display, TEXT("MORPHRIG_BENCH 10 capture begins"));
    }
    if (BenchPhase % 2 == 1) FrameMs.Add(FrameTime);
    if ((BenchTime >= 8 && BenchPhase == 1) || (BenchTime >= 16 && BenchPhase == 3))
    {
        const int32 Count = Ten ? 10 : 1;
        FString Output = TEXT("frame,frame_time_ms\n");
        double Total = 0;
        for (int32 Index = 0; Index < FrameMs.Num(); ++Index)
        {
            Total += FrameMs[Index];
            Output += FString::Printf(TEXT("%d,%.4f\n"), Index, FrameMs[Index]);
        }
        TArray<float> Sorted = FrameMs;
        Sorted.Sort();
        const float Average = Total / FMath::Max(1, FrameMs.Num());
        const float P95 = Sorted.IsEmpty() ? 0 : Sorted[FMath::FloorToInt(0.95f * (Sorted.Num() - 1))];
        const FString Filename = FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("Profiling"),
            FString::Printf(TEXT("MorphRigFrameTimes_%d.csv"), Count));
        IFileManager::Get().MakeDirectory(*FPaths::GetPath(Filename), true);
        FFileHelper::SaveStringToFile(Output, *Filename);
        UE_LOG(LogMorphRig, Display, TEXT("MORPHRIG_BENCH %d %d frames, mean %.3f ms, p95 %.3f ms, %.2f FPS (%s)"),
            Count, FrameMs.Num(), Average, P95, 1000 / FMath::Max(Average, 0.01f), *Filename);
        ++BenchPhase;
        if (Count == 1) SetExtraCount(true);
        else
        {
            Benchmark = false;
            if (!Demo) FGenericPlatformMisc::RequestExit(false);
        }
    }
}
