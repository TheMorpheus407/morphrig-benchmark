// Foot ground adaptation (slope + step) and secondary motion springs.
#include "MorphRigAnimProxy.h"

#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "MorphRigAnimInstance.h"
#include "MorphRigManifest.h"
#include "MorphRigProxyInternal.h"
#include "TwoBoneIK.h"

namespace
{
	/** Rotation that maps the current bone direction onto a new one. */
	FQuat RotationBetweenDirections(const FVector& CurrentDir, const FVector& NewDir)
	{
		const FVector A = CurrentDir.GetSafeNormal();
		const FVector B = NewDir.GetSafeNormal();
		if (A.IsNearlyZero() || B.IsNearlyZero())
		{
			return FQuat::Identity;
		}
		return FQuat::FindBetweenNormals(A, B);
	}
}

void FOperativeAnimInstanceProxy::ApplyFootIK(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& InOutCS) const
{
	if (ThighIndex[0] == INDEX_NONE || CalfIndex[0] == INDEX_NONE || FootIndex[0] == INDEX_NONE)
	{
		return;
	}

	const FTransform& ComponentTransform = GetComponentTransform();
	const FVector ComponentUp = ComponentTransform.GetUnitAxis(EAxis::Z);

	// --- gather the targets ---------------------------------------------
	struct FLegData
	{
		bool bValid = false;
		FVector Target = FVector::ZeroVector;
		FVector Normal = FVector::UpVector;
	};
	FLegData Legs[2];

	for (int32 Side = 0; Side < 2; ++Side)
	{
		const FMorphRigFootTarget& Foot = Instance.FootTargets[Side];
		if (!Foot.bValid)
		{
			continue;
		}
		const FVector TargetLocal = ComponentTransform.InverseTransformPosition(Foot.WorldLocation);
		const FVector NormalLocal = ComponentTransform.InverseTransformVector(Foot.WorldNormal).GetSafeNormal();
		Legs[Side].bValid = true;
		Legs[Side].Target = TargetLocal;
		Legs[Side].Normal = NormalLocal;
	}

	if (!Legs[0].bValid && !Legs[1].bValid)
	{
		return;
	}

	// --- pelvis offset ---------------------------------------------------
	float PelvisOffset = 0.f;
	for (int32 Side = 0; Side < 2; ++Side)
	{
		if (!Legs[Side].bValid)
		{
			continue;
		}
		const FVector Hip = InOutCS[ThighIndex[Side]].GetLocation();
		const FVector Ankle = InOutCS[FootIndex[Side]].GetLocation();
		const float LegLength = FVector::Dist(Hip, Ankle);
		const float Reach = FVector::Dist(Hip, Legs[Side].Target);
		if (LegLength > KINDA_SMALL_NUMBER && Reach > LegLength * 0.98f)
		{
			PelvisOffset = FMath::Max(PelvisOffset, Reach - LegLength * 0.98f);
		}
	}
	PelvisOffset = FMath::Clamp(PelvisOffset, 0.f, 20.f);

	if (PelvisOffset > 0.f && PelvisIndex != INDEX_NONE)
	{
		FTransform Pelvis = InOutCS[PelvisIndex];
		Pelvis.AddToTranslation(ComponentUp * PelvisOffset);
		InOutCS[PelvisIndex] = Pelvis;
	}

	// --- solve the legs --------------------------------------------------
	for (int32 Side = 0; Side < 2; ++Side)
	{
		if (!Legs[Side].bValid)
		{
			continue;
		}
		if (ThighIndex[Side] == INDEX_NONE || CalfIndex[Side] == INDEX_NONE || FootIndex[Side] == INDEX_NONE)
		{
			continue;
		}

		const int32 Thigh = ThighIndex[Side];
		const int32 Calf = CalfIndex[Side];
		const int32 Foot = FootIndex[Side];

		const FVector Hip = InOutCS[Thigh].GetLocation() + ComponentUp * PelvisOffset;
		const FVector Knee = InOutCS[Calf].GetLocation();
		const FVector Ankle = InOutCS[Foot].GetLocation();

		// The knee bends forward: the component forward is +Y.
		const FVector Pole = Hip + FVector(0.f, 1.f, 0.f) * 100.f;

		FVector OutKnee = Knee;
		FVector OutAnkle = Ankle;
		AnimationCore::SolveTwoBoneIK(Hip, Knee, Ankle, Pole, Legs[Side].Target, OutKnee, OutAnkle, false, 1.0, 1.2);

		// Thigh: point the bone at the new knee position.
		FTransform ThighCS = InOutCS[Thigh];
		ThighCS.SetLocation(Hip);
		const FVector ThighDir = InOutCS[Thigh].GetUnitAxis(EAxis::Y);
		const FQuat ThighDelta = RotationBetweenDirections(ThighDir, OutKnee - Hip);
		ThighCS.SetRotation(ThighDelta * InOutCS[Thigh].GetRotation());
		InOutCS[Thigh] = ThighCS;

		// Calf: point the bone at the new ankle position.
		FTransform CalfCS = InOutCS[Calf];
		CalfCS.SetLocation(OutKnee);
		const FVector CalfDir = InOutCS[Calf].GetUnitAxis(EAxis::Y);
		const FQuat CalfDelta = RotationBetweenDirections(CalfDir, OutAnkle - OutKnee);
		CalfCS.SetRotation(CalfDelta * InOutCS[Calf].GetRotation());
		InOutCS[Calf] = CalfCS;

		// Foot: align with the ground normal, clamped so the ankle cannot invert.
		FVector GroundUp = Legs[Side].Normal;
		const FVector ComponentUpLocal = FVector(0.f, 0.f, 1.f);
		float Tilt = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(FVector::DotProduct(GroundUp, ComponentUpLocal), -1.f, 1.f)));
		const float MaxTilt = 30.f;
		if (Tilt > MaxTilt)
		{
			const FVector Clamped = FMath::Lerp(GroundUp, ComponentUpLocal, (Tilt - MaxTilt) / FMath::Max(Tilt, KINDA_SMALL_NUMBER)).GetSafeNormal();
			GroundUp = Clamped;
			Tilt = MaxTilt;
		}

		FVector Forward(0.f, 1.f, 0.f);
		FVector Right = FVector::CrossProduct(GroundUp, Forward).GetSafeNormal();
		if (Right.IsNearlyZero())
		{
			Right = FVector(1.f, 0.f, 0.f);
		}
		Forward = FVector::CrossProduct(Right, GroundUp).GetSafeNormal();
		const FQuat TargetFootRotation = FRotationMatrix::MakeFromXY(Forward, GroundUp).ToQuat();

		FTransform FootCS = InOutCS[Foot];
		FootCS.SetLocation(OutAnkle);
		FootCS.SetRotation(FQuat::Slerp(InOutCS[Foot].GetRotation(), TargetFootRotation, 0.9f));
		InOutCS[Foot] = FootCS;
	}
}

