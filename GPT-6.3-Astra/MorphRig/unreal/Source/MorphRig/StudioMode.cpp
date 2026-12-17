#include "StudioMode.h"
#include "Studio.h"
#include "Components/CapsuleComponent.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Engine/Engine.h"
#include "UnrealClient.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/FileHelper.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

IMPLEMENT_PRIMARY_GAME_MODULE(FDefaultGameModuleImpl, MorphRig, "MorphRig");

AStudioMode::AStudioMode()
{
    HUDClass = AStudioHUD::StaticClass();
    DefaultPawnClass = nullptr;
    PrimaryActorTick.bCanEverTick = true;
    PrimaryActorTick.TickGroup = TG_PrePhysics;
}
void AStudioMode::BeginPlay()
{
    Super::BeginPlay();
    Stage = MakeShared<FStudio>(this);
    Stage->Initialize();
}
void AStudioMode::Tick(float Dt)
{
    Super::Tick(Dt);
    if (Stage)
        Stage->Frame(Dt);
}
void FStudio::Initialize()
{
    PC = Mode->GetWorld()->GetFirstPlayerController();
    if (!PC)
        return;
    Camera = Mode->GetWorld()->SpawnActor<ACameraActor>();
    PC->bAutoManageActiveCameraTarget = false;
    PC->SetViewTarget(Camera);
    PC->SetShowMouseCursor(true);
    PC->SetInputMode(FInputModeGameAndUI().SetHideCursorDuringCapture(false).SetLockMouseToViewportBehavior(
        EMouseLockMode::DoNotLock));
    if (GEngine)
        GEngine->bEnableOnScreenDebugMessages = false;
    Room();
    Load();
    if (!Mesh || Clips.IsEmpty())
        return;
    Spawn();
    bReady = true;
    Reset();
    const TCHAR *Args = FCommandLine::Get();
    bHud = !FParse::Param(Args, TEXT("NoHUD"));
    bBench = FParse::Param(Args, TEXT("MorphBench"));
    bTest = FParse::Param(Args, TEXT("MorphTest"));
    bCapture = FParse::Param(Args, TEXT("MorphCapture"));
    bExitAfterDemo = FParse::Param(Args, TEXT("MorphDemo"));
    if (bExitAfterDemo)
        ToggleDemo();
    int CustomView = 0;
    if (FParse::Value(Args, TEXT("StudioView="), CustomView))
        SetView(CustomView % 7);
    FString Take;
    if (FParse::Value(Args, TEXT("Take="), Take) && Index.Contains(Take))
    {
        Show(Take);
        float At;
        if (FParse::Value(Args, TEXT("At="), At))
        {
            Base.Time = FMath::Clamp<double>(At, 0, Current().Length);
            Fade = 0;
            Pause();
        }
    }
    if (FParse::Param(Args, TEXT("Group")))
    {
        bGroup = true;
        Configure();
        SetView(6);
    }
    if (FParse::Param(Args, TEXT("Browser")))
        Open(EPanel::Browser);
    if (FParse::Param(Args, TEXT("Facial")))
        Open(EPanel::Face);
    SetCamera();
}
void FStudio::Load()
{
    Mesh = Mode->Retain(LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Unit/Operative.Operative")));
    Voice = Mode->Retain(LoadObject<USoundWave>(nullptr, TEXT("/Game/Unit/dialogue.dialogue")));
    FString Data;
    TSharedPtr<FJsonObject> Root;
    const FString Filename = FPaths::ProjectContentDir() / TEXT("Catalog/animation_manifest.json");
    if (!FFileHelper::LoadFileToString(Data, *Filename) ||
        !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Data), Root))
    {
        UE_LOG(LogTemp, Error, TEXT("MORPH | Missing runtime catalog %s"), *Filename);
        return;
    }
    int Missing = 0;
    for (const auto &Value : Root->GetArrayField(TEXT("clips")))
    {
        auto O = Value->AsObject();
        auto &C = Clips.AddDefaulted_GetRef();
        C.Id = O->GetStringField(TEXT("id"));
        C.Length = O->GetNumberField(TEXT("duration"));
        C.Loop = O->GetBoolField(TEXT("loop"));
        C.Static = C.Length < 0.0001 || O->GetStringField(TEXT("form")) == TEXT("pose");
        O->TryGetNumberField(TEXT("speed"), C.Speed);
        for (const auto &Item : O->GetArrayField(TEXT("events")))
        {
            auto Event = Item->AsObject();
            C.Marks.Add({Event->GetStringField(TEXT("name")), Event->GetNumberField(TEXT("time"))});
        }
        C.Sequence = Mode->Retain(
            LoadObject<UAnimSequence>(nullptr, *FString::Printf(TEXT("/Game/Motion/%s.%s"), *C.Id, *C.Id)));
        if (!C.Sequence)
        {
            UE_LOG(LogTemp, Error, TEXT("MORPH | Missing animation %s"), *C.Id);
            Missing++;
        }
        else if (!C.Static && FMath::Abs(C.Length - C.Sequence->GetPlayLength()) > 0.005)
            UE_LOG(LogTemp, Warning, TEXT("MORPH | %s imported %.5f vs %.5f"), *C.Id, C.Sequence->GetPlayLength(),
                   C.Length);
        Index.Add(C.Id, Clips.Num() - 1);
    }
    for (const auto &Value : Root->GetArrayField(TEXT("controls")))
        Controls.Add(Value->AsString());
    Search();
    UE_LOG(LogTemp, Display, TEXT("MORPH | %d/%d sequences, audio %s"), Clips.Num() - Missing, Clips.Num(),
           *GetNameSafe(Voice));
}

