#include "OperativeAnimInstance.h"
#include "Animation/AnimNodeBase.h"
#include "Animation/AnimSequence.h"
#include "AnimationRuntime.h"
#include "BonePose.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"

namespace
{
	const TArray<FName>& GetUpperBodyBoneNames()
	{
		static const TArray<FName> UpperBones = {
			FName("spine_01"), FName("spine_02"), FName("spine_03"),
			FName("neck_01"), FName("neck_02"), FName("head"),
			FName("eye_l"), FName("eye_r"), FName("jaw"), FName("tongue_01"), FName("tongue_02"),
			FName("sec_hair_01"), FName("sec_hair_02"), FName("sec_hair_03"),
			FName("sec_cable_01"), FName("sec_cable_02"), FName("sec_cable_03"), FName("sec_cable_04"),
			FName("clavicle_l"), FName("upperarm_l"), FName("upperarm_twist_l"), FName("lowerarm_l"), FName("lowerarm_twist_l"), FName("hand_l"),
			FName("thumb_01_l"), FName("thumb_02_l"), FName("thumb_03_l"),
			FName("index_01_l"), FName("index_02_l"), FName("index_03_l"),
			FName("middle_01_l"), FName("middle_02_l"), FName("middle_03_l"),
			FName("ring_01_l"), FName("ring_02_l"), FName("ring_03_l"),
			FName("pinky_01_l"), FName("pinky_02_l"), FName("pinky_03_l"),
			FName("clavicle_r"), FName("upperarm_r"), FName("upperarm_twist_r"), FName("lowerarm_r"), FName("lowerarm_twist_r"), FName("hand_r"),
			FName("thumb_01_r"), FName("thumb_02_r"), FName("thumb_03_r"),
			FName("index_01_r"), FName("index_02_r"), FName("index_03_r"),
			FName("middle_01_r"), FName("middle_02_r"), FName("middle_03_r"),
			FName("ring_01_r"), FName("ring_02_r"), FName("ring_03_r"),
			FName("pinky_01_r"), FName("pinky_02_r"), FName("pinky_03_r"),
			FName("prop_blade_r"), FName("prop_power_cell")
		};
		return UpperBones;
	}

	const TArray<FName>& GetAll96ClipNamesList()
	{
		static const TArray<FName> Ids = {
			FName("idle_relaxed"), FName("idle_combat"), FName("idle_wounded"),
			FName("walk_f"), FName("walk_fl"), FName("walk_l"), FName("walk_bl"),
			FName("walk_b"), FName("walk_br"), FName("walk_r"), FName("walk_fr"),
			FName("run_f"), FName("run_fl"), FName("run_l"), FName("run_bl"),
			FName("run_b"), FName("run_br"), FName("run_r"), FName("run_fr"),
			FName("sprint_f"),
			FName("start_f"), FName("stop_f"), FName("turn_l90"), FName("turn_r90"), FName("pivot_l180"), FName("pivot_r180"),
			FName("jump_start"), FName("jump_air"), FName("jump_land"), FName("fall"), FName("land_heavy"),
			FName("dash_f"), FName("dash_b"), FName("dash_l"), FName("dash_r"),
			FName("blink_out"), FName("blink_in"),
			FName("melee_1"), FName("melee_2"), FName("melee_3"),
			FName("ranged_fire"), FName("ranged_burst"), FName("reload"),
			FName("cast_directional"), FName("cast_ground"), FName("cast_self"),
			FName("channel_start"), FName("channel_loop"), FName("channel_end"), FName("channel_interrupt"),
			FName("charge_start"), FName("charge_hold"), FName("charge_release"), FName("charge_cancel"),
			FName("deploy"),
			FName("uplink_start"), FName("uplink_loop"), FName("uplink_end"), FName("uplink_cancel"),
			FName("hit_f"), FName("hit_b"), FName("hit_l"), FName("hit_r"),
			FName("stun_start"), FName("stun_loop"), FName("stun_end"),
			FName("knockback"), FName("knockup_start"), FName("knockup_air"),
			FName("knockdown_front"), FName("knockdown_back"),
			FName("prone_front"), FName("prone_back"),
			FName("getup_front"), FName("getup_back"),
			FName("sleep_start"), FName("sleep_loop"), FName("sleep_end"),
			FName("death_front"), FName("death_back"), FName("dead_front"), FName("dead_back"), FName("respawn"),
			FName("greet"), FName("victory"), FName("defeat"), FName("dialogue"),
			FName("aim_down_left"), FName("aim_down_center"), FName("aim_down_right"),
			FName("aim_level_left"), FName("aim_level_center"), FName("aim_level_right"),
			FName("aim_up_left"), FName("aim_up_center"), FName("aim_up_right")
		};
		return Ids;
	}

	const TMap<FName, TMap<FName, float>>& GetFacialPresets()
	{
		static TMap<FName, TMap<FName, float>> Presets;
		if (Presets.Num() == 0)
		{
			Presets.Add(FName("neutral"), {});
			Presets.Add(FName("joy_confidence"), {
				{FName("mouth_smile_l"), 0.78f}, {FName("mouth_smile_r"), 0.72f},
				{FName("cheek_raise_l"), 0.62f}, {FName("cheek_raise_r"), 0.62f},
				{FName("eye_squint_l"), 0.24f}, {FName("eye_squint_r"), 0.24f},
				{FName("brow_up_outer_l"), 0.35f}, {FName("brow_up_outer_r"), 0.28f},
				{FName("jaw_open"), 0.08f}
			});
			Presets.Add(FName("anger"), {
				{FName("brow_down_l"), 0.92f}, {FName("brow_down_r"), 0.92f},
				{FName("eye_squint_l"), 0.52f}, {FName("eye_squint_r"), 0.52f},
				{FName("nose_sneer_l"), 0.65f}, {FName("nose_sneer_r"), 0.65f},
				{FName("mouth_frown_l"), 0.58f}, {FName("mouth_frown_r"), 0.58f},
				{FName("mouth_press_l"), 0.55f}, {FName("mouth_press_r"), 0.55f}
			});
			Presets.Add(FName("concern_sadness"), {
				{FName("brow_up_inner_l"), 0.85f}, {FName("brow_up_inner_r"), 0.85f},
				{FName("brow_down_l"), 0.20f}, {FName("brow_down_r"), 0.20f},
				{FName("eye_blink_l"), 0.18f}, {FName("eye_blink_r"), 0.18f},
				{FName("mouth_frown_l"), 0.68f}, {FName("mouth_frown_r"), 0.68f},
				{FName("mouth_pucker"), 0.22f}
			});
			Presets.Add(FName("surprise"), {
				{FName("brow_up_inner_l"), 0.95f}, {FName("brow_up_inner_r"), 0.95f},
				{FName("brow_up_outer_l"), 0.92f}, {FName("brow_up_outer_r"), 0.92f},
				{FName("eye_wide_l"), 0.88f}, {FName("eye_wide_r"), 0.88f},
				{FName("jaw_open"), 0.52f}, {FName("mouth_funnel"), 0.42f}
			});
			Presets.Add(FName("pain"), {
				{FName("eye_squint_l"), 0.88f}, {FName("eye_squint_r"), 0.72f},
				{FName("eye_blink_l"), 0.45f}, {FName("eye_blink_r"), 0.25f},
				{FName("brow_down_l"), 0.72f}, {FName("brow_down_r"), 0.55f},
				{FName("brow_up_inner_l"), 0.58f}, {FName("brow_up_inner_r"), 0.58f},
				{FName("nose_sneer_l"), 0.75f}, {FName("nose_sneer_r"), 0.60f},
				{FName("mouth_stretch_l"), 0.78f}, {FName("mouth_stretch_r"), 0.65f},
				{FName("jaw_open"), 0.26f}
			});
			Presets.Add(FName("focus"), {
				{FName("brow_down_l"), 0.48f}, {FName("brow_down_r"), 0.48f},
				{FName("eye_squint_l"), 0.36f}, {FName("eye_squint_r"), 0.36f},
				{FName("mouth_press_l"), 0.42f}, {FName("mouth_press_r"), 0.42f},
				{FName("mouth_close"), 0.25f}
			});
		}
		return Presets;
	}

