#include "OperativePose.h"

void OpMath::TwoBone(FTransform& A, FTransform& B, FTransform& C, const FTransform& Goal, const FVector& Pole)
{
	const FVector H = A.GetLocation(), K = B.GetLocation(), F = C.GetLocation();
	const double L1 = (K - H).Size(), L2 = (F - K).Size();
	FVector T = Goal.GetLocation() - H; double D = T.Size();
	if (D < 1e-3 || L1 < 1e-3 || L2 < 1e-3) return;
	const FVector U = T / D; D = FMath::Clamp(D, FMath::Abs(L1 - L2) + 0.05, (L1 + L2) * 0.9998);
	// bend direction: keep the current one while it is well defined, otherwise the anatomical pole
	const FVector Dir0 = (F - H).GetSafeNormal(); FVector Bend = (K - H) - Dir0 * ((K - H) | Dir0); const double Size = Bend.Size();
	const FQuat Swing = FQuat::FindBetweenNormals(Dir0, U); Bend = Swing.RotateVector(Bend.GetSafeNormal());
	const float W = FMath::SmoothStep(0.8f, 3.5f, float(Size));
	FVector N = FMath::Lerp(Pole, Bend, W); N = (N - U * (N | U)).GetSafeNormal(); if (N.IsNearlyZero()) N = Pole;
	const double X = (L1 * L1 - L2 * L2 + D * D) / (2.0 * D), Y = FMath::Sqrt(FMath::Max(L1 * L1 - X * X, 0.0));
	const FVector K2 = H + U * X + N * Y, F2 = H + U * D;
	const FQuat Q1 = FQuat::FindBetweenVectors(K - H, K2 - H);
	A.SetRotation((Q1 * A.GetRotation()).GetNormalized());
	const FVector Low = Q1.RotateVector(F - K); const FQuat Q2 = FQuat::FindBetweenVectors(Low, F2 - K2) * Q1;
	B.SetRotation((Q2 * B.GetRotation()).GetNormalized()); B.SetLocation(K2);
	C.SetRotation(Goal.GetRotation()); C.SetLocation(F2);
}

void FOpDecay::Begin(float InX0, float InV0, float Duration)
{
	X0 = InX0; V0 = InV0; T1 = Duration;
	if (X0 < 0.f) { /* callers pass magnitudes */ X0 = 0.f; V0 = 0.f; }
	V0 = FMath::Min(V0, 0.f);                                   // never overshoot away from the target
	if (V0 < -KINDA_SMALL_NUMBER && X0 > KINDA_SMALL_NUMBER) T1 = FMath::Min(T1, -5.f * X0 / V0);
	T1 = FMath::Max(T1, 1e-3f); A0 = FMath::Max(0.f, (-8.f * V0 * T1 - 20.f * X0) / (T1 * T1));
}

float FOpDecay::Eval(float T) const
{
	if (T >= T1) return 0.f;
	const float T2 = T1 * T1, T3 = T2 * T1, T4 = T3 * T1, T5 = T4 * T1;
	const float A = -(A0 * T2 + 6.f * V0 * T1 + 12.f * X0) / (2.f * T5), B = (3.f * A0 * T2 + 16.f * V0 * T1 + 30.f * X0) / (2.f * T4), C = -(3.f * A0 * T2 + 12.f * V0 * T1 + 20.f * X0) / (2.f * T3);
	return FMath::Max(0.f, ((((A * T + B) * T + C) * T + A0 * .5f) * T + V0) * T + X0);
}

void FOpInertia::Begin(const FOpPose& Last, const FOpPose& Before, float LastDt, const FOpPose& Target, float InDuration)
{
	const int32 N = Target.L.Num(); if (Last.L.Num() != N || InDuration <= 0.f) { bActive = false; return; }
	const bool bVel = Before.L.Num() == N && LastDt > 1e-4f; Rot.SetNum(N); Pos.SetNum(N); Elapsed = 0.f; Duration = InDuration; bActive = true;
	for (int32 i = 0; i < N; ++i)
	{
		const FQuat Inv = Target.L[i].GetRotation().Inverse(); FQuat Q = Last.L[i].GetRotation() * Inv; if (Q.W < 0) Q = -Q;
		FVector Ax; float An; { double Ad; Q.ToAxisAndAngle(Ax, Ad); An = float(Ad); }
		float V = 0.f;
		if (bVel) { FQuat P = Before.L[i].GetRotation() * Inv; if (P.W < 0) P = -P; const float Prev = 2.f * FMath::Atan2(float(FVector(P.X, P.Y, P.Z) | Ax), float(P.W)); V = FMath::Clamp((An - Prev) / LastDt, -30.f, 30.f); }
		Rot[i].Axis = Ax; Rot[i].D.Begin(An, V, InDuration);
		const FVector D = Last.L[i].GetLocation() - Target.L[i].GetLocation(); const float X = float(D.Size()); const FVector Dir = X > 1e-4f ? D / X : FVector::ZeroVector;
		const float PV = bVel ? FMath::Clamp((X - float((Before.L[i].GetLocation() - Target.L[i].GetLocation()) | Dir)) / LastDt, -600.f, 600.f) : 0.f;
		Pos[i].Dir = Dir; Pos[i].D.Begin(X, PV, InDuration);
	}
	Face.SetNum(Target.Face.Num()); for (int32 i = 0; i < Face.Num(); ++i) Face[i] = (Last.Face.IsValidIndex(i) ? Last.Face[i] : 0.f) - Target.Face[i];
}

