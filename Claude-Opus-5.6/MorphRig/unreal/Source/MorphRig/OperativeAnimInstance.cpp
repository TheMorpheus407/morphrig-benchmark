#include "OperativeAnimInstance.h"
#include "OperativeCharacter.h"
#include "OperativeClipSet.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimationPoseData.h"
#include "Animation/AnimNodeBase.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMeshSocket.h"

static const TCHAR* GOpBones[] = { TEXT("root"), TEXT("pelvis"), TEXT("spine_01"), TEXT("spine_02"), TEXT("spine_03"), TEXT("spine_04"), TEXT("neck_01"), TEXT("neck_02"), TEXT("head"), TEXT("jaw"), TEXT("tongue_01"), TEXT("tongue_02"), TEXT("tongue_03"), TEXT("eye_l"), TEXT("eye_r"), TEXT("clavicle_l"), TEXT("clavicle_r"), TEXT("upperarm_l"), TEXT("upperarm_r"), TEXT("lowerarm_l"), TEXT("lowerarm_r"), TEXT("hand_l"), TEXT("hand_r"), TEXT("thigh_l"), TEXT("thigh_r"), TEXT("calf_l"), TEXT("calf_r"), TEXT("foot_l"), TEXT("foot_r"), TEXT("ball_l"), TEXT("ball_r"), TEXT("emitter_r"), TEXT("cell"), TEXT("beacon"),
	TEXT("upperarm_twist_01_l"), TEXT("upperarm_twist_01_r"), TEXT("upperarm_twist_02_l"), TEXT("upperarm_twist_02_r"), TEXT("lowerarm_twist_01_l"), TEXT("lowerarm_twist_01_r"), TEXT("lowerarm_twist_02_l"), TEXT("lowerarm_twist_02_r"), TEXT("shoulder_corr_l"), TEXT("shoulder_corr_r"), TEXT("elbow_corr_l"), TEXT("elbow_corr_r"), TEXT("pauldron_r"), TEXT("thigh_twist_01_l"), TEXT("thigh_twist_01_r"), TEXT("calf_twist_01_l"), TEXT("calf_twist_01_r"), TEXT("knee_corr_l"), TEXT("knee_corr_r"), TEXT("hip_corr_l"), TEXT("hip_corr_r") };

void FOperativeProxy::Initialize(UAnimInstance* Instance)
{
	FAnimInstanceProxy::Initialize(Instance); bCached = false;
	const USkeletalMeshComponent* C = Instance->GetSkelMeshComponent();
	if (C && C->GetSkeletalMeshAsset())
	{
		if (const USkeletalMeshSocket* S = C->GetSkeletalMeshAsset()->FindSocket(TEXT("emitter_muzzle"))) MuzzleLocal = FTransform(S->RelativeRotation, S->RelativeLocation);
		if (const USkeletalMeshSocket* S = C->GetSkeletalMeshAsset()->FindSocket(TEXT("hand_l"))) GripLocal = FTransform(S->RelativeRotation, S->RelativeLocation);
	}
	if (const UOperativeClipSet* Set = UOperativeClipSet::Get())
	{
		Shapes = Set->FaceShapes; JawMax = Set->JawMaxDegrees; TongueOutCm = Set->TongueOutCm; TongueBackCm = Set->TongueBackCm;
		for (int32 i = 0; i < 3 && i < Set->TongueUpDegrees.Num(); ++i) TongueUpDeg[i] = Set->TongueUpDegrees[i];
		static const TCHAR* PN[3] = { TEXT("down"), TEXT("level"), TEXT("up") }; static const TCHAR* YN[3] = { TEXT("left"), TEXT("center"), TEXT("right") };
		for (int32 p = 0; p < 3; ++p) for (int32 y = 0; y < 3; ++y) { const FOperativeClip* K = Set->Find(*FString::Printf(TEXT("aim_%s_%s"), PN[p], YN[y])); AimSeq[p * 3 + y] = K ? K->Sequence.Get() : nullptr; }
	}
	auto Idx = [&](const TCHAR* N) { return Shapes.IndexOfByKey(FName(N)); };
	BlinkMid[0] = Idx(TEXT("blink_mid_l")); BlinkMid[1] = Idx(TEXT("blink_mid_r")); Blink[0] = Idx(TEXT("blink_l")); Blink[1] = Idx(TEXT("blink_r")); LidDown[0] = Idx(TEXT("lid_down_l")); LidDown[1] = Idx(TEXT("lid_down_r")); LidUp[0] = Idx(TEXT("lid_up_l")); LidUp[1] = Idx(TEXT("lid_up_r"));
}

void FOperativeProxy::PreUpdate(UAnimInstance* Instance, float Dt)
{
	FAnimInstanceProxy::PreUpdate(Instance, Dt);
	const USkeletalMeshComponent* C = Instance->GetSkelMeshComponent();
	if (AOperativeCharacter* Ch = C ? Cast<AOperativeCharacter>(C->GetOwner()) : nullptr) { Ch->FillFrame(F, Dt); F.Comp = C->GetComponentTransform(); }
}

void FOperativeProxy::PostEvaluate(UAnimInstance* Instance)
{
	FAnimInstanceProxy::PostEvaluate(Instance);
	if (UOperativeAnimInstance* I = Cast<UOperativeAnimInstance>(Instance)) I->Debug = D;
}

