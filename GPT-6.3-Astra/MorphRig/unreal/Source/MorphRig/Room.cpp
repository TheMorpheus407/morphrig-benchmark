#include "Studio.h"
#include "Camera/CameraComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/PointLightComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Materials/MaterialInterface.h"

namespace
{
constexpr double Grade = .36397023426620234; // tan(20 degrees)
constexpr double RampWidth = 80 / Grade;
} // namespace
double StudioFloor(FVector Point)
{
    double X = Point.X - 250;
    if (X < 0 || X >= 695)
        return 0;
    bool Right = FMath::Abs(Point.Y - 235) <= 105, Left = FMath::Abs(Point.Y + 235) <= 105;
    if (!Right && !Left)
        return 0;
    if (X > 695 - RampWidth)
        return (695 - X) * Grade;
    if (Left)
        return FMath::Min(80., (FMath::FloorToDouble(X / 56) + 1) * 20);
    return FMath::Min(80., X * Grade);
}

void FStudio::Room()
{
    UWorld *W = Mode->GetWorld();
    auto *UnitBox = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
    auto *UnitRound = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
    auto *UnitBall = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
    auto *Mat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Unit/M_Room.M_Room"));
    AActor *Room = W->SpawnActor<AActor>();
    auto *BaseNode = NewObject<USceneComponent>(Room);
    Room->SetRootComponent(BaseNode);
    BaseNode->RegisterComponent();
    TMap<FString, UMaterialInstanceDynamic *> Paint;
    auto Shape = [&](FVector Position, FVector Size, FString Hex, FRotator Rot = FRotator::ZeroRotator, double Glow = 0,
                     int Kind = 0)
    {
        auto *C = NewObject<UStaticMeshComponent>(Room);
        C->SetupAttachment(BaseNode);
        C->SetStaticMesh(Kind == 1 ? UnitRound : Kind == 2 ? UnitBall : UnitBox);
        C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        C->SetRelativeTransform(FTransform(Rot, Position, Size / 100));
        if (Mat)
        {
            FString Key = Hex + FString::SanitizeFloat(Glow);
            if (!Paint.Contains(Key))
            {
                auto *D = UMaterialInstanceDynamic::Create(Mat, Room);
                D->SetVectorParameterValue(TEXT("Tint"), FLinearColor::FromSRGBColor(FColor::FromHex(Hex)));
                D->SetScalarParameterValue(TEXT("Glow"), Glow);
                Paint.Add(Key, D);
            }
            C->SetMaterial(0, Paint[Key]);
        }
        C->SetCastShadow(Size.GetMin() > 1);
        C->RegisterComponent();
        return C;
    };
    const FString Ink = "182935", Tin = "637883", Metal = "405967", White = "C3D0C9", Mint = "61F9D8",
                  Orange = "FF9B5E";
    // Recessed plinth, inch marks and radial ticks.
    Shape({0, 0, -13}, {2800, 2800, 25}, "455764");
    for (int i = -5; i <= 5; i++)
        for (int j = -5; j <= 5; j++)
            Shape({i * 220., j * 220., -2.15}, {219.2, 219.2, 4}, "72838B");
    Shape({0, 0, -.8}, {352, 352, 1.58}, Metal, {}, 0, 1);
    Shape({0, 0, -.6}, {332, 332, 1.20}, Tin, {}, 0, 1);
    for (int k = 0; k < 64; k++)
    {
        FRotator R(0, 360 * k / 64., 0);
        Shape(R.Vector() * 170, {k % 4 == 0 ? 7. : 3., k % 4 == 0 ? 1.9 : .7, .1}, k % 16 == 0 ? Mint : White, R,
              k % 16 == 0 ? 1. : 0.);
    }
    for (int Wall = 0; Wall < 4; Wall++)
    {
        FRotator R(0, Wall * 90, 0);
        auto WallPanel = [&](FVector Center, FVector Size, FString Hex, double Glow = 0)
        { Shape(R.RotateVector(Center), Size, Hex, R, Glow); };
        WallPanel({1220, 0, 350}, {28, 2460, 750}, Ink);
        for (int i = -4; i <= 4; i++)
        {
            WallPanel({1202, i * 270., 350}, {16, 267, 720}, "51626C");
            WallPanel({1193, i * 270., 48}, {4, 267, 96}, "384B58");
            WallPanel({1193, i * 270., 610}, {4, 267, 220}, Metal);
            if (i % 2 != 0)
            {
                WallPanel({1190, i * 270., 290}, {8, 34, 390}, Ink);
                WallPanel({1183, i * 270., 300}, {8, 7, 345}, "DAF2FF", 2.5);
            }
        }
        WallPanel({1183, 0, 48}, {8, 2420, 6}, Ink);
        WallPanel({1177, 0, 55}, {6, 2420, 1.6}, "D7F1FA", 1.3);
        WallPanel({1177, 0, 5}, {6, 2420, 4}, "85C9DB", 1.4);
        WallPanel({1181, 0, 447}, {5, 2420, 6}, Ink);
        WallPanel({1181, 0, 460}, {6, 2420, 3}, "FFF6DE", 1.6);
        for (int Side : {-1, 1})
        {
            WallPanel({1185, Side * 527., 282}, {10, 126., 365}, Metal);
            for (int i = 0; i < 6; i++)
                WallPanel({1177, Side * 527., 182 + i * 23.}, {5, 89, 6}, Ink);
            WallPanel({1177, Side * 527., 417}, {5, 89, 12}, Orange, .9);
        }
    }
    // Two 80 cm platforms. +Y has a 20 degree ascent. -Y has four 20 cm steps.
    for (int Side : {-1, 1})
    {
        double Y = Side * 235.;
        for (int Dir : {-1, 1})
        {
            if (Side < 0 && Dir > 0)
                continue;
            const double X = Dir > 0 ? 250 + RampWidth * .5 : 945 - RampWidth * .5;
            FRotator R(Dir * 20, 0, 0);
            FVector Shift = R.RotateVector(FVector(0, 0, 5));
            Shape(FVector(X, Y, 40) - Shift, {FMath::Sqrt(RampWidth * RampWidth + 80 * 80), 210, 10}, Tin, R);
            for (int Edge : {-1, 1})
                Shape(FVector(X, Y + Edge * 96, 40) + Shift * .02, {RampWidth * 1.059, 4, .2}, Mint, R, .75);
            for (int i = 1; i <= 8; i++)
                Shape({X + Dir * ((i - .5) * RampWidth / 8. - RampWidth * .5), Y, (i - 1) * 5. - 3.},
                      {RampWidth / 8., 208, (i - 1) * 10. + 4.}, Metal);
        }
        if (Side < 0)
            for (int i = 0; i < 4; i++)
            {
                double X = 278. + 56 * i;
                Shape({X, Y, 10. * (i + 1)}, {56, 210, 20. * (i + 1)}, Tin);
                Shape({X - 26, Y, 20. * (i + 1)}, {3, 206, .4}, Orange, {}, .7);
            }
        double Start = Side < 0 ? 474 : 250 + RampWidth;
        Shape({(Start + 945. - RampWidth) * .5, Y, 40}, {945. - RampWidth - Start, 210, 80}, Metal);
        for (int Edge : {-1, 1})
            Shape({595, Y + Edge * 96, 80}, {230, 4, .15}, White);
        for (int i = 0; i < 10; i++)
            Shape({212, Y + i * 18. - 81, .02}, {6, 10, .1}, Side > 0 ? Mint : Orange, {}, .3);
    }

    // Station on the right, two freely movable calibration discs downrange.
    Shape({0, 465, 1}, {225, 225, 2}, Ink, {}, 0, 1);
    Shape({0, 465, 1.7}, {210, 210, 1}, "516876", {}, 0, 1);
    for (int k : {-1, 1})
    {
        Shape({95., 465. + k * 82, 45}, {44, 32, 90}, Ink);
        Shape({95., 465. + k * 82, 90}, {49, 37, 5}, Tin);
        Shape({95., 465. + k * 82, 94}, {24, 24, 4}, Mint, {}, 1.35, 1);
    }
    for (int k = 0; k < 2; k++)
    {
        for (int i = 0; i < 4; i++)
        {
            double Size[] = {86, 80, 54, 24};
            TargetComponents.Add(Shape({0, 0, 0}, {Size[i], Size[i], 5.}, i % 2 ? (k ? Mint : Orange) : Ink,
                                       FRotator(90, 0, 0), i % 2 ? .6 : 0., 1));
        }
    }
    Beam = Shape({0, 0, 0}, {2, 2, 2}, Mint, {}, 3, 1);
    Burst = Shape({0, 0, 0}, {3, 3, 3}, "FFF7C6", {}, 6, 2);
    Beacon = Shape({0, 0, 0}, {8, 8, 2}, Mint, {}, 1.7, 1);
    Beam->SetVisibility(false);
    Burst->SetVisibility(false);
    Beacon->SetVisibility(false);

    auto Source = [&](FRotator Angle, double Lux, FLinearColor Color, bool Shadow)
    {
        auto *Light = NewObject<UDirectionalLightComponent>(Room);
        Light->SetupAttachment(BaseNode);
        Light->SetMobility(EComponentMobility::Movable);
        Light->SetRelativeRotation(Angle);
        Light->SetIntensity(Lux);
        Light->SetLightColor(Color);
        Light->SetCastShadows(Shadow);
        Light->SetLightSourceAngle(3.);
        Light->RegisterComponent();
    };
    Source({-51, 145, 0}, 4.25, {1, .90, .82}, true);
    Source({-15, -117, 0}, 2.4, {.7, .85, 1}, false);
    Source({-31, 23, 0}, 4.8, {.62, .91, 1}, false);
    Source({36, -42, 0}, 1.6, {.68, .78, 1}, false);
    Source({23, 164, 0}, 1.4, {1, .86, .75}, false);
}

