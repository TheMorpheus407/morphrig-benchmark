#include "Studio.h"
#include "Animation/AnimationPoseData.h"
#include "Animation/AttributesContainer.h"
#include "BonePose.h"
#include "Engine/SkeletalMesh.h"
#include "Misc/MemStack.h"

// Evaluate native, cooked UAnimSequence tracks in the mesh's full reference order.
// UPoseableMeshComponent allocates RequiredBones for every joint, irrespective of LOD.
void FStudio::Sample(const FString &Name, double Time, FPoseBuffer &Out)
{
    auto &C = Clip(Name);
    if (!C.Sequence)
    {
        Out = Mesh->GetRefSkeleton().GetRefBonePose();
        return;
    }
    FMemMark Scope(FMemStack::Get());
    FBoneContainer &Required = Actors[0]->RequiredBones;
    FCompactPose Pose;
    Pose.SetBoneContainer(&Required);
    Pose.ResetToRefPose();
    FBlendedCurve Curves;
    Curves.InitFrom(Required);
    UE::Anim::FStackAttributeContainer Attributes;
    FAnimationPoseData Data(Pose, Curves, Attributes);
    const double At = C.Length > 0 ? FMath::Clamp(Time / C.Length, 0., 1.) * C.Sequence->GetPlayLength() : 0;
    C.Sequence->GetAnimationPose(Data, FAnimExtractContext(At, false));
    Out.SetNumUninitialized(Names.Num());
    for (auto Key : Pose.ForEachBoneIndex())
        Out[Key.GetInt()] = Pose[Key];
}

void FStudio::Globals(const FPoseBuffer &Pose, FPoseBuffer &Out)
{
    Out.SetNumUninitialized(Pose.Num());
    for (int i = 0; i < Pose.Num(); i++)
        Out[i] = Parent[i] < 0 ? Pose[i] : Pose[i] * Out[Parent[i]];
}

FVector FStudio::Bone(int IndexIn) const
{
    if (!WorldPose.IsValidIndex(IndexIn))
        return Pos;
    return Actors[0]->GetComponentTransform().TransformPosition(WorldPose[IndexIn].GetLocation());
}

void FStudio::AimPose(FPoseBuffer &Pose)
{
    if (AimWeight <= .0001)
        return;
    const FString X = AimYaw < 0 ? "left" : "right", Y = AimPitch < 0 ? "down" : "up";
    auto *A = Stills.Find("aim_level_center");
    auto *B = Stills.Find("aim_level_" + X);
    auto *C = Stills.Find("aim_" + Y + "_center");
    auto *D = Stills.Find("aim_" + Y + "_" + X);
    if (!A || !B || !C || !D)
        return;
    const double U = FMath::Abs(AimYaw) / 60, V = FMath::Abs(AimPitch) / 35;
    for (int i : UpperMask)
    {
        FTransform Low, High;
        Low.Blend((*A)[i], (*B)[i], U);
        High.Blend((*C)[i], (*D)[i], U);
        Low.BlendWith(High, V);
        Pose[i].BlendWith(Low, AimWeight);
    }
}

void FStudio::AddDelta(FPoseBuffer &Pose, const FLayer &Layer)
{
    if (!Layer.Active())
        return;
    auto *Origin = Stills.Find(Layer.Id);
    if (!Origin)
        return;
    FPoseBuffer Value;
    Sample(Layer.Id, Layer.Time, Value);
    for (int i : UpperMask)
    {
        const auto &A = (*Origin)[i];
        const auto &B = Value[i];
        Pose[i].SetRotation((B.GetRotation() * A.GetRotation().Inverse() * Pose[i].GetRotation()).GetNormalized());
        Pose[i].AddToTranslation(B.GetLocation() - A.GetLocation());
    }
}