bool FOperativeProxy::Cache(const FBoneContainer& BC)
{
	if (bCached && BoneSerial == BC.GetSerialNumber()) return true;
	const FReferenceSkeleton& R = BC.GetReferenceSkeleton(); const int32 N = BC.GetCompactPoseNumBones(); if (N == 0) return false;
	auto Find = [&](const TCHAR* Name) -> int32 { const int32 M = R.FindBoneIndex(Name); return M == INDEX_NONE ? INDEX_NONE : BC.MakeCompactPoseIndex(FMeshPoseBoneIndex(M)).GetInt(); };
	for (int32 i = 0; i < NumNamed; ++i) { B[i] = Find(GOpBones[i]); if (B[i] == INDEX_NONE) return false; }
	BoneNames.SetNum(N); for (int32 i = 0; i < N; ++i) BoneNames[i] = R.GetBoneName(BC.MakeMeshPoseIndex(FCompactPoseBoneIndex(i)).GetInt()); Parent.SetNum(N); RefL.SetNum(N); RefCS.SetNum(N); UpperMask.Init(0.f, N); LowerMask.Init(0.f, N); OverlayMask.Init(0.f, N);
	for (int32 i = 0; i < N; ++i) { const FCompactPoseBoneIndex I(i); const FCompactPoseBoneIndex P = BC.GetParentBoneIndex(I); Parent[i] = P.GetInt(); RefL[i] = BC.GetRefPoseTransform(I); RefCS[i] = Parent[i] < 0 ? RefL[i] : RefL[i] * RefCS[Parent[i]]; }
	const TPair<int32, float> Sp[] = { { B[Spine1], .35f }, { B[Spine2], .6f }, { B[Spine3], .85f }, { B[Spine4], 1.f } };
	for (int32 i = 1; i < N; ++i)
	{
		bool bSet = false; for (const auto& S : Sp) if (S.Key == i) { UpperMask[i] = S.Value; bSet = true; }
		if (!bSet) { if (Parent[i] >= 0 && UpperMask[Parent[i]] >= 1.f) UpperMask[i] = 1.f; else LowerMask[i] = 1.f; }
		OverlayMask[i] = UpperMask[i];
	}
	for (int32 s = 0; s < 2; ++s)
	{
		const FTransform& Ft = RefCS[B[FootL + s]]; const FVector A = Ft.GetLocation(), Bl = RefCS[B[BallL + s]].GetLocation(); const FVector Fw = FVector(Bl.X - A.X, Bl.Y - A.Y, 0).GetSafeNormal();
		HeelLocal[s] = Ft.InverseTransformPosition(FVector(A.X, A.Y, 0) - Fw * 5.0); SoleBallLocal[s] = Ft.InverseTransformPosition(FVector(Bl.X, Bl.Y, 0)); ToeLocal[s] = RefCS[B[BallL + s]].InverseTransformPosition(FVector(Bl.X, Bl.Y, 0) + Fw * 6.2);          // front end of the flat sole
		LegLen[s] = float((RefCS[B[CalfL + s]].GetLocation() - RefCS[B[ThighL + s]].GetLocation()).Size() + (A - RefCS[B[CalfL + s]].GetLocation()).Size());
	}
	auto Chain = [&](FOpChain& C, const TCHAR* Base) { for (int32 i = 0; i < 3; ++i) C.Bone[i] = Find(*FString::Printf(TEXT("%s_0%d"), Base, i + 1)); if (C.IsReady()) { C.TipAxis = RefL[C.Bone[2]].GetLocation().GetSafeNormal(); C.Len[2] = float(RefL[C.Bone[2]].GetLocation().Size()) * .95f; } };
	Chain(Hair, TEXT("hair")); Hair.Stiffness = 5200.f; Hair.Damping = 135.f; Hair.Sag = .30f; Hair.MaxAngle = 20.f; Chain(Strap, TEXT("strap")); Strap.Stiffness = 1300.f; Strap.Damping = 62.f; Strap.Sag = .85f; Strap.MaxAngle = 52.f;
	for (int32 i = 0; i < 9; ++i)
	{
		Aim9[i].Init(N, Shapes.Num()); if (!AimSeq[i]) return false;
		FPoseContext C(this); FOpSample S; S.Seq = AimSeq[i]; Sample(S, C, Aim9[i]);
	}
	Last = FOpPose(); Before = FOpPose(); Final = FOpPose(); Inertia.Clear(); BoneSerial = BC.GetSerialNumber(); bCached = true; return true;
}

void FOperativeProxy::Sample(const FOpSample& S, FPoseContext& C, FOpPose& Out) const
{
	C.ResetToRefPose(); FAnimationPoseData Data(C); const FAnimExtractContext X(double(S.Time), false, FDeltaTimeRecord(), S.bLoop); S.Seq->GetAnimationPose(Data, X);
	const int32 N = C.Pose.GetNumBones(); Out.L.SetNum(N); for (int32 i = 0; i < N; ++i) Out.L[i] = C.Pose[FCompactPoseBoneIndex(i)];
	if (!S.Seq->IsValidAdditive() && RefL.Num() == N) Out.L[0] = RefL[0];                    // travel belongs to the capsule, never to the mesh
	Out.Face.SetNum(Shapes.Num()); for (int32 k = 0; k < Shapes.Num(); ++k) Out.Face[k] = C.Curve.Get(Shapes[k]);
}

void FOperativeProxy::ToCS(const FOpPose& P, TArray<FTransform>& CS) const { const int32 N = P.L.Num(); CS.SetNum(N); for (int32 i = 0; i < N; ++i) CS[i] = Parent[i] < 0 ? P.L[i] : P.L[i] * CS[Parent[i]]; }
void FOperativeProxy::SetCS(FOpPose& P, TArray<FTransform>& CS, int32 i, const FTransform& T) const { CS[i] = T; P.L[i] = Parent[i] < 0 ? T : T.GetRelativeTransform(CS[Parent[i]]); P.L[i].NormalizeRotation(); }

/** Rotations are blended in component space so that the chest and arms keep their authored direction above any gait. */
void FOperativeProxy::Layer(FOpPose& P, const FOpPose& U, const TArray<float>& Mask, float Scale, float Lower) const
{
	TArray<FTransform> Cb, Cu; ToCS(P, Cb); ToCS(U, Cu); const int32 N = P.L.Num(); TArray<FQuat> Rn; Rn.SetNum(N);
	for (int32 i = 0; i < N; ++i)
	{
		const float W = FMath::Clamp(Mask[i] * Scale + LowerMask[i] * Lower, 0.f, 1.f);
		Rn[i] = W <= 0.f ? Cb[i].GetRotation() : W >= 1.f ? Cu[i].GetRotation() : FQuat::Slerp(Cb[i].GetRotation(), Cu[i].GetRotation(), W);
		FTransform& L = P.L[i]; L.SetRotation(Parent[i] < 0 ? Rn[i] : (Rn[Parent[i]].Inverse() * Rn[i]).GetNormalized());
		if (W > 0.f) { L.SetLocation(FMath::Lerp(L.GetLocation(), U.L[i].GetLocation(), W)); L.SetScale3D(FMath::Lerp(L.GetScale3D(), U.L[i].GetScale3D(), W)); }
	}
	for (int32 k = 0; k < P.Face.Num(); ++k) P.Face[k] = FMath::Lerp(P.Face[k], U.Face[k], Scale);
}

void FOperativeProxy::AimGrid(FOpPose& Out) const
{
	const float X = FMath::Clamp(F.Aim.X, -60.f, 60.f) / 60.f + 1.f, Y = FMath::Clamp(F.Aim.Y, -35.f, 35.f) / 35.f + 1.f; const int32 Xi = FMath::Min(int32(X), 1), Yi = FMath::Min(int32(Y), 1); const float U = X - Xi, V = Y - Yi;
	const FOpPose* Q[4] = { &Aim9[Yi * 3 + Xi], &Aim9[Yi * 3 + Xi + 1], &Aim9[Yi * 3 + 3 + Xi], &Aim9[Yi * 3 + 4 + Xi] }; const float W[4] = { (1 - U) * (1 - V), U * (1 - V), (1 - U) * V, U * V };
	Out = *Q[0]; const int32 N = Out.L.Num();
	for (int32 i = 0; i < N; ++i)
	{
		FQuat S(0, 0, 0, 0); FVector T = FVector::ZeroVector; const FQuat R0 = Q[0]->L[i].GetRotation();
		for (int32 k = 0; k < 4; ++k) { FQuat R = Q[k]->L[i].GetRotation(); if ((R | R0) < 0) R = -R; S += R * W[k]; T += Q[k]->L[i].GetLocation() * W[k]; }
		Out.L[i].SetRotation(S.GetNormalized()); Out.L[i].SetLocation(T);
	}
}

