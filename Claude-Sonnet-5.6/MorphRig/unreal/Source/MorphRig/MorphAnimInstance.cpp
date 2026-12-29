#line 2 "MorphAnimInstance.cpp" // __FILE__ without the build machine's directories
#include "MorphAnimInstance.h"

#include "Animation/AnimSequence.h"
#include "Animation/AnimationPoseData.h"
#include "Animation/AttributesRuntime.h"
#include "AnimationRuntime.h"
#include "BonePose.h"
#include "TwoBoneIK.h"

UMorphAnimInstance::UMorphAnimInstance()
{
	bUseMultiThreadedAnimationUpdate = false;
}

FAnimInstanceProxy* UMorphAnimInstance::CreateAnimInstanceProxy()
{
	return new FMorphAnimProxy(this);
}

void UMorphAnimInstance::DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy)
{
	delete static_cast<FMorphAnimProxy*>(InProxy);
}

FVector UMorphAnimInstance::GetAnimatedFoot(int32 Side) const
{
	return GetProxyOnGameThread<FMorphAnimProxy>().LastFootAnimated[Side];
}

FVector UMorphAnimInstance::GetAnimatedAnkle(int32 Side) const
{
	return GetProxyOnGameThread<FMorphAnimProxy>().LastAnkleAnimated[Side];
}

FVector UMorphAnimInstance::GetFoot(int32 Side) const
{
	return GetProxyOnGameThread<FMorphAnimProxy>().LastFootPosition[Side];
}

void FMorphAnimProxy::PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds)
{
	FAnimInstanceProxy::PreUpdate(InAnimInstance, DeltaSeconds);
	Request = CastChecked<UMorphAnimInstance>(InAnimInstance)->Request;
}

void FMorphAnimProxy::CacheSkeleton(const FBoneContainer& Container)
{
	const auto Find = [&Container](const TCHAR* Name) -> FCompactPoseBoneIndex
	{
		const int32 MeshIndex = Container.GetPoseBoneIndexForBoneName(FName(Name));
		if (MeshIndex == INDEX_NONE)
		{
			return FCompactPoseBoneIndex(INDEX_NONE);
		}
		return Container.MakeCompactPoseIndex(FMeshPoseBoneIndex(MeshIndex));
	};
	Bones.Root = Find(TEXT("root"));
	Bones.Pelvis = Find(TEXT("pelvis"));
	Bones.Spine01 = Find(TEXT("spine_01"));
	Bones.Neck = Find(TEXT("neck_01"));
	Bones.Head = Find(TEXT("head"));
	Bones.Jaw = Find(TEXT("jaw"));
	Bones.EyeL = Find(TEXT("eye_l"));
	Bones.EyeR = Find(TEXT("eye_r"));
	const TCHAR* Sides[2] = { TEXT("l"), TEXT("r") };
	for (int32 S = 0; S < 2; ++S)
	{
		Bones.Thigh[S] = Find(*FString::Printf(TEXT("thigh_%s"), Sides[S]));
		Bones.Calf[S] = Find(*FString::Printf(TEXT("calf_%s"), Sides[S]));
		Bones.Foot[S] = Find(*FString::Printf(TEXT("foot_%s"), Sides[S]));
		Bones.Ball[S] = Find(*FString::Printf(TEXT("ball_%s"), Sides[S]));
		Bones.KneeHalf[S] = Find(*FString::Printf(TEXT("knee_half_%s"), Sides[S]));
		Bones.HipHalf[S] = Find(*FString::Printf(TEXT("hip_half_%s"), Sides[S]));
	}
	Bones.Pony[0] = Find(TEXT("pony_01"));
	Bones.Pony[1] = Find(TEXT("pony_02"));
	Bones.Pony[2] = Find(TEXT("pony_03"));

	const FCompactPoseBoneIndex Spine03 = Find(TEXT("spine_03"));
	const FCompactPoseBoneIndex ClavicleR = Find(TEXT("clavicle_r"));
	Bones.RightArm.Init(false, Container.GetCompactPoseNumBones());
	for (int32 i = 0; i < Container.GetCompactPoseNumBones(); ++i)
	{
		const FCompactPoseBoneIndex Index(i);
		const FCompactPoseBoneIndex Parent = Container.GetParentBoneIndex(Index);
		if (Index == ClavicleR || (Parent.GetInt() != INDEX_NONE && Bones.RightArm[Parent.GetInt()] && Parent != Spine03))
		{
			Bones.RightArm[i] = true;
		}
		if (Index == Spine03)
		{
			Bones.RightArm[i] = true;
		}
	}

	// upper body = spine_01 and every descendant
	const int32 Num = Container.GetCompactPoseNumBones();
	Bones.Upper.Init(false, Num);
	for (int32 i = 0; i < Num; ++i)
	{
		const FCompactPoseBoneIndex Index(i);
		const FCompactPoseBoneIndex Parent = Container.GetParentBoneIndex(Index);
		if (Index == Bones.Spine01 || (Parent.GetInt() != INDEX_NONE && Bones.Upper[Parent.GetInt()]))
		{
			Bones.Upper[i] = true;
		}
	}
}

