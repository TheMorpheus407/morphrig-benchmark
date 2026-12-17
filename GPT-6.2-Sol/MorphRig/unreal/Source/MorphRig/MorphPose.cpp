#include "MorphOperative.h"
#include "Animation/AnimInstanceProxy.h"
#include "Animation/AnimNodeBase.h"
#include "Animation/AnimationPoseData.h"
#include "Animation/AnimSequence.h"
#include "Misc/Parse.h"
#if WITH_EDITOR
#include "Animation/AnimData/IAnimationDataModel.h"
#endif
#include "AnimationRuntime.h"
#include "Components/SkeletalMeshComponent.h"
#include "TwoBoneIK.h"

namespace
{
void Sample(FPoseContext& Pose, const FMorphSample& Input)
{
    Pose.ResetToRefPose();
    if (Input.Asset)
    {
        FAnimationPoseData Data(Pose);
        Input.Asset->GetAnimationPose(Data, FAnimExtractContext(Input.Time, Input.RootMotion));
    }
}

void Blend(FTransform& A, const FTransform& B, float Alpha)
{
    A.BlendWith(B, Alpha);
}

FString BoneName(const FBoneContainer& Bones, FCompactPoseBoneIndex Index)
{
    const int32 MeshIndex = Bones.MakeMeshPoseIndex(Index).GetInt();
    return Bones.GetReferenceSkeleton().GetBoneName(MeshIndex).ToString();
}

FCompactPoseBoneIndex FindBone(const FBoneContainer& Bones, const TCHAR* Name)
{
    FString Label(Name);
    int32 Index = Bones.GetReferenceSkeleton().FindBoneIndex(FName(*Label));
    if (Index == INDEX_NONE)
    {
        Label.ReplaceInline(TEXT("."), TEXT("_"));
        Index = Bones.GetReferenceSkeleton().FindBoneIndex(FName(*Label));
    }
    return Bones.MakeCompactPoseIndex(FMeshPoseBoneIndex(Index));
}

float UpperWeight(const FString& Bone)
{
    if (Bone == TEXT("spine_01")) return 0.22f;
    if (Bone == TEXT("spine_02")) return 0.58f;
    if (Bone == TEXT("root") || Bone == TEXT("pelvis") ||
        Bone.StartsWith(TEXT("thigh")) || Bone.StartsWith(TEXT("shin")) ||
        Bone.StartsWith(TEXT("foot")) || Bone.StartsWith(TEXT("toe")) ||
        Bone.StartsWith(TEXT("heel")) || Bone.Contains(TEXT("ground")))
    {
        return 0;
    }
    return 1;
}

bool Facial(const FString& Bone)
{
    return Bone.StartsWith(TEXT("eye")) || Bone.StartsWith(TEXT("lid")) ||
        Bone.StartsWith(TEXT("brow")) || Bone.StartsWith(TEXT("cheek")) ||
        Bone.StartsWith(TEXT("lip")) || Bone == TEXT("jaw") || Bone == TEXT("tongue");
}

FTransform ComponentBone(const FCompactPose& Pose, FCompactPoseBoneIndex Index)
{
    FTransform Result = Pose[Index];
    for (auto Parent = Pose.GetParentBoneIndex(Index); Parent.IsValid();
        Parent = Pose.GetParentBoneIndex(Parent))
    {
        Result *= Pose[Parent];
    }
    return Result;
}

FTransform ComponentReference(const FBoneContainer& Bones, FCompactPoseBoneIndex Index)
{
    FTransform Result = Bones.GetRefPoseTransform(Index);
    for (auto Parent = Bones.GetParentBoneIndex(Index); Parent.IsValid(); Parent = Bones.GetParentBoneIndex(Parent))
    {
        Result *= Bones.GetRefPoseTransform(Parent);
    }
    return Result;
}

void BindWornProp(FCompactPose& Pose, const TCHAR* PropName, const TCHAR* CarrierName)
{
    const FBoneContainer& Bones = Pose.GetBoneContainer();
    const auto Prop = FindBone(Bones, PropName);
    const auto Carrier = FindBone(Bones, CarrierName);
    if (!Prop.IsValid() || !Carrier.IsValid()) return;
    const auto Parent = Pose.GetParentBoneIndex(Prop);
    if (!Parent.IsValid()) return;

    // A worn prop follows its carrier after the locomotion, aim and action masks.
    const FTransform Local = ComponentReference(Bones, Prop).GetRelativeTransform(ComponentReference(Bones, Carrier));
    Pose[Prop] = (Local * ComponentBone(Pose, Carrier)).GetRelativeTransform(ComponentBone(Pose, Parent));
}

void SolveGround(FCompactPose& Pose, const FMorphGround& Ground, int32 Side)
{
    if (Ground.Weight < 0.001) return;
    const FBoneContainer& Bones = Pose.GetBoneContainer();
    const auto Thigh = FindBone(Bones, Side == 0 ? TEXT("thigh.L") : TEXT("thigh.R"));
    const auto Shin = FindBone(Bones, Side == 0 ? TEXT("shin.L") : TEXT("shin.R"));
    const auto Foot = FindBone(Bones, Side == 0 ? TEXT("foot.L") : TEXT("foot.R"));
    if (!Thigh.IsValid() || !Shin.IsValid() || !Foot.IsValid()) return;

    FTransform Hip = ComponentBone(Pose, Thigh);
    FTransform Knee = ComponentBone(Pose, Shin);
    FTransform Ankle = ComponentBone(Pose, Foot);
    FVector Target = Ankle.GetTranslation();
    Target.Z += Ground.Offset;
    if (Ground.Locked)
    {
        FVector Correction = Ground.Lock - Target;
        Correction.Z = 0;
        Target += Correction.GetClampedToMaxSize(12) * 0.75;
    }
    const FVector Pole = Knee.GetLocation() + FVector(45, 0, 0);
    AnimationCore::SolveTwoBoneIK(Hip, Knee, Ankle, Pole, Target, false, 1.0, 1.0);
    const FQuat Tilt = FQuat::FindBetweenNormals(FVector::UpVector, Ground.Normal);
    Ankle.SetRotation((Tilt * Ankle.GetRotation()).GetNormalized());
    const auto Parent = Pose.GetParentBoneIndex(Thigh);
    const FTransform Pelvis = Parent.IsValid() ? ComponentBone(Pose, Parent) : FTransform::Identity;
    const float Weight = Ground.Weight;
    Blend(Pose[Thigh], Hip.GetRelativeTransform(Pelvis), Weight);
    Blend(Pose[Shin], Knee.GetRelativeTransform(Hip), Weight);
    Blend(Pose[Foot], Ankle.GetRelativeTransform(Knee), Weight);
}
}