void FStudio::Rig(double Dt)
{
    FPoseBuffer Pose;
    Sample(Base.Id, Base.Time, Pose);
    if (Base.Id.StartsWith("dash_"))
        Pose[0].SetTranslation(Mesh->GetRefSkeleton().GetRefBonePose()[0].GetTranslation());
    const bool CanAim = !bSolo && Walkable();
    if (bTarget)
    {
        FRotator Look = (Target - Pos - FVector(0, 0, 145)).Rotation();
        GoalYaw = FMath::Clamp(FMath::UnwindDegrees(Look.Yaw - Yaw), -60., 60.);
        GoalPitch = FMath::Clamp(Look.Pitch, -35., 35.);
    }
    const double Weight = CanAim && (bAim || bTarget || Shot.Active()) ? 1 : 0;
    if (Dt > 0)
    {
        AimWeight = FMath::FInterpConstantTo(AimWeight, Weight, Dt, Shot.Active() ? 16. : 7.);
        AimYaw = FMath::FInterpTo(AimYaw, GoalYaw, Dt, 14.);
        AimPitch = FMath::FInterpTo(AimPitch, GoalPitch, Dt, 14.);
    }
    if (CanAim)
    {
        AimPose(Pose);
        AddDelta(Pose, Shot);
        AddDelta(Pose, Impact);
    }
    if (Fade > 0 && FromPose.Num() == Pose.Num())
    {
        Fade = FMath::Max(0., Fade - Dt);
        const double W = FMath::SmoothStep(0., FadeTime, Fade);
        for (int i = 0; i < Pose.Num(); i++)
            if (i != BeaconBone)
                Pose[i].BlendWith(FromPose[i], W);
    }
    if (Controls.IsValidIndex(FaceSelection))
    {
        auto *Value = Stills.Find(Controls[FaceSelection]);
        if (Value)
            for (int i : FaceMask)
                Pose[i].BlendWith((*Value)[i], FaceWeight);
    }
    Previous = Pose;
    Unit->SetActorLocationAndRotation(Pos + FVector(0, 0, 90 + Height), FRotator(0, Yaw + ImportYaw, 0));
    if (bGroundIK && !bSolo && Walkable())
        AdaptFeet(Pose, Dt);
    else
        for (auto &Foot : Feet)
        {
            Foot.bPlanted = false;
            Foot.GroundOffset = 0;
        }
    Actors[0]->BoneSpaceTransforms = Pose;
    Actors[0]->RefreshBoneTransforms();
    Globals(Pose, WorldPose);
    if (bGroup)
    {
        const FString Id = Moving() || Current().Loop ? Base.Id : Idle();
        for (int i = 1; i < Actors.Num(); i++)
        {
            auto *A = Actors[i];
            int Slot = (i - 1) % 3 - 1, Row = (i - 1) / 3 + 1;
            FVector Place = Pos + FRotator(0, Yaw, 0).RotateVector(FVector(-150 * Row, Slot * 175, 0));
            Place.Z = StudioFloor(Place);
            A->SetWorldLocationAndRotation(Place, FRotator(0, Yaw + ImportYaw, 0));
            double T = FMath::Fmod(ActiveTime + i * .371, FMath::Max(.001, Clip(Id).Length));
            Sample(Id, T, A->BoneSpaceTransforms);
            A->RefreshBoneTransforms();
        }
    }
}