void FOperativeProxy::ApplyAim(FOpPose& U, float W)
{
	if (W <= 0.f) return;
	FOpPose A; AimGrid(A); TArray<FTransform> Ca, Cc, Cu; ToCS(A, Ca); ToCS(Aim9[4], Cc); ToCS(U, Cu); const int32 N = U.L.Num(); TArray<FQuat> Rn; Rn.SetNum(N);
	// residual of the grid interpolation, removed at the shoulder so that the muzzle is exact between the samples too
	const FVector Want = OpMath::AimDir(F.Aim.X, F.Aim.Y); const FVector Has = (MuzzleLocal * Ca[B[Emitter]]).GetUnitAxis(EAxis::X); const FQuat Fix = FQuat::FindBetweenNormals(Has, Want);
	const FTransform GripRel = (GripLocal * Cu[B[HandL]]).GetRelativeTransform(Cu[B[Emitter]]);
	TArray<uint8> InArm; InArm.Init(0, N);
	for (int32 i = 0; i < N; ++i)
	{
		FQuat R = Cu[i].GetRotation(); InArm[i] = i == B[UArmR] || (Parent[i] >= 0 && InArm[Parent[i]]);
		if (UpperMask[i] > 0.f) { FQuat Dl = Ca[i].GetRotation() * Cc[i].GetRotation().Inverse(); if (InArm[i]) Dl = Fix * Dl; R = OpMath::Part(Dl.GetNormalized(), W) * R; }
		Rn[i] = R.GetNormalized(); U.L[i].SetRotation(Parent[i] < 0 ? Rn[i] : (Rn[Parent[i]].Inverse() * Rn[i]).GetNormalized());
	}
	ToCS(U, Cu); D.MuzzleDir = (MuzzleLocal * Cu[B[Emitter]]).GetUnitAxis(EAxis::X);
	if (F.bGripIK)
	{	// two-handed hold: put the left palm back onto the emitter exactly where the clip has it
		const FTransform PalmGoal = GripRel * Cu[B[Emitter]]; const FTransform HandGoal = GripLocal.Inverse() * PalmGoal; FTransform T1 = Cu[B[UArmL]], T2 = Cu[B[LArmL]], T3 = Cu[B[HandL]]; const FVector Pole = (T2.GetLocation() - (T1.GetLocation() + T3.GetLocation()) * .5).GetSafeNormal();
		OpMath::TwoBone(T1, T2, T3, HandGoal, Pole); SetCS(U, Cu, B[UArmL], T1); SetCS(U, Cu, B[LArmL], T2); SetCS(U, Cu, B[HandL], T3); D.GripErrorCm = float((T3.GetLocation() - HandGoal.GetLocation()).Size());
	}
}

/** Twist and half-joint helpers follow the final limbs; the same formulas as the constraints of Operative_Rig. */
void FOperativeProxy::Helpers(FOpPose& P, TArray<FTransform>& CS) const
{
	auto NoRoll = [&](int32 Bone, int32 Child, int32 Par) { const FQuat Rp = CS[Par].GetRotation() * RefCS[Par].GetRotation().Inverse(); const FVector D0 = Rp.RotateVector((RefCS[Child].GetLocation() - RefCS[Bone].GetLocation()).GetSafeNormal()), D1 = (CS[Child].GetLocation() - CS[Bone].GetLocation()).GetSafeNormal(); return (FQuat::FindBetweenNormals(D0, D1) * Rp * RefCS[Bone].GetRotation()).GetNormalized(); };
	auto Rot = [&](int32 Bone, const FQuat& Q) { FTransform T = P.L[Bone] * CS[Parent[Bone]]; T.SetRotation(Q); SetCS(P, CS, Bone, T); };
	// helper carried by a joint that turns half as far as the limb
	auto Half = [&](int32 Bone, int32 Limb, const FQuat& Full, int32 Par) { const FTransform Rest = RefCS[Limb].GetRelativeTransform(RefCS[Par]) * CS[Par]; const FTransform H(FQuat::Slerp(Rest.GetRotation(), Full, .5f), CS[Limb].GetLocation()); SetCS(P, CS, Bone, RefCS[Bone].GetRelativeTransform(RefCS[Limb]) * H); };
	for (int32 s = 0; s < 2; ++s)
	{
		const int32 Cl = B[ClavL + s], Ua = B[UArmL + s], La = B[LArmL + s], Ha = B[HandL + s], Th = B[ThighL + s], Ca = B[CalfL + s], Fo = B[FootL + s];
		const FQuat N1 = NoRoll(Ua, La, Cl), Ru = CS[Ua].GetRotation(), Rl = CS[La].GetRotation();
		Rot(B[UTw1L + s], N1 * (RefCS[Ua].GetRotation().Inverse() * RefCS[B[UTw1L + s]].GetRotation())); { const FQuat Own = Ru * (RefCS[Ua].GetRotation().Inverse() * RefCS[B[UTw2L + s]].GetRotation()), Goal = N1 * (RefCS[Ua].GetRotation().Inverse() * RefCS[B[UTw2L + s]].GetRotation()); Rot(B[UTw2L + s], FQuat::Slerp(Own, Goal, .5f)); }
		// roll of the hand carried back along the forearm
		{ const FQuat Rh = CS[Ha].GetRotation() * RefCS[Ha].GetRotation().Inverse() * RefCS[La].GetRotation(); const FVector Ax = RefCS[La].GetRotation().UnrotateVector((RefCS[Ha].GetLocation() - RefCS[La].GetLocation()).GetSafeNormal()); const FQuat Ro = FQuat::FindBetweenNormals(Rh.RotateVector(Ax), (CS[Ha].GetLocation() - CS[La].GetLocation()).GetSafeNormal()) * Rh;
			for (int32 k = 0; k < 2; ++k) { const int32 T = B[(k ? LTw2L : LTw1L) + s]; const FQuat Of = RefCS[La].GetRotation().Inverse() * RefCS[T].GetRotation(); Rot(T, FQuat::Slerp(Rl * Of, Ro * Of, k ? 1.f : .5f)); } }
		Half(B[ElCL + s], La, Rl, Ua); Half(B[ShCL + s], Ua, N1, Cl); if (s) Half(B[Pauldron], Ua, N1, Cl);
		const FQuat N2 = NoRoll(Th, Ca, B[Pelvis]); { const int32 T = B[TTwL + s]; const FQuat Of = RefCS[Th].GetRotation().Inverse() * RefCS[T].GetRotation(); Rot(T, FQuat::Slerp(CS[Th].GetRotation() * Of, N2 * Of, .85f)); }
		{ const int32 T = B[CTwL + s]; const FQuat Of = RefCS[Ca].GetRotation().Inverse() * RefCS[T].GetRotation(), Rf = CS[Fo].GetRotation() * RefCS[Fo].GetRotation().Inverse() * RefCS[Ca].GetRotation(); const FVector Ax = RefCS[Ca].GetRotation().UnrotateVector((RefCS[Fo].GetLocation() - RefCS[Ca].GetLocation()).GetSafeNormal());
			const FQuat Ro = FQuat::FindBetweenNormals(Rf.RotateVector(Ax), (CS[Fo].GetLocation() - CS[Ca].GetLocation()).GetSafeNormal()) * Rf; Rot(T, FQuat::Slerp(CS[Ca].GetRotation() * Of, Ro * Of, .6f)); }
		Half(B[KnCL + s], Ca, CS[Ca].GetRotation(), Th); Half(B[HiCL + s], Th, N2, B[Pelvis]);
	}
}

