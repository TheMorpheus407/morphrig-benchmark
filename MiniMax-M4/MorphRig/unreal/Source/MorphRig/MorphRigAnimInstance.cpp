// Native animation controller implementation (game thread side).
#include "MorphRigAnimInstance.h"

#include "Animation/AnimInstanceProxy.h"
#include "Components/SkeletalMeshComponent.h"
#include "MorphRigAnimProxy.h"
#include "MorphRigManifest.h"

DEFINE_LOG_CATEGORY_STATIC(LogMorphRigAnim, Log, All);

namespace
{
	// Secondary motion chains: bone -> parent bone that drives it.
	const TCHAR* GSecondaryBones[] = { TEXT("hair_01"), TEXT("hair_02"), TEXT("hair_03"), TEXT("cable_01"), TEXT("cable_02"), TEXT("cable_03") };
	const TCHAR* GSecondaryParents[] = { TEXT("head"), TEXT("hair_01"), TEXT("hair_02"), TEXT("spine_03"), TEXT("cable_01"), TEXT("cable_02") };

	const float GSecondaryStiffness = 100.f;	// critically damped: 2*sqrt(100) = 20
	const float GSecondaryDamping = 20.f;
	const float GSecondaryCoupling = 0.05f;	// radians of lag per rad/s of parent motion
	const float GSecondaryMaxAngle = 0.35f;	// ~20 degrees
}

UOperativeAnimInstance::UOperativeAnimInstance()
{
}

FAnimInstanceProxy* UOperativeAnimInstance::CreateAnimInstanceProxy()
{
	return new FOperativeAnimInstanceProxy(this);
}

void UOperativeAnimInstance::NativeInitializeAnimation()
{
	Super::NativeInitializeAnimation();

	UMorphRigManifest* Manifest = UMorphRigManifest::Get();

	FaceChannelValues.Reset();
	FaceChannelValues.SetNumZeroed(Manifest->FaceChannels.Num());
	FaceUserValues.Reset();

	for (int32 Index = 0; Index < Manifest->FaceChannels.Num(); ++Index)
	{
		const FMorphRigFaceChannel& Channel = Manifest->FaceChannels[Index];
		FaceUserValues.Add(Channel.Name, 0.f);
	}

	SecondaryOffsets.SetNumZeroed(UE_ARRAY_COUNT(GSecondaryBones));

	// Reset the layer players.
	Committed = FMorphRigLayerPlayer();
	Upper = FMorphRigLayerPlayer();
	Hit = FMorphRigLayerPlayer();
	Manual = FMorphRigLayerPlayer();
	Transition = FMorphRigLayerPlayer();

	StateLabel = TEXT("Idle");
	AnimState = EOperativeAnimState::Idle;

	UE_LOG(LogMorphRigAnim, Log, TEXT("MorphRig: anim instance initialised with %d manifest clips and %d face channels"),
		Manifest->Clips.Num(), Manifest->FaceChannels.Num());
}

