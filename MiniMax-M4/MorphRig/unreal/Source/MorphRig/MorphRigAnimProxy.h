// Worker-thread animation proxy: evaluates the MorphRig clip set by hand.
//
// The controller is a node-less anim instance (there is no AnimBlueprint graph),
// so the proxy samples UAnimSequence assets into FCompactPose buffers, blends
// them itself and writes the result into the output pose.
#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstanceProxy.h"
#include "BonePose.h"
#include "MorphRigTypes.h"
#include "MorphRigAnimProxy.generated.h"

class UAnimSequence;
class UOperativeAnimInstance;

/** Cached per channel face data (neutral reference and last sampled delta). */
struct FMorphRigFaceChannelCache
{
	/** Neutral reference pose, local space, parallel to the face bone list. */
	TArray<FTransform> NeutralLocal;
	bool bNeutralReady = false;

	/** Last sampled value and its per bone additive delta. */
	float CachedValue = TNumericLimits<float>::Max();
	TArray<FTransform> CachedDeltaLocal;
};

/**
 * Proxy for UOperativeAnimInstance.
 *
 * Game thread state arrives through UOperativeAnimInstance::Frame; the proxy
 * never mutates it.  All pose work happens here on the worker thread.
 */
USTRUCT()
struct MORPHRIG_API FOperativeAnimInstanceProxy : public FAnimInstanceProxy
{
	GENERATED_BODY()

	FOperativeAnimInstanceProxy() = default;
	explicit FOperativeAnimInstanceProxy(UAnimInstance* InAnimInstance);
	virtual ~FOperativeAnimInstanceProxy() override;

	//~ Begin FAnimInstanceProxy
	virtual void Initialize(UAnimInstance* InAnimInstance) override;
	virtual void InitializeObjects(UAnimInstance* InAnimInstance) override;
	virtual void ClearObjects() override;
	virtual void PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds) override;
	virtual void UpdateAnimationNode(const FAnimationUpdateContext& InContext) override;
	virtual bool Evaluate(FPoseContext& Output) override;
	//~ End FAnimInstanceProxy

private:
	// ---- skeleton cache -------------------------------------------------
	void EnsureBoneCache(const FBoneContainer& BoneContainer);
	void CacheFaceNeutral(UAnimSequence* Sequence, FMorphRigFaceChannelCache& Cache, const TArray<int32>& FaceBoneIndices, const FBoneContainer& BoneContainer);

	// ---- pose helpers ---------------------------------------------------
	bool EvalSequence(UAnimSequence* Sequence, float Time, bool bLoop, bool bExtractRootMotion, FCompactPose& OutPose) const;
	void LocalToCS(const FCompactPose& Pose, const FBoneContainer& BoneContainer, TArray<FTransform>& OutCS) const;
	void CSToLocal(const TArray<FTransform>& CS, const FBoneContainer& BoneContainer, FCompactPose& OutPose) const;
	void BlendCS(TArray<FTransform>& Out, const TArray<FTransform>& A, const TArray<FTransform>& B, float Weight) const;
	void BlendCSMasked(TArray<FTransform>& Out, const TArray<FTransform>& A, const TArray<FTransform>& B, float Weight, const TArray<uint8>& Mask) const;
	void ApplyLocalDelta(TArray<FTransform>& CS, const FBoneContainer& BoneContainer, int32 BoneIndex, const FTransform& Delta) const;

	// ---- layers ---------------------------------------------------------
	void BuildLocomotion(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& OutCS) const;
	void BuildDirectionalSet(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, const TCHAR* Prefix, float AngleDeg, float Phase, TArray<FTransform>& OutCS) const;

	/**
	 * Advance the locomotion phase clocks.
	 *
	 * The idle runs in real time, the walk / run / sprint cycles run at
	 * (controller speed / nominal speed of the clip) so the foot contacts
	 * track the capsule at 150 / 400 / 650 cm/s.
	 */
	void AdvanceLocomotionClocks(float DeltaSeconds, float SpeedCmS);

	/** Wrap a phase into the length of a looping clip. */
	static float WrapPhase(float Phase, float Length);
	void ApplyAimGrid(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& InOutCS) const;
	void ApplyUpperBodyAction(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& InOutCS) const;
	void ApplyHitReaction(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& InOutCS) const;
	void ApplyFace(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& InOutCS);
	void ApplyEyeLookAt(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& InOutCS) const;
	void ApplyFootIK(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& InOutCS) const;
	void ApplySecondaryMotion(const UOperativeAnimInstance& Instance, const FBoneContainer& BoneContainer, TArray<FTransform>& InOutCS) const;

	UAnimSequence* FindSequence(const FString& ClipId) const;

	// ---- state ----------------------------------------------------------
	/** Upper body mask (spine and everything above it, face excluded). */
	TArray<uint8> UpperBodyMask;

	/** Face bone mask. */
	TArray<uint8> FaceMask;

	/** Compact indices of the 22 face bones, in skeleton order. */
	TArray<int32> FaceBoneIndices;

	/** Compact indices of the secondary motion bones (hair and cable chains). */
	TArray<int32> SecondaryBoneIndices;

	int32 RootIndex = INDEX_NONE;
	int32 PelvisIndex = INDEX_NONE;
	int32 Spine01Index = INDEX_NONE;
	int32 ThighIndex[2] = { INDEX_NONE, INDEX_NONE };
	int32 CalfIndex[2] = { INDEX_NONE, INDEX_NONE };
	int32 FootIndex[2] = { INDEX_NONE, INDEX_NONE };
	int32 EyeIndex[2] = { INDEX_NONE, INDEX_NONE };

	/** The retractable forearm blade bone. */
	int32 BladeIndex = INDEX_NONE;

	/** Local axis of the eye bone that points along the gaze. */
	int32 GazeAxisLocal = 1;

	const FBoneContainer* CachedBoneContainer = nullptr;
	int32 CachedNumBones = 0;

	/** Interrupt blending: pose snapshot taken when a committed action is replaced. */
	bool bInterruptActive = false;
	float InterruptTime = 0.f;
	float InterruptDuration = 0.2f;
	TArray<FTransform> InterruptSnapshot;

	/** Last fully evaluated component space pose (used for the interrupt snapshot). */
	TArray<FTransform> LastEvaluatedCS;

	/** Locomotion phase clocks in seconds (idle, walk, run, sprint). */
	float IdlePhase = 0.f;
	float WalkPhase = 0.f;
	float RunPhase = 0.f;
	float SprintPhase = 0.f;

	/** Per channel face cache. */
	TMap<FString, FMorphRigFaceChannelCache> FaceCache;

	/** Scratch buffers, reused every frame. */
	mutable TArray<FTransform> ScratchA;
	mutable TArray<FTransform> ScratchB;
	mutable TArray<FTransform> ScratchC;
};