	// Clean analytical 2-bone IK solver in Component Space for slope & step adaptation
	void SolveLegTwoBoneIK(
		FCSPose<FCompactPose>& CSPose,
		const FCompactPoseBoneIndex& UpperIdx,
		const FCompactPoseBoneIndex& LowerIdx,
		const FCompactPoseBoneIndex& FootIdx,
		float ZOffsetCm,
		const FRotator& FootSlopeRot)
	{
		if (UpperIdx == INDEX_NONE || LowerIdx == INDEX_NONE || FootIdx == INDEX_NONE)
		{
			return;
		}
		FTransform UpperTM = CSPose.GetComponentSpaceTransform(UpperIdx);
		FTransform LowerTM = CSPose.GetComponentSpaceTransform(LowerIdx);
		FTransform FootTM = CSPose.GetComponentSpaceTransform(FootIdx);

		const FVector A = UpperTM.GetLocation();
		const FVector B = LowerTM.GetLocation();
		const FVector C = FootTM.GetLocation();
		const FVector Target = C + FVector(0.0f, 0.0f, ZOffsetCm);

		const float Len1 = FVector::Dist(A, B);
		const float Len2 = FVector::Dist(B, C);
		const float MaxReach = FMath::Max(1.0f, (Len1 + Len2) * 0.995f);
		const float MinReach = FMath::Abs(Len1 - Len2) + 1.0f;

		FVector AT = Target - A;
		const float Dist = FMath::Clamp(AT.Size(), MinReach, MaxReach);
		const FVector Dir = AT.GetSafeNormal();

		// Law of cosines for exact knee hinge bend in the original knee plane
		const float CosAngleA = FMath::Clamp((Len1 * Len1 + Dist * Dist - Len2 * Len2) / FMath::Max(0.001f, 2.0f * Len1 * Dist), -1.0f, 1.0f);
		const float AngleA = FMath::Acos(CosAngleA);

		// Preserve natural forward knee pole plane
		FVector KneeHint = (B - A) - Dir * FVector::DotProduct(B - A, Dir);
		if (KneeHint.SizeSquared() < 1e-4f)
		{
			KneeHint = FVector(0.0f, 1.0f, 0.0f); // Mesh local +Y is front!
		}
		KneeHint.Normalize();

		const FVector NewB = A + (Dir * FMath::Cos(AngleA) + KneeHint * FMath::Sin(AngleA)) * Len1;
		const FVector NewC = A + Dir * Dist;

		// Rotate upper bone to point from A -> NewB
		const FQuat DeltaUpper = FQuat::FindBetweenNormals((B - A).GetSafeNormal(), (NewB - A).GetSafeNormal());
		UpperTM.SetRotation((DeltaUpper * UpperTM.GetRotation()).GetNormalized());
		CSPose.SetComponentSpaceTransform(UpperIdx, UpperTM);

		// Rotate lower bone to point from NewB -> NewC
		const FVector OldLowerDir = (DeltaUpper.RotateVector(C - B)).GetSafeNormal();
		const FVector NewLowerDir = (NewC - NewB).GetSafeNormal();
		const FQuat DeltaLower = FQuat::FindBetweenNormals(OldLowerDir, NewLowerDir);
		LowerTM.SetLocation(NewB);
		LowerTM.SetRotation((DeltaLower * DeltaUpper * LowerTM.GetRotation()).GetNormalized());
		CSPose.SetComponentSpaceTransform(LowerIdx, LowerTM);

		// Position foot at NewC and gently align sole to ground normal (clamped <= 22 deg to prevent ankle inversion!)
		FootTM.SetLocation(NewC);
		const FRotator ClampedSlope(
			FMath::Clamp(FootSlopeRot.Pitch, -22.0f, 22.0f),
			0.0f,
			FMath::Clamp(FootSlopeRot.Roll, -20.0f, 20.0f));
		FootTM.SetRotation((ClampedSlope.Quaternion() * FootTM.GetRotation()).GetNormalized());
		CSPose.SetComponentSpaceTransform(FootIdx, FootTM);
	}
}

// =============================================================================
// FOperativeAnimProxy (Evaluation Thread)
// =============================================================================

void FOperativeAnimProxy::PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds)
{
	FAnimInstanceProxy::PreUpdate(InAnimInstance, DeltaSeconds);
	UOperativeAnimInstance* Op = Cast<UOperativeAnimInstance>(InAnimInstance);
	if (!Op) return;

	Clips = Op->ClipMap;
	ActiveClip = Op->CurrentClipId;
	ActiveTime = Op->CurrentClipTime;
	bActiveLoop = Op->bCurrentLoop;
	PrevClip = Op->PrevClipId;
	PrevTime = Op->PrevClipTime;
	bPrevLoop = Op->bPrevLoop;
	CrossFadeAlpha = (Op->BlendDuration > 1e-4f) ? FMath::Clamp(Op->BlendElapsed / Op->BlendDuration, 0.0f, 1.0f) : 1.0f;

	bUseLocomotionBlend = (Op->CurrentState == EOperativeAnimState::Locomotion) && !Op->bBrowserMode;
	bWoundedIdle = Op->bWoundedIdle;
	bRelaxedIdle = Op->bRelaxedIdle;
	SpeedCmS = Op->SpeedCmS;
	MoveAngleDeg = Op->MoveAngleDeg;
	LocoPhase = Op->LocoPhase;

	UpperClip = Op->UpperClipId;
	UpperTime = Op->UpperClipTime;
	UpperWeight = Op->UpperWeight;

	const bool bAllowAim = !Op->bBrowserMode && (
		Op->CurrentState == EOperativeAnimState::Locomotion ||
		Op->CurrentState == EOperativeAnimState::ChannelLoop ||
		Op->CurrentState == EOperativeAnimState::ChargeHold);
	bEnableAimOffset = bAllowAim && (Op->AimWeight > 0.01f);
	AimYawDeg = Op->AimYawDeg;
	AimPitchDeg = Op->AimPitchDeg;
	AimWeight = Op->AimWeight;

	AdditiveHitClip = Op->AdditiveClipId;
	AdditiveHitTime = Op->AdditiveTime;
	AdditiveHitWeight = Op->AdditiveWeight;

	const bool bAllowIK = Op->bEnableFootIK && !Op->bBrowserMode && (
		Op->CurrentState == EOperativeAnimState::Locomotion ||
		Op->CurrentState == EOperativeAnimState::ChannelLoop ||
		Op->CurrentState == EOperativeAnimState::ChargeHold ||
		Op->CurrentState == EOperativeAnimState::UplinkLoop);
	bEnableFootIK = bAllowIK;
	PelvisZOffsetCm = Op->PelvisZOffsetCm;
	LeftFootZOffsetCm = Op->LeftFootZOffsetCm;
	RightFootZOffsetCm = Op->RightFootZOffsetCm;
	LeftFootRotOffset = Op->LeftFootRotOffset;
	RightFootRotOffset = Op->RightFootRotOffset;

	CableSpringDeg = Op->CableAngleDeg;
	HairSpringDeg = Op->HairAngleDeg;

	bFacialOverrideActive = Op->bFacialOverrideActive;
	FacialMorphOverrides = Op->FacialMorphOverrides;
	EyeLookYawDeg = Op->EyeLookYawDeg;
	EyeLookPitchDeg = Op->EyeLookPitchDeg;
	bStasisFrozen = Op->bStasisFrozen;
}

void FOperativeAnimProxy::SampleClip(
	FName ClipId,
	float TimeSec,
	bool bLoop,
	FCompactPose& OutPose,
	FBlendedCurve& OutCurve,
	UE::Anim::FStackAttributeContainer& OutAttr) const
{
	OutPose.ResetToRefPose();
	const TObjectPtr<UAnimSequence>* Found = Clips.Find(ClipId);
	if (!Found || !(*Found))
	{
		return;
	}
	UAnimSequence* Seq = *Found;
	const double PlayLen = FMath::Max(0.0333, (double)Seq->GetPlayLength());
	double SampleTime = (double)TimeSec;
	if (bLoop && PlayLen > 0.034)
	{
		SampleTime = FMath::Fmod(SampleTime, PlayLen);
		if (SampleTime < 0.0) SampleTime += PlayLen;
	}
	else
	{
		SampleTime = FMath::Clamp(SampleTime, 0.0, PlayLen);
	}

	FAnimExtractContext ExtractCtx(SampleTime, false);
	FAnimationPoseData PoseData(OutPose, OutCurve, OutAttr);
	Seq->GetAnimationPose(PoseData, ExtractCtx);
}

