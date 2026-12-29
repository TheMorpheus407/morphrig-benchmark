// MORPHRIG - plain pose container and the small solvers used by the animation proxy (no editor or plugin dependency).
#pragma once
#include "CoreMinimal.h"

/** Local-space pose in compact bone order plus the face channels. */
struct FOpPose
{
	TArray<FTransform> L;
	TArray<float> Face;
	void Init(int32 Bones, int32 Shapes) { L.SetNum(Bones); Face.SetNumZeroed(Shapes); }
	bool IsValid() const { return L.Num() > 0; }
};

namespace OpMath
{
	/** Rotation scaled along the shortest arc. */
	FORCEINLINE FQuat Part(const FQuat& Q, float W) { return FQuat::Slerp(FQuat::Identity, Q, W); }
	FORCEINLINE float Damp(float Current, float Target, float Rate, float Dt) { return FMath::Lerp(Target, Current, FMath::Exp(-Rate * Dt)); }
	FORCEINLINE FVector AimDir(float YawDeg, float PitchDeg) { float SY, CY, SP, CP; FMath::SinCos(&SY, &CY, FMath::DegreesToRadians(YawDeg)); FMath::SinCos(&SP, &CP, FMath::DegreesToRadians(PitchDeg)); return FVector(-SY * CP, CY * CP, SP); }
	/** component space: yaw + = right, pitch + = up */
	FORCEINLINE void DirToAim(const FVector& D, float& Yaw, float& Pitch) { Yaw = FMath::RadiansToDegrees(FMath::Atan2(-D.X, D.Y)); Pitch = FMath::RadiansToDegrees(FMath::Atan2(D.Z, FVector2D(D.X, D.Y).Size())); }
	/** Analytic two-bone solve. Bend stays on the side of Pole; bone roll follows the minimal rotation. */
	void TwoBone(FTransform& A, FTransform& B, FTransform& C, const FTransform& Goal, const FVector& Pole);
}

/** Critically damped scalar spring (stable at any step). */
struct FOpSpring
{
	float X = 0.f, V = 0.f;
	float Step(float Target, float Omega, float Dt)
	{
		const float D = X - Target, T = (V + Omega * D) * Dt, E = FMath::Exp(-Omega * Dt);
		V = (V - Omega * T) * E; X = Target + (D + T) * E; return X;
	}
	void Reset(float To = 0.f) { X = To; V = 0.f; }
};

/** Offset that fades to zero with matching start velocity (quintic, after Bollo 2018). */
struct FOpDecay
{
	float X0 = 0.f, V0 = 0.f, T1 = 0.f, A0 = 0.f;
	void Begin(float InX0, float InV0, float Duration);
	float Eval(float T) const;
};

/** Hides every pose discontinuity: remembers what was shown last and blends that offset out over the new motion. */
struct FOpInertia
{
	void Begin(const FOpPose& Last, const FOpPose& Before, float LastDt, const FOpPose& Target, float Duration);
	void Apply(FOpPose& Pose, float Dt);
	bool IsActive() const { return bActive; }
	float Alpha() const { return bActive && Duration > 0.f ? FMath::Clamp(Elapsed / Duration, 0.f, 1.f) : 1.f; }
	void Clear() { bActive = false; }
private:
	struct FRot { FVector Axis; FOpDecay D; };
	struct FPos { FVector Dir; FOpDecay D; };
	TArray<FRot> Rot; TArray<FPos> Pos; TArray<float> Face;
	float Elapsed = 0.f, Duration = 0.f; bool bActive = false;
};

/** Three-joint chain simulated in world space (hair lock, belt strap). */
struct FOpChain
{
	int32 Bone[3] = { INDEX_NONE, INDEX_NONE, INDEX_NONE };
	FVector P[3], V[3], B0[3];
	float Len[3] = { 1, 1, 1 };
	FVector TipAxis = FVector::YAxisVector;
	/** Sag: how far the chain falls towards the ground when its parent tilts away from upright */
	float Stiffness = 1300.f, Damping = 62.f, Sag = 0.85f, MaxAngle = 52.f;
	bool bValid = false;
	bool IsReady() const { return Bone[0] != INDEX_NONE && Bone[1] != INDEX_NONE && Bone[2] != INDEX_NONE; }
	/** CS = component pose (modified in place), KeepOut = sphere (component space) the chain must not enter */
	void Step(TArray<FTransform>& CS, const FTransform& Comp, float Dt, const FVector& ParentDown, const FVector& KeepOut, float KeepOutRadius, float FloorZ);
};
