#include "OperativeAnimInstance.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimNodeBase.h"
#include "Animation/AnimationPoseData.h"
#include "Animation/AnimCurveTypes.h"
#include "AnimationRuntime.h"
#include "BonePose.h"
#include "BoneContainer.h"
#include "Components/SkeletalMeshComponent.h"

static FTransform MixTransform(const FTransform& A, const FTransform& B, float Alpha)
{
	if (Alpha <= 0.f) return A;
	if (Alpha >= 1.f) return B;
	FTransform R;
	R.SetTranslation(FMath::Lerp(A.GetTranslation(), B.GetTranslation(), Alpha));
	R.SetRotation(FQuat::Slerp(A.GetRotation(), B.GetRotation(), Alpha).GetNormalized());
	R.SetScale3D(FMath::Lerp(A.GetScale3D(), B.GetScale3D(), Alpha));
	return R;
}

static float UpperWeightForBone(const FString& Name)
{
	if (Name == TEXT("root") || Name == TEXT("Operative_Rig") || Name == TEXT("pelvis"))
		return 0.f;
	if (Name.StartsWith(TEXT("thigh")) || Name.StartsWith(TEXT("calf")) || Name.StartsWith(TEXT("foot")) || Name.StartsWith(TEXT("toe")))
		return 0.f;
	if (Name == TEXT("spine_01")) return 0.30f;
	if (Name == TEXT("spine_02")) return 0.62f;
	if (Name == TEXT("spine_03")) return 1.0f;
	return 1.0f;
}

void FOperativeAnimInstanceProxy::Initialize(UAnimInstance* InAnimInstance)
{
	FAnimInstanceProxy::Initialize(InAnimInstance);
	OverlayBoneWeights.Reset();
	HitBoneWeights.Reset();
}

void FOperativeAnimInstanceProxy::PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds)
{
	FAnimInstanceProxy::PreUpdate(InAnimInstance, DeltaSeconds);
	UOperativeAnimInstance* Inst = Cast<UOperativeAnimInstance>(InAnimInstance);
	if (!Inst) return;
	BaseSeq = Inst->BaseSeq;
	PrevSeq = Inst->PrevSeq;
	BaseTime = Inst->BaseTime;
	PrevTime = Inst->PrevTime;
	bBaseLoop = Inst->bBaseLoop;
	BaseBlend = Inst->BaseBlend;
	OverlaySeq = Inst->OverlaySeq;
	OverlayPrevSeq = Inst->OverlayPrevSeq;
	OverlayTime = Inst->OverlayTime;
	OverlayPrevTime = Inst->OverlayPrevTime;
	bOverlayLoop = Inst->bOverlayLoop;
	OverlayBlend = Inst->OverlayBlend;
	OverlayWeight = Inst->OverlayWeight;
	AimSeq = Inst->AimSeq;
	AimPrevSeq = Inst->AimPrevSeq;
	AimBlend = Inst->AimBlend;
	AimWeight = Inst->AimWeight;
	HitSeq = Inst->HitSeq;
	HitTime = Inst->HitTime;
	HitWeight = Inst->HitWeight;
	bHitActive = Inst->bHitActive;
}

