// Deterministic showcase sequence implementation.
#include "OperativeDirector.h"

#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "MorphRigAnimInstance.h"
#include "MorphRigManifest.h"
#include "OperativeCharacter.h"

DEFINE_LOG_CATEGORY_STATIC(LogMorphRigDirector, Log, All);

AOperativeDirector::AOperativeDirector()
{
	PrimaryActorTick.bCanEverTick = true;
}

void AOperativeDirector::BeginPlay()
{
	Super::BeginPlay();

	Operative = Cast<AOperativeCharacter>(GetWorld()->GetFirstPlayerController() ? GetWorld()->GetFirstPlayerController()->GetPawn() : nullptr);
	TracePath = FPaths::ProjectSavedDir() / TEXT("Logs") / TEXT("showcase_trace.txt");
	BuildSteps();
}

void AOperativeDirector::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (bRunning)
	{
		WriteTrace(TEXT("=== showcase aborted ==="));
		FlushTrace();
	}
	Super::EndPlay(EndPlayReason);
}

void AOperativeDirector::BuildSteps()
{
	Steps.Reset();

	auto Add = [this](const TCHAR* Name, float Duration) -> int32
	{
		FMorphRigShowcaseStep Step;
		Step.Name = Name;
		Step.Duration = Duration;
		Steps.Add(Step);
		return Steps.Num() - 1;
	};

	Add(TEXT("idle_relaxed"), 1.5f);
	Steps[0].Move = FVector2D(0.f, 0.f);

	const int32 Walk = Add(TEXT("walk_f"), 1.5f);
	Steps[Walk].Move = FVector2D(1.f, 0.f);
	Steps[Walk].Speed = 150.f;

	const int32 Run = Add(TEXT("run_l"), 1.5f);
	Steps[Run].Move = FVector2D(0.f, 1.f);
	Steps[Run].Speed = 400.f;

	const int32 AimMove = Add(TEXT("aim_while_moving"), 2.0f);
	Steps[AimMove].Move = FVector2D(1.f, 0.f);
	Steps[AimMove].Speed = 150.f;
	Steps[AimMove].AimWeight = 1.f;
	Steps[AimMove].AimYaw = -30.f;
	Steps[AimMove].AimPitch = -15.f;

	const int32 Ranged = Add(TEXT("ranged_while_moving"), 1.5f);
	Steps[Ranged].Move = FVector2D(1.f, 0.f);
	Steps[Ranged].Speed = 200.f;
	Steps[Ranged].AimWeight = 1.f;
	Steps[Ranged].UpperClip = TEXT("ranged_fire");

	const int32 Melee = Add(TEXT("melee_1"), 1.2f);
	Steps[Melee].CommittedClip = TEXT("melee_1");
	Steps[Melee].Priority = 60;

	const int32 ChannelStart = Add(TEXT("channel_start"), 0.8f);
	Steps[ChannelStart].CommittedClip = TEXT("channel_start");
	Steps[ChannelStart].Priority = 60;

	const int32 ChannelLoop = Add(TEXT("channel_loop"), 2.0f);
	Steps[ChannelLoop].CommittedClip = TEXT("channel_loop");
	Steps[ChannelLoop].Priority = 60;

	const int32 ChannelInterrupt = Add(TEXT("channel_interrupt"), 1.0f);
	Steps[ChannelInterrupt].CommittedClip = TEXT("channel_interrupt");
	Steps[ChannelInterrupt].Priority = 60;

	const int32 ChargeStart = Add(TEXT("charge_start"), 1.0f);
	Steps[ChargeStart].CommittedClip = TEXT("charge_start");
	Steps[ChargeStart].Priority = 60;

	const int32 ChargeRelease = Add(TEXT("charge_release"), 1.0f);
	Steps[ChargeRelease].CommittedClip = TEXT("charge_release");
	Steps[ChargeRelease].Priority = 60;

	const int32 ChargeCancel = Add(TEXT("charge_cancel"), 0.8f);
	Steps[ChargeCancel].CommittedClip = TEXT("charge_cancel");
	Steps[ChargeCancel].Priority = 60;

	const int32 Reload = Add(TEXT("reload"), 2.0f);
	Steps[Reload].UpperClip = TEXT("reload");

	const int32 Deploy = Add(TEXT("deploy"), 1.8f);
	Steps[Deploy].CommittedClip = TEXT("deploy");
	Steps[Deploy].Priority = 60;

	const int32 UplinkStart = Add(TEXT("uplink_start"), 1.0f);
	Steps[UplinkStart].CommittedClip = TEXT("uplink_start");
	Steps[UplinkStart].Priority = 60;

	const int32 UplinkLoop = Add(TEXT("uplink_loop"), 1.5f);
	Steps[UplinkLoop].CommittedClip = TEXT("uplink_loop");
	Steps[UplinkLoop].Priority = 60;

	const int32 UplinkEnd = Add(TEXT("uplink_end"), 1.0f);
	Steps[UplinkEnd].CommittedClip = TEXT("uplink_end");
	Steps[UplinkEnd].Priority = 60;

	const int32 Hits = Add(TEXT("hit_reactions"), 2.4f);
	Steps[Hits].HitClip = TEXT("hit_f");

	const int32 Stun = Add(TEXT("stun"), 1.8f);
	Steps[Stun].CommittedClip = TEXT("stun_start");
	Steps[Stun].Priority = 80;

	const int32 Knockup = Add(TEXT("knockup"), 1.8f);
	Steps[Knockup].CommittedClip = TEXT("knockup_start");
	Steps[Knockup].Priority = 80;

	const int32 Knockdown = Add(TEXT("knockdown"), 1.8f);
	Steps[Knockdown].CommittedClip = TEXT("knockdown_front");
	Steps[Knockdown].Priority = 80;

	const int32 GetUp = Add(TEXT("getup"), 1.8f);
	Steps[GetUp].CommittedClip = TEXT("getup_front");
	Steps[GetUp].Priority = 80;

	const int32 Death = Add(TEXT("death_front"), 2.5f);
	Steps[Death].CommittedClip = TEXT("death_front");
	Steps[Death].Priority = 100;

	const int32 Respawn = Add(TEXT("respawn"), 2.5f);
	Steps[Respawn].CommittedClip = TEXT("respawn");
	Steps[Respawn].Priority = 100;

	const int32 Speech = Add(TEXT("dialogue_speech"), 4.0f);
	Steps[Speech].CommittedClip = TEXT("dialogue");
	Steps[Speech].Priority = 60;

	Add(TEXT("end"), 0.5f);
}