bool FMorphAnimProxy::Sample(const FMorphSample& S, const FPoseContext& Context, FCompactPose& OutPose) const
{
	if (!S.Sequence)
	{
		return false;
	}
	OutPose.SetBoneContainer(&Context.Pose.GetBoneContainer());
	FBlendedCurve Curve;
	Curve.InitFrom(Context.Curve);
	UE::Anim::FStackAttributeContainer Attributes;
	FAnimationPoseData Data(OutPose, Curve, Attributes);
	const FAnimExtractContext Extract(static_cast<double>(S.Time), false, FDeltaTimeRecord(), S.bLoop);
	S.Sequence->GetAnimationPose(Data, Extract);
	return true;
}

static void LerpTransform(FTransform& A, const FTransform& B, float Alpha)
{
	FQuat Q = B.GetRotation();
	if ((Q | A.GetRotation()) < 0.f)
	{
		Q *= -1.f;
	}
	A.SetRotation(FQuat::FastLerp(A.GetRotation(), Q, Alpha).GetNormalized());
	A.SetTranslation(FMath::Lerp(A.GetTranslation(), B.GetTranslation(), Alpha));
}

bool FMorphAnimProxy::Blend(TConstArrayView<FMorphSample> Samples, const FPoseContext& Context, FCompactPose& OutPose) const
{
	float Total = 0.f;
	for (const FMorphSample& S : Samples)
	{
		if (!S.Sequence || S.Weight <= KINDA_SMALL_NUMBER)
		{
			continue;
		}
		if (Total <= 0.f)
		{
			if (Sample(S, Context, OutPose))
			{
				Total = S.Weight;
			}
			continue;
		}
		FCompactPose Other;
		if (!Sample(S, Context, Other))
		{
			continue;
		}
		Total += S.Weight;
		const float Alpha = S.Weight / Total;
		for (const FCompactPoseBoneIndex Index : OutPose.ForEachBoneIndex())
		{
			LerpTransform(OutPose[Index], Other[Index], Alpha);
		}
	}
	return Total > 0.f;
}