void UOperativeAnimInstance::NativeUpdateAnimation(float DeltaSeconds)
{
	Super::NativeUpdateAnimation(DeltaSeconds);

	if (DeltaSeconds <= 0.f)
	{
		return;
	}

	EventClockS += DeltaSeconds;

	const float Rate = FMath::Clamp(PlaybackRate, 0.5f, 1.5f);

	AdvanceLayer(Committed, DeltaSeconds, Rate);
	AdvanceLayer(Upper, DeltaSeconds, Rate);
	AdvanceLayer(Hit, DeltaSeconds, Rate);
	AdvanceLayer(Manual, DeltaSeconds, Rate);
	AdvanceLayer(Transition, DeltaSeconds, Rate);

	UpdateSecondaryMotion(DeltaSeconds);
	RebuildFaceChannels();
	UpdatePublicState();

	// Publish the snapshot for the worker thread proxy.
	Frame.MoveDirection = MoveDirection;
	Frame.SpeedCmS = SpeedCmS;
	Frame.AimYawDeg = AimYawDeg;
	Frame.AimPitchDeg = AimPitchDeg;
	Frame.AimWeight = AimWeight;
	Frame.bCombatStance = bCombatStance;
	Frame.bWounded = bWounded;
	Frame.PlaybackRate = Rate;
	Frame.bHasLookAtTarget = bHasLookAtTarget;
	Frame.LookAtTarget = LookAtTarget;
	Frame.CommittedClip = Committed.ClipId;
	Frame.CommittedTime = Committed.Time;
	Frame.CommittedWeight = Committed.Weight;
	Frame.UpperClip = Upper.ClipId;
	Frame.UpperTime = Upper.Time;
	Frame.UpperWeight = Upper.Weight;
	Frame.HitClip = Hit.ClipId;
	Frame.HitTime = Hit.Time;
	Frame.HitWeight = Hit.Weight;
	Frame.ManualClip = Manual.ClipId;
	Frame.ManualTime = Manual.Time;
	Frame.ManualWeight = Manual.Weight;
	Frame.bManualLoop = Manual.bLoop;
	Frame.TransitionClip = Transition.ClipId;
	Frame.TransitionTime = Transition.Time;
	Frame.TransitionWeight = Transition.Weight;
	Frame.FaceChannelValues = FaceChannelValues;
	Frame.bCommittedInterrupted = bCommittedInterrupted;
	Frame.bTeleportRequested = bTeleportRequested;
	Frame.bBladeExtended = bBladeExtended;

	// The interrupt flag is consumed by the proxy on the next evaluation.
	bCommittedInterrupted = false;
	bTeleportRequested = false;
}

void UOperativeAnimInstance::AdvanceLayer(FMorphRigLayerPlayer& Layer, float DeltaSeconds, float Rate)
{
	if (!Layer.bActive)
	{
		Layer.Weight = 0.f;
		return;
	}

	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	const FMorphRigClipMeta* Clip = Manifest->FindClip(Layer.ClipId);
	if (!Clip || !Clip->Sequence)
	{
		Layer.bActive = false;
		Layer.Weight = 0.f;
		Layer.ClipId.Empty();
		return;
	}

	const float Duration = FMath::Max(0.001f, Clip->DurationS > 0.f ? Clip->DurationS : Clip->Sequence->GetPlayLength());
	const float Advance = DeltaSeconds * Rate;

	Layer.PrevTime = Layer.Time;
	float NewTime = Layer.Time + Advance;

	if (Layer.bLoop)
	{
		// Fire the tail of the pass first, then restart the pass.
		if (NewTime >= Duration)
		{
			FireEventsInRange(Layer, *Clip, Layer.Time, Duration);
			const int32 Overflows = static_cast<int32>(FMath::FloorToInt((NewTime - Duration) / Duration)) + 1;
			NewTime = FMath::Fmod(NewTime, Duration);
			Layer.PassId += Overflows;
			Layer.FiredEvents.Reset();
			FireEventsInRange(Layer, *Clip, 0.f, NewTime);
		}
		else
		{
			FireEventsInRange(Layer, *Clip, Layer.Time, NewTime);
		}
	}
	else
	{
		if (NewTime >= Duration)
		{
			FireEventsInRange(Layer, *Clip, Layer.Time, Duration);
			NewTime = Duration;
			if (!Layer.bFinished)
			{
				Layer.bFinished = true;
				Layer.TargetWeight = 0.f;
			}
		}
		else
		{
			FireEventsInRange(Layer, *Clip, Layer.Time, NewTime);
		}
	}

	Layer.Time = NewTime;

	// Blend weight.
	const float Target = Layer.TargetWeight;
	const float BlendTime = (Target > Layer.Weight) ? FMath::Max(0.01f, Layer.BlendIn) : FMath::Max(0.01f, Layer.BlendOut);
	Layer.Weight = FMath::FInterpConstantTo(Layer.Weight, Target, DeltaSeconds, 1.f / BlendTime);

	if (Layer.Weight <= 0.001f && Target <= 0.f)
	{
		Layer.Weight = 0.f;
		Layer.bActive = false;
		Layer.ClipId.Empty();
		Layer.Time = 0.f;
		Layer.PrevTime = 0.f;
		Layer.bFinished = false;
		Layer.PassId = 0;
		Layer.FiredEvents.Reset();
	}
}

