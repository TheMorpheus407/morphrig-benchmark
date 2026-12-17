// Locomotion, aim grid, upper body layering and additive hit reactions.
#include "MorphRigAnimProxy.h"

#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "MorphRigAnimInstance.h"
#include "MorphRigManifest.h"
#include "MorphRigProxyInternal.h"

namespace
{
	/** Two nearest directions for an angle and their blend weights. */
	void DirectionBlend(float AngleDeg, int32& OutA, int32& OutB, float& OutWeight)
	{
		float Normalised = FMath::Fmod(AngleDeg, 360.f);
		if (Normalised < 0.f) { Normalised += 360.f; }

		int32 BestA = 0;
		float BestDist = TNumericLimits<float>::Max();
		int32 BestB = 0;
		float SecondDist = TNumericLimits<float>::Max();

		for (int32 Index = 0; Index < 8; ++Index)
		{
			float Diff = FMath::Abs(Normalised - MorphRigProxy::GDirectionAngles[Index]);
			Diff = FMath::Min(Diff, 360.f - Diff);
			if (Diff < BestDist)
			{
				SecondDist = BestDist;
				BestB = BestA;
				BestDist = Diff;
				BestA = Index;
			}
			else if (Diff < SecondDist)
			{
				SecondDist = Diff;
				BestB = Index;
			}
		}

		OutA = BestA;
		OutB = BestB;
		const float Total = BestDist + SecondDist;
		OutWeight = (Total > KINDA_SMALL_NUMBER) ? FMath::Clamp(SecondDist / Total, 0.f, 1.f) : 0.f;
	}
}

void FOperativeAnimInstanceProxy::BuildDirectionalSet(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, const TCHAR* Prefix, float AngleDeg, float Phase, TArray<FTransform>& OutCS) const
{
	int32 IndexA = 0;
	int32 IndexB = 0;
	float Weight = 0.f;
	DirectionBlend(AngleDeg, IndexA, IndexB, Weight);

	FCompactPose PoseA;
	FCompactPose PoseB;
	PoseA.SetBoneContainer(&BoneContainer);
	PoseA.ResetToRefPose();
	PoseB.SetBoneContainer(&BoneContainer);
	PoseB.ResetToRefPose();

	UAnimSequence* SeqA = FindSequence(FString::Printf(TEXT("%s%s"), Prefix, MorphRigProxy::GDirectionSuffix[IndexA]));
	UAnimSequence* SeqB = FindSequence(FString::Printf(TEXT("%s%s"), Prefix, MorphRigProxy::GDirectionSuffix[IndexB]));

	// Both directions share the phase of the family, so the blend does not
	// foot slide while the direction changes.
	const float TimeA = SeqA ? WrapPhase(Phase, SeqA->GetPlayLength()) : 0.f;
	const float TimeB = SeqB ? WrapPhase(Phase, SeqB->GetPlayLength()) : 0.f;

	TArray<FTransform> CSA;
	TArray<FTransform> CSB;
	const bool bHasA = EvalSequence(SeqA, TimeA, true, false, PoseA);
	const bool bHasB = EvalSequence(SeqB, TimeB, true, false, PoseB);

	if (!bHasA && !bHasB)
	{
		return;
	}

	if (bHasA) { LocalToCS(PoseA, BoneContainer, CSA); }
	if (bHasB) { LocalToCS(PoseB, BoneContainer, CSB); }

	if (bHasA && bHasB)
	{
		BlendCS(OutCS, CSA, CSB, Weight);
	}
	else if (bHasA)
	{
		OutCS = CSA;
	}
	else
	{
		OutCS = CSB;
	}
}