void FMorphAnimProxy::ApplyAim(FPoseContext& Output) const
{
	if (Request.AimWeight <= 0.001f || !Request.Aim[4])
	{
		return;
	}
	// bilinear weights on the 3 x 3 grid (yaw +-60, pitch +-35)
	const float Y = FMath::Clamp(Request.AimYaw / 60.f, -1.f, 1.f) + 1.f;   // 0 left .. 2 right
	const float P = FMath::Clamp(Request.AimPitch / 35.f, -1.f, 1.f) + 1.f; // 0 down .. 2 up
	const int32 Y0 = FMath::Min(1, FMath::FloorToInt(Y));
	const int32 P0 = FMath::Min(1, FMath::FloorToInt(P));
	const float Fy = Y - Y0;
	const float Fp = P - P0;
	FMorphSample Center;
	Center.Sequence = Request.Aim[4];
	FCompactPose Ref;
	if (!Sample(Center, Output, Ref))
	{
		return;
	}
	TArray<FMorphSample, TInlineAllocator<4>> Corners;
	for (int32 i = 0; i < 2; ++i)
	{
		for (int32 j = 0; j < 2; ++j)
		{
			FMorphSample S;
			S.Sequence = Request.Aim[(P0 + i) * 3 + (Y0 + j)];
			S.Weight = (i ? Fp : 1.f - Fp) * (j ? Fy : 1.f - Fy);
			Corners.Add(S);
		}
	}
	FCompactPose Target;
	if (!Blend(Corners, Output, Target))
	{
		return;
	}
	// pure aiming: spine_01 is blended in mesh space, so a moving pelvis does not swing the aim around
	FQuat SpineLocal = FQuat::Identity;
	const bool bMeshSpine = Request.bAimOverride && Bones.Spine01.GetInt() != INDEX_NONE && Bones.Pelvis.GetInt() != INDEX_NONE
		&& Bones.Root.GetInt() != INDEX_NONE;
	if (bMeshSpine)
	{
		const FQuat CurrentPelvis = Output.Pose[Bones.Root].GetRotation() * Output.Pose[Bones.Pelvis].GetRotation();
		const FQuat AimSpine = Target[Bones.Root].GetRotation() * Target[Bones.Pelvis].GetRotation() * Target[Bones.Spine01].GetRotation();
		SpineLocal = (CurrentPelvis.Inverse() * AimSpine).GetNormalized();
	}
	for (const FCompactPoseBoneIndex Index : Output.Pose.ForEachBoneIndex())
	{
		if (!Bones.Upper.IsValidIndex(Index.GetInt()) || !Bones.Upper[Index.GetInt()])
		{
			continue;
		}
		const FQuat Current = Output.Pose[Index].GetRotation();
		if (Request.bAimOverride)
		{
			const FQuat Wanted = bMeshSpine && Index == Bones.Spine01 ? SpineLocal : Target[Index].GetRotation();
			Output.Pose[Index].SetRotation(FQuat::Slerp(Current, Wanted, Request.AimWeight).GetNormalized());
		}
		else
		{
			FQuat Delta = Target[Index].GetRotation() * Ref[Index].GetRotation().Inverse();
			Delta = FQuat::Slerp(FQuat::Identity, Delta, Request.AimWeight);
			Output.Pose[Index].SetRotation((Delta * Current).GetNormalized());
		}
	}
}

void FMorphAnimProxy::ApplyRecoil(FPoseContext& Output) const
{
	if (!Request.Recoil || Request.RecoilWeight <= 0.001f)
	{
		return;
	}
	FMorphSample Now, Reference;
	Now.Sequence = Reference.Sequence = Request.Recoil;
	Now.Time = Request.RecoilTime;
	Reference.Time = Request.RecoilReference;
	FCompactPose NowPose, ReferencePose;
	if (!Sample(Now, Output, NowPose) || !Sample(Reference, Output, ReferencePose))
	{
		return;
	}
	for (const FCompactPoseBoneIndex Index : Output.Pose.ForEachBoneIndex())
	{
		if (Bones.RightArm.IsValidIndex(Index.GetInt()) && Bones.RightArm[Index.GetInt()])
		{
			FQuat Delta = NowPose[Index].GetRotation() * ReferencePose[Index].GetRotation().Inverse();
			Delta = FQuat::Slerp(FQuat::Identity, Delta, Request.RecoilWeight);
			Output.Pose[Index].SetRotation((Delta * Output.Pose[Index].GetRotation()).GetNormalized());
		}
	}
}

