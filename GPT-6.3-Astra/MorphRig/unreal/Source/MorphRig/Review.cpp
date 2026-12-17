#include "Studio.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "UnrealClient.h"
#include "Misc/FileHelper.h"

void FStudio::ToggleDemo()
{
    bool Start = !bDemo;
    Reset();
    bDemo = Start;
    DemoTime = 0;
    Remainder = 0;
    DemoStep = 0;
    ActiveTime = 0;
    if (Start)
    {
        Pos = FVector(-266., -280., 0.);
        SetView(3);
        UE_LOG(LogTemp, Display, TEXT("MORPH | BEGIN studio demonstration"));
    }
}

// This score calls the live controller. It does not replace or directly scrub any poses.
void FStudio::TickDemo(double Dt)
{
    DemoTime += Dt;
    struct FCue
    {
        double At;
        const char *Command;
    };
    static const FCue Score[] = {{.25, "travel"},          {1.15, "aim"},          {1.5, "ranged_burst"},
                                 {1.78, "hit_r"},          {2.35, "strafe"},       {2.58, "cast_directional"},
                                 {3.55, "stop"},           {3.95, "front"},        {4.15, "channel_start"},
                                 {5.65, "cancel"},         {6.22, "charge_start"}, {7.56, "finish"},
                                 {8.46, "uplink_start"},   {9.7, "cancel"},        {10.5, "side"},
                                 {10.6, "slow"},           {10.7, "dash_l"},       {11.95, "fast"},
                                 {12.06, "melee_1"},       {12.7, "melee_2"},      {13.36, "melee_3"},
                                 {14.3, "normal"},         {14.35, "front"},       {14.45, "reload"},
                                 {16.9, "deploy"},         {18.92, "jump_start"},  {19.78, "death_front"},
                                 {22.20, "respawn"},       {24.26, "stun_start"},   {25.35, "finish"},
                                 {26.3, "knockdown_back"}, {28.02, "finish"},      {30.4, "cast_ground"},
                                 {30.79, "death_back"},    {33.37, "respawn"},     {35.49, "victory"},
                                 {38.42, "exit"}};
    while (DemoStep < UE_ARRAY_COUNT(Score) && DemoTime >= Score[DemoStep].At)
    {
        const FString Id = Score[DemoStep++].Command;
        if (Id == "travel")
        {
            Move = FVector(1, 0, 0);
            InputSpeed = 150;
        }
        else if (Id == "strafe")
        {
            Move = FVector(0, 1, 0);
            InputSpeed = 400;
        }
        else if (Id == "stop")
        {
            Move = FVector::ZeroVector;
            InputSpeed = 0;
            bAim = false;
        }
        else if (Id == "aim")
        {
            bAim = true;
            GoalYaw = -34;
            GoalPitch = 12;
        }
        else if (Id == "cancel")
            EndAction(true);
        else if (Id == "finish")
            EndAction(false);
        else if (Id == "side")
            SetView(1);
        else if (Id == "front")
            SetView(0);
        else if (Id == "slow")
            ApplyRate(.5);
        else if (Id == "fast")
            ApplyRate(1.5);
        else if (Id == "normal")
            ApplyRate(1);
        else if (Id == "exit")
        {
            UE_LOG(LogTemp, Display, TEXT("MORPH | END studio demonstration"));
            Reset();
            if (bExitAfterDemo)
                UKismetSystemLibrary::QuitGame(Mode, PC, EQuitPreference::Quit, false);
        }
        else
            Action(Id);
    }
}

void FStudio::Benchmark()
{
    if (!BenchStart)
    {
        BenchStart = LastTickTime;
        FrameLog = "instances,frame,frame_ms\n";
        FIntPoint Res = GEngine->GameViewport->Viewport->GetSizeXY();
        UE_LOG(LogTemp, Display, TEXT("MORPH | benchmark viewport %d x %d"), Res.X, Res.Y);
        SetView(6);
    }
    const double T = LastTickTime - BenchStart;
    if (T < 6.)
        return;
    if (T < 16.)
    {
        Times.Add(WallTime * 1000.);
        FrameLog += FString::Printf(TEXT("%d,%d,%.5f\n"), bGroup ? 10 : 1, Times.Num(), WallTime * 1000.);
        return;
    }
    if (!Times.IsEmpty())
    {
        Times.Sort();
        double Total = 0;
        for (double Ms : Times)
            Total += Ms;
        UE_LOG(LogTemp, Display,
               TEXT("MORPH | benchmark %d actors, %d frames, mean %.3f ms / %.1f FPS, p50 %.3f ms, p95 %.3f ms, p99 "
                    "%.3f ms"),
               bGroup ? 10 : 1, Times.Num(), Total / Times.Num(), 1000. * Times.Num() / Total, Times[Times.Num() / 2],
               Times[Times.Num() * 95 / 100], Times[Times.Num() * 99 / 100]);
    }
    if (!bGroup)
    {
        Times.Reset();
        BenchStart = LastTickTime;
        bGroup = true;
        Configure();
        return;
    }
    FFileHelper::SaveStringToFile(FrameLog, *(FPaths::ProjectSavedDir() / TEXT("frame_times.csv")));
    bBench = false;
    UKismetSystemLibrary::QuitGame(Mode, PC, EQuitPreference::Quit, false);
}

// The smoke test visits each real asset, evaluating every source sample through
// Unreal's cooked animation decompressor. Compare loop seams in local space.
void FStudio::CheckAll()
{
    if (Clock < 1)
        return;
    if (TestStep >= Clips.Num())
    {
        UE_LOG(LogTemp, Display, TEXT("MORPH | SAMPLE TEST END (%d sequences, %d controls)"), TestStep, Controls.Num());
        bTest = false;
        UKismetSystemLibrary::QuitGame(Mode, PC, EQuitPreference::Quit, false);
        return;
    }
    auto &C = Clips[TestStep++];
    Show(C.Id);
    FPoseBuffer Start, Value;
    Sample(C.Id, 0, Start);
    int Count = FMath::RoundToInt(30 * C.Length);
    double MaxDelta = 0, MaxAngle = 0, Seam = 0, SeamAngle = 0;
    bool Valid = C.Sequence != nullptr;
    for (int k = 0; k <= Count; k++)
    {
        Sample(C.Id, k / 30., Value);
        for (int i = 0; i < Names.Num(); i++)
        {
            Valid = Valid && Value[i].IsValid();
            if (!Valid)
                continue;
            double Delta = FVector::Dist(Value[i].GetLocation(), Start[i].GetLocation());
            double Angle = FMath::RadiansToDegrees(Value[i].GetRotation().AngularDistance(Start[i].GetRotation()));
            MaxDelta = FMath::Max(MaxDelta, Delta);
            MaxAngle = FMath::Max(MaxAngle, Angle);
            if (k == Count && C.Loop)
            {
                Seam = FMath::Max(Seam, Delta);
                SeamAngle = FMath::Max(SeamAngle, Angle);
            }
        }
    }
    double Root = FVector::Dist2D(Start[0].GetLocation(), Value[0].GetLocation());
    UE_LOG(LogTemp, Display,
           TEXT("MORPH | TEST %s %s frames=%d maxDelta_cm=%.4f maxAngle_deg=%.3f loopSeam_cm=%.4f loopSeam_deg=%.3f "
                "root_cm=%.3f"),
           *C.Id, Valid ? TEXT("VALID") : TEXT("ERROR"), Count + 1, MaxDelta, MaxAngle, Seam, SeamAngle, Root);
}