bool FOperativeAnimInstanceProxy::Evaluate(FPoseContext& Output)
{
	Output.ResetToRefPose();
	const FBoneContainer& Container = Output.Pose.GetBoneContainer();
	const int32 NumBones = Output.Pose.GetNumBones();
	if (BaseSeq == nullptr)
	{
		return true;
	}
	if (OverlayBoneWeights.Num() != NumBones)
	{
		OverlayBoneWeights.SetNumZeroed(NumBones);
		HitBoneWeights.SetNumZeroed(NumBones);
		for (int32 i = 0; i < NumBones; ++i)
		{
			FCompactPoseBoneIndex CBone(i);
			int32 SkelIdx = Container.GetSkeletonIndex(CBone);
			FName BoneName = Container.GetReferenceSkeleton().GetBoneName(SkelIdx);
			FString S = BoneName.ToString();
			OverlayBoneWeights[i] = UpperWeightForBone(S);
			HitBoneWeights[i] = UpperWeightForBone(S);
			if (S == TEXT("root")) RootBoneIndex = i;
		}
	}
	auto EvalSeq = [&](UAnimSequence* Seq, float Time, bool bLoop, FCompactPose& Pose, FBlendedCurve& Curve, UE::Anim::FStackAttributeContainer& Attr)
	{
		Pose.SetBoneContainer(&Container);
		Curve.InitFrom(Output.Curve);
		FAnimationPoseData PD(Pose, Curve, Attr);
		FAnimExtractContext Ctx(static_cast<double>(Time), false, FDeltaTimeRecord(), bLoop);
		Ctx.bExtractRootMotion = false;
		Seq->GetAnimationPose(PD, Ctx);
	};
	// ---- base ----
	{
		FAnimationPoseData OutPD(Output);
		FAnimExtractContext Ctx(static_cast<double>(BaseTime), false, FDeltaTimeRecord(), bBaseLoop);
		Ctx.bExtractRootMotion = false;
		BaseSeq->GetAnimationPose(OutPD, Ctx);
	}
	if (PrevSeq && BaseBlend < 1.f)
	{
		FCompactPose PrevPose;
		FBlendedCurve PrevCurve;
		UE::Anim::FStackAttributeContainer PrevAttr;
		EvalSeq(PrevSeq, PrevTime, bBaseLoop, PrevPose, PrevCurve, PrevAttr);
		const float Alpha = FMath::Clamp(BaseBlend, 0.f, 1.f);
		for (int32 i = 0; i < NumBones; ++i)
		{
			Output.Pose[FCompactPoseBoneIndex(i)] = MixTransform(PrevPose[FCompactPoseBoneIndex(i)], Output.Pose[FCompactPoseBoneIndex(i)], Alpha);
		}
	}
	// ---- aim overlay ----
	if (AimSeq && AimWeight > 0.001f)
	{
		FCompactPose APose;
		FBlendedCurve ACurve;
		UE::Anim::FStackAttributeContainer AAttr;
		EvalSeq(AimSeq, 0.f, false, APose, ACurve, AAttr);
		if (AimPrevSeq && AimBlend < 1.f)
		{
			FCompactPose PPose;
			FBlendedCurve PCurve;
			UE::Anim::FStackAttributeContainer PAttr;
			EvalSeq(AimPrevSeq, 0.f, false, PPose, PCurve, PAttr);
			const float Alpha = FMath::Clamp(AimBlend, 0.f, 1.f);
			for (int32 i = 0; i < NumBones; ++i)
			{
				APose[FCompactPoseBoneIndex(i)] = MixTransform(PPose[FCompactPoseBoneIndex(i)], APose[FCompactPoseBoneIndex(i)], Alpha);
			}
		}
		for (int32 i = 0; i < NumBones; ++i)
		{
			float W = OverlayBoneWeights[i] * AimWeight;
			if (W > 0.001f)
			{
				Output.Pose[FCompactPoseBoneIndex(i)] = MixTransform(Output.Pose[FCompactPoseBoneIndex(i)], APose[FCompactPoseBoneIndex(i)], W);
			}
		}
	}
	// ---- upper-body overlay ----
	if (OverlaySeq && OverlayWeight > 0.001f)
	{
		FCompactPose OPose;
		FBlendedCurve OCurve;
		UE::Anim::FStackAttributeContainer OAttr;
		EvalSeq(OverlaySeq, OverlayTime, bOverlayLoop, OPose, OCurve, OAttr);
		if (OverlayPrevSeq && OverlayBlend < 1.f)
		{
			FCompactPose PPose;
			FBlendedCurve PCurve;
			UE::Anim::FStackAttributeContainer PAttr;
			EvalSeq(OverlayPrevSeq, OverlayPrevTime, bOverlayLoop, PPose, PCurve, PAttr);
			const float Alpha = FMath::Clamp(OverlayBlend, 0.f, 1.f);
			for (int32 i = 0; i < NumBones; ++i)
			{
				OPose[FCompactPoseBoneIndex(i)] = MixTransform(PPose[FCompactPoseBoneIndex(i)], OPose[FCompactPoseBoneIndex(i)], Alpha);
			}
		}
		for (int32 i = 0; i < NumBones; ++i)
		{
			float W = OverlayBoneWeights[i] * OverlayWeight;
			if (W > 0.001f)
			{
				Output.Pose[FCompactPoseBoneIndex(i)] = MixTransform(Output.Pose[FCompactPoseBoneIndex(i)], OPose[FCompactPoseBoneIndex(i)], W);
			}
		}
	}
	// ---- additive hit ----
	if (HitSeq && bHitActive && HitWeight > 0.001f)
	{
		FCompactPose HPose;
		FBlendedCurve HCurve;
		UE::Anim::FStackAttributeContainer HAttr;
		EvalSeq(HitSeq, HitTime, false, HPose, HCurve, HAttr);
		for (int32 i = 0; i < NumBones; ++i)
		{
			float W = HitBoneWeights[i] * HitWeight;
			if (W > 0.001f)
			{
				FCompactPoseBoneIndex CB(i);
				const FTransform& Ref = Container.GetRefPoseTransform(CB);
				FQuat RefQ = Ref.GetRotation();
				FQuat HitQ = HPose[CB].GetRotation();
				FQuat DeltaQ = RefQ.Inverse() * HitQ;
				FQuat CurQ = Output.Pose[CB].GetRotation();
				FQuat MidQ = FQuat::Slerp(FQuat::Identity, DeltaQ, W);
				Output.Pose[CB].SetRotation((CurQ * MidQ).GetNormalized());
			}
		}
	}
	// ---- root neutralization: controller drives capsule, mesh stays attached ----
	if (RootBoneIndex != INDEX_NONE)
	{
		const FTransform& Ref = Container.GetRefPoseTransform(FCompactPoseBoneIndex(RootBoneIndex));
		Output.Pose[FCompactPoseBoneIndex(RootBoneIndex)].SetTranslation(Ref.GetTranslation());
		Output.Pose[FCompactPoseBoneIndex(RootBoneIndex)].SetRotation(Ref.GetRotation());
	}
	Output.Pose.NormalizeRotations();
	return true;
}