void FMorphAnimProxy::ApplyAdditive(FPoseContext& Output) const
{
	for (const FMorphSample& S : Request.Additive)
	{
		if (!S.Sequence || S.Weight <= 0.001f)
		{
			continue;
		}
		FCompactPose Delta;
		if (!Sample(S, Output, Delta))
		{
			continue;
		}
		FBlendedCurve AddCurve;
		AddCurve.InitFrom(Output.Curve);
		UE::Anim::FStackAttributeContainer AddAttributes;
		FAnimationPoseData AddData(Delta, AddCurve, AddAttributes);
		FAnimationPoseData BaseData(Output);
		FAnimationRuntime::AccumulateAdditivePose(BaseData, AddData, S.Weight, EAdditiveAnimationType::AAT_LocalSpaceBase);
		Output.Pose.NormalizeRotations();
	}
}

void FMorphAnimProxy::CrossFade(FCompactPose& Pose, float DeltaSeconds)
{
	const FBoneContainer& Container = Pose.GetBoneContainer();
	const int32 NumMeshBones = Container.GetReferenceSkeleton().GetNum();
	if (LastLocal.Num() != NumMeshBones)
	{
		LastLocal = TArray<FTransform>(Container.GetReferenceSkeleton().GetRefBonePose());
		FromLocal = LastLocal;
		SeenTransition = Request.TransitionSerial;
		TransitionAlpha = 1.f;
	}
	if (Request.TransitionSerial != SeenTransition)
	{
		SeenTransition = Request.TransitionSerial;
		FromLocal = LastLocal;
		TransitionAlpha = 0.f;
		ActiveTransitionTime = FMath::Max(0.01f, Request.TransitionTime);
		bActiveUpperOnly = Request.bTransitionUpperOnly;
	}
	if (TransitionAlpha < 1.f)
	{
		TransitionAlpha = FMath::Min(1.f, TransitionAlpha + DeltaSeconds / ActiveTransitionTime);
		const float A = TransitionAlpha * TransitionAlpha * (3.f - 2.f * TransitionAlpha);
		for (const FCompactPoseBoneIndex Index : Pose.ForEachBoneIndex())
		{
			if (bActiveUpperOnly && !(Bones.Upper.IsValidIndex(Index.GetInt()) && Bones.Upper[Index.GetInt()]))
			{
				continue;
			}
			const int32 MeshIndex = Container.MakeMeshPoseIndex(Index).GetInt();
			FTransform Out = FromLocal[MeshIndex];
			LerpTransform(Out, Pose[Index], A);
			Pose[Index] = Out;
		}
	}
	for (const FCompactPoseBoneIndex Index : Pose.ForEachBoneIndex())
	{
		LastLocal[Container.MakeMeshPoseIndex(Index).GetInt()] = Pose[Index];
	}
}

static void ToComponent(const FCompactPose& Pose, TArray<FTransform>& Out)
{
	Out.SetNum(Pose.GetNumBones());
	for (const FCompactPoseBoneIndex Index : Pose.ForEachBoneIndex())
	{
		const FCompactPoseBoneIndex Parent = Pose.GetParentBoneIndex(Index);
		Out[Index.GetInt()] = Parent.GetInt() == INDEX_NONE ? Pose[Index] : Pose[Index] * Out[Parent.GetInt()];
	}
}

/** Writes a new component space rotation / position of one bone back into the local pose. */
static void SetComponent(FCompactPose& Pose, TArray<FTransform>& Component, FCompactPoseBoneIndex Index, const FTransform& Value)
{
	const FCompactPoseBoneIndex Parent = Pose.GetParentBoneIndex(Index);
	Pose[Index] = Parent.GetInt() == INDEX_NONE ? Value : Value.GetRelativeTransform(Component[Parent.GetInt()]);
	ToComponent(Pose, Component);
}