void FStudio::Spawn()
{
    Unit = Mode->GetWorld()->SpawnActor<AActor>();
    auto *Capsule = NewObject<UCapsuleComponent>(Unit);
    Capsule->InitCapsuleSize(28, 90);
    Capsule->SetCollisionProfileName(TEXT("Pawn"));
    Unit->SetRootComponent(Capsule);
    Capsule->RegisterComponent();
    for (int i = 0; i < 10; i++)
    {
        AActor *Owner = i ? Mode->GetWorld()->SpawnActor<AActor>() : Unit;
        auto *Model = NewObject<UPoseableMeshComponent>(Owner);
        if (i == 0)
        {
            Model->SetupAttachment(Capsule);
            Model->SetRelativeLocation(FVector(0, 0, -90));
        }
        else
            Owner->SetRootComponent(Model);
        Model->SetSkinnedAssetAndUpdate(Mesh);
        Model->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Model->SetCastShadow(true);
        Model->SetBoundsScale(2.f);
        Model->RegisterComponent();
        Actors.Add(Model);
        if (i == 0)
        {
            for (int j = 0; j < Model->GetNumMaterials(); j++)
            {
                auto *Material = Model->CreateDynamicMaterialInstance(j);
                TeamMaterials.Add(Material);
            }
        }
        else
            for (int j = 0; j < TeamMaterials.Num(); j++)
                Model->SetMaterial(j, TeamMaterials[j]);
    }
    auto &Ref = Mesh->GetRefSkeleton();
    for (int i = 0; i < Ref.GetNum(); i++)
    {
        Names.Add(Ref.GetBoneName(i).ToString());
        Parent.Add(Ref.GetParentIndex(i));
    }
    auto Find = [&](FString Id) { return Ref.FindBoneIndex(*Id); };
    Pelvis = Find("pelvis");
    Head = Find("head");
    Muzzle = Find("muzzle");
    BeaconBone = Find("beacon");
    if (Muzzle < 0)
        Muzzle = Find("emitter");
    if (Muzzle < 0)
        Muzzle = Find("hand_R");
    Globals(Ref.GetRefBonePose(), WorldPose);
    for (int i = 0; i < 2; i++)
    {
        FString Tag = i ? "_R" : "_L";
        auto &F = Feet[i];
        F.Hip = Find("thigh" + Tag);
        F.Knee = Find("shin" + Tag);
        F.Ankle = Find("foot" + Tag);
        if (F.Hip < 0 || F.Knee < 0 || F.Ankle < 0 || Pelvis < 0)
            bGroundIK = false;
        if (F.Ankle >= 0)
            F.Height = WorldPose[F.Ankle].GetLocation().Z;
    }
    if (bGroundIK)
    {
        FVector Right = WorldPose[Feet[1].Hip].GetLocation() - WorldPose[Feet[0].Hip].GetLocation();
        ImportYaw = FMath::UnwindDegrees(90. - Right.Rotation().Yaw);
    }
    for (int i = 0; i < Names.Num(); i++)
    {
        if (Parent[i] >= 0 && (Parent[i] == Find("spine") || i == Find("spine") || UpperMask.Contains(Parent[i])))
            UpperMask.Add(i);
        if (Parent[i] >= 0 && (Parent[i] == Head || FaceMask.Contains(Parent[i])))
            FaceMask.Add(i);
    }
    for (const auto &C : Clips)
        if (C.Static || C.Id.StartsWith("hit_") || C.Id.StartsWith("ranged_") || C.Id == "cast_directional")
            Sample(C.Id, 0, Stills.Add(C.Id));
    for (auto &Name : Controls)
    {
        auto *Seq = Mode->Retain(
            LoadObject<UAnimSequence>(nullptr, *FString::Printf(TEXT("/Game/Controls/%s.%s"), *Name, *Name)));
        if (!Seq)
        {
            UE_LOG(LogTemp, Error, TEXT("MORPH | Missing face control %s"), *Name);
            continue;
        }
        FStudioClip Helper;
        Helper.Id = Name;
        Helper.Sequence = Seq;
        Index.Add(Name, Clips.Add(Helper));
        Sample(Name, 0, Stills.Add(Name));
        Clips.Pop();
        Index.Remove(Name);
    }
    UE_LOG(LogTemp, Display,
           TEXT("MORPH | %s: %d bones, %d upper, %d face, %d controls, %d LODs, bounds %s. Floor IK %d, orientation "
                "%.1f, %d materials"),
           *Mesh->GetName(), Names.Num(), UpperMask.Num(), FaceMask.Num(), Controls.Num(), Mesh->GetLODNum(),
           *(Mesh->GetBounds().BoxExtent * 2).ToString(), bGroundIK, ImportYaw, TeamMaterials.Num());
}