// Solve against the same analytic surfaces that produced the room geometry.
// During contact a world-space anchor stabilizes the foot in the horizontal plane.
// Recover the authored pole from the knee and rotate each segment without stretching.
void FStudio::AdaptFeet(FPoseBuffer &Pose, double Dt)
{
    Globals(Pose, WorldPose);
    FTransform Model = Actors[0]->GetComponentTransform();
    FVector Goals[2], Normals[2];
    double Drop = 0;
    const double Phase = Base.Time / FMath::Max(.001, Current().Length);
    const double Stance = Base.Id.StartsWith("walk_") ? .54 : Base.Id == "sprint_f" ? .24 : .30;
    for (int i = 0; i < 2; i++)
    {
        auto &Foot = Feet[i];
        FVector Original = Bone(Foot.Ankle);
        double U = FMath::Fmod(Phase + .5 * i, 1.);
        const bool Contact = Moving() && U < Stance && Fade < .035;
        if (!Foot.bPlanted || !Contact || FVector::Dist2D(Foot.Lock, Original) > 25.)
            Foot.Lock = Original;
        Foot.bPlanted = Contact;
        FVector TargetPoint = Original;
        if (Contact)
        {
            double Alpha = FMath::SmoothStep(0., .04, U) * (1. - FMath::SmoothStep(Stance - .035, Stance, U));
            TargetPoint.X = FMath::Lerp(Original.X, Foot.Lock.X, Alpha);
            TargetPoint.Y = FMath::Lerp(Original.Y, Foot.Lock.Y, Alpha);
        }
        const double Surface = StudioFloor(TargetPoint);
        double Offset = Surface - Pos.Z;
        if (Moving() && !Contact)
        {
            FVector Ahead = TargetPoint + FRotator(0, Yaw, 0).RotateVector(Move) * 11;
            Offset = FMath::Max(Offset, StudioFloor(Ahead) - Pos.Z);
        }
        Foot.GroundOffset = FMath::FInterpTo(Foot.GroundOffset, Offset, Dt, 22);
        TargetPoint.Z += FMath::Max(Foot.GroundOffset, Offset - 1.6);
        if (Contact)
            TargetPoint.Z = Surface + Original.Z - Pos.Z;
        double Slope = (StudioFloor(TargetPoint + FVector(4, 0, 0)) - StudioFloor(TargetPoint - FVector(4, 0, 0))) / 8;
        if (FMath::Abs(Slope) > .4)
            Slope = 0;
        Normals[i] = Model.InverseTransformVectorNoScale(FVector(-Slope, 0, 1).GetSafeNormal());
        Goals[i] = Model.InverseTransformPosition(TargetPoint);
        Drop = FMath::Min(Drop, Foot.GroundOffset);
        const FVector H = WorldPose[Foot.Hip].GetLocation(), K = WorldPose[Foot.Knee].GetLocation(),
                      A = WorldPose[Foot.Ankle].GetLocation();
        const double Reach = (H - K).Size() + (K - A).Size() - .08;
        Drop = FMath::Min(Drop, Reach - (H - Goals[i]).Size());
    }
    Drop = FMath::Max(-20., Drop);
    Pose[Pelvis].AddToTranslation(WorldPose[Parent[Pelvis]].InverseTransformVector(FVector(0, 0, Drop)));
    Globals(Pose, WorldPose);
    for (int i = 0; i < 2; i++)
    {
        const auto &F = Feet[i];
        const auto &Upper = WorldPose[F.Hip];
        const auto &Lower = WorldPose[F.Knee];
        const auto &Ankle = WorldPose[F.Ankle];
        FVector A = Upper.GetLocation(), B = Lower.GetLocation(), C = Ankle.GetLocation();
        FVector AB = B - A, BC = C - B, AT = Goals[i] - A;
        double L = AB.Size(), M = BC.Size(), D = FMath::Clamp(AT.Size(), FMath::Abs(L - M) + .01, L + M - .01);
        if (L < 1 || M < 1)
            continue;
        FVector Axis = AT.GetSafeNormal();
        auto Pole = FVector::VectorPlaneProject(AB, (C - A).GetSafeNormal());
        if (Pole.Size() < .05)
            Pole = FRotator(0, -ImportYaw, 0).Vector();
        FVector Side = FVector::VectorPlaneProject(Pole, Axis).GetSafeNormal();
        double Along = (L * L + D * D - M * M) / (2 * D);
        FVector Bend = Axis * Along + Side * FMath::Sqrt(FMath::Max(0., L * L - Along * Along));
        FQuat HipRot = FQuat::FindBetweenVectors(AB, Bend) * Upper.GetRotation();
        FQuat KneeRot = FQuat::FindBetweenVectors(BC, Axis * D - Bend) * Lower.GetRotation();
        FQuat AnkleRot = FQuat::FindBetweenNormals(FVector::UpVector, Normals[i]) * Ankle.GetRotation();
        Pose[F.Hip].SetRotation((WorldPose[Parent[F.Hip]].GetRotation().Inverse() * HipRot).GetNormalized());
        Pose[F.Knee].SetRotation((HipRot.Inverse() * KneeRot).GetNormalized());
        Pose[F.Ankle].SetRotation((KneeRot.Inverse() * AnkleRot).GetNormalized());
    }
}