void FMorphAnimProxy::ApplyProcedural(FCompactPose& Pose)
{
	TArray<FTransform> Component;
	ToComponent(Pose, Component);
	const auto Valid = [](FCompactPoseBoneIndex I) { return I.GetInt() != INDEX_NONE; };

	for (int32 S = 0; S < 2; ++S)
	{
		if (Valid(Bones.Ball[S]))
		{
			LastFootAnimated[S] = Component[Bones.Ball[S].GetInt()].GetTranslation();
		}
		if (Valid(Bones.Foot[S]))
		{
			LastAnkleAnimated[S] = Component[Bones.Foot[S].GetInt()].GetTranslation();
		}
	}

	// ---- ground adaptation and foot locking
	if (Request.bFootIK && Valid(Bones.Pelvis))
	{
		if (FMath::Abs(Request.PelvisOffset) > 0.05f)
		{
			FTransform Pelvis = Component[Bones.Pelvis.GetInt()];
			Pelvis.AddToTranslation(FVector(0.f, 0.f, Request.PelvisOffset));
			SetComponent(Pose, Component, Bones.Pelvis, Pelvis);
		}
		for (int32 S = 0; S < 2; ++S)
		{
			if (!Valid(Bones.Thigh[S]) || !Valid(Bones.Calf[S]) || !Valid(Bones.Foot[S]))
			{
				continue;
			}
			const FTransform HipT = Component[Bones.Thigh[S].GetInt()];
			const FTransform KneeT = Component[Bones.Calf[S].GetInt()];
			const FTransform FootT = Component[Bones.Foot[S].GetInt()];
			const FVector Ball = Valid(Bones.Ball[S]) ? Component[Bones.Ball[S].GetInt()].GetTranslation() : FootT.GetTranslation();
			// the pelvis offset already moved the foot: undo it, then add the ground offset
			FVector Target = FootT.GetTranslation() - FVector(0.f, 0.f, Request.PelvisOffset) + Request.FootOffset[S];
			if (Request.bFootLock[S])
			{
				const FVector LockedFoot = Request.FootLockPosition[S] + (FootT.GetTranslation() - Ball);
				Target.X = FMath::Lerp(Target.X, LockedFoot.X, Request.FootLockWeight[S]);
				Target.Y = FMath::Lerp(Target.Y, LockedFoot.Y, Request.FootLockWeight[S]);
			}
			if (Target.Equals(FootT.GetTranslation(), 0.05f) && Request.FootNormal[S].Equals(FVector::UpVector, 0.001f))
			{
				continue;
			}
			FTransform Hip = HipT, Knee = KneeT, Foot = FootT;
			const FVector Mid = (HipT.GetTranslation() + FootT.GetTranslation()) * 0.5f;
			FVector KneeDir = (KneeT.GetTranslation() - Mid);
			if (KneeDir.SizeSquared() < 1.f)
			{
				KneeDir = FVector(0.f, 1.f, 0.f);
			}
			const FVector JointTarget = KneeT.GetTranslation() + KneeDir.GetSafeNormal() * 60.f;
			AnimationCore::SolveTwoBoneIK(Hip, Knee, Foot, JointTarget, Target, false, 1.0, 1.0);
			SetComponent(Pose, Component, Bones.Thigh[S], Hip);
			SetComponent(Pose, Component, Bones.Calf[S], Knee);
			// foot keeps its orientation, tilted to the ground normal (at most 25 degrees)
			FQuat Tilt = FQuat::FindBetweenNormals(FVector::UpVector, Request.FootNormal[S]);
			FVector Axis;
			float Angle;
			Tilt.ToAxisAndAngle(Axis, Angle);
			Angle = FMath::Min(Angle, FMath::DegreesToRadians(25.f));
			Tilt = FQuat(Axis, Angle);
			FTransform NewFoot = Component[Bones.Foot[S].GetInt()];
			NewFoot.SetRotation(Tilt * FootT.GetRotation());
			SetComponent(Pose, Component, Bones.Foot[S], NewFoot);
		}
		// half-angle correctives follow the adjusted legs
		for (int32 S = 0; S < 2; ++S)
		{
			const FBoneContainer& Container = Pose.GetBoneContainer();
			const auto RefLocal = [&Container](FCompactPoseBoneIndex I) { return Container.GetRefPoseTransform(I); };
			const auto HalfSwing = [&](FCompactPoseBoneIndex Half, FCompactPoseBoneIndex Child, float Push)
			{
				if (!Valid(Half) || !Valid(Child))
				{
					return;
				}
				// swing of the child bone relative to its reference direction, in the parent's space
				const FVector RefDir = RefLocal(Child).GetRotation().RotateVector(FVector::RightVector);
				const FVector CurDir = Pose[Child].GetRotation().RotateVector(FVector::RightVector);
				const FQuat Swing = FQuat::FindBetweenNormals(RefDir, CurDir);
				FTransform Local = RefLocal(Half);
				Local.SetRotation((FQuat::Slerp(FQuat::Identity, Swing, 0.5f) * Local.GetRotation()).GetNormalized());
				if (Push > 0.f)
				{
					const FVector Front = Local.GetRotation().RotateVector(FVector::UpVector);
					Local.AddToTranslation(Front * Push);
				}
				Pose[Half] = Local;
			};
			float Push = 0.f;
			if (Valid(Bones.Thigh[S]) && Valid(Bones.Calf[S]) && Valid(Bones.Foot[S]))
			{
				const FVector A = (Component[Bones.Calf[S].GetInt()].GetTranslation() - Component[Bones.Thigh[S].GetInt()].GetTranslation()).GetSafeNormal();
				const FVector B = (Component[Bones.Foot[S].GetInt()].GetTranslation() - Component[Bones.Calf[S].GetInt()].GetTranslation()).GetSafeNormal();
				Push = 1.3f * FMath::Max(0.f, FMath::Acos(FMath::Clamp(static_cast<float>(A | B), -1.f, 1.f)) - 0.8f);
			}
			HalfSwing(Bones.KneeHalf[S], Bones.Calf[S], Push);
			HalfSwing(Bones.HipHalf[S], Bones.Thigh[S], 0.f);
		}
		ToComponent(Pose, Component);
	}

	// ---- look at: neck and head turn toward the target, the eyes finish the job
	const auto AimBone = [&](FCompactPoseBoneIndex Index, const FVector& Forward, const FVector& Target, float Weight, float MaxDegrees)
	{
		if (!Valid(Index) || Weight <= 0.001f)
		{
			return;
		}
		FTransform T = Component[Index.GetInt()];
		const FVector Want = (Target - T.GetTranslation()).GetSafeNormal();
		if (Want.IsNearlyZero())
		{
			return;
		}
		FQuat Delta = FQuat::FindBetweenNormals(Forward, Want);
		FVector Axis;
		float Angle;
		Delta.ToAxisAndAngle(Axis, Angle);
		Angle = FMath::Min(Angle, FMath::DegreesToRadians(MaxDegrees)) * Weight;
		T.SetRotation((FQuat(Axis, Angle) * T.GetRotation()).GetNormalized());
		SetComponent(Pose, Component, Index, T);
	};
	// facing direction of the head and eyes in the current pose (+Y is the character's front)
	const FBoneContainer& Container = Pose.GetBoneContainer();
	const auto RefForwardIn = [&Container](FCompactPoseBoneIndex Index)
	{
		FTransform Ref = Container.GetRefPoseTransform(Index);
		FCompactPoseBoneIndex P = Container.GetParentBoneIndex(Index);
		while (P.GetInt() != INDEX_NONE)
		{
			Ref *= Container.GetRefPoseTransform(P);
			P = Container.GetParentBoneIndex(P);
		}
		return Ref.GetRotation().UnrotateVector(FVector(0.f, 1.f, 0.f));
	};
	if (Request.LookWeight > 0.001f && Valid(Bones.Head))
	{
		if (Valid(Bones.Neck))
		{
			const FVector HeadForward = Component[Bones.Head.GetInt()].GetRotation().RotateVector(RefForwardIn(Bones.Head));
			AimBone(Bones.Neck, HeadForward, Request.LookTarget, Request.LookWeight * 0.4f, 30.f);
		}
		const FVector HeadForward = Component[Bones.Head.GetInt()].GetRotation().RotateVector(RefForwardIn(Bones.Head));
		AimBone(Bones.Head, HeadForward, Request.LookTarget, Request.LookWeight * 0.8f, 45.f);
	}
	const FCompactPoseBoneIndex Eyes[2] = { Bones.EyeL, Bones.EyeR };
	const FVector2D Offsets[2] = { Request.EyeOffsetL, Request.EyeOffsetR };
	for (int32 S = 0; S < 2; ++S)
	{
		if (!Valid(Eyes[S]))
		{
			continue;
		}
		if (Request.EyeLookWeight > 0.001f)
		{
			const FVector Forward = Component[Eyes[S].GetInt()].GetRotation().RotateVector(RefForwardIn(Eyes[S]));
			AimBone(Eyes[S], Forward, Request.LookTarget, Request.EyeLookWeight, 28.f);
		}
		if (!Offsets[S].IsNearlyZero())
		{
			// yaw toward the character's left (+X) is a positive rotation of +Y about -Z
			FTransform T = Component[Eyes[S].GetInt()];
			const FQuat Yaw(FVector::UpVector, FMath::DegreesToRadians(-Offsets[S].X));
			const FQuat Pitch(FVector::ForwardVector, FMath::DegreesToRadians(-Offsets[S].Y));
			T.SetRotation((Yaw * Pitch * T.GetRotation()).GetNormalized());
			SetComponent(Pose, Component, Eyes[S], T);
		}
	}
	// ---- jaw override from the face panel (chin moves down about the side axis)
	if (Request.ExtraJawDegrees > 0.01f && Valid(Bones.Jaw))
	{
		FTransform T = Component[Bones.Jaw.GetInt()];
		const FQuat Open(FVector::ForwardVector, FMath::DegreesToRadians(-Request.ExtraJawDegrees));
		T.SetRotation((Open * T.GetRotation()).GetNormalized());
		SetComponent(Pose, Component, Bones.Jaw, T);
	}

	ApplyPonytail(Pose, Component);

	for (int32 S = 0; S < 2; ++S)
	{
		if (Valid(Bones.Ball[S]))
		{
			LastFootPosition[S] = Component[Bones.Ball[S].GetInt()].GetTranslation();
		}
	}
	if (Valid(Bones.Pelvis))
	{
		LastPelvisPosition = Component[Bones.Pelvis.GetInt()].GetTranslation();
	}
}

