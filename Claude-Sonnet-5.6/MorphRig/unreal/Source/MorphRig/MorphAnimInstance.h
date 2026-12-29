#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimInstanceProxy.h"
#include "MorphAnimInstance.generated.h"

class UAnimSequence;

/** One weighted sample of a clip. */
struct FMorphSample
{
	const UAnimSequence* Sequence = nullptr;
	float Time = 0.f;
	float Weight = 1.f;
	bool bLoop = false;
};

/** Everything the pose evaluation needs for one frame. Built on the game thread by the character. */
struct FMorphPoseRequest
{
	/** Locomotion / status layer, weighted blend. */
	TArray<FMorphSample, TInlineAllocator<8>> Base;
	/** Upper body override (spine_01 and above). */
	TArray<FMorphSample, TInlineAllocator<2>> Upper;
	float UpperWeight = 0.f;
	/** Full body override. */
	TArray<FMorphSample, TInlineAllocator<2>> Full;
	float FullWeight = 0.f;
	/** Additive hit reactions (sequences imported as additive). */
	TArray<FMorphSample, TInlineAllocator<4>> Additive;
	/** Aim grid: rows down/level/up, columns left/center/right. */
	const UAnimSequence* Aim[9] = {};
	float AimYaw = 0.f;    // +right, degrees
	float AimPitch = 0.f;  // +up
	float AimWeight = 0.f;
	/** true: the upper body takes the sampled aim pose (pure aiming). false: only its offset from the centre
	 *  pose is added, on top of an action that already raises the arm. */
	bool bAimOverride = true;
	/** Recoil of a shot fired while already aiming: the clip's motion relative to its pose at the muzzle time. */
	const UAnimSequence* Recoil = nullptr;
	float RecoilTime = 0.f;
	float RecoilReference = 0.f;
	float RecoilWeight = 0.f;

	/** Cross-fade from the last shown pose (no snapping on interruption). */
	int32 TransitionSerial = 0;
	float TransitionTime = 0.18f;
	bool bTransitionUpperOnly = false;

	/** Ground adaptation (component space, computed from traces on the game thread). */
	bool bFootIK = false;
	float PelvisOffset = 0.f;
	FVector FootOffset[2] = { FVector::ZeroVector, FVector::ZeroVector };
	FVector FootNormal[2] = { FVector::UpVector, FVector::UpVector };
	bool bFootLock[2] = { false, false };
	FVector FootLockPosition[2] = { FVector::ZeroVector, FVector::ZeroVector };
	float FootLockWeight[2] = { 0.f, 0.f };

	/** Head and eyes look-at, target in component space. */
	FVector LookTarget = FVector::ZeroVector;
	float LookWeight = 0.f;
	float EyeLookWeight = 0.f;
	/** Panel overrides. */
	float ExtraJawDegrees = 0.f;
	FVector2D EyeOffsetL = FVector2D::ZeroVector;  // yaw(+left), pitch(+down)
	FVector2D EyeOffsetR = FVector2D::ZeroVector;

	/** Secondary motion. */
	FTransform ComponentTransform = FTransform::Identity;
	float DeltaSeconds = 0.f;
	bool bSimulatePonytail = true;
	bool bResetSecondary = false;
};

USTRUCT()
struct FMorphAnimProxy : public FAnimInstanceProxy
{
	GENERATED_BODY()

	FMorphAnimProxy() = default;
	explicit FMorphAnimProxy(UAnimInstance* Instance) : FAnimInstanceProxy(Instance) {}

	virtual void PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds) override;
	virtual bool Evaluate(FPoseContext& Output) override;

	/** Component space positions of the feet (ball of the evaluated pose, before IK), for the next trace. */
	FVector LastFootPosition[2] = { FVector::ZeroVector, FVector::ZeroVector };
	FVector LastFootAnimated[2] = { FVector::ZeroVector, FVector::ZeroVector };
	FVector LastAnkleAnimated[2] = { FVector::ZeroVector, FVector::ZeroVector };
	FVector LastPelvisPosition = FVector::ZeroVector;

private:
	FMorphPoseRequest Request;

	// ---- cross fade state (indexed by mesh bone index)
	TArray<FTransform> LastLocal;
	TArray<FTransform> FromLocal;
	int32 SeenTransition = 0;
	float TransitionAlpha = 1.f;
	float ActiveTransitionTime = 0.18f;
	bool bActiveUpperOnly = false;

	// ---- ponytail particles (world space)
	FVector PonyPos[4];
	FVector PonyVel[4];
	bool bPonyValid = false;
	float PonyAccumulator = 0.f;

	// ---- cached bone data
	struct FBones
	{
		FCompactPoseBoneIndex Root{INDEX_NONE}, Pelvis{INDEX_NONE}, Spine01{INDEX_NONE}, Neck{INDEX_NONE},
			Head{INDEX_NONE}, Jaw{INDEX_NONE}, EyeL{INDEX_NONE}, EyeR{INDEX_NONE};
		FCompactPoseBoneIndex Thigh[2] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
		FCompactPoseBoneIndex Calf[2] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
		FCompactPoseBoneIndex Foot[2] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
		FCompactPoseBoneIndex Ball[2] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
		FCompactPoseBoneIndex KneeHalf[2] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
		FCompactPoseBoneIndex HipHalf[2] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
		FCompactPoseBoneIndex Pony[3] = { FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE), FCompactPoseBoneIndex(INDEX_NONE) };
		TBitArray<> Upper;
		TBitArray<> RightArm; // spine_03 and the right arm chain (recoil)
	};
	FBones Bones;
	uint16 BonesSerial = 0;
	void CacheSkeleton(const FBoneContainer& Container);

	bool Sample(const FMorphSample& S, const FPoseContext& Context, FCompactPose& OutPose) const;
	bool Blend(TConstArrayView<FMorphSample> Samples, const FPoseContext& Context, FCompactPose& OutPose) const;
	void ApplyAim(FPoseContext& Output) const;
	void ApplyRecoil(FPoseContext& Output) const;
	void ApplyAdditive(FPoseContext& Output) const;
	void CrossFade(FCompactPose& Pose, float DeltaSeconds);
	void ApplyProcedural(FCompactPose& Pose);
	void ApplyPonytail(FCompactPose& Pose, TArray<FTransform>& Component);
};

/** Native animation controller of the Operative: evaluates the request the character publishes. */
UCLASS(transient, NotBlueprintable)
class UMorphAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	UMorphAnimInstance();

	FMorphPoseRequest Request;

	/** Animated (pre-IK) foot positions in component space from the last evaluation. */
	FVector GetAnimatedFoot(int32 Side) const;
	FVector GetFoot(int32 Side) const;
	FVector GetAnimatedAnkle(int32 Side) const;

protected:
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
	virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy) override;
};
