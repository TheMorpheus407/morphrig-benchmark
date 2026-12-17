// Worker-thread animation proxy implementation.
#include "MorphRigAnimProxy.h"

#include "Animation/AnimSequence.h"
#include "Animation/AnimationPoseData.h"
#include "Animation/AnimTypes.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "MorphRigAnimInstance.h"
#include "MorphRigManifest.h"
#include "AnimationRuntime.h"
#include "Animation/AnimCurveTypes.h"
#include "Animation/AttributesRuntime.h"
#include "AnimationCore.h"
#include "TwoBoneIK.h"
#include "MorphRigProxyInternal.h"

DEFINE_LOG_CATEGORY_STATIC(LogMorphRigProxy, Log, All);

FOperativeAnimInstanceProxy::FOperativeAnimInstanceProxy(UAnimInstance* InAnimInstance)
	: FAnimInstanceProxy(InAnimInstance)
{
}

FOperativeAnimInstanceProxy::~FOperativeAnimInstanceProxy()
{
}

void FOperativeAnimInstanceProxy::Initialize(UAnimInstance* InAnimInstance)
{
	FAnimInstanceProxy::Initialize(InAnimInstance);
	FaceCache.Reset();
	bInterruptActive = false;
	LastEvaluatedCS.Reset();
}

void FOperativeAnimInstanceProxy::InitializeObjects(UAnimInstance* InAnimInstance)
{
	FAnimInstanceProxy::InitializeObjects(InAnimInstance);
}

void FOperativeAnimInstanceProxy::ClearObjects()
{
	FAnimInstanceProxy::ClearObjects();
	FaceCache.Reset();
	LastEvaluatedCS.Reset();
}

void FOperativeAnimInstanceProxy::PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds)
{
	FAnimInstanceProxy::PreUpdate(InAnimInstance, DeltaSeconds);
	// The manifest is loaded lazily; make sure it exists before the first evaluation.
	UMorphRigManifest::Get();
}

void FOperativeAnimInstanceProxy::UpdateAnimationNode(const FAnimationUpdateContext& InContext)
{
	// There is no anim graph: all of the work happens in Evaluate.  This hook is
	// kept so the controller has a well defined update point that runs every frame
	// regardless of whether the graph is evaluated on the game or a worker thread.
}

float FOperativeAnimInstanceProxy::WrapPhase(float Phase, float Length)
{
	if (Length <= KINDA_SMALL_NUMBER)
	{
		return 0.f;
	}
	float Wrapped = FMath::Fmod(Phase, Length);
	if (Wrapped < 0.f)
	{
		Wrapped += Length;
	}
	return Wrapped;
}

void FOperativeAnimInstanceProxy::AdvanceLocomotionClocks(float DeltaSeconds, float SpeedCmS)
{
	if (DeltaSeconds <= 0.f)
	{
		return;
	}

	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();

	// The nominal speed of the base clip of a family decides how fast its
	// cycle runs: the foot contacts have to track the capsule, so the cycle is
	// scaled with (controller speed / nominal speed).  The rate is clamped so a
	// slow walk does not crawl and a sprint does not run away.
	auto NominalOf = [Manifest](const TCHAR* ClipId, float Fallback) -> float
	{
		if (const FMorphRigClipMeta* Clip = Manifest->FindClip(ClipId))
		{
			if (Clip->NominalSpeedCmS > 1.f)
			{
				return Clip->NominalSpeedCmS;
			}
		}
		return Fallback;
	};

	const float WalkNominal = NominalOf(TEXT("walk_f"), MorphRigProxy::GWalkSpeed);
	const float RunNominal = NominalOf(TEXT("run_f"), MorphRigProxy::GRunSpeed);
	const float SprintNominal = NominalOf(TEXT("sprint_f"), MorphRigProxy::GSprintSpeed);

	IdlePhase += DeltaSeconds;
	WalkPhase += DeltaSeconds * FMath::Clamp(SpeedCmS / WalkNominal, 0.5f, 1.6f);
	RunPhase += DeltaSeconds * FMath::Clamp(SpeedCmS / RunNominal, 0.5f, 1.6f);
	SprintPhase += DeltaSeconds * FMath::Clamp(SpeedCmS / SprintNominal, 0.5f, 1.6f);
}

UAnimSequence* FOperativeAnimInstanceProxy::FindSequence(const FString& ClipId) const
{
	if (ClipId.IsEmpty())
	{
		return nullptr;
	}
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	const FMorphRigClipMeta* Clip = Manifest->FindClip(ClipId);
	return Clip ? Clip->Sequence : nullptr;
}