void FMorphAnimProxy::ApplyPonytail(FCompactPose& Pose, TArray<FTransform>& Component)
{
	for (int32 i = 0; i < 3; ++i)
	{
		if (Bones.Pony[i].GetInt() == INDEX_NONE)
		{
			return;
		}
	}
	if (!Request.bSimulatePonytail || Bones.Head.GetInt() == INDEX_NONE)
	{
		bPonyValid = false;
		return;
	}
	const FTransform& World = Request.ComponentTransform;
	// animated (target) joint positions; the tip extends the last bone
	FVector Target[4];
	for (int32 i = 0; i < 3; ++i)
	{
		Target[i] = World.TransformPosition(Component[Bones.Pony[i].GetInt()].GetTranslation());
	}
	const FBoneContainer& Container = Pose.GetBoneContainer();
	const FVector TipLocal = Container.GetRefPoseTransform(Bones.Pony[2]).GetTranslation();
	const float TipLength = 8.f;
	// direction of the third bone: same as from joint 2 to 3 in the animated pose
	const FVector Dir2 = (Target[2] - Target[1]).GetSafeNormal();
	const FVector LastAxisLocal = Component[Bones.Pony[2].GetInt()].GetRotation().UnrotateVector(World.InverseTransformVectorNoScale(Dir2));
	Target[3] = Target[2] + Dir2 * TipLength;
	float Length[3];
	for (int32 i = 0; i < 3; ++i)
	{
		Length[i] = FVector::Distance(Target[i], Target[i + 1]);
	}
	if (!bPonyValid || Request.bResetSecondary || FVector::DistSquared(PonyPos[0], Target[0]) > FMath::Square(60.f))
	{
		for (int32 i = 0; i < 4; ++i)
		{
			PonyPos[i] = Target[i];
			PonyVel[i] = FVector::ZeroVector;
		}
		bPonyValid = true;
		PonyAccumulator = 0.f;
	}
	const float Step = 1.f / 120.f;
	PonyAccumulator = FMath::Min(PonyAccumulator + Request.DeltaSeconds, 0.1f);
	const FVector HeadCentre = World.TransformPosition(Component[Bones.Head.GetInt()].GetTranslation()) + FVector(0.f, 0.f, 10.f);
	while (PonyAccumulator >= Step)
	{
		PonyAccumulator -= Step;
		PonyPos[0] = Target[0];
		for (int32 i = 1; i < 4; ++i)
		{
			const float Stiffness = 260.f * (1.25f - 0.25f * i);
			const FVector Accel = (Target[i] - PonyPos[i]) * Stiffness - PonyVel[i] * 14.f;
			PonyVel[i] += Accel * Step;
			FVector P = PonyPos[i] + PonyVel[i] * Step;
			FVector D = P - PonyPos[i - 1];
			if (D.SizeSquared() < KINDA_SMALL_NUMBER)
			{
				D = Target[i] - Target[i - 1];
			}
			P = PonyPos[i - 1] + D.GetSafeNormal() * Length[i - 1];
			const FVector Off = P - HeadCentre;
			if (Off.SizeSquared() < FMath::Square(9.8f))
			{
				P = HeadCentre + Off.GetSafeNormal() * 9.8f;
			}
			PonyVel[i] += (P - (PonyPos[i] + PonyVel[i] * Step)) * (0.35f / Step);
			PonyPos[i] = P;
		}
	}
	for (int32 i = 0; i < 3; ++i)
	{
		FTransform T = Component[Bones.Pony[i].GetInt()];
		const FVector Current = i < 2
			? (Component[Bones.Pony[i + 1].GetInt()].GetTranslation() - T.GetTranslation()).GetSafeNormal()
			: T.GetRotation().RotateVector(LastAxisLocal).GetSafeNormal();
		const FVector Wanted = World.InverseTransformPosition(PonyPos[i + 1]) - T.GetTranslation();
		const FQuat Swing = FQuat::FindBetweenNormals(Current, Wanted.GetSafeNormal());
		T.SetRotation((Swing * T.GetRotation()).GetNormalized());
		SetComponent(Pose, Component, Bones.Pony[i], T);
	}
}