void AOperativeDirector::StartSequence()
{
	StepIndex = INDEX_NONE;
	StepTime = 0.f;
	EventCursor = 0;
	bRunning = true;
	SequenceStartSeconds = GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0;
	TraceBuffer.Reset();

	WriteTrace(FString::Printf(TEXT("=== MorphRig showcase sequence start (%d steps) ==="), Steps.Num()));
	UE_LOG(LogMorphRigDirector, Log, TEXT("MorphRig: showcase sequence started"));
}

void AOperativeDirector::ApplyStep(const FMorphRigShowcaseStep& Step)
{
	if (Operative)
	{
		Operative->bInShowcaseSequence = true;
		Operative->SetScriptedMove(Step.Move, Step.Speed);

		if (Operative->AnimInstance)
		{
			Operative->AnimInstance->AimWeight = Step.AimWeight;
			Operative->AnimInstance->AimYawDeg = Step.AimYaw;
			Operative->AnimInstance->AimPitchDeg = Step.AimPitch;

			if (!Step.CommittedClip.IsEmpty())
			{
				Operative->AnimInstance->RequestCommittedAction(Step.CommittedClip, Step.Priority, true);
			}
			if (!Step.UpperClip.IsEmpty())
			{
				Operative->AnimInstance->RequestUpperBodyAction(Step.UpperClip);
			}
			if (!Step.HitClip.IsEmpty())
			{
				Operative->AnimInstance->RequestHitReaction(Step.HitClip);
			}
		}
	}

	const FString State = Operative && Operative->AnimInstance ? Operative->AnimInstance->StateLabel : FString();
	WriteTrace(FString::Printf(TEXT("[%7.3f] STEP %-22s state=%-18s clip=%s"),
		GetWorld() ? GetWorld()->GetTimeSeconds() - SequenceStartSeconds : 0.0,
		*Step.Name, *State, *Step.CommittedClip));
}

void AOperativeDirector::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	if (!bRunning)
	{
		return;
	}

	// Log the events fired by the controller as they arrive.
	if (Operative && Operative->AnimInstance)
	{
		const TArray<FMorphRigEventLogEntry>& Log = Operative->AnimInstance->EventLog;
		while (EventCursor < Log.Num())
		{
			const FMorphRigEventLogEntry& Entry = Log[EventCursor++];
			WriteTrace(FString::Printf(TEXT("[%7.3f] EVENT %-16s clip=%-20s t=%.3f"),
				GetWorld() ? GetWorld()->GetTimeSeconds() - SequenceStartSeconds : 0.0,
				*Entry.EventName, *Entry.ClipId, Entry.TimeS));
		}
	}

	StepTime += DeltaSeconds;

	if (StepIndex == INDEX_NONE)
	{
		StepIndex = 0;
		StepTime = 0.f;
		ApplyStep(Steps[0]);
		return;
	}

	if (StepTime >= Steps[StepIndex].Duration)
	{
		StepIndex++;
		StepTime = 0.f;
		if (!Steps.IsValidIndex(StepIndex))
		{
			bRunning = false;
			WriteTrace(TEXT("=== showcase complete ==="));
			FlushTrace();
			UE_LOG(LogMorphRigDirector, Log, TEXT("MorphRig: showcase sequence complete"));
			if (bQuitWhenDone)
			{
				FGenericPlatformMisc::RequestExit(false);
			}
			return;
		}
		ApplyStep(Steps[StepIndex]);
		return;
	}

	// The committed clip only fires once per step; re-issue it if the layer ended.
	const FMorphRigShowcaseStep& Step = Steps[StepIndex];
	if (!Step.CommittedClip.IsEmpty() && Operative && Operative->AnimInstance)
	{
		if (!Operative->AnimInstance->Committed.bActive && Operative->AnimInstance->Committed.ClipId.IsEmpty())
		{
			Operative->AnimInstance->RequestCommittedAction(Step.CommittedClip, Step.Priority, true);
		}
	}
}

void AOperativeDirector::WriteTrace(const FString& Line)
{
	TraceBuffer += Line + TEXT("\n");
	UE_LOG(LogMorphRigDirector, Log, TEXT("%s"), *Line);

	if (TraceBuffer.Len() > 4096)
	{
		FlushTrace();
	}
}

void AOperativeDirector::FlushTrace()
{
	if (TraceBuffer.IsEmpty())
	{
		return;
	}
	IFileManager::Get().MakeDirectory(*FPaths::GetPath(TracePath), true);
	FFileHelper::SaveStringToFile(TraceBuffer, *TracePath, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM, &IFileManager::Get(), FILEWRITE_Append);
	TraceBuffer.Reset();
}
