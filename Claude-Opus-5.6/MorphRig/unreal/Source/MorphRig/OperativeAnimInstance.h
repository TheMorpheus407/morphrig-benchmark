// MORPHRIG - native animation graph. The character fills FOpFrame on the game thread; the proxy turns it into a pose on a worker thread.
#pragma once
#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimInstanceProxy.h"
#include "OperativePose.h"
#include "OperativeAnimInstance.generated.h"

class UAnimSequence;
class UOperativeClipSet;

struct FOpSample { const UAnimSequence* Seq = nullptr; float Time = 0.f; float Weight = 1.f; bool bLoop = false; };

/** LandZ / LandWeight: height of the place where a swinging foot will land and how far the swing has progressed */
struct FOpFootGround { bool bHit = false; float HeelZ = 0.f, BallZ = 0.f, LandZ = 0.f, LandWeight = 0.f; FVector Normal = FVector::UpVector; };

/** Everything the worker needs for one frame. */
struct FOpFrame
{
	uint32 Serial = 0; float Dt = 0.f; FTransform Comp;
	// layers
	TArray<FOpSample, TInlineAllocator<8>> Body; float StripYaw = 0.f;
	FOpSample Upper; bool bUpper = false; float UpperLowerBody = 0.f;
	FOpSample Overlay; float OverlayWeight = 0.f;
	uint32 TransitionSerial = 0; float TransitionTime = .2f;
	// aim grid, degrees (yaw + right, pitch + up)
	FVector2f Aim = FVector2f::ZeroVector; float AimWeight = 0.f; bool bAimBody = false; bool bAimHold = false; bool bGripIK = false; float PouchIK = 0.f;
	// additive hit
	FOpSample Hit; float HitWeight = 0.f;
	// attention
	FVector LookWorld = FVector::ZeroVector; float LookWeight = 0.f, EyeWeight = 0.f; FVector2f Gaze = FVector2f::ZeroVector; float GazeWeight = 0.f;
	// ground
	FOpFootGround Foot[2]; float GroundWeight = 0.f; float StepPop = 0.f, DeltaZ = 0.f; FVector FootShift[2] = { FVector::ZeroVector, FVector::ZeroVector }; float Stride = 1.f; FVector StrideDir = FVector::ForwardVector; bool Contact[2] = { false, false }; bool bAutoContact = false, bFootLock = false; float FloorAlign = 0.f; FVector FloorNormal = FVector::UpVector; float FloorZ = 0.f; float Dip = 0.f;
	// props
	float BeaconScale = 1.f, CellScale = 1.f;
	// face: Final = Clip * FaceClip + FaceAdd
	float FaceClip = 1.f; TArray<float> FaceAdd; float JawAdd = 0.f, TongueUp = 0.f, TongueOut = 0.f, TongueBack = 0.f;
	bool bFreeze = false, bRaw = false, bSecondary = true, bResetSim = false;
};

/** Values read back for the showcase displays and the self test. */
struct FOpDebug
{
	FVector FootWorld[2] = { FVector::ZeroVector, FVector::ZeroVector }, HeelWorld[2] = { FVector::ZeroVector, FVector::ZeroVector }, BallWorld[2] = { FVector::ZeroVector, FVector::ZeroVector };
	FVector ToeWorld[2] = { FVector::ZeroVector, FVector::ZeroVector };
	bool bPlanted[2] = { false, false }; float Slip[2] = { 0, 0 }; float FootClear[2] = { 0, 0 };
	float PelvisOffset = 0.f, HelperErrorDeg = 0.f, MuzzleErrorDeg = 0.f, MaxBoneStep = 0.f, InertiaAlpha = 1.f, GripErrorCm = 0.f; bool bNaN = false; FName StepBone, HelperBone; FVector MuzzleDir = FVector::ForwardVector;
	float Shapes[48] = { 0 };
	/** leg solve inputs per side: knee offset from the hip-ankle line before the solve, goal distance / leg length, distance the solve had to move the ankle */
	float Off[2] = { 0, 0 }, OffWant[2] = { 0, 0 }, KneeOut[2] = { 0, 0 }, Reach[2] = { 0, 0 }, Pull[2] = { 0, 0 };
};

