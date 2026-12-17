// Face composition (channel sweeps, presets, visemes) and eye look at.
#include "MorphRigAnimProxy.h"

#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "MorphRigAnimInstance.h"
#include "MorphRigManifest.h"
#include "MorphRigProxyInternal.h"

void FOperativeAnimInstanceProxy::ApplyFace(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& InOutCS)
{
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	if (Manifest->FaceChannels.Num() == 0 || FaceBoneIndices.Num() == 0)
	{
		return;
	}

	for (int32 ChannelIndex = 0; ChannelIndex < Manifest->FaceChannels.Num(); ++ChannelIndex)
	{
		const FMorphRigFaceChannel& Channel = Manifest->FaceChannels[ChannelIndex];
		const float Value = Instance.FaceChannelValues.IsValidIndex(ChannelIndex) ? Instance.FaceChannelValues[ChannelIndex] : 0.f;
		if (FMath::IsNearlyZero(Value, 0.0005f))
		{
			continue;
		}

		UAnimSequence* Sweep = Manifest->FaceSweeps.FindRef(Channel.Name);
		if (!Sweep)
		{
			continue;
		}

		const float PlayLength = Sweep->GetPlayLength();
		if (PlayLength <= 0.f)
		{
			continue;
		}

		FMorphRigFaceChannelCache& Cache = FaceCache.FindOrAdd(Channel.Name);

		if (!Cache.bNeutralReady)
		{
			// The neutral reference of the sweep: value 0 mapped into the sweep.
			float NeutralT = 0.f;
			if (Channel.Max > Channel.Min)
			{
				NeutralT = FMath::Clamp((0.f - Channel.Min) / (Channel.Max - Channel.Min), 0.f, 1.f);
			}
			FCompactPose NeutralPose;
			NeutralPose.SetBoneContainer(&BoneContainer);
			NeutralPose.ResetToRefPose();
			if (EvalSequence(Sweep, NeutralT * PlayLength, false, false, NeutralPose))
			{
				Cache.NeutralLocal.Reset();
				for (const int32 BoneIndex : FaceBoneIndices)
				{
					Cache.NeutralLocal.Add(NeutralPose[FCompactPoseBoneIndex(BoneIndex)]);
				}
				Cache.bNeutralReady = true;
			}
			else
			{
				continue;
			}
		}

		// Only re-sample when the value actually changed (quantised to 1/128).
		const float Quantised = FMath::GridSnap(Value, 1.f / 128.f);
		if (!FMath::IsNearlyEqual(Cache.CachedValue, Quantised, 0.0001f))
		{
			float T = 0.f;
			if (Channel.Max > Channel.Min)
			{
				T = FMath::Clamp((Quantised - Channel.Min) / (Channel.Max - Channel.Min), 0.f, 1.f);
			}
			FCompactPose ValuePose;
			ValuePose.SetBoneContainer(&BoneContainer);
			ValuePose.ResetToRefPose();
			if (EvalSequence(Sweep, T * PlayLength, false, false, ValuePose))
			{
				Cache.CachedDeltaLocal.Reset();
				for (int32 Index = 0; Index < FaceBoneIndices.Num(); ++Index)
				{
					const FCompactPoseBoneIndex BoneIndex(FaceBoneIndices[Index]);
					const FTransform& Neutral = Cache.NeutralLocal[Index];
					const FTransform& Posed = ValuePose[BoneIndex];
					// The delta that maps the neutral pose onto the posed sweep, in the
					// bone's own space.
					Cache.CachedDeltaLocal.Add(Posed * Neutral.Inverse());
				}
				Cache.CachedValue = Quantised;
			}
		}

		if (Cache.CachedDeltaLocal.Num() != FaceBoneIndices.Num())
		{
			continue;
		}

		for (int32 Index = 0; Index < FaceBoneIndices.Num(); ++Index)
		{
			ApplyLocalDelta(InOutCS, BoneContainer, FaceBoneIndices[Index], Cache.CachedDeltaLocal[Index]);
		}
	}
}

void FOperativeAnimInstanceProxy::ApplyEyeLookAt(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& InOutCS) const
{
	const FMorphRigAnimFrame& Frame = Instance.Frame;
	if (!Frame.bHasLookAtTarget || EyeIndex[0] == INDEX_NONE)
	{
		return;
	}

	const FTransform& ComponentTransform = GetComponentTransform();
	const FVector TargetLocal = ComponentTransform.InverseTransformPosition(Frame.LookAtTarget);

	for (int32 Side = 0; Side < 2; ++Side)
	{
		const int32 BoneIndex = EyeIndex[Side];
		if (BoneIndex == INDEX_NONE || !InOutCS.IsValidIndex(BoneIndex))
		{
			continue;
		}

		const FTransform EyeCS = InOutCS[BoneIndex];
		const FVector Direction = (TargetLocal - EyeCS.GetLocation()).GetSafeNormal();
		if (Direction.IsNearlyZero())
		{
			continue;
		}

		const EAxis::Type Axis = (GazeAxisLocal == 0) ? EAxis::X : ((GazeAxisLocal == 2) ? EAxis::Z : EAxis::Y);
		const FVector GazeAxis = EyeCS.GetUnitAxis(Axis);

		FQuat Delta = FQuat::FindBetweenNormals(GazeAxis, Direction);

		// Keep the eye from rolling: drop the twist around the gaze axis.
		FQuat Swing;
		FQuat Twist;
		Delta.ToSwingTwist(GazeAxis, Swing, Twist);
		Delta = Swing.GetNormalized();

		// Clamp the total rotation so the eye never spins around.
		const float Angle = Delta.GetAngle();
		const float MaxAngle = FMath::DegreesToRadians(50.f);
		if (Angle > MaxAngle)
		{
			Delta = FQuat::Slerp(FQuat::Identity, Delta, MaxAngle / FMath::Max(Angle, KINDA_SMALL_NUMBER)).GetNormalized();
		}

		const FQuat NewRotation = Delta * EyeCS.GetRotation();
		InOutCS[BoneIndex].SetRotation(NewRotation);
	}
}
