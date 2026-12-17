#include "MorphOperative.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/TextRenderComponent.h"
#include "Engine/Canvas.h"
#include "Engine/DirectionalLight.h"
#include "Engine/Engine.h"
#include "Engine/PointLight.h"
#include "Engine/StaticMeshActor.h"
#include "GameFramework/PlayerStart.h"
#include "InputKeyEventArgs.h"
#include "Materials/MaterialInterface.h"
#include "Engine/CollisionProfile.h"

AMorphMode::AMorphMode()
{
    DefaultPawnClass = AMorphOperative::StaticClass();
    PlayerControllerClass = AMorphPlayerController::StaticClass();
    HUDClass = AMorphHUD::StaticClass();
}

void AMorphMode::InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage)
{
    Super::InitGame(MapName, Options, ErrorMessage);
    BuildRange();
}

AActor* AMorphMode::ChoosePlayerStart_Implementation(AController* Controller)
{
    return Spawn ? Spawn.Get() : Super::ChoosePlayerStart_Implementation(Controller);
}

void AMorphMode::BuildRange()
{
    UWorld* World = GetWorld();
    Spawn = World->SpawnActor<APlayerStart>(FVector(0, 0, 93), FRotator::ZeroRotator);
    auto* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
    auto* Cylinder = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
    auto Material = [](const TCHAR* Name)
    {
        const FString Path = FString::Printf(TEXT("/Game/Operative/Materials/M_%s.M_%s"), Name, Name);
        return LoadObject<UMaterialInterface>(nullptr, *Path);
    };
    auto* Floor = Material(TEXT("floor"));
    auto* Panel = Material(TEXT("panel"));
    auto* Stripe = Material(TEXT("stripe"));
    auto* Signal = Material(TEXT("signal_teal"));
    auto* White = Material(TEXT("signal_white"));

    auto Block = [&](FVector Location, FVector Size, UMaterialInterface* Surface,
        FRotator Rotation = FRotator::ZeroRotator, bool Collision = true, bool Round = false)
    {
        auto* Actor = World->SpawnActor<AStaticMeshActor>(Location, Rotation);
        auto* Component = Actor->GetStaticMeshComponent();
        Component->SetMobility(EComponentMobility::Movable);
        Component->SetStaticMesh(Round ? Cylinder : Cube);
        Component->SetWorldScale3D(Size / 100);
        if (Surface) Component->SetMaterial(0, Surface);
        Component->SetCollisionProfileName(Collision ? UCollisionProfile::BlockAll_ProfileName :
            UCollisionProfile::NoCollision_ProfileName);
        Component->SetCastShadow(Collision);
        return Component;
    };

    Block(FVector(0, 0, -11), FVector(1900, 1540, 22), Floor);
    for (int32 I = -8; I <= 8; ++I)
    {
        Block(FVector(I * 100, 0, 0.2), FVector(0.63, 1340, 0.6), Panel, {}, false);
        if (I >= -6 && I <= 6) Block(FVector(0, I * 100, 0.2), FVector(1740, 0.63, 0.6), Panel, {}, false);
    }
    Block(FVector(-900, 0, 96), FVector(20, 1540, 200), Panel);
    Block(FVector(0, 740, 96), FVector(1810, 18, 200), Panel);
    Block(FVector(0, -740, 96), FVector(1810, 18, 200), Panel);
    for (int32 I = -6; I <= 6; ++I)
    {
        Block(FVector(-885, I * 111, 137), FVector(7, 81, 8), I % 3 == 0 ? Signal : Panel, {}, false);
        Block(FVector(-885, I * 111, 0.9), FVector(26, 68, 1.4), Stripe, {}, false);
    }

    // The walkable face rises 20 degrees to the platform.
    Block(FVector(-400, 325, 37.5), FVector(245, 150, 14), Panel, FRotator(20, 180, 0));
    const double RampHeight = 84;
    Block(FVector(-590, 325, RampHeight / 2), FVector(170, 150, RampHeight), Floor);
    Block(FVector(-604, 325, RampHeight + 1.0), FVector(91, 3, 1.5), Signal, {}, false);
    for (int32 I = 0; I < 4; ++I)
    {
        const double X = -282 - 60 * I;
        const double Z = 10 + 20 * I;
        Block(FVector(X, -305, Z), FVector(60, 150, Z * 2), Panel);
        Block(FVector(X + 22, -305, 20.0 + 20 * I + 0.25), FVector(7, 140, 0.50), Stripe, {}, false);
    }

    Block(FVector(183, 320, 40), FVector(110, 68, 80), Panel);
    Block(FVector(183, 320, 81), FVector(116, 80, 5), Floor);
    Block(FVector(183, 300, 85), FVector(74, 4, 2), Signal, {}, false);
    if (auto* Cell = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Operative/Props/Cell.Cell")))
    {
        auto* Display = World->SpawnActor<AStaticMeshActor>(FVector(167, 317, 88), FRotator(0, 30, 0));
        Display->GetStaticMeshComponent()->SetStaticMesh(Cell);
    }
    Block(FVector(270, 140, 1), FVector(88, 88, 1), Panel, {}, false, true);
    Block(FVector(0, 0, 0.6), FVector(180, 2, 1), White, {}, false);
    for (double Y : {-96.0, 96.0})
        Block(FVector(0, Y, 0.6), FVector(87, 3, 1), Stripe, {}, false);

    auto Label = [&](const FString& Line, FVector Location, float Size)
    {
        AActor* Actor = World->SpawnActor<AActor>(Location, FRotator(0, 0, 0));
        auto* Sign = NewObject<UTextRenderComponent>(Actor);
        Actor->SetRootComponent(Sign);
        Sign->RegisterComponent();
        Sign->SetWorldLocationAndRotation(Location, FRotator(0, 0, 0));
        Sign->SetText(FText::FromString(Line));
        Sign->SetTextRenderColor(FColor(150, 207, 199));
        Sign->SetWorldSize(Size);
    };
    Label(TEXT("MORPHRIG  /  MOTION LAB"), FVector(-883, -360, 183), 29);
    Label(TEXT("20 DEG  /  INCLINE"), FVector(-515, 250, 112), 17);
    Label(TEXT("20 CM  /  STEP COURSE"), FVector(-515, -375, 106), 17);
    Label(TEXT("PROP CONTACT"), FVector(121, 289, 86), 14);

    auto* Key = World->SpawnActor<ADirectionalLight>(FVector(300, -320, 400), FRotator(-46, 150, 0));
    auto* Light = Key->GetLightComponent();
    Light->SetMobility(EComponentMobility::Movable);
    Light->SetIntensity(4.4f);
    Light->SetLightColor(FLinearColor(1.0, 0.91, 0.81));
    Light->SetCastShadows(true);
    auto* Fill = World->SpawnActor<ADirectionalLight>(FVector(180, 300, 280), FRotator(-35, -141, 0));
    Fill->GetLightComponent()->SetMobility(EComponentMobility::Movable);
    Fill->GetLightComponent()->SetIntensity(1.75);
    Fill->GetLightComponent()->SetLightColor(FLinearColor(0.61, 0.81, 1.0));
    Fill->GetLightComponent()->SetCastShadows(false);
    auto* Edge = World->SpawnActor<APointLight>(FVector(-265, -110, 255), FRotator::ZeroRotator);
    auto* EdgeLight = Cast<UPointLightComponent>(Edge->GetLightComponent());
    EdgeLight->SetMobility(EComponentMobility::Movable);
    EdgeLight->SetIntensity(2200);
    EdgeLight->SetAttenuationRadius(655);
    EdgeLight->SetLightColor(FLinearColor(0.37, 1, 0.78));
    EdgeLight->SetCastShadows(false);

    auto AddInspectionFill = [&](FVector Position, float Intensity, const FLinearColor& Color, float Radius)
    {
        auto* Stand = World->SpawnActor<APointLight>(Position, FRotator::ZeroRotator);
        auto* Fixture = Cast<UPointLightComponent>(Stand->GetLightComponent());
        Fixture->SetMobility(EComponentMobility::Movable);
        Fixture->SetIntensity(Intensity);
        Fixture->SetAttenuationRadius(740);
        Fixture->SetSourceRadius(Radius);
        Fixture->SetLightColor(Color);
        Fixture->SetCastShadows(false);
    };
    AddInspectionFill(FVector(265, -43, 193), 1250, FLinearColor(0.99, 0.91, 0.87), 72);
    AddInspectionFill(FVector(7, -290, 179), 1050, FLinearColor(0.82, 0.92, 1.0), 88);
}

void AMorphPlayerController::BeginPlay()
{
    Super::BeginPlay();
    bShowMouseCursor = true;
    FInputModeGameAndUI Mode;
    Mode.SetHideCursorDuringCapture(false);
    Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
    SetInputMode(Mode);
}

bool AMorphPlayerController::InputKey(const FInputKeyEventArgs& Params)
{
    const bool Base = Super::InputKey(Params);
    if (auto* Operative = GetPawn<AMorphOperative>())
    {
        return Operative->HandleKey(Params) || Base;
    }
    return Base;
}

void AMorphHUD::DrawHUD()
{
    Super::DrawHUD();
    const auto* Actor = Cast<AMorphOperative>(GetOwningPawn());
    if (!Actor || !Canvas) return;
    const float Width = Canvas->ClipX;
    const float Height = Canvas->ClipY;
    const float Scale = FMath::Max(0.65f, FMath::Min(Width / 1920, Height / 1080));
    const FLinearColor Ink(0.91f, 0.96f, 0.94f);
    const FLinearColor Muted(0.57f, 0.67f, 0.70f);
    const FLinearColor Aqua(0.29f, 1.0f, 0.76f);
    const FLinearColor Amber(1.0f, 0.72f, 0.38f);
    const FLinearColor Panel(0.028f, 0.061f, 0.082f, 0.93f);
    auto Text = [&](const FString& Line, FLinearColor Color, float X, float Y, float Size = 1)
    {
        DrawText(Line, Color, X, Y, GEngine->GetSmallFont(), Size * Scale, false);
    };
    auto Box = [&](float X, float Y, float W, float H) { DrawRect(Panel, X, Y, W, H); };
    const float Margin = 22 * Scale;
    const float X = Margin;
    const float Y = Margin;
    Box(X, Y, 325 * Scale, 139 * Scale);
    DrawRect(Aqua, X, Y, 3 * Scale, 139 * Scale);
    Text(TEXT("MORPHRIG  /  OPERATIVE LAB"), Aqua, X + 13 * Scale, Y + 10 * Scale, 1.25f);
    Text(Actor->StateText(), Ink, X + 13 * Scale, Y + 31 * Scale);
    const auto* Clip = Actor->CurrentClip();
    const auto& Frame = Actor->GetFrame();
    const double Time = Frame.Overlay.Asset ? Frame.Overlay.Time : Frame.Body.Time;
    if (Clip)
    {
        Text(Clip->Id.ToString(), Ink, X + 13 * Scale, Y + 49 * Scale);
        Text(FString::Printf(TEXT("%05.2f / %05.2fs  |  %.2fx  |  %3.0f cm/s"),
            Time, Clip->Duration, Actor->Rate, Actor->GetVelocity().Size2D()), Muted,
            X + 13 * Scale, Y + 67 * Scale);
        const float Fraction = Clip->Duration > 0 ? FMath::Clamp(Time / Clip->Duration, 0.0, 1.0) : 1;
        DrawRect(Muted, X + 13 * Scale, Y + 86 * Scale, 298 * Scale, 2 * Scale);
        DrawRect(Aqua, X + 13 * Scale, Y + 86 * Scale, 298 * Scale * Fraction, 2 * Scale);
        for (const FMorphMarker& Marker : Clip->Markers)
        {
            const float U = Clip->Duration > 0 ? FMath::Clamp(Marker.Time / Clip->Duration, 0.0, 1.0) : 0;
            DrawRect(Amber, X + (13 + 298 * U) * Scale, Y + 83 * Scale, 2 * Scale, 8 * Scale);
        }
    }
    if (!Actor->LastMarker.IsNone())
        Text(FString::Printf(TEXT("%s  @  %.2fs"), *Actor->LastMarker.ToString(), Actor->LastMarkerTime),
            Amber, X + 13 * Scale, Y + 101 * Scale);
    Text(FString::Printf(TEXT("LOD %d  |  %d OPS  |  %s  |  AIM %+.0f / %+.0f"), Actor->LOD,
        Actor->Ten ? 10 : 1, Actor->Team ? TEXT("CROSS") : TEXT("BAR"), Actor->AimYaw, Actor->AimPitch),
        Muted, X + 13 * Scale, Y + 119 * Scale, 0.91f);

    const float Footer = Height - Margin - 31 * Scale;
    Box(Margin, Footer, Width - 2 * Margin, 31 * Scale);
    Text(TEXT("F1  CONTROLS     F2  CAMERA     TAB  CLIPS     F8  FACE     F9  DEMO     F10  RESET     F11  DIALOGUE"),
        Ink, Margin + 11 * Scale, Footer + 8 * Scale);

    if (Actor->Help)
    {
        const float BX = Width - Margin - 395 * Scale;
        Box(BX, Margin, 395 * Scale, 288 * Scale);
        Text(TEXT("RANGE CONTROLS"), Aqua, BX + 13 * Scale, Margin + 13 * Scale, 1.24f);
        static const TCHAR* Lines[] = {
            TEXT("WASD move   M walk / run / sprint   V wounded"),
            TEXT("Click target   J / L aim yaw   I / K pitch   U toggle"),
            TEXT("Space jump   Q dash   B blink   Z / O turns / Shift pivots"),
            TEXT("F fire   Shift+F burst   R reload   1–3 melee"),
            TEXT("4 directional   5 ground   6 self   7 deploy"),
            TEXT("E channel   C charge   8 uplink   X interrupt"),
            TEXT("H / Shift+H hit   N stun   P sleep   T down / recover"),
            TEXT("Y knockup   Shift+Y knockback   G death / respawn"),
            TEXT("Shift+T or Shift+G back   9 root   0 stasis"),
            TEXT("[ silence  ] disarm   – / = rate   F12 attention test"),
            TEXT("F3 team   F4 LOD   F5 crowd   F6 bones   F7 normals"),
            TEXT("Tab / F8 type a filter, arrows, Enter, Escape"),
        };
        for (int32 I = 0; I < UE_ARRAY_COUNT(Lines); ++I)
            Text(Lines[I], I % 2 ? Muted : Ink, BX + 13 * Scale, Margin + (41 + I * 19) * Scale);
    }

    if (Actor->Browser || Actor->FacePanel)
    {
        const float BX = Width - Margin - 365 * Scale;
        const float BY = Actor->Help ? Margin + 302 * Scale : Margin;
        const float Capacity = FMath::FloorToFloat((Footer - BY - 78 * Scale) / (20 * Scale));
        const int32 Rows = FMath::Clamp(FMath::TruncToInt(Capacity), 2, 17);
        Box(BX, BY, 365 * Scale, (76 + 20 * Rows) * Scale);
        Text(Actor->FacePanel ? TEXT("FACIAL CONTROLS") : TEXT("MOTION LIBRARY"), Aqua,
            BX + 14 * Scale, BY + 11 * Scale, 1.25f);
        Text(FString::Printf(TEXT("FILTER   %s"), Actor->Search.IsEmpty() ? TEXT("Type to search") : *Actor->Search),
            Ink, BX + 14 * Scale, BY + 35 * Scale);
        const auto Results = Actor->Filtered();
        const int32 Start = FMath::Clamp(Actor->Selection - Rows / 2, 0, FMath::Max(Results.Num() - Rows, 0));
        for (int32 Row = 0; Row < Rows && Results.IsValidIndex(Start + Row); ++Row)
        {
            const int32 I = Start + Row;
            const float RowY = BY + (56 + Row * 20) * Scale;
            if (I == Actor->Selection) DrawRect(FLinearColor(0.12, 0.27, 0.26, 0.9), BX, RowY, 365 * Scale, 19 * Scale);
            Text(Results[I], I == Actor->Selection ? Aqua : Ink, BX + 14 * Scale, RowY + Scale);
        }
        const FString Note = Actor->FacePanel
            ? FString::Printf(TEXT("ENTER APPLY   LEFT / RIGHT WEIGHT  %.1f"), Actor->FaceStrength)
            : FString::Printf(TEXT("%d MATCHES    ENTER PLAY    ESC CLOSE"), Results.Num());
        Text(Note, Muted, BX + 14 * Scale, BY + (57 + Rows * 20) * Scale, 0.91f);
    }

    if (Actor->View == 3 && Clip && Clip->Id == TEXT("dialogue") && !Actor->DialogueTranscript.IsEmpty())
    {
        const float BY = Footer - 86 * Scale;
        const float BW = FMath::Min(880 * Scale, Width - Margin * 2);
        const float BX = (Width - BW) / 2;
        Box(BX, BY, BW, 66 * Scale);
        FString Left, Right;
        if (Actor->DialogueTranscript.Len() > 82)
        {
            int32 Split = FMath::Min(78, Actor->DialogueTranscript.Len() - 1);
            while (Split > 0 && !FChar::IsWhitespace(Actor->DialogueTranscript[Split])) --Split;
            Left = Actor->DialogueTranscript.Left(Split);
            Right = Actor->DialogueTranscript.Mid(Split).TrimStart();
        }
        else Left = Actor->DialogueTranscript;
        Text(Left, Ink, BX + 14 * Scale, BY + 12 * Scale, 1.12f);
        if (!Right.IsEmpty()) Text(Right, Ink, BX + 14 * Scale, BY + 34 * Scale, 1.12f);
    }
}