void FStudio::Configure()
{
    for (auto *M : TeamMaterials)
        if (M)
        {
            M->SetVectorParameterValue(TEXT("Team"), Accent());
            M->SetScalarParameterValue(TEXT("Debug"), Debug);
        }
    for (int i = 0; i < Actors.Num(); i++)
    {
        Actors[i]->SetVisibility(!i || bGroup);
        Actors[i]->SetForcedLOD(Lod);
    }
}
void FStudio::ApplyRate(double NewRate)
{
    Rate = FMath::Clamp(NewRate, .5, 1.5);
    if (VoicePlayer.IsValid())
        VoicePlayer->SetPitchMultiplier(Rate);
}
void FStudio::Audio()
{
    if (VoicePlayer.IsValid())
        VoicePlayer->Stop();
    if (Base.Id == "dialogue" && Voice)
    {
        VoicePlayer = UGameplayStatics::SpawnSound2D(Mode, Voice, 1.f, Rate, Base.Time);
        if (VoicePlayer.IsValid())
            VoicePlayer->SetPaused(Frozen());
    }
}
void FStudio::Pause()
{
    bPause = !bPause;
    if (VoicePlayer.IsValid())
        VoicePlayer->SetPaused(Frozen());
}

void FStudio::Frame(float Dt)
{
    if (!bReady)
        return;
    Clock += Dt;
    double Wall = FPlatformTime::Seconds();
    if (LastTickTime > 0)
    {
        WallTime = Wall - LastTickTime;
        FrameMs = FMath::Lerp(FrameMs, WallTime * 1000., .04);
    }
    LastTickTime = Wall;
    bClick = Press(EKeys::LeftMouseButton);
    if (bBench)
        Benchmark();
    else if (bTest)
        CheckAll();
    else
        Input(Dt);
    if (!Frozen())
    {
        // Preserve the transport clock across render hitches. The cue sheet uses
        // exact 60 Hz simulation ticks and never counts a render as a marker.
        const bool Scheduled = bDemo;
        double Left = FMath::Min(Base.Id == "dialogue" ? WallTime : double(Dt), 1.);
        if (Scheduled)
            Left += Remainder;
        while (Left > 1.e-7)
        {
            double Slice = Scheduled ? 1. / 60. : FMath::Min(Left, 1. / 30.);
            if (Scheduled && Left < Slice)
                break;
            if (bDemo)
                TickDemo(Slice);
            const double Step = Slice * Rate;
            ActiveTime += Step;
            EventAge += Step;
            Update(Step);
            Rig(Step);
            Left -= Slice;
        }
        Remainder = Scheduled ? Left : 0.;
    }
    else if (bSolo || Panel == EPanel::Face)
        Rig(0);
    SetCamera();
    UpdateFX();
    if (bCapture && Clock > 2.5)
    {
        FScreenshotRequest::RequestScreenshot(TEXT("Studio.png"), bHud, false);
        bCapture = false;
        bTestStart = true;
    }
    if (bTestStart && Clock > 3.2)
        UKismetSystemLibrary::QuitGame(Mode, PC, EQuitPreference::Quit, false);
}