void UOperativeAnimInstance::FireEventsInRange(FMorphRigLayerPlayer& Layer, const FMorphRigClipMeta& Clip, float From, float To)
{
	if (To <= From)
	{
		return;
	}

	for (int32 Index = 0; Index < Clip.Events.Num(); ++Index)
	{
		if (Layer.FiredEvents.Contains(Index))
		{
			continue;
		}
		const FMorphRigEvent& Event = Clip.Events[Index];
		if (Event.TimeS > From && Event.TimeS <= To)
		{
			Layer.FiredEvents.Add(Index);
			DispatchEvent(Event.Name, Clip.Id, Event.TimeS);
		}
	}
}

void UOperativeAnimInstance::DispatchEvent(const FString& EventName, const FString& ClipId, float TimeS)
{
	FMorphRigEventLogEntry Entry;
	Entry.EventName = EventName;
	Entry.ClipId = ClipId;
	Entry.TimeS = TimeS;
	Entry.WorldTimeS = static_cast<float>(EventClockS);

	FrameEvents.Add(Entry);
	EventLog.Add(Entry);
	while (EventLog.Num() > 12)
	{
		EventLog.RemoveAt(0);
	}

	UE_LOG(LogMorphRigAnim, Verbose, TEXT("MorphRig event %s @ %.3f (clip %s)"), *EventName, TimeS, *ClipId);

	OnAnimationEvent.Broadcast(EventName, ClipId, TimeS);
}

void UOperativeAnimInstance::UpdateSecondaryMotion(float DeltaSeconds)
{
	const USkeletalMeshComponent* Mesh = GetSkelMeshComponent();
	if (!Mesh)
	{
		return;
	}

	const float Dt = FMath::Clamp(DeltaSeconds, 0.f, 0.1f);

	for (int32 Index = 0; Index < UE_ARRAY_COUNT(GSecondaryBones); ++Index)
	{
		const FString BoneName(GSecondaryBones[Index]);
		const FString ParentName(GSecondaryParents[Index]);

		const FQuat ParentRot = Mesh->GetBoneTransform(FName(*ParentName), RTS_Component).GetRotation();
		const FQuat* Prev = SecondaryParentRotation.Find(ParentName);

		FVector Omega(0.f, 0.f, 0.f);	// rad/s in component space
		if (Prev && Dt > KINDA_SMALL_NUMBER)
		{
			const FQuat Delta = ParentRot * Prev->Inverse();
			FVector Axis = FVector::ForwardVector;
			float Angle = 0.f;
			Delta.ToAxisAndAngle(Axis, Angle);
			Axis = Axis.GetSafeNormal();
			Omega = Axis * (Angle / Dt);
		}
		SecondaryParentRotation.Add(ParentName, ParentRot);

		// Convert the parent motion into the parent's local frame (approximate for the
		// hanging chains used here) and use it as the spring target.
		const FVector LocalOmega = ParentRot.UnrotateVector(Omega);
		const FVector Target = -GSecondaryCoupling * LocalOmega;

		FVector& Offset = SecondarySpringOffset.FindOrAdd(BoneName);
		FVector& Velocity = SecondarySpringVelocity.FindOrAdd(BoneName);

		const FVector Accel = -GSecondaryStiffness * (Offset - Target) - GSecondaryDamping * Velocity;
		Velocity += Accel * Dt;
		Offset += Velocity * Dt;

		if (Offset.SizeSquared() > FMath::Square(GSecondaryMaxAngle))
		{
			Offset = Offset.GetSafeNormal() * GSecondaryMaxAngle;
			Velocity *= 0.25f;
		}

		if (SecondaryOffsets.IsValidIndex(Index))
		{
			SecondaryOffsets[Index] = Offset;
		}
	}
}