void FOperativeAnimProxy::EvaluateLocomotion8Dir(
	FCompactPose& OutPose,
	FBlendedCurve& OutCurve,
	UE::Anim::FStackAttributeContainer& OutAttr) const
{
	// Idle selection
	const FName IdleId = bWoundedIdle ? FName("idle_wounded") : (bRelaxedIdle ? FName("idle_relaxed") : FName("idle_combat"));
	if (SpeedCmS < 5.0f)
	{
		SampleClip(IdleId, ActiveTime, true, OutPose, OutCurve, OutAttr);
		return;
	}

	// 8 directional sectors around [-180, +180]: F=0, FR=+45, R=+90, BR=+135, B=+/-180, BL=-135, L=-90, FL=-45
	static const FName WalkDirs[8] = {
		FName("walk_f"), FName("walk_fr"), FName("walk_r"), FName("walk_br"),
		FName("walk_b"), FName("walk_bl"), FName("walk_l"), FName("walk_fl")
	};
	static const FName RunDirs[8] = {
		FName("run_f"), FName("run_fr"), FName("run_r"), FName("run_br"),
		FName("run_b"), FName("run_bl"), FName("run_l"), FName("run_fl")
	};

	float NormDeg = FMath::Fmod(MoveAngleDeg, 360.0f);
	if (NormDeg < 0.0f) NormDeg += 360.0f;
	const float SectorF = NormDeg / 45.0f;
	const int32 IdxA = FMath::FloorToInt(SectorF) % 8;
	const int32 IdxB = (IdxA + 1) % 8;
	const float DirAlpha = FMath::Frac(SectorF);

	auto SampleDirRing = [&](const FName (&Ring)[8], FCompactPose& POut, FBlendedCurve& COut, UE::Anim::FStackAttributeContainer& AOut)
	{
		const UAnimSequence* SeqA = Clips.FindRef(Ring[IdxA]);
		const UAnimSequence* SeqB = Clips.FindRef(Ring[IdxB]);
		const float LenA = SeqA ? FMath::Max(0.1f, SeqA->GetPlayLength()) : 1.0f;
		const float LenB = SeqB ? FMath::Max(0.1f, SeqB->GetPlayLength()) : 1.0f;

		FCompactPose PoseA; PoseA.SetBoneContainer(&OutPose.GetBoneContainer());
		FBlendedCurve CurveA; CurveA.InitFrom(OutCurve);
		UE::Anim::FStackAttributeContainer AttrA;
		SampleClip(Ring[IdxA], LocoPhase * LenA, true, PoseA, CurveA, AttrA);

		if (DirAlpha < 0.01f)
		{
			POut.CopyBonesFrom(PoseA);
			COut.CopyFrom(CurveA);
			return;
		}

		FCompactPose PoseB; PoseB.SetBoneContainer(&OutPose.GetBoneContainer());
		FBlendedCurve CurveB; CurveB.InitFrom(OutCurve);
		UE::Anim::FStackAttributeContainer AttrB;
		SampleClip(Ring[IdxB], LocoPhase * LenB, true, PoseB, CurveB, AttrB);

		FAnimationPoseData DataA(PoseA, CurveA, AttrA);
		FAnimationPoseData DataB(PoseB, CurveB, AttrB);
		FAnimationPoseData DataOut(POut, COut, AOut);
		FAnimationRuntime::BlendTwoPosesTogether(DataA, DataB, 1.0f - DirAlpha, DataOut);
	};

	// Speed zones: 0..150 Idle->Walk, 150..400 Walk->Run, 400..650 Run->Sprint (forward only!)
	if (SpeedCmS <= 150.0f)
	{
		const float Alpha = FMath::Clamp(SpeedCmS / 150.0f, 0.0f, 1.0f);
		FCompactPose PoseIdle; PoseIdle.SetBoneContainer(&OutPose.GetBoneContainer());
		FBlendedCurve CurveIdle; CurveIdle.InitFrom(OutCurve);
		UE::Anim::FStackAttributeContainer AttrIdle;
		SampleClip(IdleId, ActiveTime, true, PoseIdle, CurveIdle, AttrIdle);

		FCompactPose PoseWalk; PoseWalk.SetBoneContainer(&OutPose.GetBoneContainer());
		FBlendedCurve CurveWalk; CurveWalk.InitFrom(OutCurve);
		UE::Anim::FStackAttributeContainer AttrWalk;
		SampleDirRing(WalkDirs, PoseWalk, CurveWalk, AttrWalk);

		FAnimationPoseData DI(PoseIdle, CurveIdle, AttrIdle);
		FAnimationPoseData DW(PoseWalk, CurveWalk, AttrWalk);
		FAnimationPoseData DO(OutPose, OutCurve, OutAttr);
		FAnimationRuntime::BlendTwoPosesTogether(DI, DW, 1.0f - Alpha, DO);
	}
	else if (SpeedCmS <= 400.0f)
	{
		const float Alpha = FMath::Clamp((SpeedCmS - 150.0f) / 250.0f, 0.0f, 1.0f);
		FCompactPose PoseWalk; PoseWalk.SetBoneContainer(&OutPose.GetBoneContainer());
		FBlendedCurve CurveWalk; CurveWalk.InitFrom(OutCurve);
		UE::Anim::FStackAttributeContainer AttrWalk;
		SampleDirRing(WalkDirs, PoseWalk, CurveWalk, AttrWalk);

		FCompactPose PoseRun; PoseRun.SetBoneContainer(&OutPose.GetBoneContainer());
		FBlendedCurve CurveRun; CurveRun.InitFrom(OutCurve);
		UE::Anim::FStackAttributeContainer AttrRun;
		SampleDirRing(RunDirs, PoseRun, CurveRun, AttrRun);

		FAnimationPoseData DW(PoseWalk, CurveWalk, AttrWalk);
		FAnimationPoseData DR(PoseRun, CurveRun, AttrRun);
		FAnimationPoseData DO(OutPose, OutCurve, OutAttr);
		FAnimationRuntime::BlendTwoPosesTogether(DW, DR, 1.0f - Alpha, DO);
	}
	else
	{
		const float Alpha = FMath::Clamp((SpeedCmS - 400.0f) / 250.0f, 0.0f, 1.0f);
		FCompactPose PoseRun; PoseRun.SetBoneContainer(&OutPose.GetBoneContainer());
		FBlendedCurve CurveRun; CurveRun.InitFrom(OutCurve);
		UE::Anim::FStackAttributeContainer AttrRun;
		SampleDirRing(RunDirs, PoseRun, CurveRun, AttrRun);

		const UAnimSequence* SeqS = Clips.FindRef(FName("sprint_f"));
		const float LenS = SeqS ? FMath::Max(0.1f, SeqS->GetPlayLength()) : 0.6f;
		FCompactPose PoseSprint; PoseSprint.SetBoneContainer(&OutPose.GetBoneContainer());
		FBlendedCurve CurveSprint; CurveSprint.InitFrom(OutCurve);
		UE::Anim::FStackAttributeContainer AttrSprint;
		SampleClip(FName("sprint_f"), LocoPhase * LenS, true, PoseSprint, CurveSprint, AttrSprint);

		FAnimationPoseData DR(PoseRun, CurveRun, AttrRun);
		FAnimationPoseData DS(PoseSprint, CurveSprint, AttrSprint);
		FAnimationPoseData DO(OutPose, OutCurve, OutAttr);
		FAnimationRuntime::BlendTwoPosesTogether(DR, DS, 1.0f - Alpha, DO);
	}
}

void FOperativeAnimProxy::EvaluateAimGrid3x3(
	FCompactPose& OutPose,
	FBlendedCurve& OutCurve,
	UE::Anim::FStackAttributeContainer& OutAttr) const
{
	// 3x3 calibrated grid: Yaw {-60, 0, +60} x Pitch {-35, 0, +35}
	static const FName Grid[3][3] = {
		{ FName("aim_down_left"),  FName("aim_down_center"),  FName("aim_down_right")  },
		{ FName("aim_level_left"), FName("aim_level_center"), FName("aim_level_right") },
		{ FName("aim_up_left"),    FName("aim_up_center"),    FName("aim_up_right")    }
	};

	const float u = FMath::Clamp((AimYawDeg + 60.0f) / 60.0f, 0.0f, 2.0f);
	const float v = FMath::Clamp((AimPitchDeg + 35.0f) / 35.0f, 0.0f, 2.0f);
	const int32 c0 = FMath::Clamp(FMath::FloorToInt(u), 0, 1);
	const int32 c1 = c0 + 1;
	const int32 r0 = FMath::Clamp(FMath::FloorToInt(v), 0, 1);
	const int32 r1 = r0 + 1;
	const float fu = FMath::Clamp(u - (float)c0, 0.0f, 1.0f);
	const float fv = FMath::Clamp(v - (float)r0, 0.0f, 1.0f);

	auto SampleRow = [&](int32 Row, FCompactPose& POut, FBlendedCurve& COut, UE::Anim::FStackAttributeContainer& AOut)
	{
		FCompactPose P0; P0.SetBoneContainer(&OutPose.GetBoneContainer());
		FBlendedCurve C0; C0.InitFrom(OutCurve);
		UE::Anim::FStackAttributeContainer A0;
		SampleClip(Grid[Row][c0], 0.0f, false, P0, C0, A0);

		FCompactPose P1; P1.SetBoneContainer(&OutPose.GetBoneContainer());
		FBlendedCurve C1; C1.InitFrom(OutCurve);
		UE::Anim::FStackAttributeContainer A1;
		SampleClip(Grid[Row][c1], 0.0f, false, P1, C1, A1);

		FAnimationPoseData D0(P0, C0, A0);
		FAnimationPoseData D1(P1, C1, A1);
		FAnimationPoseData DO(POut, COut, AOut);
		FAnimationRuntime::BlendTwoPosesTogether(D0, D1, 1.0f - fu, DO);
	};

	FCompactPose PR0; PR0.SetBoneContainer(&OutPose.GetBoneContainer());
	FBlendedCurve CR0; CR0.InitFrom(OutCurve);
	UE::Anim::FStackAttributeContainer AR0;
	SampleRow(r0, PR0, CR0, AR0);

	FCompactPose PR1; PR1.SetBoneContainer(&OutPose.GetBoneContainer());
	FBlendedCurve CR1; CR1.InitFrom(OutCurve);
	UE::Anim::FStackAttributeContainer AR1;
	SampleRow(r1, PR1, CR1, AR1);

	FAnimationPoseData D0(PR0, CR0, AR0);
	FAnimationPoseData D1(PR1, CR1, AR1);
	FAnimationPoseData DO(OutPose, OutCurve, OutAttr);
	FAnimationRuntime::BlendTwoPosesTogether(D0, D1, 1.0f - fv, DO);
}

