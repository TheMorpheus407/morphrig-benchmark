// Operative character: commands, event handling and the prop / effect visuals.
#include "OperativeCharacter.h"
#include "MorphRigHelpText.h"

#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "MorphRigAnimInstance.h"
#include "MorphRigManifest.h"
#include "UObject/ConstructorHelpers.h"

DEFINE_LOG_CATEGORY_STATIC(LogMorphRigCmds, Log, All);

int32 AOperativeCharacter::GetHelpLineCount()
{
	return MorphRigHelp::LineCount;
}

void AOperativeCharacter::PlayAction(const FString& ClipId, int32 Priority)
{
	if (!AnimInstance || bDead)
	{
		return;
	}
	if (AnimInstance->RequestCommittedAction(ClipId, Priority))
	{
		bCommitted = true;
		// Face the movement direction when a dash starts.
		if (ClipId.StartsWith(TEXT("dash")))
		{
			const float Angle = FMath::RadiansToDegrees(FMath::Atan2(-AnimInstance->MoveDirection.Y, AnimInstance->MoveDirection.X));
			CameraYaw = GetActorRotation().Yaw + Angle;
		}
	}
}

void AOperativeCharacter::PlayUpperAction(const FString& ClipId)
{
	if (!AnimInstance || bDead)
	{
		return;
	}
	AnimInstance->RequestUpperBodyAction(ClipId);
}

void AOperativeCharacter::PlayHit(const FString& ClipId)
{
	if (!AnimInstance || bDead)
	{
		return;
	}
	AnimInstance->RequestHitReaction(ClipId);
}

void AOperativeCharacter::InterruptCommitted()
{
	if (!AnimInstance)
	{
		return;
	}
	AnimInstance->CancelCommittedAction();
	bCommitted = false;
}

void AOperativeCharacter::SetViewMode(EOperativeViewMode NewMode)
{
	ViewMode = NewMode;
	UpdateCamera(0.f);
}

void AOperativeCharacter::CycleViewMode()
{
	const int32 Next = (static_cast<int32>(ViewMode) + 1) % 5;
	SetViewMode(static_cast<EOperativeViewMode>(Next));
}

void AOperativeCharacter::SetTeam(EOperativeTeam NewTeam)
{
	Team = NewTeam;

	if (TeamMaterial)
	{
		const FLinearColor Accent = (Team == EOperativeTeam::TeamA)
			? FLinearColor(0.05f, 0.85f, 1.0f, 1.f)
			: FLinearColor(1.0f, 0.6f, 0.05f, 1.f);
		TeamMaterial->SetVectorParameterValue(TEXT("AccentColor"), Accent);
	}
}

void AOperativeCharacter::ToggleOutline()
{
	bOutlineEnabled = !bOutlineEnabled;
	UE_LOG(LogMorphRigCmds, Log, TEXT("Operative: outline %s"), bOutlineEnabled ? TEXT("on") : TEXT("off"));
}

void AOperativeCharacter::SetForcedLOD(int32 NewLOD)
{
	ForcedLOD = FMath::Clamp(NewLOD, 0, 3);
	if (OperativeMesh)
	{
		OperativeMesh->SetForcedLOD(ForcedLOD);
	}
	UE_LOG(LogMorphRigCmds, Log, TEXT("Operative: forced LOD %d (0 = auto)"), ForcedLOD);
}

void AOperativeCharacter::SetInstanceCount(int32 NewCount)
{
	InstanceCount = FMath::Clamp(NewCount, 1, 10);
	SpawnExtraOperatives(InstanceCount - 1);
	UE_LOG(LogMorphRigCmds, Log, TEXT("Operative: instance count %d"), InstanceCount);
}

void AOperativeCharacter::SetPlaybackRate(float NewRate)
{
	PlaybackRate = FMath::Clamp(NewRate, 0.5f, 1.5f);
	if (AnimInstance)
	{
		AnimInstance->PlaybackRate = PlaybackRate;
	}
}

void AOperativeCharacter::ResetOperative()
{
	bDead = false;
	bCommitted = false;
	if (AnimInstance)
	{
		AnimInstance->ResetController();
		AnimInstance->PlaybackRate = PlaybackRate;
	}
	CellProp->AttachToComponent(OperativeMesh, FAttachmentTransformRules::SnapToTargetNotIncludingScale, TEXT("socket_cell"));
	BeaconProp->AttachToComponent(OperativeMesh, FAttachmentTransformRules::SnapToTargetNotIncludingScale, TEXT("socket_beacon_dock"));
	BeamMesh->SetVisibility(false);
	ProjectileMesh->SetVisibility(false);
	UE_LOG(LogMorphRigCmds, Log, TEXT("Operative: reset"));
}

void AOperativeCharacter::KillOperative(bool bFromFront)
{
	if (bDead || !AnimInstance)
	{
		return;
	}
	bDead = true;
	AnimInstance->RequestCommittedAction(bFromFront ? TEXT("death_front") : TEXT("death_back"), 100, true);
	UE_LOG(LogMorphRigCmds, Log, TEXT("Operative: death (%s)"), bFromFront ? TEXT("front") : TEXT("back"));
}

void AOperativeCharacter::RespawnOperative()
{
	if (!AnimInstance)
	{
		return;
	}
	bDead = false;
	bCommitted = false;
	AnimInstance->ResetController();
	AnimInstance->RequestCommittedAction(TEXT("respawn"), 100, true);
	CellProp->AttachToComponent(OperativeMesh, FAttachmentTransformRules::SnapToTargetNotIncludingScale, TEXT("socket_cell"));
	BeaconProp->AttachToComponent(OperativeMesh, FAttachmentTransformRules::SnapToTargetNotIncludingScale, TEXT("socket_beacon_dock"));
	UE_LOG(LogMorphRigCmds, Log, TEXT("Operative: respawn"));
}