void FStudio::UpdateFX()
{
    if (!bReady)
        return;
    for (int i = 0; i < TargetComponents.Num(); i++)
    {
        auto *Disc = TargetComponents[i];
        FVector Center = Target + FVector(-(i % 4) * 1., (i / 4) * 490., 0);
        Disc->SetWorldLocation(Center);
        Disc->SetVisibility(bTarget || View == 3 || View == 5 || View == 6);
    }
    const bool Link = Base.Id == "channel_loop" || Pulse > 0;
    const bool Blink = (Base.Id == "blink_out" && Base.Time > .352) || (Base.Id == "blink_in" && Base.Time < .04);
    Actors[0]->SetVisibility(!Blink);
    FVector Start = Bone(Muzzle), End = Start + FRotator(AimPitch, Yaw + AimYaw, 0).Vector() * 370;
    if (bTarget)
        End = Target;
    Beam->SetVisibility(Link);
    Burst->SetVisibility(Link || Base.Id == "charge_hold");
    if (Link)
    {
        Beam->SetWorldTransform(FTransform(FQuat::FindBetweenVectors(FVector::UpVector, End - Start),
                                           (Start + End) * .5, FVector(.018, .018, (End - Start).Size() / 100.)));
    }
    double Size = Pulse > 0 ? .085 : .064 + .015 * FMath::Sin(ActiveTime * 20.);
    Burst->SetWorldTransform(FTransform(FQuat::Identity, Start, FVector(Size)));
    Beacon->SetVisibility(Base.Id == "deploy" && Base.Time > 1.13);
    Beacon->SetWorldLocation(Bone(BeaconBone) + FVector(0, 0, 8));
}