void FOperativeAnimInstanceProxy::EnsureBoneCache(const FBoneContainer& BoneContainer)
{
	if (CachedBoneContainer == &BoneContainer && CachedNumBones == BoneContainer.GetNumBones())
	{
		return;
	}

	CachedBoneContainer = &BoneContainer;
	CachedNumBones = BoneContainer.GetNumBones();

	UpperBodyMask.SetNumZeroed(CachedNumBones);
	FaceMask.SetNumZeroed(CachedNumBones);
	FaceBoneIndices.Reset();
	SecondaryBoneIndices.Reset();

	RootIndex = INDEX_NONE;
	PelvisIndex = INDEX_NONE;
	Spine01Index = INDEX_NONE;
	BladeIndex = INDEX_NONE;
	for (int32 Index = 0; Index < 2; ++Index)
	{
		ThighIndex[Index] = INDEX_NONE;
		CalfIndex[Index] = INDEX_NONE;
		FootIndex[Index] = INDEX_NONE;
		EyeIndex[Index] = INDEX_NONE;
	}

	Spine01Index = BoneContainer.GetPoseBoneIndexForBoneName(TEXT("spine_01"));
	RootIndex = BoneContainer.GetPoseBoneIndexForBoneName(TEXT("root"));
	PelvisIndex = BoneContainer.GetPoseBoneIndexForBoneName(TEXT("pelvis"));

	ThighIndex[0] = BoneContainer.GetPoseBoneIndexForBoneName(TEXT("thigh_l"));
	ThighIndex[1] = BoneContainer.GetPoseBoneIndexForBoneName(TEXT("thigh_r"));
	CalfIndex[0] = BoneContainer.GetPoseBoneIndexForBoneName(TEXT("calf_l"));
	CalfIndex[1] = BoneContainer.GetPoseBoneIndexForBoneName(TEXT("calf_r"));
	FootIndex[0] = BoneContainer.GetPoseBoneIndexForBoneName(TEXT("foot_l"));
	FootIndex[1] = BoneContainer.GetPoseBoneIndexForBoneName(TEXT("foot_r"));
	EyeIndex[0] = BoneContainer.GetPoseBoneIndexForBoneName(TEXT("eye_l"));
	EyeIndex[1] = BoneContainer.GetPoseBoneIndexForBoneName(TEXT("eye_r"));
	BladeIndex = BoneContainer.GetPoseBoneIndexForBoneName(TEXT("blade_01"));

	for (int32 Index = 0; Index < CachedNumBones; ++Index)
	{
		const bool bUpper = Spine01Index != INDEX_NONE && MorphRigProxy::IsDescendantOf(BoneContainer, Index, Spine01Index);
		UpperBodyMask[Index] = bUpper ? 1 : 0;
	}

	// Face bones are excluded from the upper body mask: they are composed last.
	for (const TCHAR* FaceName : MorphRigProxy::GFaceBones)
	{
		const int32 BoneIndex = BoneContainer.GetPoseBoneIndexForBoneName(FaceName);
		if (BoneIndex != INDEX_NONE)
		{
			FaceBoneIndices.Add(BoneIndex);
			FaceMask[BoneIndex] = 1;
			UpperBodyMask[BoneIndex] = 0;
		}
	}

	for (const TCHAR* SecondaryName : MorphRigProxy::GSecondaryBones)
	{
		const int32 BoneIndex = BoneContainer.GetPoseBoneIndexForBoneName(SecondaryName);
		if (BoneIndex != INDEX_NONE)
		{
			SecondaryBoneIndices.Add(BoneIndex);
		}
	}

	// Work out empirically which local axis of the eye bone points along the
	// component forward (+Y).  We use the reference pose of the skeleton.
	GazeAxisLocal = 1;
	if (EyeIndex[0] != INDEX_NONE)
	{
		const USkeletalMesh* MeshAsset = GetSkelMeshComponent() ? GetSkelMeshComponent()->GetSkeletalMeshAsset() : nullptr;
		if (MeshAsset)
		{
			const FReferenceSkeleton& RefSkeleton = MeshAsset->GetRefSkeleton();
			const int32 MeshBoneIndex = RefSkeleton.FindBoneIndex(FName(TEXT("eye_l")));
			if (MeshBoneIndex != INDEX_NONE)
			{
				const FTransform CS = MorphRigProxy::ReferenceComponentTransform(RefSkeleton, MeshBoneIndex);
				const FVector AxisX = CS.GetUnitAxis(EAxis::X);
				const FVector AxisY = CS.GetUnitAxis(EAxis::Y);
				const FVector AxisZ = CS.GetUnitAxis(EAxis::Z);
				const FVector Forward(0.f, 1.f, 0.f);
				float Best = AxisY.Dot(Forward);
				int32 BestIndex = 1;
				if (AxisX.Dot(Forward) > Best) { Best = AxisX.Dot(Forward); BestIndex = 0; }
				if (AxisZ.Dot(Forward) > Best) { Best = AxisZ.Dot(Forward); BestIndex = 2; }
				GazeAxisLocal = BestIndex;
			}
		}
	}

	FaceCache.Reset();
}