void FOperativeAnimProxy::ApplyUpperBodyBlend(
	FCompactPose& BasePose,
	FBlendedCurve& BaseCurve,
	const FCompactPose& UpperPose,
	const FBlendedCurve& UpperCurve,
	float Weight) const
{
	if (Weight <= 0.005f) return;
	const FBoneContainer& BC = BasePose.GetBoneContainer();
	const int32 NumBones = BasePose.GetNumBones();
	TArray<float> PerBoneWeights;
	PerBoneWeights.Init(0.0f, NumBones);

	for (const FName& BN : GetUpperBodyBoneNames())
	{
		const int32 SkelIdx = BC.GetPoseBoneIndexForBoneName(BN);
		if (SkelIdx != INDEX_NONE)
		{
			const FCompactPoseBoneIndex CIdx = BC.MakeCompactPoseIndex(FMeshPoseBoneIndex(SkelIdx));
			if (CIdx != INDEX_NONE)
			{
				const float SpineScale = (BN == FName("spine_01")) ? 0.55f : 1.0f;
				PerBoneWeights[CIdx.GetInt()] = FMath::Clamp(Weight * SpineScale, 0.0f, 1.0f);
			}
		}
	}

	FCompactPose BlendedPose; BlendedPose.SetBoneContainer(&BC);
	FBlendedCurve BlendedCurve; BlendedCurve.InitFrom(BaseCurve);
	UE::Anim::FStackAttributeContainer DummyAttr1, DummyAttr2, DummyAttrOut;

	FCompactPose BaseCopy; BaseCopy.CopyBonesFrom(BasePose);
	FBlendedCurve BaseCurveCopy; BaseCurveCopy.CopyFrom(BaseCurve);
	FCompactPose UpperCopy; UpperCopy.CopyBonesFrom(UpperPose);
	FBlendedCurve UpperCurveCopy; UpperCurveCopy.CopyFrom(UpperCurve);

	FAnimationPoseData D1(BaseCopy, BaseCurveCopy, DummyAttr1);
	FAnimationPoseData D2(UpperCopy, UpperCurveCopy, DummyAttr2);
	FAnimationPoseData DOut(BlendedPose, BlendedCurve, DummyAttrOut);
	FAnimationRuntime::BlendTwoPosesTogetherPerBone(D1, D2, PerBoneWeights, DOut);

	BasePose.CopyBonesFrom(BlendedPose);
	BaseCurve.Combine(BlendedCurve);
}

void FOperativeAnimProxy::ApplyGroundFootIK(FCompactPose& InOutPose) const
{
	if (!bEnableFootIK) return;
	if (FMath::Abs(PelvisZOffsetCm) < 0.05f && FMath::Abs(LeftFootZOffsetCm) < 0.05f && FMath::Abs(RightFootZOffsetCm) < 0.05f)
	{
		return;
	}
	const FBoneContainer& BC = InOutPose.GetBoneContainer();
	auto FindIdx = [&](FName BN) -> FCompactPoseBoneIndex
	{
		const int32 S = BC.GetPoseBoneIndexForBoneName(BN);
		return (S != INDEX_NONE) ? BC.MakeCompactPoseIndex(FMeshPoseBoneIndex(S)) : FCompactPoseBoneIndex(INDEX_NONE);
	};

	FCSPose<FCompactPose> CSPose;
	CSPose.InitPose(InOutPose);

	const FCompactPoseBoneIndex PelvisIdx = FindIdx(FName("pelvis"));
	if (PelvisIdx != INDEX_NONE)
	{
		FTransform PTM = CSPose.GetComponentSpaceTransform(PelvisIdx);
		PTM.AddToTranslation(FVector(0.0f, 0.0f, PelvisZOffsetCm));
		CSPose.SetComponentSpaceTransform(PelvisIdx, PTM);
	}

	SolveLegTwoBoneIK(CSPose, FindIdx(FName("thigh_l")), FindIdx(FName("calf_l")), FindIdx(FName("foot_l")), LeftFootZOffsetCm, LeftFootRotOffset);
	SolveLegTwoBoneIK(CSPose, FindIdx(FName("thigh_r")), FindIdx(FName("calf_r")), FindIdx(FName("foot_r")), RightFootZOffsetCm, RightFootRotOffset);

	FCSPose<FCompactPose>::ConvertComponentPosesToLocalPosesSafe(CSPose, InOutPose);
}

void FOperativeAnimProxy::ApplySecondarySpringsAndEyes(FCompactPose& InOutPose) const
{
	const FBoneContainer& BC = InOutPose.GetBoneContainer();
	auto AddLocalRot = [&](FName BN, const FRotator& R)
	{
		if (R.IsNearlyZero(0.01f)) return;
		const int32 S = BC.GetPoseBoneIndexForBoneName(BN);
		if (S == INDEX_NONE) return;
		const FCompactPoseBoneIndex CIdx = BC.MakeCompactPoseIndex(FMeshPoseBoneIndex(S));
		if (CIdx == INDEX_NONE) return;
		FTransform& TM = InOutPose[CIdx];
		TM.SetRotation((TM.GetRotation() * R.Quaternion()).GetNormalized());
	};

	// Subtle clamped spring follow-through on neural data cable & side hair fringe
	for (int32 i = 1; i <= 4; ++i)
	{
		const float Scale = 0.25f * (float)i;
		AddLocalRot(FName(*FString::Printf(TEXT("sec_cable_0%d"), i)), FRotator(CableSpringDeg.X * Scale, CableSpringDeg.Y * Scale, 0.0f));
	}
	for (int32 i = 1; i <= 3; ++i)
	{
		const float Scale = 0.28f * (float)i;
		AddLocalRot(FName(*FString::Printf(TEXT("sec_hair_0%d"), i)), FRotator(HairSpringDeg.X * Scale, HairSpringDeg.Y * Scale, 0.0f));
	}

	// Independent eye look override from Facial Control Panel
	if (FMath::Abs(EyeLookYawDeg) > 0.1f || FMath::Abs(EyeLookPitchDeg) > 0.1f)
	{
		const FRotator EyeR(FMath::Clamp(EyeLookPitchDeg, -24.0f, 24.0f), FMath::Clamp(EyeLookYawDeg, -30.0f, 30.0f), 0.0f);
		AddLocalRot(FName("eye_l"), EyeR);
		AddLocalRot(FName("eye_r"), EyeR);
	}
}