void UOperativeAnimInstance::RebuildFaceChannels()
{
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	if (FaceChannelValues.Num() != Manifest->FaceChannels.Num())
	{
		FaceChannelValues.SetNumZeroed(Manifest->FaceChannels.Num());
	}

	// Start from the user authored values.
	for (int32 Index = 0; Index < Manifest->FaceChannels.Num(); ++Index)
	{
		const FMorphRigFaceChannel& Channel = Manifest->FaceChannels[Index];
		const float* User = FaceUserValues.Find(Channel.Name);
		FaceChannelValues[Index] = User ? *User : 0.f;
	}

	// Expression presets add on top of the user values.
	if (!ExpressionPreset.IsEmpty())
	{
		if (const FMorphRigFaceWeightMap* Preset = Manifest->FacePresets.Find(ExpressionPreset))
		{
			for (const TPair<FString, float>& Pair : Preset->Weights)
			{
				AccumulateFaceChannel(Pair.Key, Pair.Value);
			}
		}
	}

	// Visemes add on top as well.
	if (!ActiveViseme.IsEmpty())
	{
		if (const FMorphRigFaceWeightMap* Viseme = Manifest->FaceVisemes.Find(ActiveViseme))
		{
			for (const TPair<FString, float>& Pair : Viseme->Weights)
			{
				AccumulateFaceChannel(Pair.Key, Pair.Value);
			}
		}
	}

	// Clamp to the channel range.
	for (int32 Index = 0; Index < Manifest->FaceChannels.Num(); ++Index)
	{
		const FMorphRigFaceChannel& Channel = Manifest->FaceChannels[Index];
		FaceChannelValues[Index] = FMath::Clamp(FaceChannelValues[Index], Channel.Min, Channel.Max);
	}
}

void UOperativeAnimInstance::AccumulateFaceChannel(const FString& ChannelName, float Value)
{
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	for (int32 Index = 0; Index < Manifest->FaceChannels.Num(); ++Index)
	{
		if (Manifest->FaceChannels[Index].Name == ChannelName && FaceChannelValues.IsValidIndex(Index))
		{
			FaceChannelValues[Index] += Value;
			return;
		}
	}
}

void UOperativeAnimInstance::UpdatePublicState()
{
	// Work out which state the controller is currently in.
	EOperativeAnimState NewState = EOperativeAnimState::Idle;
	FString Label = TEXT("Idle");

	if (Committed.bActive && Committed.Weight > 0.f)
	{
		NewState = EOperativeAnimState::CommittedAction;
		Label = Committed.ClipId;
	}
	else if (Upper.bActive && Upper.Weight > 0.f)
	{
		NewState = EOperativeAnimState::UpperBodyAction;
		Label = Upper.ClipId;
	}
	else if (Manual.bActive && Manual.Weight > 0.f)
	{
		NewState = EOperativeAnimState::CommittedAction;
		Label = Manual.ClipId;
	}
	else if (Transition.bActive && Transition.Weight > 0.f)
	{
		NewState = EOperativeAnimState::Locomotion;
		Label = Transition.ClipId;
	}
	else if (SpeedCmS > 15.f)
	{
		NewState = EOperativeAnimState::Locomotion;
		Label = (SpeedCmS > 500.f) ? TEXT("Sprint") : (SpeedCmS > 200.f ? TEXT("Run") : TEXT("Walk"));
	}
	else if (AimWeight > 0.05f)
	{
		NewState = EOperativeAnimState::Aim;
		Label = TEXT("Aim");
	}

	AnimState = NewState;
	StateLabel = Label;

	// The "active clip" reported to the HUD is the most specific playing layer.
	const FMorphRigLayerPlayer* Primary = nullptr;
	if (Committed.bActive && Committed.Weight > 0.f) { Primary = &Committed; }
	else if (Manual.bActive && Manual.Weight > 0.f) { Primary = &Manual; }
	else if (Upper.bActive && Upper.Weight > 0.f) { Primary = &Upper; }
	else if (Transition.bActive && Transition.Weight > 0.f) { Primary = &Transition; }
	else if (Hit.bActive && Hit.Weight > 0.f) { Primary = &Hit; }

	if (Primary)
	{
		ActiveClipId = Primary->ClipId;
		ActiveClipTime = Primary->Time;
		const FMorphRigClipMeta* Clip = UMorphRigManifest::Get()->FindClip(Primary->ClipId);
		ActiveClipDuration = Clip ? Clip->DurationS : 0.f;
	}
	else
	{
		ActiveClipId = SpeedCmS > 15.f ? (SpeedCmS > 500.f ? TEXT("sprint_f") : (SpeedCmS > 200.f ? TEXT("run_f") : TEXT("walk_f"))) : (bWounded ? TEXT("idle_wounded") : (bCombatStance ? TEXT("idle_combat") : TEXT("idle_relaxed")));
		ActiveClipTime = 0.f;
		ActiveClipDuration = 0.f;
	}
	ActiveClipPlaybackRate = FMath::Clamp(PlaybackRate, 0.5f, 1.5f);
}