bool FMorphAnimProxy::Evaluate(FPoseContext& Output)
{
	const FBoneContainer& Container = Output.Pose.GetBoneContainer();
	if (!Container.IsValid())
	{
		return false;
	}
	if (BonesSerial != Container.GetSerialNumber())
	{
		BonesSerial = Container.GetSerialNumber();
		CacheSkeleton(Container);
	}
	Output.ResetToRefPose();

	FCompactPose Base;
	if (Blend(Request.Base, Output, Base))
	{
		Output.Pose.CopyBonesFrom(Base);
	}
	if (Request.UpperWeight > 0.001f)
	{
		FCompactPose Upper;
		if (Blend(Request.Upper, Output, Upper))
		{
			for (const FCompactPoseBoneIndex Index : Output.Pose.ForEachBoneIndex())
			{
				if (Bones.Upper[Index.GetInt()])
				{
					LerpTransform(Output.Pose[Index], Upper[Index], Request.UpperWeight);
				}
			}
		}
	}
	if (Request.FullWeight > 0.001f)
	{
		FCompactPose Full;
		if (Blend(Request.Full, Output, Full))
		{
			for (const FCompactPoseBoneIndex Index : Output.Pose.ForEachBoneIndex())
			{
				LerpTransform(Output.Pose[Index], Full[Index], Request.FullWeight);
			}
		}
	}
	ApplyAim(Output);
	ApplyRecoil(Output);
	ApplyAdditive(Output);

	// root motion drives the capsule, never the mesh
	if (Bones.Root.GetInt() != INDEX_NONE)
	{
		Output.Pose[Bones.Root] = Container.GetRefPoseTransform(Bones.Root);
	}
	CrossFade(Output.Pose, Request.DeltaSeconds);
	ApplyProcedural(Output.Pose);
	Output.Pose.NormalizeRotations();
	return true;
}