bool FOperativeAnimProxy::Evaluate(FPoseContext& Output)
{
	const FBoneContainer& BC = Output.Pose.GetBoneContainer();
	Output.Pose.ResetToRefPose();

	// 1) Base full-body evaluation (either 8-Dir Locomotion Blend or Active Action Clip)
	if (bUseLocomotionBlend)
	{
		EvaluateLocomotion8Dir(Output.Pose, Output.Curve, Output.CustomAttributes);
	}
	else
	{
		SampleClip(ActiveClip, ActiveTime, bActiveLoop, Output.Pose, Output.Curve, Output.CustomAttributes);
	}

	// 2) Smooth cross-fade from interrupted/previous clip (NEVER snaps back to frame 0 on interrupt!)
	if (CrossFadeAlpha < 0.995f && PrevClip != NAME_None)
	{
		FCompactPose PrevPose; PrevPose.SetBoneContainer(&BC);
		FBlendedCurve PrevCurve; PrevCurve.InitFrom(Output.Curve);
		UE::Anim::FStackAttributeContainer PrevAttr;
		SampleClip(PrevClip, PrevTime, bPrevLoop, PrevPose, PrevCurve, PrevAttr);

		FCompactPose CurCopy; CurCopy.CopyBonesFrom(Output.Pose);
		FBlendedCurve CurCurveCopy; CurCurveCopy.CopyFrom(Output.Curve);
		UE::Anim::FStackAttributeContainer CurAttrCopy;

		FAnimationPoseData DPrev(PrevPose, PrevCurve, PrevAttr);
		FAnimationPoseData DCur(CurCopy, CurCurveCopy, CurAttrCopy);
		FAnimationPoseData DOut(Output.Pose, Output.Curve, Output.CustomAttributes);
		FAnimationRuntime::BlendTwoPosesTogether(DPrev, DCur, 1.0f - CrossFadeAlpha, DOut);
	}

	// 3) 3x3 Bilinear Upper-Body AimOffset (legs stay 100% grounded!)
	if (bEnableAimOffset && (FMath::Abs(AimYawDeg) > 0.5f || FMath::Abs(AimPitchDeg) > 0.5f))
	{
		FCompactPose AimPose; AimPose.SetBoneContainer(&BC);
		FBlendedCurve AimCurve; AimCurve.InitFrom(Output.Curve);
		UE::Anim::FStackAttributeContainer AimAttr;
		EvaluateAimGrid3x3(AimPose, AimCurve, AimAttr);
		// Blend cleanly only when not fighting a strong upper-body override
		const float EffAimW = AimWeight * FMath::Clamp(1.0f - UpperWeight * 0.4f, 0.25f, 1.0f);
		ApplyUpperBodyBlend(Output.Pose, Output.Curve, AimPose, AimCurve, EffAimW);
	}

	// 4) Moving Upper-Body Action Layer (ranged_fire, ranged_burst, reload, cast_directional, cast_self)
	if (UpperClip != NAME_None && UpperWeight > 0.01f)
	{
		FCompactPose UpperPose; UpperPose.SetBoneContainer(&BC);
		FBlendedCurve UpperCurve; UpperCurve.InitFrom(Output.Curve);
		UE::Anim::FStackAttributeContainer UpperAttr;
		SampleClip(UpperClip, UpperTime, false, UpperPose, UpperCurve, UpperAttr);
		ApplyUpperBodyBlend(Output.Pose, Output.Curve, UpperPose, UpperCurve, UpperWeight);
	}

	// 5) Directional Local-Space Additive Hit Layer (hit_f/b/l/r — zero foot snap!)
	if (AdditiveHitClip != NAME_None && AdditiveHitWeight > 0.01f)
	{
		FCompactPose HitPose; HitPose.SetBoneContainer(&BC);
		FBlendedCurve HitCurve; HitCurve.InitFrom(Output.Curve);
		UE::Anim::FStackAttributeContainer HitAttr;
		SampleClip(AdditiveHitClip, AdditiveHitTime, false, HitPose, HitCurve, HitAttr);

		// Convert sampled hit pose cleanly to Local-Space Additive Delta relative to RefPose!
		FCompactPose RefPose; RefPose.SetBoneContainer(&BC);
		RefPose.ResetToRefPose();
		FAnimationRuntime::ConvertPoseToAdditive(HitPose, RefPose);

		FAnimationPoseData BaseData(Output.Pose, Output.Curve, Output.CustomAttributes);
		FAnimationPoseData AddData(HitPose, HitCurve, HitAttr);
		FAnimationRuntime::AccumulateLocalSpaceAdditivePose(BaseData, AddData, AdditiveHitWeight);
	}

	// 6) Ground Foot IK (adapts to 20 deg ramp & 20 cm steps without skating or ankle inversion!)
	ApplyGroundFootIK(Output.Pose);

	// 7) Secondary spring follow-through & live eye look
	ApplySecondarySpringsAndEyes(Output.Pose);

	// 8) Live Facial Control Panel overrides (expression presets, individual L/R morphs, visemes!)
	if (bFacialOverrideActive)
	{
		for (const auto& Pair : FacialMorphOverrides)
		{
			Output.Curve.Set(Pair.Key, FMath::Clamp(Pair.Value, 0.0f, 1.0f));
		}
	}

	Output.Pose.NormalizeRotations();
	return true;
}

// =============================================================================
// UOperativeAnimInstance (Game Thread State Machine & Event Marker Dispatcher)
// =============================================================================

FAnimInstanceProxy* UOperativeAnimInstance::CreateAnimInstanceProxy()
{
	AnimProxy = new FOperativeAnimProxy(this);
	return AnimProxy;
}

void UOperativeAnimInstance::DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy)
{
	delete InProxy;
	AnimProxy = nullptr;
}

void UOperativeAnimInstance::NativeInitializeAnimation()
{
	Super::NativeInitializeAnimation();
	LoadAll96Animations();
	BuildMarkerTable();
}

void UOperativeAnimInstance::LoadAll96Animations()
{
	AllClipIds = GetAll96ClipNamesList();
	ClipMap.Empty();
	LoopClipMap.Empty();

	int32 LoadedCount = 0;
	for (const FName& Id : AllClipIds)
	{
		const FString Path = FString::Printf(TEXT("/Game/Operative/Animations/%s.%s"), *Id.ToString(), *Id.ToString());
		if (UAnimSequence* Seq = LoadObject<UAnimSequence>(nullptr, *Path))
		{
			ClipMap.Add(Id, Seq);
			++LoadedCount;
		}
		const FString S = Id.ToString();
		const bool bLoop = S.StartsWith(TEXT("idle_")) || S.StartsWith(TEXT("walk_")) || S.StartsWith(TEXT("run_"))
			|| S == TEXT("sprint_f") || S.EndsWith(TEXT("_loop")) || S.EndsWith(TEXT("_air"))
			|| S == TEXT("fall") || S == TEXT("charge_hold") || S.StartsWith(TEXT("prone_"))
			|| S.StartsWith(TEXT("dead_")) || S.StartsWith(TEXT("aim_"));
		LoopClipMap.Add(Id, bLoop);
	}
	UE_LOG(LogTemp, Log, TEXT("MorphRig UOperativeAnimInstance loaded %d / %d AnimSequences"), LoadedCount, AllClipIds.Num());
}

void UOperativeAnimInstance::BuildMarkerTable()
{
	MarkerMap.Empty();
	auto AddM = [&](const TCHAR* Clip, int32 Frame, const TCHAR* Name)
	{
		MarkerMap.FindOrAdd(FName(Clip)).Add({ (float)Frame / 30.0f, FName(Name) });
	};

	// Footsteps on all 17 directional locomotion loops
	for (const FName& Id : AllClipIds)
	{
		const FString S = Id.ToString();
		if (S.StartsWith(TEXT("walk_"))) { AddM(*S, 2, TEXT("foot_r")); AddM(*S, 18, TEXT("foot_l")); }
		else if (S.StartsWith(TEXT("run_"))) { AddM(*S, 2, TEXT("foot_r")); AddM(*S, 14, TEXT("foot_l")); }
	}
	AddM(TEXT("sprint_f"), 1, TEXT("foot_r")); AddM(TEXT("sprint_f"), 10, TEXT("foot_l"));
	AddM(TEXT("start_f"), 6, TEXT("foot_r")); AddM(TEXT("start_f"), 15, TEXT("foot_l"));
	AddM(TEXT("stop_f"), 6, TEXT("foot_r")); AddM(TEXT("stop_f"), 14, TEXT("foot_l"));
	AddM(TEXT("jump_start"), 7, TEXT("jump_takeoff"));
	AddM(TEXT("jump_land"), 2, TEXT("land_soft"));
	AddM(TEXT("land_heavy"), 4, TEXT("land_heavy_impact")); AddM(TEXT("land_heavy"), 20, TEXT("recovery"));
	for (const TCHAR* D : { TEXT("dash_f"), TEXT("dash_b"), TEXT("dash_l"), TEXT("dash_r") })
	{
		AddM(D, 1, TEXT("dash_start")); AddM(D, 13, TEXT("dash_end"));
	}
	AddM(TEXT("blink_out"), 9, TEXT("blink_teleport"));
	AddM(TEXT("blink_in"), 2, TEXT("blink_arrive"));

	// Melee contact windows & recovery
	AddM(TEXT("melee_1"), 4, TEXT("blade_extend")); AddM(TEXT("melee_1"), 8, TEXT("melee_hit_start")); AddM(TEXT("melee_1"), 14, TEXT("melee_hit_end")); AddM(TEXT("melee_1"), 18, TEXT("recovery"));
	AddM(TEXT("melee_2"), 9, TEXT("melee_hit_start")); AddM(TEXT("melee_2"), 15, TEXT("melee_hit_end")); AddM(TEXT("melee_2"), 20, TEXT("recovery"));
	AddM(TEXT("melee_3"), 11, TEXT("melee_hit_start")); AddM(TEXT("melee_3"), 18, TEXT("melee_hit_end")); AddM(TEXT("melee_3"), 24, TEXT("recovery"));

	// Ranged muzzle fires (including 3 distinct burst markers!) & Reload cell handoffs
	AddM(TEXT("ranged_fire"), 3, TEXT("muzzle_fire")); AddM(TEXT("ranged_fire"), 9, TEXT("recovery"));
	AddM(TEXT("ranged_burst"), 3, TEXT("muzzle_fire_1")); AddM(TEXT("ranged_burst"), 8, TEXT("muzzle_fire_2")); AddM(TEXT("ranged_burst"), 13, TEXT("muzzle_fire_3")); AddM(TEXT("ranged_burst"), 18, TEXT("recovery"));
	AddM(TEXT("reload"), 12, TEXT("reload_grab_cell")); AddM(TEXT("reload"), 18, TEXT("reload_eject_cell")); AddM(TEXT("reload"), 34, TEXT("reload_insert_cell")); AddM(TEXT("reload"), 44, TEXT("reload_lock"));

	// Casts, Channels, Charges, Deploy, Uplink
	AddM(TEXT("cast_directional"), 10, TEXT("cast_release"));
	AddM(TEXT("cast_ground"), 14, TEXT("cast_release"));
	AddM(TEXT("cast_self"), 11, TEXT("cast_release"));
	AddM(TEXT("channel_start"), 12, TEXT("channel_begin"));
	AddM(TEXT("channel_end"), 5, TEXT("channel_complete"));
	AddM(TEXT("channel_interrupt"), 2, TEXT("channel_interrupted"));
	AddM(TEXT("charge_start"), 14, TEXT("charge_ready"));
	AddM(TEXT("charge_release"), 6, TEXT("charge_fire"));
	AddM(TEXT("charge_cancel"), 4, TEXT("charge_dissipate"));
	AddM(TEXT("deploy"), 8, TEXT("deploy_grab_beacon")); AddM(TEXT("deploy"), 22, TEXT("deploy_place_release"));
	AddM(TEXT("uplink_start"), 16, TEXT("uplink_engaged"));
	AddM(TEXT("uplink_end"), 8, TEXT("uplink_complete"));
	AddM(TEXT("uplink_cancel"), 3, TEXT("uplink_aborted"));

	// Disables, Death, Respawn, Dialogue beats
	AddM(TEXT("stun_start"), 3, TEXT("stun_enter"));
	AddM(TEXT("stun_end"), 15, TEXT("stun_recover"));
	AddM(TEXT("knockdown_front"), 16, TEXT("body_ground_impact"));
	AddM(TEXT("knockdown_back"), 16, TEXT("body_ground_impact"));
	AddM(TEXT("getup_front"), 12, TEXT("hand_plant"));
	AddM(TEXT("getup_back"), 14, TEXT("hand_plant"));
	AddM(TEXT("death_front"), 26, TEXT("death_impact"));
	AddM(TEXT("death_back"), 24, TEXT("death_impact"));
	AddM(TEXT("respawn"), 6, TEXT("respawn_materialize")); AddM(TEXT("respawn"), 46, TEXT("respawn_ready"));
	AddM(TEXT("dialogue"), 11, TEXT("dialogue_phrase_1"));
	AddM(TEXT("dialogue"), 127, TEXT("dialogue_spike_surprise"));
	AddM(TEXT("dialogue"), 199, TEXT("dialogue_reroute"));
	AddM(TEXT("dialogue"), 281, TEXT("dialogue_stabilized_joy"));
	AddM(TEXT("dialogue"), 382, TEXT("dialogue_push_forward"));
}