void UOperativeAnimInstance::ResetRuntime()
{
	BaseSeq = nullptr; PrevSeq = nullptr; BaseTime = 0.f; BaseBlend = 1.f; bBaseFinished = false;
	OverlaySeq = nullptr; OverlayPrevSeq = nullptr; OverlayWeight = 0.f; OverlayWeightTarget = 0.f; OverlayBlend = 1.f; bOverlayActive = false;
	AimSeq = nullptr; AimPrevSeq = nullptr; AimWeight = 0.f; AimWeightTarget = 0.f; AimBlend = 1.f;
	HitSeq = nullptr; bHitActive = false; HitTime = 0.f; HitWeight = 0.f;
	PlayRate = 1.f; bPaused = false;
}

void UOperativeAnimInstance::PlayBase(UAnimSequence* Seq, bool bLoop, float BlendTime, bool bRestart)
{
	if (!Seq) return;
	if (Seq == BaseSeq && !bRestart)
	{
		bBaseLoop = bLoop;
		return;
	}
	if (BaseSeq && Seq != BaseSeq && BlendTime > 0.f)
	{
		PrevSeq = BaseSeq;
		PrevTime = BaseTime;
		PrevDuration = BaseDuration;
		BaseBlend = 0.f;
		BaseBlendSpeed = 1.f / FMath::Max(0.01f, BlendTime);
	}
	else if (Seq == BaseSeq && bRestart)
	{
		PrevSeq = nullptr;
		BaseBlend = 1.f;
	}
	else
	{
		PrevSeq = nullptr;
		BaseBlend = 1.f;
	}
	BaseSeq = Seq;
	BaseTime = 0.f;
	BaseDuration = FMath::Max(0.033f, Seq->GetPlayLength());
	bBaseLoop = bLoop;
	bBaseFinished = false;
}

void UOperativeAnimInstance::PlayOverlay(UAnimSequence* Seq, bool bLoop, float BlendTime)
{
	if (!Seq) { StopOverlay(BlendTime); return; }
	if (OverlaySeq && Seq != OverlaySeq && BlendTime > 0.f)
	{
		OverlayPrevSeq = OverlaySeq;
		OverlayPrevTime = OverlayTime;
		OverlayPrevDuration = OverlayDuration;
		OverlayBlend = 0.f;
		OverlayBlendSpeed = 1.f / FMath::Max(0.01f, BlendTime);
	}
	else if (Seq == OverlaySeq)
	{
		// keep current time for looping/state continuation
		bOverlayLoop = bLoop;
		OverlayWeightTarget = 1.f;
		return;
	}
	else
	{
		OverlayPrevSeq = nullptr;
		OverlayBlend = 1.f;
	}
	OverlaySeq = Seq;
	OverlayTime = 0.f;
	OverlayDuration = FMath::Max(0.033f, Seq->GetPlayLength());
	bOverlayLoop = bLoop;
	OverlayWeightTarget = 1.f;
	bOverlayActive = true;
	if (OverlayWeight <= 0.001f) OverlayWeight = 0.01f;
	OverlayFadeSpeed = 1.f / FMath::Max(0.02f, BlendTime * 0.7f);
}

