// Main evaluation: assembles the final pose from all layers.
#include "MorphRigAnimProxy.h"

#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "MorphRigAnimInstance.h"
#include "MorphRigManifest.h"
#include "MorphRigProxyInternal.h"

bool FOperativeAnimInstanceProxy::Evaluate(FPoseContext& Output)
{
	UOperativeAnimInstance* Instance = Cast<UOperativeAnimInstance>(GetAnimInstanceObject());
	if (!Instance)
	{
		Output.ResetToRefPose();
		return true;
	}

	const FBoneContainer& BoneContainer = Output.Pose.GetBoneContainer();
	EnsureBoneCache(BoneContainer);

	const FMorphRigAnimFrame& Frame = Instance->Frame;
	const int32 NumBones = BoneContainer.GetNumBones();

	// Advance the locomotion clocks before the locomotion pose is built.
	AdvanceLocomotionClocks(GetDeltaSeconds(), Frame.SpeedCmS);

	// A committed action that gets interrupted must not snap back to the first
	// frame of the new clip: keep the pose we are showing and blend out of it.
	if (Frame.bCommittedInterrupted && LastEvaluatedCS.Num() == NumBones)
	{
		InterruptSnapshot = LastEvaluatedCS;
		InterruptTime = 0.f;
		bInterruptActive = true;
		InterruptDuration = 0.25f;
	}

	TArray<FTransform> CS;
	BuildLocomotion(*Instance, BoneContainer, CS);

	// Blend a full body clip into the pose.
	auto BlendFullBodyClip = [&](const FString& ClipId, float Time, float Weight, bool bExtractRootMotion)
	{
		if (Weight <= 0.001f || ClipId.IsEmpty())
		{
			return;
		}
		UAnimSequence* Sequence = FindSequence(ClipId);
		if (!Sequence)
		{
			return;
		}
		FCompactPose Pose;
		Pose.SetBoneContainer(&BoneContainer);
		Pose.ResetToRefPose();
		if (!EvalSequence(Sequence, Time, false, bExtractRootMotion, Pose))
		{
			return;
		}
		TArray<FTransform> ClipCS;
		LocalToCS(Pose, BoneContainer, ClipCS);
		TArray<FTransform> Mixed;
		BlendCS(Mixed, CS, ClipCS, Weight);
		CS = Mixed;
	};

	// Browser clip (full body), transition clip, committed action.
	BlendFullBodyClip(Frame.ManualClip, Frame.ManualTime, Frame.ManualWeight, false);
	BlendFullBodyClip(Frame.TransitionClip, Frame.TransitionTime, Frame.TransitionWeight, false);

	bool bCommittedRootMotion = false;
	if (const FMorphRigClipMeta* Meta = UMorphRigManifest::Get()->FindClip(Frame.CommittedClip))
	{
		bCommittedRootMotion = (Meta->RootMotion == TEXT("root_motion"));
	}
	BlendFullBodyClip(Frame.CommittedClip, Frame.CommittedTime, Frame.CommittedWeight, bCommittedRootMotion);

	// Upper body layers.
	ApplyAimGrid(*Instance, BoneContainer, CS);
	ApplyUpperBodyAction(*Instance, BoneContainer, CS);

	// Additive hit reaction.
	ApplyHitReaction(*Instance, BoneContainer, CS);

	// Face composition and eye look at.
	ApplyFace(*Instance, BoneContainer, CS);
	ApplyEyeLookAt(*Instance, BoneContainer, CS);

	// Ground adaptation and secondary motion.
	ApplyFootIK(*Instance, BoneContainer, CS);
	ApplySecondaryMotion(*Instance, BoneContainer, CS);

	// Retractable forearm blade: translate blade_01 along its local +Y.
	if (Frame.bBladeExtended && BladeIndex != INDEX_NONE && CS.IsValidIndex(BladeIndex))
	{
		const int32 BladeParent = BoneContainer.GetParentBoneIndex(BladeIndex);
		const FTransform ParentCS = (BladeParent == INDEX_NONE) ? FTransform::Identity : CS[BladeParent];
		const FTransform Local = (BladeParent == INDEX_NONE) ? CS[BladeIndex] : ParentCS.Inverse() * CS[BladeIndex];
		FTransform NewLocal = Local;
		NewLocal.AddToTranslation(Local.GetUnitAxis(EAxis::Y) * 25.f);
		CS[BladeIndex] = (BladeParent == INDEX_NONE) ? NewLocal : ParentCS * NewLocal;
	}

	// Blend out of the interrupted pose.
	if (bInterruptActive && InterruptSnapshot.Num() == CS.Num())
	{
		const float W = FMath::Clamp(InterruptTime / FMath::Max(0.01f, InterruptDuration), 0.f, 1.f);
		TArray<FTransform> Mixed;
		BlendCS(Mixed, InterruptSnapshot, CS, W);
		CS = Mixed;
		InterruptTime += GetDeltaSeconds();
		if (W >= 1.f)
		{
			bInterruptActive = false;
		}
	}

	LastEvaluatedCS = CS;

	// Write the result back into the output pose.
	CSToLocal(CS, BoneContainer, Output.Pose);
	Output.Pose.NormalizeRotations();

	return true;
}
