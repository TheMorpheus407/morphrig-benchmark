#include "Lab.h"
#include "Animation/AnimInstanceProxy.h"
#include "Animation/AnimNodeBase.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimationPoseData.h"
#include "TwoBoneIK.h"

namespace {
void SamplePose(const FSample& Src, FPoseContext& Dest) {
    Dest.ResetToRefPose();
    if (Src.Anim) {
        FAnimationPoseData Data(Dest);
        Src.Anim->GetAnimationPose(Data,FAnimExtractContext(Src.Time));
    }
}
FCompactPoseBoneIndex Index(const FBoneContainer& Bones, const FName Name) {
    return Bones.MakeCompactPoseIndex(FMeshPoseBoneIndex(Bones.GetReferenceSkeleton().FindBoneIndex(Name)));
}
bool ChildOf(const FCompactPose& Pose,FCompactPoseBoneIndex I,FCompactPoseBoneIndex Ancestor) {
    for (;I.IsValid();I=Pose.GetParentBoneIndex(I)) if (I==Ancestor) return true;
    return false;
}
FTransform Comp(const FCompactPose& Pose,FCompactPoseBoneIndex I) {
    FTransform Transform=Pose[I];
    for (auto P=Pose.GetParentBoneIndex(I);P.IsValid();P=Pose.GetParentBoneIndex(P)) Transform*=Pose[P];
    return Transform;
}
void Feet(FCompactPose& Pose, const FMix& State) {
    const auto& B=Pose.GetBoneContainer();
    auto Pelvis=Index(B,"pelvis");
    if (!Pelvis.IsValid()) return;
    const double Drop=FMath::Min3(0.,(double)State.Floor[0],(double)State.Floor[1]);
    if (Drop<-.01) {
        auto P=Pose.GetParentBoneIndex(Pelvis);
        FVector Local=P.IsValid()?Comp(Pose,P).InverseTransformVectorNoScale(FVector(0,0,Drop)):FVector(0,0,Drop);
        Pose[Pelvis].AddToTranslation(Local);
    }
    for(int32 Side=0;Side<2;++Side) {
        const TCHAR* Suffix=Side?TEXT("R"):TEXT("L");
        auto Bone=[&](const FString& Base) {
            auto I=Index(B,FName(*(Base+TEXT("_")+Suffix)));
            if (!I.IsValid()) I=Index(B,FName(*(Base+TEXT(".")+Suffix)));
            return I;
        };
        auto Hip=Bone("thigh"), Knee=Bone("shin"), Foot=Bone("foot");
        if (!Hip.IsValid() || !Knee.IsValid() || !Foot.IsValid()) continue;
        FTransform H=Comp(Pose,Hip),K=Comp(Pose,Knee),F=Comp(Pose,Foot);
        auto Parent=Comp(Pose,Pose.GetParentBoneIndex(Hip));
        FVector At=F.GetLocation()+FVector(0,0,State.Floor[Side]-Drop);
        FVector Pole=K.GetLocation()+FVector(0,80,2);
        AnimationCore::SolveTwoBoneIK(H,K,F,Pole,At,false,1,1);
        F.SetRotation(FQuat::FindBetweenNormals(FVector::UpVector,State.Normal[Side])*F.GetRotation());
        Pose[Hip]=H.GetRelativeTransform(Parent);
        Pose[Knee]=K.GetRelativeTransform(H);
        Pose[Foot]=F.GetRelativeTransform(K);
    }
}
struct FMorphProxy final : FAnimInstanceProxy {
    using FAnimInstanceProxy::FAnimInstanceProxy;
    FMix State;
    void PreUpdate(UAnimInstance* Anim,float Dt) override {
        FAnimInstanceProxy::PreUpdate(Anim,Dt);
        if(auto* Owner=Cast<ALabOperative>(Anim->GetOwningActor())) State=Owner->Mix;
    }
    bool Evaluate(FPoseContext& Out) override {
        SamplePose(State.Base,Out);
        const auto& Bones=Out.Pose.GetBoneContainer();
        const auto Spine=Index(Bones,"spine");
        auto Beacon=Index(Bones,"beacon");
        auto Strip=[&](FPoseContext& Pose) {
            for (auto I:Out.Pose.ForEachBoneIndex()) {
                FName Name=Bones.GetReferenceSkeleton().GetBoneName(Bones.MakeMeshPoseIndex(I).GetInt());
                if (Name=="root") Pose.Pose[I].SetTranslation(Bones.GetRefPoseTransform(I).GetTranslation());
            }
        };
        if(State.StripRoot)Strip(Out);
        if(State.Old.Anim && State.BaseBlend<1) {
            FPoseContext Old(Out); SamplePose(State.Old,Old); if(State.StripOldRoot)Strip(Old);
            for(auto I:Out.Pose.ForEachBoneIndex()) {
                auto Current=Out.Pose[I]; Out.Pose[I].Blend(Old.Pose[I],Current,State.BaseBlend);
            }
        }
        if(State.Layer.Anim && State.UpperWeight>0) {
            FPoseContext Layer(Out); SamplePose(State.Layer,Layer);
            for(auto I:Out.Pose.ForEachBoneIndex()) if (ChildOf(Out.Pose,I,Spine)||I==Beacon) {
                auto Current=Out.Pose[I]; Out.Pose[I].Blend(Current,Layer.Pose[I],State.UpperWeight);
            }
        }
        if(State.AimWeight>.001 && State.AimCenter.Anim) {
            FPoseContext A(Out),B(Out),C(Out),D(Out),Neutral(Out);
            SamplePose(State.Aim[0],A); SamplePose(State.Aim[1],B);
            SamplePose(State.Aim[2],C); SamplePose(State.Aim[3],D);
            SamplePose(State.AimCenter,Neutral);
            for(auto I:Out.Pose.ForEachBoneIndex()) if (ChildOf(Out.Pose,I,Spine)) {
                FTransform Lo,Hi,Target;
                Lo.Blend(A.Pose[I],B.Pose[I],State.AimX); Hi.Blend(C.Pose[I],D.Pose[I],State.AimX);
                Target.Blend(Lo,Hi,State.AimY);
                auto& T=Out.Pose[I];
                if(State.MaskLayer) {
                    FQuat Delta=Target.GetRotation()*Neutral.Pose[I].GetRotation().Inverse();
                    T.SetRotation(FQuat::Slerp(FQuat::Identity,Delta,State.AimWeight)*T.GetRotation());
                } else {
                    auto Current=T; T.Blend(Current,Target,State.AimWeight);
                }
            }
        }
        if(State.Hit.Anim && State.HitWeight>0) {
            FPoseContext Hit(Out),Basis(Out); SamplePose(State.Hit,Hit); SamplePose({State.Hit.Anim,0},Basis);
            for(auto I:Out.Pose.ForEachBoneIndex()) if (ChildOf(Out.Pose,I,Spine)) {
                auto& T=Out.Pose[I];
                FQuat Diff=Hit.Pose[I].GetRotation()*Basis.Pose[I].GetRotation().Inverse();
                T.SetRotation(FQuat::Slerp(FQuat::Identity,Diff,State.HitWeight)*T.GetRotation());
            }
        }
        for(int Eye=0;Eye<2;++Eye) if(State.EyeYaw[Eye]!=0||State.EyePitch[Eye]!=0) {
            auto I=Index(Bones,Eye?FName("eye_R"):FName("eye_L"));
            if(I.IsValid()) {
                auto Parent=Comp(Out.Pose,Out.Pose.GetParentBoneIndex(I));
                FVector Axis=Parent.InverseTransformVectorNoScale(FVector::UpVector);
                FVector PitchAxis=Parent.InverseTransformVectorNoScale(FVector::ForwardVector);
                Out.Pose[I].SetRotation(FQuat(Axis,FMath::DegreesToRadians(State.EyeYaw[Eye]))*
                    FQuat(PitchAxis,FMath::DegreesToRadians(State.EyePitch[Eye]))*Out.Pose[I].GetRotation());
            }
        }
        if(State.Terrain) Feet(Out.Pose,State);
        if(State.LockBeacon && Beacon.IsValid()) {
            const FTransform Parent=Comp(Out.Pose,Out.Pose.GetParentBoneIndex(Beacon));
            Out.Pose[Beacon]=State.Beacon.GetRelativeTransform(Parent);
        }
        Out.Pose.NormalizeRotations();
        return true;
    }
};
}
FAnimInstanceProxy* UMorphMotion::CreateAnimInstanceProxy() { return new FMorphProxy(this); }
void UMorphMotion::DestroyAnimInstanceProxy(FAnimInstanceProxy* Proxy) { delete static_cast<FMorphProxy*>(Proxy); }
