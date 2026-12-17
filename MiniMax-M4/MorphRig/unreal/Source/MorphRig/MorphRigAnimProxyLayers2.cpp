// Aim grid blending, upper body layering and additive hit reactions.
#include "MorphRigAnimProxy.h"

#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "MorphRigAnimInstance.h"
#include "MorphRigManifest.h"
#include "MorphRigProxyInternal.h"

void FOperativeAnimInstanceProxy::ApplyAimGrid(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& InOutCS) const
{
	const FMorphRigAnimFrame& Frame = Instance.Frame;
	if (Frame.AimWeight <= 0.001f)
	{
		return;
	}

	float PitchWeights[3];
	float YawWeights[3];
	MorphRigProxy::AxisWeights(FMath::Clamp(Frame.AimPitchDeg, -35.f, 35.f), MorphRigProxy::GAimPitchValues, PitchWeights);
	MorphRigProxy::AxisWeights(FMath::Clamp(Frame.AimYawDeg, -60.f, 60.f), MorphRigProxy::GAimYawValues, YawWeights);

	TArray<FTransform> Accumulated;
	Accumulated.SetNumZeroed(BoneContainer.GetNumBones());
	float AccumulatedWeight = 0.f;

	for (int32 PitchIndex = 0; PitchIndex < 3; ++PitchIndex)
	{
		for (int32 YawIndex = 0; YawIndex < 3; ++YawIndex)
		{
			const float Weight = PitchWeights[PitchIndex] * YawWeights[YawIndex];
			if (Weight <= 0.001f)
			{
				continue;
			}

			const FString ClipId = FString::Printf(TEXT("aim_%s_%s"), MorphRigProxy::GAimPitchNames[PitchIndex], MorphRigProxy::GAimYawNames[YawIndex]);
			UAnimSequence* Sequence = FindSequence(ClipId);
			if (!Sequence)
			{
				continue;
			}

			FCompactPose Pose;
			Pose.SetBoneContainer(&BoneContainer);
			Pose.ResetToRefPose();
			if (!EvalSequence(Sequence, 0.f, false, false, Pose))
			{
				continue;
			}

			TArray<FTransform> CS;
			LocalToCS(Pose, BoneContainer, CS);

			if (AccumulatedWeight <= 0.f)
			{
				Accumulated = CS;
				AccumulatedWeight = Weight;
			}
			else
			{
				// Incremental weighted average of the four grid samples.
				const float NewTotal = AccumulatedWeight + Weight;
				const float Alpha = Weight / NewTotal;
				for (int32 BoneIndex = 0; BoneIndex < Accumulated.Num(); ++BoneIndex)
				{
					FTransform Mixed;
					Mixed.Blend(Accumulated[BoneIndex], CS[BoneIndex], Alpha);
					Accumulated[BoneIndex] = Mixed;
				}
				AccumulatedWeight = NewTotal;
			}
		}
	}

	if (AccumulatedWeight <= 0.001f)
	{
		return;
	}

	// The aim grid only drives the upper body; the planted legs must not rotate.
	BlendCSMasked(InOutCS, InOutCS, Accumulated, Frame.AimWeight, UpperBodyMask);
}

void FOperativeAnimInstanceProxy::ApplyUpperBodyAction(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& InOutCS) const
{
	const FMorphRigAnimFrame& Frame = Instance.Frame;
	if (Frame.UpperWeight <= 0.001f || Frame.UpperClip.IsEmpty())
	{
		return;
	}

	UAnimSequence* Sequence = FindSequence(Frame.UpperClip);
	if (!Sequence)
	{
		return;
	}

	FCompactPose Pose;
	Pose.SetBoneContainer(&BoneContainer);
	Pose.ResetToRefPose();
	if (!EvalSequence(Sequence, Frame.UpperTime, false, false, Pose))
	{
		return;
	}

	TArray<FTransform> CS;
	LocalToCS(Pose, BoneContainer, CS);
	BlendCSMasked(InOutCS, InOutCS, CS, Frame.UpperWeight, UpperBodyMask);
}

void FOperativeAnimInstanceProxy::ApplyHitReaction(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& InOutCS) const
{
	const FMorphRigAnimFrame& Frame = Instance.Frame;
	if (Frame.HitWeight <= 0.001f || Frame.HitClip.IsEmpty())
	{
		return;
	}

	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	UAnimSequence* Base = Manifest->AdditiveBase;
	UAnimSequence* Hit = FindSequence(Frame.HitClip);
	if (!Base || !Hit)
	{
		return;
	}

	FCompactPose BasePose;
	FCompactPose HitPose;
	BasePose.SetBoneContainer(&BoneContainer);
	BasePose.ResetToRefPose();
	HitPose.SetBoneContainer(&BoneContainer);
	HitPose.ResetToRefPose();

	if (!EvalSequence(Base, 0.f, false, false, BasePose) || !EvalSequence(Hit, Frame.HitTime, false, false, HitPose))
	{
		return;
	}

	for (int32 Index = 0; Index < BoneContainer.GetNumBones(); ++Index)
	{
		const FCompactPoseBoneIndex BoneIndex(Index);
		const FTransform BaseLocal = BasePose[BoneIndex];
		const FTransform HitLocal = HitPose[BoneIndex];

		// Delta of the hit pose relative to the additive base, in the bone's
		// own space (the base pose mapped onto the hit pose).
		const FTransform Delta = HitLocal * BaseLocal.Inverse();

		FTransform WeightedDelta;
		WeightedDelta.Blend(FTransform::Identity, Delta, FMath::Clamp(Frame.HitWeight, 0.f, 1.f));
		ApplyLocalDelta(InOutCS, BoneContainer, Index, WeightedDelta);
	}
}