struct FMorphPoseProxy final : FAnimInstanceProxy
{
    explicit FMorphPoseProxy(UAnimInstance* Instance) : FAnimInstanceProxy(Instance) {}

    virtual void PreUpdate(UAnimInstance* Instance, float DeltaSeconds) override
    {
        FAnimInstanceProxy::PreUpdate(Instance, DeltaSeconds);
        if (const auto* Actor = Cast<AMorphOperative>(Instance->GetOwningActor()))
        {
            Frame = Actor->GetFrame();
        }
    }

    virtual bool Evaluate(FPoseContext& Out) override
    {
        Sample(Out, Frame.Body);
        const FBoneContainer& Bones = Out.Pose.GetBoneContainer();
        if (Frame.Body.Asset && !LoggedPose && FParse::Param(FCommandLine::Get(), TEXT("MorphPoseDebug")))
        {
            LoggedPose = true;
            for (const TCHAR* Name : {TEXT("root"), TEXT("pelvis"), TEXT("spine_01"), TEXT("spine_02"),
                TEXT("chest"), TEXT("neck"), TEXT("head")})
            {
                const auto Index = FindBone(Bones, Name);
                if (!Index.IsValid()) continue;
                const FTransform Pose = Out.Pose[Index];
                const auto& Ref = Bones.GetRefPoseTransform(Index);
                FTransform Encoded;
                Frame.Body.Asset->GetBoneTransform(Encoded, FSkeletonPoseBoneIndex(Bones.GetSkeletonIndex(Index)),
                    FAnimExtractContext(Frame.Body.Time), false);
                if (FName(Name) == TEXT("root"))
                {
                    UE_LOG(LogTemp, Display, TEXT("MORPHRIG_ROOT_AXIS pose=%s ref=%s encoded=%s"),
                        *Pose.GetRotation().Rotator().ToCompactString(), *Ref.GetRotation().Rotator().ToCompactString(),
                        *Encoded.GetRotation().Rotator().ToCompactString());
                }
                UE_LOG(LogTemp, Display, TEXT("MORPHRIG_POSE_DEBUG %s %s pose=%s scale=%s ref=%s refScale=%s encoded=%s encodedScale=%s"),
                    *Frame.Body.Asset->GetName(), Name, *Pose.GetTranslation().ToCompactString(),
                    *Pose.GetScale3D().ToCompactString(), *Ref.GetTranslation().ToCompactString(),
                    *Ref.GetScale3D().ToCompactString(), *Encoded.GetTranslation().ToCompactString(), *Encoded.GetScale3D().ToCompactString());
#if WITH_EDITOR
                const auto* Model = Frame.Body.Asset->GetDataModel();
                if (Model)
                {
                    const FTransform Raw = Model->GetBoneTrackTransform(FName(Name), FFrameNumber(0));
                    UE_LOG(LogTemp, Display, TEXT("MORPHRIG_POSE_MODEL %s translation=%s scale=%s"),
                        Name, *Raw.GetTranslation().ToCompactString(), *Raw.GetScale3D().ToCompactString());
                }
#endif
            }
        }

        if (Frame.NearbyTravel.Asset && Frame.TravelWeight > 0.001f)
        {
            FPoseContext Other(Out);
            Sample(Other, Frame.NearbyTravel);
            for (auto I : Out.Pose.ForEachBoneIndex())
            {
                Blend(Out.Pose[I], Other.Pose[I], Frame.TravelWeight);
            }
        }

        if (Frame.AimWeight > 0.001f && Frame.Aim[0])
        {
            FPoseContext LL(Out), RL(Out), LU(Out), RU(Out);
            Sample(LL, {Frame.Aim[0]});
            Sample(RL, {Frame.Aim[1]});
            Sample(LU, {Frame.Aim[2]});
            Sample(RU, {Frame.Aim[3]});
            for (auto I : Out.Pose.ForEachBoneIndex())
            {
                const FString Bone = BoneName(Bones, I);
                const float Weight = UpperWeight(Bone) * Frame.AimWeight;
                if (Weight <= 0 || Facial(Bone)) continue;
                Blend(LL.Pose[I], RL.Pose[I], Frame.AimBlend.X);
                Blend(LU.Pose[I], RU.Pose[I], Frame.AimBlend.X);
                Blend(LL.Pose[I], LU.Pose[I], Frame.AimBlend.Y);
                Blend(Out.Pose[I], LL.Pose[I], Weight);
            }
        }

        if (Frame.Overlay.Asset && Frame.OverlayWeight > 0.001f)
        {
            FPoseContext Layer(Out), Neutral(Out);
            Sample(Layer, Frame.Overlay);
            if (Frame.AimWeight > 0.001f) Sample(Neutral, {Frame.Overlay.Asset, 0});
            for (auto I : Out.Pose.ForEachBoneIndex())
            {
                const FString Bone = BoneName(Bones, I);
                float Weight = UpperWeight(Bone) * Frame.OverlayWeight;
                if (Facial(Bone)) Weight *= 0.35f;
                if (Weight <= 0) continue;
                if (Frame.AimWeight > 0.001f)
                {
                    FTransform Target = Out.Pose[I];
                    const FQuat Delta = Layer.Pose[I].GetRotation() * Neutral.Pose[I].GetRotation().Inverse();
                    Target.SetRotation((Delta * Target.GetRotation()).GetNormalized());
                    Target.AddToTranslation(Layer.Pose[I].GetTranslation() - Neutral.Pose[I].GetTranslation());
                    Blend(Out.Pose[I], Target, Weight);
                }
                else Blend(Out.Pose[I], Layer.Pose[I], Weight);
            }
        }

        if (Frame.Hit.Asset)
        {
            FPoseContext Hit(Out), Zero(Out);
            Sample(Hit, Frame.Hit);
            Sample(Zero, {Frame.Hit.Asset, 0});
            for (auto I : Out.Pose.ForEachBoneIndex())
            {
                const float Weight = UpperWeight(BoneName(Bones, I));
                if (Weight <= 0) continue;
                const FQuat Delta = Hit.Pose[I].GetRotation() * Zero.Pose[I].GetRotation().Inverse();
                Out.Pose[I].SetRotation((FQuat::Slerp(FQuat::Identity, Delta, Weight) *
                    Out.Pose[I].GetRotation()).GetNormalized());
                Out.Pose[I].AddToTranslation((Hit.Pose[I].GetTranslation() - Zero.Pose[I].GetTranslation()) * Weight);
            }
        }

        if (Frame.Face.Asset)
        {
            FPoseContext Face(Out);
            Sample(Face, Frame.Face);
            for (auto I : Out.Pose.ForEachBoneIndex())
            {
                if (Facial(BoneName(Bones, I))) Blend(Out.Pose[I], Face.Pose[I], Frame.FaceWeight);
            }
            Out.Curve.LerpTo(Face.Curve, Frame.FaceWeight);
        }

        if (Serial != Frame.Serial || Previous.Num() != Out.Pose.GetNumBones())
        {
            if (Previous.Num() == Out.Pose.GetNumBones()) BlendOrigin = Previous;
            else BlendOrigin.Reset();
            Serial = Frame.Serial;
        }
        const float Transition = FMath::SmoothStep(0.0f, 1.0f, Frame.Transition);
        if (BlendOrigin.Num() == Out.Pose.GetNumBones() && Transition < 1)
        {
            for (auto I : Out.Pose.ForEachBoneIndex())
            {
                const FTransform Goal = Out.Pose[I];
                Out.Pose[I] = BlendOrigin[I.GetInt()];
                Blend(Out.Pose[I], Goal, Transition);
            }
        }
        const FName BodyName = Frame.Body.Asset ? Frame.Body.Asset->GetFName() : NAME_None;
        if (BodyName != TEXT("reload")) BindWornProp(Out.Pose, TEXT("prop_cell"), TEXT("forearm.R"));
        if (BodyName != TEXT("deploy")) BindWornProp(Out.Pose, TEXT("prop_beacon"), TEXT("pelvis"));

        Previous.SetNumUninitialized(Out.Pose.GetNumBones());
        for (auto I : Out.Pose.ForEachBoneIndex()) Previous[I.GetInt()] = Out.Pose[I];
        const auto Pelvis = FindBone(Bones, TEXT("pelvis"));
        if (Pelvis.IsValid())
        {
            const double Down = FMath::Min(Frame.Ground[0].Offset * Frame.Ground[0].Weight,
                Frame.Ground[1].Offset * Frame.Ground[1].Weight);
            if (Down < -0.5)
            {
                const auto Parent = Out.Pose.GetParentBoneIndex(Pelvis);
                const FTransform Root = ComponentBone(Out.Pose, Parent);
                Out.Pose[Pelvis].AddToTranslation(Root.InverseTransformVector(
                    FVector(0, 0, FMath::Clamp(Down * 0.42, -8.5, 0.0))));
            }
        }
        SolveGround(Out.Pose, Frame.Ground[0], 0);
        SolveGround(Out.Pose, Frame.Ground[1], 1);
        Out.Pose.NormalizeRotations();
        return true;
    }

private:
    FMorphFrame Frame;
    uint32 Serial = 0;
    bool LoggedPose = false;
    TArray<FTransform> Previous;
    TArray<FTransform> BlendOrigin;
};

FAnimInstanceProxy* UMorphAnimInstance::CreateAnimInstanceProxy()
{
    return new FMorphPoseProxy(this);
}

void UMorphAnimInstance::DestroyAnimInstanceProxy(FAnimInstanceProxy* Proxy)
{
    delete Proxy;
}