namespace
{
	/** Shared helper that starts a layer on a clip. */
	void StartLayer(UOperativeAnimInstance* Instance, FMorphRigLayerPlayer& Layer, const FMorphRigClipMeta& Clip, bool bLoop)
	{
		Layer.ClipId = Clip.Id;
		Layer.Time = 0.f;
		Layer.PrevTime = 0.f;
		Layer.Weight = 0.f;
		Layer.TargetWeight = 1.f;
		Layer.bActive = true;
		Layer.bFinished = false;
		Layer.bLoop = bLoop || Clip.bLoop;
		Layer.PassId = 0;
		Layer.FiredEvents.Reset();
		Layer.BlendIn = Clip.BlendInS;
		Layer.BlendOut = Clip.BlendOutS;
	}
}

bool UOperativeAnimInstance::RequestCommittedAction(const FString& ClipId, int32 Priority, bool bForce)
{
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	const FMorphRigClipMeta* Clip = Manifest->FindClip(ClipId);
	if (!Clip || !Clip->Sequence)
	{
		UE_LOG(LogMorphRigAnim, Warning, TEXT("MorphRig: committed action '%s' not available"), *ClipId);
		return false;
	}

	if (!bForce && Committed.bActive && Priority < Committed.Priority)
	{
		// A higher priority state owns the body; refuse the lower priority request.
		UE_LOG(LogMorphRigAnim, Verbose, TEXT("MorphRig: '%s' (prio %d) refused, '%s' (prio %d) owns the body"),
			*ClipId, Priority, *Committed.ClipId, Committed.Priority);
		return false;
	}

	const bool bInterrupted = Committed.bActive && !Committed.ClipId.IsEmpty() && Committed.ClipId != ClipId;
	StartLayer(this, Committed, *Clip, Clip->bLoop);
	Committed.Priority = Priority;

	if (bInterrupted)
	{
		// Tell the proxy to blend out of the pose it is currently showing instead of
		// snapping back to the first frame of the new clip.
		bCommittedInterrupted = true;
	}

	UE_LOG(LogMorphRigAnim, Log, TEXT("MorphRig: committed action '%s' (prio %d)"), *ClipId, Priority);
	return true;
}

bool UOperativeAnimInstance::RequestUpperBodyAction(const FString& ClipId)
{
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	const FMorphRigClipMeta* Clip = Manifest->FindClip(ClipId);
	if (!Clip || !Clip->Sequence)
	{
		UE_LOG(LogMorphRigAnim, Warning, TEXT("MorphRig: upper body action '%s' not available"), *ClipId);
		return false;
	}

	StartLayer(this, Upper, *Clip, Clip->bLoop);
	UE_LOG(LogMorphRigAnim, Log, TEXT("MorphRig: upper body action '%s'"), *ClipId);
	return true;
}

bool UOperativeAnimInstance::RequestHitReaction(const FString& ClipId)
{
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	const FMorphRigClipMeta* Clip = Manifest->FindClip(ClipId);
	if (!Clip || !Clip->Sequence)
	{
		UE_LOG(LogMorphRigAnim, Warning, TEXT("MorphRig: hit reaction '%s' not available"), *ClipId);
		return false;
	}

	StartLayer(this, Hit, *Clip, false);
	return true;
}