bool FOperativeProxy::Evaluate(FPoseContext& Output)
{
	const FBoneContainer& BC = Output.Pose.GetBoneContainer();
	if (!Cache(BC) || F.Body.Num() == 0 || !F.Body[0].Seq) { Output.ResetToRefPose(); return true; }
	const float Dt = F.Serial != LastSerial ? F.Dt : 0.f; LastSerial = F.Serial;
	if (F.bFreeze && Final.IsValid()) { Write(Output, Final); return true; }

	if (F.bResetSim) { for (int32 s = 0; s < 2; ++s) { Lock[s] = FOpFootLock(); LastKind[s] = -1; GoalWorld[s] = FVector::ZeroVector; } DropNow = 0.f; }
	// ---- 1. body layer
	FPoseContext Scratch(this); FOpPose P; const int32 N = Parent.Num();
	Sample(F.Body[0], Scratch, P);
	if (F.Body.Num() > 1)
	{
		float Sum = F.Body[0].Weight; FOpPose Q;
		for (int32 s = 1; s < F.Body.Num(); ++s)
		{
			if (!F.Body[s].Seq || F.Body[s].Weight <= 0.f) continue;
			FPoseContext Sc(this); Sample(F.Body[s], Sc, Q); Sum += F.Body[s].Weight; const float W = F.Body[s].Weight / Sum;
			for (int32 i = 0; i < N; ++i) { FQuat R = Q.L[i].GetRotation(); if ((R | P.L[i].GetRotation()) < 0) R = -R; P.L[i].SetRotation((P.L[i].GetRotation() * (1.f - W) + R * W).GetNormalized()); P.L[i].SetLocation(FMath::Lerp(P.L[i].GetLocation(), Q.L[i].GetLocation(), W)); }
			for (int32 k = 0; k < P.Face.Num(); ++k) P.Face[k] = FMath::Lerp(P.Face[k], Q.Face[k], W);
		}
	}
	if (F.StripYaw != 0.f) P.L[B[Pelvis]] = P.L[B[Pelvis]] * FTransform(FQuat(FVector::UpVector, FMath::DegreesToRadians(F.StripYaw)));
	TArray<FTransform> CS;
	if (F.bRaw)
	{	// motion viewer: the imported clip exactly as authored (plus face controls and live secondary motion)
		ToCS(P, CS); FOpPose H = P; TArray<FTransform> Ch = CS; Helpers(H, Ch); float E = 0; for (int32 i = UTw1L; i < NumNamed; ++i) { const float A = float(FMath::RadiansToDegrees(Ch[B[i]].GetRotation().AngularDistance(CS[B[i]].GetRotation()))); if (A > E) { E = A; D.HelperBone = GOpBones[i]; } } D.HelperErrorDeg = E;
		Inertia.Clear(); LastTransition = F.TransitionSerial; for (FOpFootLock& K : Lock) K = FOpFootLock();
	}
	else
	{
		// ---- 2. overlays
		if (F.OverlayWeight > 0.f && F.Overlay.Seq) { FPoseContext Sc(this); FOpPose O; Sample(F.Overlay, Sc, O); Layer(P, O, OverlayMask, F.OverlayWeight, 0.f); }
		if (F.bAimBody) ApplyAim(P, F.AimWeight);
		if (F.bAimHold && !F.bUpper) { FOpPose A = Aim9[4]; ApplyAim(A, 1.f); A.Face = P.Face; Layer(P, A, UpperMask, F.AimWeight, 0.f); }
		if (F.bUpper && F.Upper.Seq)
		{
			FPoseContext Sc(this); FOpPose U; Sample(F.Upper, Sc, U); TArray<FTransform> Cu; ToCS(U, Cu); const FTransform HandRel = Cu[B[HandL]].GetRelativeTransform(Cu[B[Pelvis]]); if (!F.bAimBody) ApplyAim(U, F.AimWeight); Layer(P, U, UpperMask, 1.f, F.UpperLowerBody);
			if (F.PouchIK > 0.f)
			{	// the belt moves with the legs: the hand that reaches for the pouch follows the real pelvis
				ToCS(P, CS); FTransform Goal = HandRel * CS[B[Pelvis]], T1 = CS[B[UArmL]], T2 = CS[B[LArmL]], T3 = CS[B[HandL]]; Goal.Blend(T3, Goal, F.PouchIK); const FVector Pole = (T2.GetLocation() - (T1.GetLocation() + T3.GetLocation()) * .5).GetSafeNormal(); OpMath::TwoBone(T1, T2, T3, Goal, Pole); SetCS(P, CS, B[UArmL], T1); SetCS(P, CS, B[LArmL], T2); SetCS(P, CS, B[HandL], T3);
			}
		}
		// ---- 3. foot goals and inertialised transition
		ToCS(P, CS); FTransform Goal[2] = { CS[B[FootL]], CS[B[FootR]] }; const bool bSwitch = F.TransitionSerial != LastTransition; LastTransition = F.TransitionSerial;
		if (bSwitch && Last.IsValid())
		{
			Inertia.Begin(Last, Before, LastDt, P, F.TransitionTime); GoalT = 0.f; GoalDur = F.TransitionTime;
			for (int32 s = 0; s < 2; ++s)
			{
				const FVector Dl = GoalLast[s].GetLocation() - Goal[s].GetLocation(); const float X = float(Dl.Size()); GoalDir[s] = X > 1e-3f ? Dl / X : FVector::ZeroVector; GoalPos[s].Begin(X, 0.f, F.TransitionTime); FQuat Q = GoalLast[s].GetRotation() * Goal[s].GetRotation().Inverse(); if (Q.W < 0) Q = -Q; double An; Q.ToAxisAndAngle(GoalAxis[s], An); GoalRot[s].Begin(float(An), 0.f, F.TransitionTime);
				bStepping[s] = FVector2D(Dl.X, Dl.Y).Size() > 3.5;
				GoalLift[s] = F.GroundWeight > .5f && FMath::Max(GoalLast[s].GetLocation().Z, Goal[s].GetLocation().Z) < 16.0 ? FMath::Clamp((float(FVector2D(Dl.X, Dl.Y).Size()) - 3.f) * .22f, 0.f, 7.f) : 0.f;       // a foot that has to move steps instead of sliding
			}
		}
		Inertia.Apply(P, Dt); D.InertiaAlpha = Inertia.Alpha();
		if (GoalDur > 0.f)
		{
			GoalT += Dt; if (GoalT >= GoalDur) GoalDur = 0.f;
			else for (int32 s = 0; s < 2; ++s) { Goal[s].AddToTranslation(GoalDir[s] * GoalPos[s].Eval(GoalT) + FVector(0, 0, GoalLift[s] * FMath::Sin(PI * GoalT / GoalDur))); const float A = GoalRot[s].Eval(GoalT); if (A > 1e-5f) Goal[s].SetRotation((FQuat(GoalAxis[s], A) * Goal[s].GetRotation()).GetNormalized()); }
		}
		if (Dt > 0.f) { Before = Last; Last = P; LastDt = Dt; }
		bool Contact[2];
		for (int32 s = 0; s < 2; ++s)
		{
			Contact[s] = F.Contact[s]; if (F.bAutoContact) { const FVector V = Goal[s].GetLocation() - GoalPrevCS[s]; const double Low = FMath::Min(Goal[s].TransformPosition(HeelLocal[s]).Z, Goal[s].TransformPosition(SoleBallLocal[s]).Z); Contact[s] = Low < 1.5 && Dt > 0.f && FVector2D(V.X, V.Y).Size() / Dt < 14.0; }
			if (GoalDur > 0.f && bStepping[s]) Contact[s] = false;                                   // a foot on its way to a new place is not planted
			if (Dt > 0.f) { GoalPrevCS[s] = Goal[s].GetLocation(); GoalLast[s] = Goal[s]; }
		}

		// ---- 4. additive hit: chest, arms, head and part of the pelvis; the feet keep their goals
		if (F.HitWeight > 0.f && F.Hit.Seq)
		{
			FPoseContext Sc(this); FOpPose H; Sample(F.Hit, Sc, H);
			for (int32 i = 1; i < N; ++i) { const float W = F.HitWeight * (UpperMask[i] > 0.f ? 1.f : i == B[Pelvis] ? .45f : 0.f); if (W <= 0.f) continue; P.L[i].SetRotation((OpMath::Part(H.L[i].GetRotation(), W) * P.L[i].GetRotation()).GetNormalized()); P.L[i].AddToTranslation(H.L[i].GetLocation() * W); }
			for (int32 k = 0; k < P.Face.Num(); ++k) P.Face[k] = FMath::Clamp(P.Face[k] + H.Face[k] * F.HitWeight, 0.f, 1.2f);
		}

		// ---- shorter steps on stairs: the stride is scaled along the travel direction, the cadence rises by the same factor
		if (F.Stride < .999f) { const FVector Sd = F.Comp.InverseTransformVectorNoScale(F.StrideDir); for (int32 s = 0; s < 2; ++s) Goal[s].AddToTranslation(Sd * (-(Goal[s].GetLocation() | Sd) * (1.f - F.Stride))); }
		// ---- 5. ground: per-foot height and slope, pelvis follows the lower foot
		const FTransform& C = F.Comp; float Low = 0.f, Avg = 0.f; bool bAny = false;
		PelvisOff.X -= F.StepPop; for (int32 s = 0; s < 2; ++s) OffFoot[s].X -= F.DeltaZ;          // foot heights live in the world: a rising capsule must not drag a planted foot along
		for (int32 s = 0; s < 2; ++s)
		{
			float Off = 0.f, Pitch = 0.f, Roll = 0.f; const FOpFootGround& G = F.Foot[s];
			if (G.bHit && F.GroundWeight > 0.f)
			{
				const float Hz = G.HeelZ - float(C.GetLocation().Z), Bz = G.BallZ - float(C.GetLocation().Z), Len = 18.f, Dh = Bz - Hz;
				if (FMath::Abs(Dh) < Len * .62f) { Off = FMath::Lerp(Hz, Bz, .3f); Pitch = FMath::Atan2(Dh, Len); const FVector Nc = C.InverseTransformVectorNoScale(G.Normal), Side = FVector::CrossProduct(FVector::UpVector, Goal[s].TransformVectorNoScale((SoleBallLocal[s] - HeelLocal[s]).GetSafeNormal())).GetSafeNormal(); Roll = FMath::Asin(FMath::Clamp(float(-(Nc | Side)), -.42f, .42f)); }
				else Off = FMath::Max(Hz, Bz);
				Off = FMath::Clamp(Off, -45.f, 45.f);
			}
			const FVector Gw = C.TransformPosition(Goal[s].GetLocation()); const float Sp = Dt > 0.f && !GoalWorld[s].IsZero() ? FMath::Min(float((Gw - GoalWorld[s]).Size2D()) / Dt, 1500.f) : 0.f; if (Dt > 0.f) GoalWorld[s] = Gw; ContactAge[s] = Contact[s] ? ContactAge[s] + Dt : 0.f;
			// the height follows the terrain at foot speed; a landing foot finishes its way down quickly
			const float W = F.GroundWeight, Rate = (Contact[s] && ContactAge[s] < .10f ? 800.f : 260.f + 1.4f * Sp) * Dt; OffFoot[s].X += FMath::Clamp(Off * W - OffFoot[s].X, -Rate, Rate); const float Body = FMath::Lerp(OffFoot[s].X, FMath::Clamp(G.LandZ - float(C.GetLocation().Z), -45.f, 45.f) * W, G.LandWeight * W); Avg += Body * .5f; D.Off[s] = OffFoot[s].X; D.OffWant[s] = Off * W; PitchFoot[s].Step(Pitch * W, Contact[s] ? 48.f : 26.f, Dt); RollFoot[s].Step(Roll * W, Contact[s] ? 48.f : 26.f, Dt); Low = bAny ? FMath::Min(Low, Body) : Body; bAny = true;
		}
		PelvisOff.Step(FMath::Clamp(Low + FMath::Clamp(Avg - Low, 0.f, 5.f), -42.f, 24.f), 19.f, Dt);
		for (int32 s = 0; s < 2; ++s)
		{
			if (FMath::Abs(OffFoot[s].X) < 1e-3f && FMath::Abs(PitchFoot[s].X) < 1e-4f && FMath::Abs(RollFoot[s].X) < 1e-4f) continue;
			const FVector A = Goal[s].GetLocation(); const double H0 = FMath::Min(Goal[s].TransformPosition(HeelLocal[s]).Z, Goal[s].TransformPosition(SoleBallLocal[s]).Z); const float Pl = 1.f - .6f * FMath::SmoothStep(1.f, 14.f, float(H0));
			const FVector Fw = Goal[s].TransformVectorNoScale((SoleBallLocal[s] - HeelLocal[s]).GetSafeNormal()).GetSafeNormal2D(), Side = FVector::CrossProduct(FVector::UpVector, Fw); const FQuat Q = FQuat(Side, -PitchFoot[s].X * Pl) * FQuat(Fw, RollFoot[s].X * Pl); const FVector Piv(A.X, A.Y, 0);
			Goal[s].SetLocation(Piv + Q.RotateVector(A - Piv) + FVector(0, 0, OffFoot[s].X)); Goal[s].SetRotation((Q * Goal[s].GetRotation()).GetNormalized());
		}
		// neither end of a sole may be below the ground it was measured over
		if (F.GroundWeight > 0.f) for (int32 s = 0; s < 2; ++s) if (F.Foot[s].bHit) { const double Pen = FMath::Max(double(F.Foot[s].HeelZ) - C.GetLocation().Z - Goal[s].TransformPosition(HeelLocal[s]).Z, double(F.Foot[s].BallZ) - C.GetLocation().Z - Goal[s].TransformPosition(SoleBallLocal[s]).Z); if (Pen > 0.0) Goal[s].AddToTranslation(FVector(0, 0, FMath::Min(Pen, 12.0))); }
		// ---- 6. planted feet stay where they touched down
		for (int32 s = 0; s < 2; ++s)
		{
			const FVector Hw = C.TransformPosition(Goal[s].TransformPosition(HeelLocal[s])), Bw = C.TransformPosition(Goal[s].TransformPosition(SoleBallLocal[s])); FOpFootLock& K = Lock[s]; const float Yw = float(FMath::RadiansToDegrees(FMath::Atan2((Bw - Hw).Y, (Bw - Hw).X)));
			if (!Contact[s]) K.bLeft = false;
			if (F.bFootLock && Contact[s] && !K.bLeft)
			{
				const int32 Kind = Hw.Z < Bw.Z - .8 ? 0 : 1; const FVector Pt = Kind ? Bw : Hw;
				if (!K.bOn) { K.bOn = true; K.Kind = Kind; K.World = Pt + K.Err; K.Yaw = Yw + K.YawErr; } else if (Kind != K.Kind) { K.Kind = Kind; K.World = Pt + K.Err; }
				FVector E = K.World - Pt; E.Z = 0; K.YawErr = FMath::Clamp(FMath::FindDeltaAngleDegrees(Yw, K.Yaw), -40.f, 40.f);
				if (E.Size() > 16.0)
				{	// the body has moved on as far as the leg reaches. a foot that is already rolling off its toes leaves the ground a little early, it is not dragged
					E = E.GetClampedToMaxSize(16.0); K.World = Pt + E; if (Hw.Z > Bw.Z + 4.0) { K.bLeft = true; K.bOn = false; }
				}
				K.Err = E;
			}
			else { K.bOn = false; const float Fd = FMath::Exp(-14.f * Dt); K.Err += (F.FootShift[s] - K.Err) * (1.f - FMath::Exp((F.FootShift[s].IsNearlyZero() ? -14.f : -45.f) * Dt)); K.YawErr *= Fd; }
			K.Lift += FMath::Clamp((K.bLeft ? 4.f : 0.f) - K.Lift, -40.f * Dt, 150.f * Dt); if (K.Lift > 1e-3f) Goal[s].AddToTranslation(FVector(0, 0, K.Lift));
			if (!K.Err.IsNearlyZero(1e-3) || FMath::Abs(K.YawErr) > 1e-2f)
			{
				const FVector Pv = C.InverseTransformPosition(K.Kind ? Bw : Hw); const FQuat Q(FVector::UpVector, FMath::DegreesToRadians(K.YawErr)); Goal[s].SetLocation(Pv + Q.RotateVector(Goal[s].GetLocation() - Pv) + C.InverseTransformVector(K.Err)); Goal[s].SetRotation((Q * Goal[s].GetRotation()).GetNormalized());
			}
		}
		// ---- 7. pelvis height, reach limit, floor alignment
		P.L[B[Pelvis]].AddToTranslation(FVector(0, 0, PelvisOff.X - F.Dip)); ToCS(P, CS);
		if (F.GroundWeight > 0.f)
		{
			double Drop = 0; for (int32 s = 0; s < 2; ++s) { const FVector Hp = CS[B[ThighL + s]].GetLocation(), Gl = Goal[s].GetLocation(); const double Hr = FVector2D(Gl.X - Hp.X, Gl.Y - Hp.Y).Size(), Mx = LegLen[s] * .996; if (Hr < Mx) Drop = FMath::Max(Drop, (Hp.Z - Gl.Z) - FMath::Sqrt(Mx * Mx - Hr * Hr)); }
			const float Need = float(FMath::Min(Drop, 26.0)) * F.GroundWeight; DropNow += FMath::Clamp(Need - DropNow, -110.f * Dt, 210.f * Dt); if (DropNow > 1e-3f) { P.L[B[Pelvis]].AddToTranslation(FVector(0, 0, -DropNow)); ToCS(P, CS); }
		}
		else DropNow = 0.f;
		if (F.FloorAlign > 0.f)
		{	// lying bodies follow the slope they lie on
			const FVector Nc = C.InverseTransformVectorNoScale(F.FloorNormal); const FQuat Q = OpMath::Part(FQuat::FindBetweenNormals(FVector::UpVector, Nc), F.FloorAlign); const FTransform T(Q, FVector(0, 0, F.FloorZ * F.FloorAlign)); P.L[B[Pelvis]] = P.L[B[Pelvis]] * T; for (int32 s = 0; s < 2; ++s) Goal[s] = Goal[s] * T; ToCS(P, CS);
		}
		// ---- 8. legs
		for (int32 s = 0; s < 2; ++s)
		{
			FTransform T1 = CS[B[ThighL + s]], T2 = CS[B[CalfL + s]], T3 = CS[B[FootL + s]]; const FVector Pole = T1.TransformVectorNoScale(RefCS[B[ThighL + s]].InverseTransformVectorNoScale(FVector::YAxisVector));
			{ const FVector Hp = T1.GetLocation(), An = T3.GetLocation(), Ax = (An - Hp).GetSafeNormal(), Kn = T2.GetLocation() - Hp; D.KneeOut[s] = float((Kn - Ax * (Kn | Ax)).Size()) * ((Kn | Pole) - (Ax | Pole) * (Kn | Ax) < 0 ? -1.f : 1.f); D.Reach[s] = float((Goal[s].GetLocation() - Hp).Size()) / LegLen[s]; D.Pull[s] = float((Goal[s].GetLocation() - An).Size()); }
			OpMath::TwoBone(T1, T2, T3, Goal[s], Pole); SetCS(P, CS, B[ThighL + s], T1); SetCS(P, CS, B[CalfL + s], T2); SetCS(P, CS, B[FootL + s], T3);
		}
		ToCS(P, CS);
		// ---- 9. attention
		if (F.LookWeight > 0.f)
		{
			const FVector Hp = CS[B[Head]].GetLocation(), To = C.InverseTransformPosition(F.LookWorld) - Hp; float Yc, Pc, Y0, P0, Y1, P1; auto Fwd = [&](int32 i) { return (CS[i].GetRotation() * RefCS[i].GetRotation().Inverse()).RotateVector(FVector::YAxisVector); };
			OpMath::DirToAim(Fwd(B[Spine4]), Yc, Pc); OpMath::DirToAim(Fwd(B[Head]), Y0, P0); OpMath::DirToAim(To.GetSafeNormal(), Y1, P1); float Rel = FMath::FindDeltaAngleDegrees(Yc, Y1); const float Fade = 1.f - FMath::SmoothStep(110.f, 150.f, FMath::Abs(Rel)); Rel = FMath::Clamp(Rel, -68.f, 68.f); Y1 = Yc + Rel; P1 = FMath::Clamp(P1, -38.f, 34.f);
			const float W = F.LookWeight * Fade, Dy = FMath::FindDeltaAngleDegrees(Y0, Y1) * W, Dp = (P1 - P0) * W; const FQuat Qy(FVector::UpVector, FMath::DegreesToRadians(Dy)); const FVector Lat = FVector::CrossProduct(Fwd(B[Head]), FVector::UpVector).GetSafeNormal(); const FQuat Q = Qy * FQuat(Lat, FMath::DegreesToRadians(Dp));
			const float Cu[3] = { .22f, .46f, 1.f }; const int32 Bn[3] = { B[Neck1], B[Neck2], B[Head] }; FQuat Tg[3]; for (int32 i = 0; i < 3; ++i) Tg[i] = (OpMath::Part(Q, Cu[i]) * CS[Bn[i]].GetRotation()).GetNormalized();
			for (int32 i = 0; i < 3; ++i) { FTransform T = P.L[Bn[i]] * CS[Parent[Bn[i]]]; T.SetRotation(Tg[i]); SetCS(P, CS, Bn[i], T); } ToCS(P, CS);
		}
		Helpers(P, CS); ToCS(P, CS);
	}

	// ---- 10. eyes, lids, jaw, tongue, shapes
	const FQuat HeadR = CS[B[Head]].GetRotation() * RefCS[B[Head]].GetRotation().Inverse(); float PdClip = 0, PdNow = 0;
	for (int32 s = 0; s < 2; ++s)
	{
		const int32 E = B[EyeL + s]; const FQuat Loc = HeadR.Inverse() * CS[E].GetRotation() * RefCS[E].GetRotation().Inverse(); float Y0, P0; OpMath::DirToAim(Loc.RotateVector(FVector::YAxisVector), Y0, P0); float Y1 = Y0, P1 = P0;
		if (F.EyeWeight > 0.f) { float Yt, Pt; OpMath::DirToAim(HeadR.UnrotateVector(F.Comp.InverseTransformPosition(F.LookWorld) - CS[E].GetLocation()).GetSafeNormal(), Yt, Pt); if (FMath::Abs(Yt) < 85.f) { Y1 = FMath::Lerp(Y1, FMath::Clamp(Yt, -34.f, 34.f), F.EyeWeight); P1 = FMath::Lerp(P1, FMath::Clamp(Pt, -26.f, 22.f), F.EyeWeight); } }
		if (F.GazeWeight > 0.f) { Y1 = FMath::Lerp(Y1, F.Gaze.X, F.GazeWeight); P1 = FMath::Lerp(P1, F.Gaze.Y, F.GazeWeight); }
		if (Y1 != Y0 || P1 != P0) { const FVector To = OpMath::AimDir(Y1, P1); FTransform T = CS[E]; T.SetRotation((HeadR * FQuat(FVector::UpVector, FMath::DegreesToRadians(Y1)) * FQuat(FVector::XAxisVector, FMath::DegreesToRadians(P1)) * RefCS[E].GetRotation()).GetNormalized()); SetCS(P, CS, E, T); }
		PdClip += -P0 * .5f; PdNow += -P1 * .5f;
	}
	for (int32 k = 0; k < P.Face.Num(); ++k) P.Face[k] = P.Face[k] * F.FaceClip + (F.FaceAdd.IsValidIndex(k) ? F.FaceAdd[k] : 0.f);
	for (int32 s = 0; s < 2; ++s)
	{
		if (LidDown[s] == INDEX_NONE || LidUp[s] == INDEX_NONE || Blink[s] == INDEX_NONE || BlinkMid[s] == INDEX_NONE) break;
		P.Face[LidDown[s]] = FMath::Clamp(P.Face[LidDown[s]] + (FMath::Max(PdNow, 0.f) - FMath::Max(PdClip, 0.f) * F.FaceClip) / 32.f, 0.f, 1.2f); P.Face[LidUp[s]] = FMath::Clamp(P.Face[LidUp[s]] + (FMath::Max(-PdNow, 0.f) - FMath::Max(-PdClip, 0.f) * F.FaceClip) / 26.f, 0.f, 1.2f);
		P.Face[Blink[s]] = FMath::Clamp(P.Face[Blink[s]], 0.f, 1.f); const float K = FMath::Clamp(P.Face[Blink[s]] + .46f * P.Face[LidDown[s]], 0.f, 1.f); P.Face[BlinkMid[s]] = 4.f * K * (1.f - K);
	}
	for (float& V : P.Face) V = FMath::Clamp(V, 0.f, 1.25f);
	if (F.FaceClip < 1.f) for (int32 i = Jaw; i <= Tongue3; ++i) { FTransform& L = P.L[B[i]]; L.SetRotation(FQuat::Slerp(RefL[B[i]].GetRotation(), L.GetRotation(), F.FaceClip)); L.SetLocation(FMath::Lerp(RefL[B[i]].GetLocation(), L.GetLocation(), F.FaceClip)); }
	if (F.JawAdd != 0.f || F.TongueUp != 0.f || F.TongueOut != 0.f || F.TongueBack != 0.f)
	{
		ToCS(P, CS); auto Turn = [&](int32 Bn, float Deg, const FVector& Move) { const FQuat Pr = CS[Parent[Bn]].GetRotation() * RefCS[Parent[Bn]].GetRotation().Inverse(); FTransform T = P.L[Bn] * CS[Parent[Bn]]; T.SetRotation((FQuat(Pr.RotateVector(FVector::XAxisVector), FMath::DegreesToRadians(Deg)) * T.GetRotation()).GetNormalized()); T.AddToTranslation(Pr.RotateVector(Move)); SetCS(P, CS, Bn, T); };
		Turn(B[Jaw], -F.JawAdd * JawMax, FVector::ZeroVector); const FVector Out = (RefCS[B[Tongue2]].GetLocation() - RefCS[B[Tongue1]].GetLocation()).GetSafeNormal();
		Turn(B[Tongue1], TongueUpDeg[0] * F.TongueUp + 16.f * F.TongueBack, Out * (TongueOutCm * F.TongueOut - TongueBackCm * F.TongueBack)); Turn(B[Tongue2], TongueUpDeg[1] * F.TongueUp - 20.f * F.TongueBack, FVector::ZeroVector); Turn(B[Tongue3], TongueUpDeg[2] * F.TongueUp, FVector::ZeroVector);
	}
	// ---- 11. secondary motion
	ToCS(P, CS);
	if (F.bResetSim) { Hair.bValid = Strap.bValid = false; }
	if (F.bSecondary)
	{	// the clips carry a baked version of this motion for tools without a simulation; the live chains start from the modelled rest shape instead
		for (const FOpChain* Q : { &Hair, &Strap }) if (Q->IsReady()) for (int32 i = 0; i < 3; ++i) { P.L[Q->Bone[i]] = RefL[Q->Bone[i]]; CS[Q->Bone[i]] = P.L[Q->Bone[i]] * CS[Parent[Q->Bone[i]]]; }
		const float FloorZ = F.Foot[0].bHit ? FMath::Min(F.Foot[0].HeelZ, F.Foot[1].HeelZ) - float(F.Comp.GetLocation().Z) : -1000.f; const FVector Skull = CS[B[Head]].TransformPosition(RefCS[B[Head]].InverseTransformPosition(FVector(0, 1.5, 168.5))), Hip = CS[B[Pelvis]].GetLocation();
		auto Down = [&](int32 Bn) { return (CS[Bn].GetRotation() * RefCS[Bn].GetRotation().Inverse()).RotateVector(FVector(0, 0, -1)); }; Hair.Step(CS, F.Comp, Dt, Down(B[Head]), Skull, 9.2f, FloorZ); Strap.Step(CS, F.Comp, Dt, Down(B[Pelvis]), Hip, 16.f, FloorZ);
		for (const FOpChain* Q : { &Hair, &Strap }) if (Q->IsReady()) for (int32 i = 0; i < 3; ++i) P.L[Q->Bone[i]] = CS[Q->Bone[i]].GetRelativeTransform(CS[Parent[Q->Bone[i]]]);
	}
	if (F.BeaconScale < 1.f) P.L[B[Beacon]].SetScale3D(FVector(FMath::Max(F.BeaconScale, .001f))); if (F.CellScale < 1.f) P.L[B[Cell]].SetScale3D(FVector(FMath::Max(F.CellScale, .001f)));

	// ---- 12. read-back
	ToCS(P, CS); float Mx = 0.f; if (Final.IsValid() && Dt > 0.f) for (int32 i = 0; i < N; ++i) { const float A = float(FMath::RadiansToDegrees(P.L[i].GetRotation().AngularDistance(Final.L[i].GetRotation()))); if (A > Mx) { Mx = A; D.StepBone = BoneNames[i]; } } D.MaxBoneStep = Mx; D.PelvisOffset = PelvisOff.X;
	for (int32 s = 0; s < 2; ++s)
	{
		const FTransform W = CS[B[FootL + s]] * F.Comp; D.FootWorld[s] = W.GetLocation(); D.HeelWorld[s] = W.TransformPosition(HeelLocal[s]); D.BallWorld[s] = W.TransformPosition(SoleBallLocal[s]); D.ToeWorld[s] = (CS[B[BallL + s]] * F.Comp).TransformPosition(ToeLocal[s]); const bool bNow = !F.bRaw && Lock[s].bOn; const int32 Kd = bNow ? Lock[s].Kind : -1;
		D.Slip[s] = Kd >= 0 && LastKind[s] == Kd && Dt > 0.f ? float((FVector2D(Kd ? D.BallWorld[s] : D.HeelWorld[s]) - FVector2D(Kd ? LastBall[s] : LastHeel[s])).Size()) : 0.f; if (Dt > 0.f) { LastKind[s] = Kd; LastHeel[s] = D.HeelWorld[s]; LastBall[s] = D.BallWorld[s]; } D.bPlanted[s] = bNow; const FOpFootGround& G = F.Foot[s]; D.FootClear[s] = G.bHit ? float(FMath::Min(D.HeelWorld[s].Z - G.HeelZ, D.BallWorld[s].Z - G.BallZ)) : 0.f;
	}
	D.bNaN = false; for (const FTransform& T : P.L) if (T.ContainsNaN()) D.bNaN = true;
	if (D.bNaN) { P = Final.IsValid() ? Final : P; }
	for (int32 k = 0; k < P.Face.Num() && k < 48; ++k) D.Shapes[k] = P.Face[k];
	Final = P; if (F.bRaw) { Before = Last; Last = P; GoalLast[0] = CS[B[FootL]]; GoalLast[1] = CS[B[FootR]]; LastDt = Dt; }
	Write(Output, P); return true;
}

void FOperativeProxy::Write(FPoseContext& Output, const FOpPose& P)
{
	Output.ResetToRefPose(); for (int32 i = 0; i < P.L.Num(); ++i) Output.Pose[FCompactPoseBoneIndex(i)] = P.L[i]; Output.Pose.NormalizeRotations();
	for (int32 k = 0; k < Shapes.Num(); ++k) { Output.Curve.Set(Shapes[k], P.Face[k]); Output.Curve.SetFlags(Shapes[k], UE::Anim::ECurveElementFlags::MorphTarget); }
}