void FOperativeAnimInstanceProxy::ApplySecondaryMotion(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& InOutCS) const
{
	const int32 Count = FMath::Min(SecondaryBoneIndices.Num(), Instance.SecondaryOffsets.Num());
	for (int32 Index = 0; Index < Count; ++Index)
	{
		const FVector Offset = Instance.SecondaryOffsets[Index];
		if (Offset.IsNearlyZero(0.0001f))
		{
			continue;
		}

		const int32 BoneIndex = SecondaryBoneIndices[Index];
		if (!InOutCS.IsValidIndex(BoneIndex))
		{
			continue;
		}

		const int32 Parent = BoneContainer.GetParentBoneIndex(BoneIndex);
		const FTransform ParentCS = (Parent == INDEX_NONE) ? FTransform::Identity : InOutCS[Parent];
		const FTransform Local = (Parent == INDEX_NONE) ? InOutCS[BoneIndex] : InOutCS[BoneIndex] * ParentCS.Inverse();

		const FQuat Delta(FRotator(Offset.X, Offset.Y, Offset.Z));
		FTransform NewLocal = Local;
		NewLocal.SetRotation(Delta * Local.GetRotation());
		InOutCS[BoneIndex] = (Parent == INDEX_NONE) ? NewLocal : NewLocal * ParentCS;
	}
}