bool FOperativeAnimInstanceProxy::EvalSequence(UAnimSequence* Sequence, float Time, bool bLoop, bool bExtractRootMotion, FCompactPose& OutPose) const
{
	if (!Sequence)
	{
		return false;
	}

	const float PlayLength = Sequence->GetPlayLength();
	if (PlayLength <= 0.f)
	{
		return false;
	}

	FAnimExtractContext ExtractContext(static_cast<double>(Time), bExtractRootMotion, FDeltaTimeRecord(), bLoop);
	FBlendedCurve Curve;
	UE::Anim::FStackAttributeContainer Attributes;
	FAnimationPoseData PoseData(OutPose, Curve, Attributes);
	Sequence->GetAnimationPose(PoseData, ExtractContext);
	return true;
}

void FOperativeAnimInstanceProxy::LocalToCS(const FCompactPose& Pose, const FBoneContainer& BoneContainer, TArray<FTransform>& OutCS) const
{
	OutCS.SetNumUninitialized(BoneContainer.GetNumBones());
	for (int32 Index = 0; Index < BoneContainer.GetNumBones(); ++Index)
	{
		const FCompactPoseBoneIndex BoneIndex(Index);
		const FTransform Local = Pose[BoneIndex];
		const int32 Parent = BoneContainer.GetParentBoneIndex(Index);
		// Component space of a bone = its local transform composed with the
		// component space of its parent (Unreal composes A * B as "apply A
		// first, then B", so the local transform comes first).
		OutCS[Index] = (Parent == INDEX_NONE) ? Local : (Local * OutCS[Parent]);
	}
}

void FOperativeAnimInstanceProxy::CSToLocal(const TArray<FTransform>& CS, const FBoneContainer& BoneContainer, FCompactPose& OutPose) const
{
	// Walk from the root down so the parent component transform is always known.
	for (int32 Index = 0; Index < BoneContainer.GetNumBones(); ++Index)
	{
		const FCompactPoseBoneIndex BoneIndex(Index);
		const int32 Parent = BoneContainer.GetParentBoneIndex(Index);
		// Inverse of the composition above: local = component * parent^-1.
		OutPose[BoneIndex] = (Parent == INDEX_NONE) ? CS[Index] : CS[Index] * CS[Parent].Inverse();
	}
}

void FOperativeAnimInstanceProxy::BlendCS(TArray<FTransform>& Out, const TArray<FTransform>& A, const TArray<FTransform>& B, float Weight) const
{
	const float W = FMath::Clamp(Weight, 0.f, 1.f);
	if (W <= 0.f)
	{
		Out = A;
		return;
	}
	if (W >= 1.f)
	{
		Out = B;
		return;
	}
	Out.SetNumUninitialized(A.Num());
	for (int32 Index = 0; Index < A.Num(); ++Index)
	{
		FTransform Result;
		Result.Blend(A[Index], B[Index], W);
		Out[Index] = Result;
	}
}

void FOperativeAnimInstanceProxy::BlendCSMasked(TArray<FTransform>& Out, const TArray<FTransform>& A, const TArray<FTransform>& B, float Weight, const TArray<uint8>& Mask) const
{
	const float W = FMath::Clamp(Weight, 0.f, 1.f);
	Out = A;
	if (W <= 0.f)
	{
		return;
	}
	for (int32 Index = 0; Index < Out.Num() && Index < B.Num(); ++Index)
	{
		if (!Mask.IsValidIndex(Index) || Mask[Index] == 0)
		{
			continue;
		}
		FTransform Result;
		Result.Blend(A[Index], B[Index], W);
		Out[Index] = Result;
	}
}

void FOperativeAnimInstanceProxy::ApplyLocalDelta(TArray<FTransform>& CS, const FBoneContainer& BoneContainer, int32 BoneIndex, const FTransform& Delta) const
{
	if (BoneIndex == INDEX_NONE || !CS.IsValidIndex(BoneIndex))
	{
		return;
	}
	const int32 Parent = BoneContainer.GetParentBoneIndex(BoneIndex);
	const FTransform ParentCS = (Parent == INDEX_NONE) ? FTransform::Identity : CS[Parent];
	const FTransform Local = (Parent == INDEX_NONE) ? CS[BoneIndex] : CS[BoneIndex] * ParentCS.Inverse();
	// The delta is expressed in the bone's own space, so it is applied before
	// the local transform is mapped into the parent space.
	const FTransform NewLocal = Delta * Local;
	CS[BoneIndex] = (Parent == INDEX_NONE) ? NewLocal : NewLocal * ParentCS;
}