void FStudio::SetView(int Id)
{
    View = FMath::Clamp(Id, 0, 6);
    Orbit = 0;
    Pitch = 0;
    Zoom = 1;
}
FString FStudio::ViewName() const
{
    static const TCHAR *Views[] = {TEXT("FRONT"), TEXT("PROFILE"),  TEXT("ORBIT"), TEXT("CHASE"),
                                   TEXT("FACE"),  TEXT("TACTICAL"), TEXT("WIDE")};
    return Views[View];
}
void FStudio::SetCamera()
{
    if (!Camera)
        return;
    double Dist = 454, Fov = 54, Tilt = 4., Angle = 0.;
    FVector Focus = Pos + FVector(0., 0., 88. + Height * .64);
    switch (View)
    {
    case 1:
        Angle = 90;
        break;
    case 2:
        Angle = 34;
        Dist = 276;
        Tilt = 7;
        Focus.Z += 28;
        break;
    case 3:
        Angle = 180;
        Dist = 460;
        Tilt = 17;
        Fov = 66;
        break;
    case 4:
        Angle = 0;
        Dist = 111;
        Tilt = 1;
        Fov = 46;
        Focus = Bone(Head) + FVector(0, 0, 4);
        break;
    case 5:
        Angle = 180;
        Dist = 1690;
        Tilt = 55;
        Fov = 53;
        break;
    case 6:
        Angle = 22;
        Dist = 975;
        Tilt = 26;
        Fov = 67;
        Focus -= FRotator(0, Yaw, 0).Vector() * 145;
        break;
    default:
        break;
    }
    if (View < 3 && (Base.Id.StartsWith("dead") || Base.Id.StartsWith("death") || Base.Id.StartsWith("knockdown") ||
                     Base.Id.StartsWith("prone") || Base.Id.StartsWith("getup")))
    {
        Dist = 530;
        Tilt = 24;
        Focus.Z -= 20;
    }
    auto *C = Camera->GetCameraComponent();
    C->SetFieldOfView(Fov);
    C->bConstrainAspectRatio = false;
    FRotator Axis(FMath::Clamp(Tilt + Pitch, -8., 83.), Yaw + Angle + Orbit, 0);
    FVector Delta = Axis.Vector() * Dist * Zoom;
    FVector Eye = Focus + Delta;
    Eye.Z = FMath::Max(10., Eye.Z);
    Camera->SetActorLocationAndRotation(Eye, (Focus - Eye).Rotation());
}