/** world anchor of a planted foot */
struct FOpFootLock { bool bOn = false, bLeft = false; float Lift = 0.f; int32 Kind = 1; FVector World = FVector::ZeroVector, Err = FVector::ZeroVector; float Yaw = 0.f, YawErr = 0.f; };

USTRUCT()
struct FOperativeProxy : public FAnimInstanceProxy
{
	GENERATED_BODY()
	FOperativeProxy() {}
	FOperativeProxy(UAnimInstance* I) : FAnimInstanceProxy(I) {}
	FOpFrame F; FOpDebug D;

protected:
	virtual void Initialize(UAnimInstance* Instance) override;
	virtual void PreUpdate(UAnimInstance* Instance, float Dt) override;
	virtual bool Evaluate(FPoseContext& Output) override;
	virtual void PostEvaluate(UAnimInstance* Instance) override;

private:
	enum EBone { Root, Pelvis, Spine1, Spine2, Spine3, Spine4, Neck1, Neck2, Head, Jaw, Tongue1, Tongue2, Tongue3, EyeL, EyeR, ClavL, ClavR, UArmL, UArmR, LArmL, LArmR, HandL, HandR, ThighL, ThighR, CalfL, CalfR, FootL, FootR, BallL, BallR, Emitter, Cell, Beacon,
		UTw1L, UTw1R, UTw2L, UTw2R, LTw1L, LTw1R, LTw2L, LTw2R, ShCL, ShCR, ElCL, ElCR, Pauldron, TTwL, TTwR, CTwL, CTwR, KnCL, KnCR, HiCL, HiCR, NumNamed };
	int32 B[NumNamed]; TArray<int32> Parent; TArray<float> UpperMask, LowerMask, OverlayMask; TArray<FTransform> RefL, RefCS; TArray<FName> Shapes; int32 BlinkMid[2], Blink[2], LidDown[2], LidUp[2]; float JawMax = 26.f, TongueUpDeg[3] = { 14, 20, 22 }, TongueOutCm = 1.15f, TongueBackCm = 1.1f;
	uint16 BoneSerial = 0; bool bCached = false; const UAnimSequence* AimSeq[9] = { nullptr }; FOpPose Aim9[9]; FTransform MuzzleLocal, GripLocal; FVector HeelLocal[2], SoleBallLocal[2], ToeLocal[2]; float LegLen[2] = { 1, 1 };
	FOpPose Last, Before, Final; FTransform GoalLast[2], GoalOffset[2]; FOpInertia Inertia; uint32 LastSerial = 0, LastTransition = 0; float LastDt = 0.f; FOpDecay GoalPos[2], GoalRot[2]; FVector GoalDir[2], GoalAxis[2]; bool bStepping[2] = { false, false }; float GoalLift[2] = { 0, 0 }, GoalT = 0.f, GoalDur = 0.f; FVector GoalPrevCS[2];
	FOpFootLock Lock[2];
	FOpSpring OffFoot[2], PitchFoot[2], RollFoot[2], PelvisOff; FOpChain Hair, Strap; FVector LastHeel[2], LastBall[2], GoalWorld[2] = { FVector::ZeroVector, FVector::ZeroVector }; int32 LastKind[2] = { -1, -1 }; TArray<FName> BoneNames; float ContactAge[2] = { 1.f, 1.f }, DropNow = 0.f;

	bool Cache(const FBoneContainer& BC);
	void Sample(const FOpSample& S, FPoseContext& Scratch, FOpPose& Out) const;
	void ToCS(const FOpPose& P, TArray<FTransform>& CS) const;
	void SetCS(FOpPose& P, TArray<FTransform>& CS, int32 Bone, const FTransform& T) const;
	void Layer(FOpPose& P, const FOpPose& U, const TArray<float>& Mask, float Scale, float Lower) const;
	void AimGrid(FOpPose& Out) const;
	void ApplyAim(FOpPose& U, float W);
	void Helpers(FOpPose& P, TArray<FTransform>& CS) const;
	void Write(FPoseContext& Output, const FOpPose& P);
};

UCLASS(Transient, NotBlueprintable)
class MORPHRIG_API UOperativeAnimInstance : public UAnimInstance
{
	GENERATED_BODY()
public:
	/** last evaluated frame, valid on the game thread */
	FOpDebug Debug;
protected:
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override { return new FOperativeProxy(this); }
	virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* P) override { delete P; }
	friend struct FOperativeProxy;
};