int32 UOperativeAnimInstance::GetStatePriority(EOperativeAnimState State)
{
	switch (State)
	{
	case EOperativeAnimState::BrowserPreview: return 99;
	case EOperativeAnimState::DeathFront:
	case EOperativeAnimState::DeathBack:
	case EOperativeAnimState::DeadFront:
	case EOperativeAnimState::DeadBack:
	case EOperativeAnimState::Respawn: return 5;
	case EOperativeAnimState::StunStart:
	case EOperativeAnimState::StunLoop:
	case EOperativeAnimState::StunEnd:
	case EOperativeAnimState::SleepStart:
	case EOperativeAnimState::SleepLoop:
	case EOperativeAnimState::SleepEnd:
	case EOperativeAnimState::Knockback:
	case EOperativeAnimState::KnockupStart:
	case EOperativeAnimState::KnockupAir:
	case EOperativeAnimState::KnockdownFront:
	case EOperativeAnimState::KnockdownBack:
	case EOperativeAnimState::ProneFront:
	case EOperativeAnimState::ProneBack:
	case EOperativeAnimState::GetupFront:
	case EOperativeAnimState::GetupBack: return 4;
	case EOperativeAnimState::Dash:
	case EOperativeAnimState::BlinkOut:
	case EOperativeAnimState::BlinkIn: return 3;
	case EOperativeAnimState::Locomotion: return 0;
	case EOperativeAnimState::Social:
	case EOperativeAnimState::Dialogue: return 1;
	default: return 2;
	}
}

FString UOperativeAnimInstance::GetStateName() const
{
	if (bStasisFrozen) return TEXT("STASIS (Held)");
	const UEnum* EnumPtr = StaticEnum<EOperativeAnimState>();
	return EnumPtr ? EnumPtr->GetNameStringByValue((int64)CurrentState) : TEXT("Unknown");
}

float UOperativeAnimInstance::GetCurrentClipDuration() const
{
	if (const TObjectPtr<UAnimSequence>* Found = ClipMap.Find(CurrentClipId))
	{
		if (*Found) return (*Found)->GetPlayLength();
	}
	return 1.0f;
}

bool UOperativeAnimInstance::TriggerFullBodyState(EOperativeAnimState NewState, FName ClipId, bool bLoop, float BlendSec, int32 OverridePriority)
{
	if (bBrowserMode && NewState != EOperativeAnimState::BrowserPreview)
	{
		bBrowserMode = false;
	}
	// Terminal death occurs ONCE and cannot be overridden except by Respawn!
	const bool bIsDead = (CurrentState == EOperativeAnimState::DeathFront || CurrentState == EOperativeAnimState::DeathBack ||
		CurrentState == EOperativeAnimState::DeadFront || CurrentState == EOperativeAnimState::DeadBack);
	if (bIsDead && NewState != EOperativeAnimState::Respawn && NewState != EOperativeAnimState::BrowserPreview &&
		NewState != EOperativeAnimState::DeadFront && NewState != EOperativeAnimState::DeadBack)
	{
		return false;
	}

	const int32 CurPrio = GetStatePriority(CurrentState);
	const int32 NewPrio = (OverridePriority >= 0) ? OverridePriority : GetStatePriority(NewState);
	if (NewPrio < CurPrio && NewState != EOperativeAnimState::Locomotion)
	{
		return false;
	}

	// Capture exact live pose time into PrevClip so interruptions cross-fade smoothly from current pose!
	PrevClipId = CurrentClipId;
	PrevClipTime = CurrentClipTime;
	bPrevLoop = bCurrentLoop;
	BlendDuration = FMath::Max(0.04f, BlendSec);
	BlendElapsed = 0.0f;

	CurrentState = NewState;
	CurrentClipId = ClipId;
	CurrentClipTime = 0.0f;
	bCurrentLoop = bLoop;
	ActiveInstanceId = ++PlayInstanceCounter;
	FiredMarkersThisLoop.Empty();
	PendingRootMotionCm = FVector::ZeroVector;
	return true;
}

void UOperativeAnimInstance::TriggerUpperBodyAction(FName ClipId)
{
	// Never overlay upper-body actions when dead or hard-disabled
	if (GetStatePriority(CurrentState) >= 4) return;
	UpperClipId = ClipId;
	UpperClipTime = 0.0f;
	UpperWeight = 1.0f;
	UpperInstanceId = ++PlayInstanceCounter;
	FiredUpperMarkers.Empty();
}

void UOperativeAnimInstance::TriggerAdditiveHit(FName HitClipId)
{
	if (GetStatePriority(CurrentState) >= 5) return;
	AdditiveClipId = HitClipId;
	AdditiveTime = 0.0f;
	AdditiveWeight = 1.0f;
	EmitMarker(HitClipId, FName("hit_triggered"), 0.0f);
}

void UOperativeAnimInstance::PlayBrowserClip(FName ClipId, bool bLoop)
{
	bBrowserMode = true;
	TriggerFullBodyState(EOperativeAnimState::BrowserPreview, ClipId, bLoop, 0.12f, 99);
}

void UOperativeAnimInstance::StopBrowserPreview()
{
	bBrowserMode = false;
	TriggerFullBodyState(EOperativeAnimState::Locomotion, bWoundedIdle ? FName("idle_wounded") : FName("idle_combat"), true, 0.16f, 99);
}

void UOperativeAnimInstance::InterruptCurrentAction()
{
	if (CurrentState == EOperativeAnimState::ChannelStart || CurrentState == EOperativeAnimState::ChannelLoop)
	{
		TriggerFullBodyState(EOperativeAnimState::ChannelInterrupt, FName("channel_interrupt"), false, 0.10f, 3);
	}
	else if (CurrentState == EOperativeAnimState::ChargeStart || CurrentState == EOperativeAnimState::ChargeHold)
	{
		TriggerFullBodyState(EOperativeAnimState::ChargeCancel, FName("charge_cancel"), false, 0.10f, 3);
	}
	else if (CurrentState == EOperativeAnimState::UplinkStart || CurrentState == EOperativeAnimState::UplinkLoop)
	{
		TriggerFullBodyState(EOperativeAnimState::UplinkCancel, FName("uplink_cancel"), false, 0.10f, 3);
	}
	else if (GetStatePriority(CurrentState) <= 2 && CurrentState != EOperativeAnimState::Locomotion)
	{
		TriggerFullBodyState(EOperativeAnimState::Locomotion, FName("idle_combat"), true, 0.14f, 3);
	}
}