bool UOperativeAnimInstance::RequestTransition(const FString& ClipId)
{
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	const FMorphRigClipMeta* Clip = Manifest->FindClip(ClipId);
	if (!Clip || !Clip->Sequence)
	{
		UE_LOG(LogMorphRigAnim, Warning, TEXT("MorphRig: transition '%s' not available"), *ClipId);
		return false;
	}

	StartLayer(this, Transition, *Clip, Clip->bLoop);
	return true;
}

bool UOperativeAnimInstance::PlayDirect(const FString& ClipId, bool bLoop)
{
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	const FMorphRigClipMeta* Clip = Manifest->FindClip(ClipId);
	if (!Clip || !Clip->Sequence)
	{
		UE_LOG(LogMorphRigAnim, Warning, TEXT("MorphRig: direct play '%s' not available"), *ClipId);
		return false;
	}

	StartLayer(this, Manual, *Clip, bLoop);
	UE_LOG(LogMorphRigAnim, Log, TEXT("MorphRig: direct play '%s' (loop=%d)"), *ClipId, bLoop ? 1 : 0);
	return true;
}

void UOperativeAnimInstance::StopDirect()
{
	if (Manual.bActive)
	{
		Manual.TargetWeight = 0.f;
	}
}

void UOperativeAnimInstance::CancelCommittedAction()
{
	if (Committed.bActive)
	{
		Committed.TargetWeight = 0.f;
		bCommittedInterrupted = true;
	}
}

void UOperativeAnimInstance::ResetController()
{
	Committed = FMorphRigLayerPlayer();
	Upper = FMorphRigLayerPlayer();
	Hit = FMorphRigLayerPlayer();
	Manual = FMorphRigLayerPlayer();
	Transition = FMorphRigLayerPlayer();
	FaceUserValues.Reset();
	ExpressionPreset.Empty();
	ActiveViseme.Empty();
	EventLog.Reset();
	FrameEvents.Reset();
	for (TPair<FString, float>& Pair : FaceUserValues)
	{
		Pair.Value = 0.f;
	}
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	for (const FMorphRigFaceChannel& Channel : Manifest->FaceChannels)
	{
		FaceUserValues.Add(Channel.Name, 0.f);
	}
	RebuildFaceChannels();
	StateLabel = TEXT("Idle");
	AnimState = EOperativeAnimState::Idle;
}

void UOperativeAnimInstance::SetFaceChannel(const FString& Channel, float Value)
{
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	const FMorphRigFaceChannel* Info = Manifest->FindFaceChannel(Channel);
	if (!Info)
	{
		return;
	}
	FaceUserValues.Add(Channel, FMath::Clamp(Value, Info->Min, Info->Max));
	RebuildFaceChannels();
}

float UOperativeAnimInstance::GetFaceChannel(const FString& Channel) const
{
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	const FMorphRigFaceChannel* Info = Manifest->FindFaceChannel(Channel);
	if (!Info)
	{
		return 0.f;
	}
	const float* Value = FaceUserValues.Find(Channel);
	return Value ? *Value : 0.f;
}

void UOperativeAnimInstance::SetExpressionPreset(const FString& PresetId)
{
	if (PresetId == ExpressionPreset)
	{
		ExpressionPreset.Empty();
	}
	else
	{
		ExpressionPreset = PresetId;
	}
	RebuildFaceChannels();
}

void UOperativeAnimInstance::SetViseme(const FString& VisemeId)
{
	if (VisemeId == ActiveViseme)
	{
		ActiveViseme.Empty();
	}
	else
	{
		ActiveViseme = VisemeId;
	}
	RebuildFaceChannels();
}

TArray<FString> UOperativeAnimInstance::GetFaceChannelNames() const
{
	TArray<FString> Result;
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	for (const FMorphRigFaceChannel& Channel : Manifest->FaceChannels)
	{
		Result.Add(Channel.Name);
	}
	return Result;
}

TArray<FString> UOperativeAnimInstance::GetExpressionPresetNames() const
{
	TArray<FString> Result;
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	Manifest->FacePresets.GetKeys(Result);
	Result.Sort();
	return Result;
}

TArray<FString> UOperativeAnimInstance::GetVisemeNames() const
{
	TArray<FString> Result;
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	Manifest->FaceVisemes.GetKeys(Result);
	Result.Sort();
	return Result;
}