void UOperativeAnimInstance::StopOverlay(float BlendTime)
{
	OverlayWeightTarget = 0.f;
	OverlayFadeSpeed = 1.f / FMath::Max(0.02f, BlendTime);
}

void UOperativeAnimInstance::SetAim(UAnimSequence* Seq, bool bActive, float BlendTime)
{
	if (Seq && Seq != AimSeq)
	{
		if (AimSeq && AimWeight > 0.001f) { AimPrevSeq = AimSeq; AimBlend = 0.f; AimBlendSpeed = 1.f / FMath::Max(0.02f, BlendTime); }
		else { AimPrevSeq = nullptr; AimBlend = 1.f; }
		AimSeq = Seq;
	}
	AimWeightTarget = bActive ? 1.f : 0.f;
	if (bActive && AimWeight <= 0.001f) AimWeight = 0.01f;
}

void UOperativeAnimInstance::TriggerHit(UAnimSequence* Seq)
{
	if (!Seq) return;
	HitSeq = Seq;
	HitTime = 0.f;
	HitDuration = FMath::Max(0.05f, Seq->GetPlayLength());
	HitWeight = 1.f;
	bHitActive = true;
}

FAnimInstanceProxy* UOperativeAnimInstance::CreateAnimInstanceProxy()
{
	return new FOperativeAnimInstanceProxy(this);
}

void UOperativeAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);
	const float Dt = DeltaSeconds * (bPaused ? 0.f : PlayRate);
	if (BaseSeq)
	{
		BaseTime += Dt;
		bBaseFinished = false;
		if (bBaseLoop)
		{
			if (BaseDuration > 0.001f)
			{
				while (BaseTime >= BaseDuration) BaseTime -= BaseDuration;
			}
		}
		else
		{
			if (BaseTime >= BaseDuration)
			{
				BaseTime = BaseDuration;
				bBaseFinished = true;
			}
		}
	}
	if (PrevSeq)
	{
		if (!bPaused) PrevTime += DeltaSeconds * PlayRate;
		if (BaseBlend < 1.f)
		{
			BaseBlend = FMath::Min(1.f, BaseBlend + DeltaSeconds * BaseBlendSpeed);
		}
		if (BaseBlend >= 1.f) PrevSeq = nullptr;
	}
	if (OverlaySeq)
	{
		if (bOverlayActive && !bPaused)
		{
			OverlayTime += DeltaSeconds * PlayRate;
			if (OverlayDuration > 0.001f)
			{
				if (bOverlayLoop) { while (OverlayTime >= OverlayDuration) OverlayTime -= OverlayDuration; }
				else OverlayTime = FMath::Min(OverlayTime, OverlayDuration);
			}
		}
		if (OverlayPrevSeq && OverlayBlend < 1.f)
		{
			OverlayBlend = FMath::Min(1.f, OverlayBlend + DeltaSeconds * OverlayBlendSpeed);
			if (OverlayBlend >= 1.f) OverlayPrevSeq = nullptr;
		}
		OverlayWeight = FMath::FInterpConstantTo(OverlayWeight, OverlayWeightTarget, DeltaSeconds, OverlayFadeSpeed);
		if (OverlayWeight <= 0.001f && OverlayWeightTarget <= 0.f)
		{
			OverlayWeight = 0.f;
			OverlaySeq = nullptr;
			OverlayPrevSeq = nullptr;
			bOverlayActive = false;
		}
	}
	if (AimSeq)
	{
		if (AimPrevSeq && AimBlend < 1.f)
		{
			AimBlend = FMath::Min(1.f, AimBlend + DeltaSeconds * AimBlendSpeed);
			if (AimBlend >= 1.f) AimPrevSeq = nullptr;
		}
		AimWeight = FMath::FInterpConstantTo(AimWeight, AimWeightTarget, DeltaSeconds, 1.f / 0.18f);
		if (AimWeight <= 0.001f && AimWeightTarget <= 0.f)
		{
			AimWeight = 0.f;
		}
	}
	if (HitSeq && bHitActive)
	{
		HitTime += DeltaSeconds * PlayRate;
		if (HitTime >= HitDuration)
		{
			bHitActive = false;
			HitWeight = 0.f;
			HitSeq = nullptr;
		}
	}
}