void FOpInertia::Apply(FOpPose& Pose, float Dt)
{
	if (!bActive) return;
	Elapsed += Dt; if (Elapsed >= Duration || Pose.L.Num() != Rot.Num()) { bActive = false; return; }
	for (int32 i = 0; i < Rot.Num(); ++i)
	{
		const float A = Rot[i].D.Eval(Elapsed), X = Pos[i].D.Eval(Elapsed);
		if (A > 1e-5f) Pose.L[i].SetRotation((FQuat(Rot[i].Axis, A) * Pose.L[i].GetRotation()).GetNormalized());
		if (X > 1e-5f) Pose.L[i].AddToTranslation(Pos[i].Dir * X);
	}
	const float W = 1.f - FMath::SmoothStep(0.f, 1.f, Elapsed / Duration);
	for (int32 i = 0; i < Face.Num() && i < Pose.Face.Num(); ++i) Pose.Face[i] += Face[i] * W;
}

void FOpChain::Step(TArray<FTransform>& CS, const FTransform& Comp, float Dt, const FVector& ParentDown, const FVector& KeepOut, float KeepOutRadius, float FloorZ)
{
	if (!IsReady()) return;
	// rest directions relative to the previous link; each target is carried by the simulated link above it
	FTransform Rel[3]; for (int32 i = 1; i < 3; ++i) Rel[i] = CS[Bone[i]].GetRelativeTransform(CS[Bone[i - 1]]); FTransform Link = CS[Bone[0]] * Comp; const FVector Tip = Rel[2].GetLocation().GetSafeNormal(); (void)Tip;
	Len[0] = float(Rel[1].GetLocation().Size()); Len[1] = float(Rel[2].GetLocation().Size()); const FVector End[3] = { Rel[1].GetLocation(), Rel[2].GetLocation(), TipAxis * Len[2] };
	const FVector Pull = (FVector(0, 0, -1) - Comp.TransformVectorNoScale(ParentDown)) * Sag, KW = Comp.TransformPosition(KeepOut); const double FloorW = Comp.TransformPosition(FVector(0, 0, FloorZ)).Z;
	auto Target = [&](const FTransform& L, int32 i) { const FVector D = L.TransformVectorNoScale(End[i]).GetSafeNormal(); return (D + Pull).GetSafeNormal(SMALL_NUMBER, D); };
	// tilt a link up until its tip rests on the floor; its length never changes
	auto OnFloor = [&](const FVector& Base, const FVector& D, const FVector& R, float L) { const double S = (FloorW + 0.8 - Base.Z) / FMath::Max(L, .1f); if (D.Z >= S) return D; FVector F(D.X, D.Y, 0.0); if (F.SizeSquared() < 1e-3) F = FVector(R.X, R.Y, 0.0); if (F.SizeSquared() < 1e-3) F = FVector(1, 0, 0); F.Normalize(); const double C = FMath::Clamp(S, -1.0, 1.0); return F * FMath::Sqrt(1.0 - C * C) + FVector(0, 0, C); };
	if (!bValid || (P[0] - Link.GetLocation()).SizeSquared() > 60.0 * 60.0) { FTransform L = Link; for (int32 i = 0; i < 3; ++i) { P[i] = L.GetLocation() + Target(L, i) * Len[i]; V[i] = FVector::ZeroVector; B0[i] = L.GetLocation(); if (i < 2) L = Rel[i + 1] * L; } bValid = true; }
	const int32 Steps = FMath::Clamp(FMath::CeilToInt(Dt * 180.f), 1, 18); const float H = Dt / Steps; FTransform Out[3];
	for (int32 s = 0; s < Steps; ++s)
	{
		FTransform L = Link;
		for (int32 i = 0; i < 3; ++i)
		{
			const FVector Base = L.GetLocation(), R = Target(L, i), T = Base + R * Len[i], Old = P[i];
			if (H > 0.f) { V[i] = (V[i] + (T - P[i]) * (Stiffness * H)) / (1.f + Damping * H); P[i] += V[i] * H; }
			FVector D = (P[i] - Base).GetSafeNormal(SMALL_NUMBER, R); const double An = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(D | R, -1.0, 1.0))); if (An > MaxAngle) D = FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(R, D), MaxAngle / An).RotateVector(R);
			P[i] = Base + D * Len[i];
			if (KeepOutRadius > 0.f) { const FVector C = P[i] - KW; const double Need = FMath::Min(double(KeepOutRadius), (T - KW).Size() - 0.4), Now = C.Size(); if (Now < Need && Now > 0.1) P[i] = KW + C * (Need / Now); }
			P[i] = Base + OnFloor(Base, (P[i] - Base).GetSafeNormal(SMALL_NUMBER, R), R, Len[i]) * Len[i];
			if (H > 0.f)
			{	// no link swings faster than 24 rad/s about its own joint
				const FVector Vb = (Base - B0[i]) / H; FVector Vr = (P[i] - Old) / H - Vb; const double Mx = Len[i] * 24.0; if (Vr.SizeSquared() > Mx * Mx) { Vr = Vr.GetClampedToMaxSize(Mx); P[i] = Base + OnFloor(Base, ((Old + (Vb + Vr) * H) - Base).GetSafeNormal(SMALL_NUMBER, R), R, Len[i]) * Len[i]; Vr = (P[i] - Old) / H - Vb; }
				V[i] = Vb + Vr;
			}
			B0[i] = Base;
			L.SetRotation((FQuat::FindBetweenNormals(L.TransformVectorNoScale(End[i]).GetSafeNormal(), (P[i] - Base).GetSafeNormal()) * L.GetRotation()).GetNormalized()); Out[i] = L; if (i < 2) L = Rel[i + 1] * L;
		}
	}
	for (int32 i = 0; i < 3; ++i) CS[Bone[i]] = Out[i].GetRelativeTransform(Comp);
}