void FOperativeAnimInstanceProxy::BuildLocomotion(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& OutCS) const
{
	const FMorphRigAnimFrame& Frame = Instance.Frame;

	FCompactPose Pose;
	Pose.SetBoneContainer(&BoneContainer);
	Pose.ResetToRefPose();

	// --- idle -----------------------------------------------------------
	const TCHAR* IdleId = Frame.bWounded ? TEXT("idle_wounded") : (Frame.bCombatStance ? TEXT("idle_combat") : TEXT("idle_relaxed"));
	UAnimSequence* IdleSeq = FindSequence(IdleId);
	TArray<FTransform> IdleCS;
	const float IdleTime = IdleSeq ? WrapPhase(IdlePhase, IdleSeq->GetPlayLength()) : 0.f;
	if (EvalSequence(IdleSeq, IdleTime, true, false, Pose))
	{
		LocalToCS(Pose, BoneContainer, IdleCS);
		OutCS = IdleCS;
	}
	else
	{
		// Reference pose fallback.
		OutCS.SetNumUninitialized(BoneContainer.GetNumBones());
		for (int32 Index = 0; Index < BoneContainer.GetNumBones(); ++Index)
		{
			const FCompactPoseBoneIndex BoneIndex(Index);
			const FTransform Local = Pose[BoneIndex];
			const int32 Parent = BoneContainer.GetParentBoneIndex(Index);
			OutCS[Index] = (Parent == INDEX_NONE) ? Local : (OutCS[Parent] * Local);
		}
	}

	// --- direction ------------------------------------------------------
	// The movement direction is stored as forward/right in body space; convert to
	// an angle that turns towards the character's left.
	float AngleDeg = 0.f;
	const float Forward = Frame.MoveDirection.X;
	const float Right = Frame.MoveDirection.Y;
	const float Magnitude = FMath::Sqrt(Forward * Forward + Right * Right);
	if (Magnitude > 0.01f)
	{
		AngleDeg = FMath::RadiansToDegrees(FMath::Atan2(-Right, Forward));
	}

	TArray<FTransform> WalkCS;
	BuildDirectionalSet(Instance, BoneContainer, TEXT("walk"), AngleDeg, WalkPhase, WalkCS);

	TArray<FTransform> RunCS;
	BuildDirectionalSet(Instance, BoneContainer, TEXT("run"), AngleDeg, RunPhase, RunCS);

	// --- speed blend ----------------------------------------------------
	const float Speed = Frame.SpeedCmS;
	const float WalkAlpha = FMath::Clamp(Speed / MorphRigProxy::GWalkSpeed, 0.f, 1.f);
	const float RunAlpha = FMath::Clamp((Speed - MorphRigProxy::GWalkSpeed) / (MorphRigProxy::GRunSpeed - MorphRigProxy::GWalkSpeed), 0.f, 1.f);
	const float SprintAlpha = FMath::Clamp((Speed - MorphRigProxy::GRunSpeed) / (MorphRigProxy::GSprintSpeed - MorphRigProxy::GRunSpeed), 0.f, 1.f);

	TArray<FTransform> Tmp;
	if (WalkCS.Num() > 0 && WalkAlpha > 0.001f)
	{
		BlendCS(Tmp, OutCS, WalkCS, WalkAlpha);
		Swap(OutCS, Tmp);
	}
	if (RunCS.Num() > 0 && RunAlpha > 0.001f)
	{
		BlendCS(Tmp, OutCS, RunCS, RunAlpha);
		Swap(OutCS, Tmp);
	}
	if (SprintAlpha > 0.001f)
	{
		FCompactPose SprintPose;
		SprintPose.SetBoneContainer(&BoneContainer);
		SprintPose.ResetToRefPose();
		UAnimSequence* SprintSeq = FindSequence(TEXT("sprint_f"));
		const float SprintTime = SprintSeq ? WrapPhase(SprintPhase, SprintSeq->GetPlayLength()) : 0.f;
		if (EvalSequence(SprintSeq, SprintTime, true, false, SprintPose))
		{
			TArray<FTransform> SprintCS;
			LocalToCS(SprintPose, BoneContainer, SprintCS);
			BlendCS(Tmp, OutCS, SprintCS, SprintAlpha);
			Swap(OutCS, Tmp);
		}
	}
}