void UOperativeAnimInstance::TriggerDeath(bool bFront)
{
	// Death overrides ANY ongoing nonterminal action/cast/jump, and triggers ONCE!
	if (CurrentState == EOperativeAnimState::DeathFront || CurrentState == EOperativeAnimState::DeathBack ||
		CurrentState == EOperativeAnimState::DeadFront || CurrentState == EOperativeAnimState::DeadBack)
	{
		return;
	}
	UpperClipId = NAME_None;
	UpperWeight = 0.0f;
	TriggerFullBodyState(
		bFront ? EOperativeAnimState::DeathFront : EOperativeAnimState::DeathBack,
		bFront ? FName("death_front") : FName("death_back"),
		false, 0.12f, 5);
}

void UOperativeAnimInstance::TriggerRespawn()
{
	UpperClipId = NAME_None;
	UpperWeight = 0.0f;
	bStasisFrozen = false;
	TriggerFullBodyState(EOperativeAnimState::Respawn, FName("respawn"), false, 0.10f, 5);
}

void UOperativeAnimInstance::ResetToIdle()
{
	bBrowserMode = false;
	bStasisFrozen = false;
	bWoundedIdle = false;
	bRelaxedIdle = false;
	UpperClipId = NAME_None;
	UpperWeight = 0.0f;
	AdditiveClipId = NAME_None;
	AdditiveWeight = 0.0f;
	ClearFacialOverrides();
	CurrentState = EOperativeAnimState::Locomotion;
	CurrentClipId = FName("idle_combat");
	CurrentClipTime = 0.0f;
	bCurrentLoop = true;
	PrevClipId = NAME_None;
	BlendElapsed = BlendDuration;
	FiredMarkersThisLoop.Empty();
}

void UOperativeAnimInstance::SetLocomotionInput(float InSpeedCmS, float InMoveAngleDeg, bool bInInAir, float InFallTime)
{
	SpeedCmS = InSpeedCmS;
	MoveAngleDeg = InMoveAngleDeg;
	const bool bWasInAir = bInAir;
	bInAir = bInInAir;

	if (bBrowserMode || bStasisFrozen) return;

	if (bInAir)
	{
		AirTime = InFallTime;
		if (CurrentState == EOperativeAnimState::Locomotion)
		{
			TriggerFullBodyState(EOperativeAnimState::Fall, FName("fall"), true, 0.15f);
		}
		else if (CurrentState == EOperativeAnimState::JumpAir && AirTime > 0.70f)
		{
			TriggerFullBodyState(EOperativeAnimState::Fall, FName("fall"), true, 0.18f);
		}
	}
	else if (bWasInAir && (CurrentState == EOperativeAnimState::JumpStart || CurrentState == EOperativeAnimState::JumpAir || CurrentState == EOperativeAnimState::Fall))
	{
		if (AirTime > 0.75f || CurrentState == EOperativeAnimState::Fall)
		{
			TriggerFullBodyState(EOperativeAnimState::LandHeavy, FName("land_heavy"), false, 0.08f, 2);
		}
		else
		{
			TriggerFullBodyState(EOperativeAnimState::JumpLand, FName("jump_land"), false, 0.08f, 2);
		}
		AirTime = 0.0f;
	}
}

void UOperativeAnimInstance::SetAimAngles(float InYawDeg, float InPitchDeg, float InWeight)
{
	AimYawDeg = FMath::Clamp(InYawDeg, -60.0f, 60.0f);
	AimPitchDeg = FMath::Clamp(InPitchDeg, -35.0f, 35.0f);
	AimWeight = FMath::Clamp(InWeight, 0.0f, 1.0f);
}

void UOperativeAnimInstance::SetFootIKData(bool bEnable, float InPelvisZ, float InLeftZ, float InRightZ, FRotator InLeftRot, FRotator InRightRot)
{
	bEnableFootIK = bEnable;
	PelvisZOffsetCm = InPelvisZ;
	LeftFootZOffsetCm = InLeftZ;
	RightFootZOffsetCm = InRightZ;
	LeftFootRotOffset = InLeftRot;
	RightFootRotOffset = InRightRot;
}

void UOperativeAnimInstance::ApplyFacialPreset(FName PresetName)
{
	FacialMorphOverrides.Empty();
	if (PresetName == FName("neutral"))
	{
		bFacialOverrideActive = false;
		return;
	}
	bFacialOverrideActive = true;
	if (const TMap<FName, float>* Found = GetFacialPresets().Find(PresetName))
	{
		FacialMorphOverrides = *Found;
	}
}

void UOperativeAnimInstance::SetFacialMorph(FName MorphName, float Value)
{
	bFacialOverrideActive = true;
	FacialMorphOverrides.Add(MorphName, FMath::Clamp(Value, 0.0f, 1.0f));
}

float UOperativeAnimInstance::GetFacialMorph(FName MorphName) const
{
	return FacialMorphOverrides.FindRef(MorphName);
}

void UOperativeAnimInstance::SetEyeLook(float YawDeg, float PitchDeg)
{
	EyeLookYawDeg = FMath::Clamp(YawDeg, -30.0f, 30.0f);
	EyeLookPitchDeg = FMath::Clamp(PitchDeg, -24.0f, 24.0f);
}

void UOperativeAnimInstance::ClearFacialOverrides()
{
	bFacialOverrideActive = false;
	FacialMorphOverrides.Empty();
	EyeLookYawDeg = 0.0f;
	EyeLookPitchDeg = 0.0f;
}

FVector UOperativeAnimInstance::ConsumeRootMotionDeltaCm()
{
	const FVector Out = PendingRootMotionCm;
	PendingRootMotionCm = FVector::ZeroVector;
	return Out;
}

void UOperativeAnimInstance::EmitMarker(FName ClipId, FName MarkerName, float ClipTime)
{
	FOperativeMarkerEvent Ev;
	Ev.ClipId = ClipId;
	Ev.MarkerName = MarkerName;
	Ev.ClipTime = ClipTime;
	Ev.WorldTime = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0;
	RecentMarkers.Add(Ev);
	if (RecentMarkers.Num() > 18)
	{
		RecentMarkers.RemoveAt(0);
	}
	if (OnMarkerFired)
	{
		OnMarkerFired(Ev);
	}
}

void UOperativeAnimInstance::CheckAndFireMarkers(FName ClipId, float PrevTime, float NewTime, TSet<int32>& FiredSet)
{
	const TArray<FAnimClipMarkerDef>* List = MarkerMap.Find(ClipId);
	if (!List) return;
	for (int32 i = 0; i < List->Num(); ++i)
	{
		if (FiredSet.Contains(i)) continue;
		const float Mt = (*List)[i].Time;
		if (Mt >= PrevTime - 0.001f && Mt <= NewTime + 0.001f)
		{
			FiredSet.Add(i);
			EmitMarker(ClipId, (*List)[i].Name, Mt);
		}
	}
}

void UOperativeAnimInstance::AdvanceStateMachineCompletion()
{
	switch (CurrentState)
	{
	case EOperativeAnimState::JumpStart:
		TriggerFullBodyState(EOperativeAnimState::JumpAir, FName("jump_air"), true, 0.08f, 2);
		break;
	case EOperativeAnimState::BlinkOut:
		TriggerFullBodyState(EOperativeAnimState::BlinkIn, FName("blink_in"), false, 0.06f, 3);
		break;
	case EOperativeAnimState::ChannelStart:
		TriggerFullBodyState(EOperativeAnimState::ChannelLoop, FName("channel_loop"), true, 0.10f, 2);
		break;
	case EOperativeAnimState::ChargeStart:
		TriggerFullBodyState(EOperativeAnimState::ChargeHold, FName("charge_hold"), true, 0.10f, 2);
		break;
	case EOperativeAnimState::UplinkStart:
		TriggerFullBodyState(EOperativeAnimState::UplinkLoop, FName("uplink_loop"), true, 0.10f, 2);
		break;
	case EOperativeAnimState::StunStart:
		TriggerFullBodyState(EOperativeAnimState::StunLoop, FName("stun_loop"), true, 0.10f, 4);
		break;
	case EOperativeAnimState::SleepStart:
		TriggerFullBodyState(EOperativeAnimState::SleepLoop, FName("sleep_loop"), true, 0.12f, 4);
		break;
	case EOperativeAnimState::KnockupStart:
		TriggerFullBodyState(EOperativeAnimState::KnockupAir, FName("knockup_air"), true, 0.10f, 4);
		break;
	case EOperativeAnimState::KnockdownFront:
		TriggerFullBodyState(EOperativeAnimState::ProneFront, FName("prone_front"), true, 0.12f, 4);
		break;
	case EOperativeAnimState::KnockdownBack:
		TriggerFullBodyState(EOperativeAnimState::ProneBack, FName("prone_back"), true, 0.12f, 4);
		break;
	case EOperativeAnimState::DeathFront:
		TriggerFullBodyState(EOperativeAnimState::DeadFront, FName("dead_front"), true, 0.04f, 5);
		break;
	case EOperativeAnimState::DeathBack:
		TriggerFullBodyState(EOperativeAnimState::DeadBack, FName("dead_back"), true, 0.04f, 5);
		break;
	case EOperativeAnimState::BrowserPreview:
		// One-shot clip in browser holds cleanly at end frame
		break;
	default:
		// All recovery/attack/dash/getup/respawn/social one-shots return cleanly to Locomotion!
		TriggerFullBodyState(EOperativeAnimState::Locomotion, bWoundedIdle ? FName("idle_wounded") : FName("idle_combat"), true, 0.15f, 99);
		break;
	}
}

void UOperativeAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);
	if (DeltaSeconds <= 0.0f || bStasisFrozen)
	{
		return;
	}

	const float ScaledDt = DeltaSeconds * PlaybackRate;
	BlendElapsed = FMath::Min(BlendDuration, BlendElapsed + DeltaSeconds);

	// 1) Advance synchronized 8-dir locomotion phase (adapts stride cadence to controller speed!)
	if (CurrentState == EOperativeAnimState::Locomotion && !bBrowserMode)
	{
		const FName IdleName = bWoundedIdle ? FName("idle_wounded") : (bRelaxedIdle ? FName("idle_relaxed") : FName("idle_combat"));
		if (SpeedCmS < 5.0f)
		{
			CurrentClipId = IdleName;
		}
		else
		{
			// Pick nominal display clip name for HUD telemetry
			const FString Prefix = (SpeedCmS > 520.0f) ? TEXT("sprint_f") : ((SpeedCmS > 275.0f) ? TEXT("run_") : TEXT("walk_"));
			if (Prefix == TEXT("sprint_f"))
			{
				CurrentClipId = FName("sprint_f");
			}
			else
			{
				static const TCHAR* Sfx[8] = { TEXT("f"), TEXT("fr"), TEXT("r"), TEXT("br"), TEXT("b"), TEXT("bl"), TEXT("l"), TEXT("fl") };
				float ND = FMath::Fmod(MoveAngleDeg, 360.0f); if (ND < 0.0f) ND += 360.0f;
				const int32 Sec = FMath::RoundToInt(ND / 45.0f) % 8;
				CurrentClipId = FName(*(Prefix + Sfx[Sec]));
			}

			// Stride cadence scaled smoothly to actual controller velocity
			const float CycleRateHz = (SpeedCmS <= 150.0f)
				? FMath::Lerp(0.65f, 0.94f, SpeedCmS / 150.0f)
				: (SpeedCmS <= 400.0f ? FMath::Lerp(0.94f, 1.25f, (SpeedCmS - 150.0f) / 250.0f)
				                      : FMath::Lerp(1.25f, 1.67f, FMath::Clamp((SpeedCmS - 400.0f) / 250.0f, 0.0f, 1.0f)));
			PrevLocoPhase = LocoPhase;
			LocoPhase = FMath::Fmod(LocoPhase + ScaledDt * CycleRateHz, 1.0f);

			// Emit deduplicated footstep markers strictly once per stance strike (phase 0.08 & 0.58)
			if (PrevLocoPhase < 0.08f && LocoPhase >= 0.08f) EmitMarker(CurrentClipId, FName("foot_r"), LocoPhase);
			if (PrevLocoPhase < 0.58f && LocoPhase >= 0.58f) EmitMarker(CurrentClipId, FName("foot_l"), LocoPhase);
		}
	}

	// 2) Advance primary clip timer + extract root motion on dash_f/b/l/r + deduplicated markers!
	const float PlayLen = FMath::Max(0.0333f, GetCurrentClipDuration());
	const float OldTime = CurrentClipTime;
	CurrentClipTime += ScaledDt;

	if (CurrentState == EOperativeAnimState::Dash)
	{
		if (UAnimSequence* DashSeq = ClipMap.FindRef(CurrentClipId))
		{
			const double T0 = FMath::Clamp((double)OldTime, 0.0, (double)PlayLen);
			const double T1 = FMath::Clamp((double)CurrentClipTime, 0.0, (double)PlayLen);
			if (T1 > T0)
			{
				const FTransform RM = DashSeq->ExtractRootMotionFromRange(T0, T1, FAnimExtractContext());
				PendingRootMotionCm += RM.GetTranslation();
			}
		}
	}

	if (bCurrentLoop)
	{
		if (CurrentClipTime >= PlayLen)
		{
			CheckAndFireMarkers(CurrentClipId, OldTime, PlayLen, FiredMarkersThisLoop);
			CurrentClipTime = FMath::Fmod(CurrentClipTime, PlayLen);
			FiredMarkersThisLoop.Empty();
			CheckAndFireMarkers(CurrentClipId, 0.0f, CurrentClipTime, FiredMarkersThisLoop);
		}
		else
		{
			CheckAndFireMarkers(CurrentClipId, OldTime, CurrentClipTime, FiredMarkersThisLoop);
		}
	}
	else
	{
		CheckAndFireMarkers(CurrentClipId, OldTime, FMath::Min(CurrentClipTime, PlayLen), FiredMarkersThisLoop);
		if (CurrentClipTime >= PlayLen)
		{
			CurrentClipTime = PlayLen;
			AdvanceStateMachineCompletion();
		}
	}

	// 3) Advance Upper-Body Overlay clip (ranged_fire / ranged_burst / reload / cast_directional / cast_self)
	if (UpperClipId != NAME_None)
	{
		const UAnimSequence* USeq = ClipMap.FindRef(UpperClipId);
		const float ULen = USeq ? FMath::Max(0.05f, USeq->GetPlayLength()) : 0.4f;
		const float UOld = UpperClipTime;
		UpperClipTime += ScaledDt;
		CheckAndFireMarkers(UpperClipId, UOld, FMath::Min(UpperClipTime, ULen), FiredUpperMarkers);
		if (UpperClipTime >= ULen)
		{
			UpperWeight = FMath::Max(0.0f, UpperWeight - DeltaSeconds * 8.0f);
			if (UpperWeight <= 0.01f)
			{
				UpperClipId = NAME_None;
				UpperWeight = 0.0f;
			}
		}
	}

	// 4) Advance Directional Additive Hit clip (hit_f/b/l/r)
	if (AdditiveClipId != NAME_None)
	{
		const UAnimSequence* HSeq = ClipMap.FindRef(AdditiveClipId);
		const float HLen = HSeq ? FMath::Max(0.1f, HSeq->GetPlayLength()) : 0.4f;
		AdditiveTime += ScaledDt;
		if (AdditiveTime >= HLen)
		{
			AdditiveClipId = NAME_None;
			AdditiveWeight = 0.0f;
		}
		else
		{
			// Smooth fade-out tail so additive hit settles cleanly without pop
			const float Remain = HLen - AdditiveTime;
			AdditiveWeight = FMath::Clamp(Remain / 0.08f, 0.0f, 1.0f);
		}
	}

	// 5) Clamped Damped-Spring Secondary Motion solver (zero runaway at any FPS!)
	if (const APawn* OwnerPawn = TryGetPawnOwner())
	{
		const float ClampedDt = FMath::Min(DeltaSeconds, 0.033f);
		const FVector CurVel = OwnerPawn->GetVelocity();
		const FVector Accel = (CurVel - PrevOwnerVel) / FMath::Max(0.004f, ClampedDt);
		PrevOwnerVel = CurVel;

		const FVector LocalAccel = OwnerPawn->GetActorTransform().InverseTransformVectorNoScale(Accel).GetClampedToMaxSize(1800.0f);
		const FVector2D TargetForce(-LocalAccel.X * 0.014f, -LocalAccel.Y * 0.014f);

		auto StepSpring = [&](FVector2D& Ang, FVector2D& Vel, float Stiff, float Damp, float MaxDeg)
		{
			const FVector2D Force = TargetForce * 3.5f - Ang * Stiff - Vel * Damp;
			Vel += Force * ClampedDt;
			Ang += Vel * ClampedDt;
			Ang.X = FMath::Clamp(Ang.X, -MaxDeg, MaxDeg);
			Ang.Y = FMath::Clamp(Ang.Y, -MaxDeg, MaxDeg);
		};
		StepSpring(CableAngleDeg, CableVelDeg, 45.0f, 9.0f, 18.0f);
		StepSpring(HairAngleDeg, HairVelDeg, 55.0f, 11.0f, 14.0f);
	}
}