void AOperativeCharacter::PlaySpeechSample()
{
	if (!AnimInstance)
	{
		return;
	}
	AnimInstance->RequestCommittedAction(TEXT("dialogue"), 60, true);
	UE_LOG(LogMorphRigCmds, Log, TEXT("Operative: speech sample"));
}

void AOperativeCharacter::SetLookAtTarget(const FVector& Target, bool bEnabled)
{
	PendingLookAtTarget = Target;
	bHasPendingLookAt = bEnabled;
}

void AOperativeCharacter::SetScriptedMove(const FVector2D& Direction, float SpeedCmS)
{
	ScriptedMoveDirection = Direction;
	ScriptedSpeedCmS = SpeedCmS;
}

void AOperativeCharacter::HandleAnimationEvent(const FString& EventName, const FString& ClipId, float TimeS)
{
	UE_LOG(LogMorphRigCmds, Verbose, TEXT("Operative event %s (clip %s @ %.3f)"), *EventName, *ClipId, TimeS);

	if (EventName == TEXT("ReloadCellOut"))
	{
		// The power cell leaves the forearm housing and is held by the left hand.
		CellProp->AttachToComponent(OperativeMesh, FAttachmentTransformRules::SnapToTargetNotIncludingScale, TEXT("socket_hand_l"));
	}
	else if (EventName == TEXT("ReloadCellIn"))
	{
		CellProp->AttachToComponent(OperativeMesh, FAttachmentTransformRules::SnapToTargetNotIncludingScale, TEXT("socket_cell"));
	}
	else if (EventName == TEXT("DeployAttach"))
	{
		BeaconProp->AttachToComponent(OperativeMesh, FAttachmentTransformRules::SnapToTargetNotIncludingScale, TEXT("socket_hand_l"));
	}
	else if (EventName == TEXT("DeployRelease"))
	{
		// The beacon is released into the world.
		BeaconProp->DetachFromComponent(FDetachmentTransformRules::KeepWorldTransform);
		BeaconProp->SetSimulatePhysics(true);
	}
	else if (EventName == TEXT("Muzzle"))
	{
		ProjectileLifeTime = 0.35f;
		ProjectileMesh->SetVisibility(true);
	}
	else if (EventName == TEXT("CastRelease") || EventName == TEXT("ChannelStart") || EventName == TEXT("ChargeFull"))
	{
		BeamLifeTime = 0.25f;
		BeamMesh->SetVisibility(true);
	}
	else if (EventName == TEXT("CastImpact"))
	{
		BeamLifeTime = 0.1f;
	}
	else if (EventName == TEXT("ChargeRelease"))
	{
		BeamLifeTime = 0.2f;
		BeamMesh->SetVisibility(true);
	}
	else if (EventName == TEXT("ChannelEnd") || EventName == TEXT("ChannelInterrupt") || EventName == TEXT("ChargeCancel"))
	{
		BeamMesh->SetVisibility(false);
	}
	else if (EventName == TEXT("BladeExtend"))
	{
		AnimInstance->bBladeExtended = true;
	}
	else if (EventName == TEXT("BladeRetract"))
	{
		AnimInstance->bBladeExtended = false;
	}
	else if (EventName == TEXT("BlinkTeleport"))
	{
		// The blink teleport is an event, never baked travel.
		UE_LOG(LogMorphRigCmds, Log, TEXT("Operative: blink teleport event"));
	}
	else if (EventName == TEXT("RespawnDone"))
	{
		CellProp->AttachToComponent(OperativeMesh, FAttachmentTransformRules::SnapToTargetNotIncludingScale, TEXT("socket_cell"));
		BeaconProp->AttachToComponent(OperativeMesh, FAttachmentTransformRules::SnapToTargetNotIncludingScale, TEXT("socket_beacon_dock"));
		BeaconProp->SetSimulatePhysics(false);
	}
}

void AOperativeCharacter::UpdateVisuals(float DeltaSeconds)
{
	if (BeamLifeTime > 0.f)
	{
		BeamLifeTime -= DeltaSeconds;
		if (BeamLifeTime <= 0.f)
		{
			BeamMesh->SetVisibility(false);
		}
	}
	if (ProjectileLifeTime > 0.f)
	{
		ProjectileLifeTime -= DeltaSeconds;
		if (ProjectileLifeTime <= 0.f)
		{
			ProjectileMesh->SetVisibility(false);
		}
	}

	// The committed layer owns the body while it is playing.
	if (AnimInstance)
	{
		bCommitted = AnimInstance->Committed.bActive && AnimInstance->Committed.Weight > 0.f;
	}
}

void AOperativeCharacter::SpawnExtraOperatives(int32 Count)
{
	for (AOperativeCharacter* Extra : ExtraOperatives)
	{
		if (Extra)
		{
			Extra->Destroy();
		}
	}
	ExtraOperatives.Reset();

	if (Count <= 0 || !GetWorld())
	{
		return;
	}

	FActorSpawnParameters SpawnParams;
	SpawnParams.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	for (int32 Index = 0; Index < Count; ++Index)
	{
		const FVector Location = GetActorLocation() + FVector(0.f, -220.f * (Index + 1), 0.f);
		AOperativeCharacter* Extra = GetWorld()->SpawnActor<AOperativeCharacter>(AOperativeCharacter::StaticClass(), Location, GetActorRotation(), SpawnParams);
		if (Extra)
		{
			Extra->SetTeam(Team);
			Extra->bShowControlPanel = false;
			Extra->bShowHelpOverlay = false;
			ExtraOperatives.Add(Extra);
		}
	}
}
