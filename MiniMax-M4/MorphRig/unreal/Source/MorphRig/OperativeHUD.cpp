// Canvas HUD implementation.
#include "OperativeHUD.h"

#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "MorphRigAnimInstance.h"
#include "MorphRigHelpText.h"
#include "MorphRigManifest.h"
#include "OperativeCharacter.h"

namespace
{
	const FLinearColor GTextColor(0.9f, 0.95f, 1.f, 1.f);
	const FLinearColor GAccentColor(0.2f, 0.9f, 1.f, 1.f);
	const FLinearColor GEventColor(1.f, 0.8f, 0.2f, 1.f);
}

void AOperativeHUD::DrawHUD()
{
	Super::DrawHUD();

	AOperativeCharacter* Operative = Cast<AOperativeCharacter>(GetOwningPawn());
	if (!Operative || !Canvas)
	{
		return;
	}

	UOperativeAnimInstance* Anim = Operative->AnimInstance;
	if (!Anim)
	{
		return;
	}

	const float PanelX = 24.f;
	float Y = 24.f;

	DrawText(TEXT("MORPHRIG OPERATIVE"), GTextColor, PanelX, Y, GEngine->GetMediumFont());
	Y += 26.f;

	DrawStateBlock(Operative, Y);
	Y += 12.f;

	DrawTimeline(Operative, Y);
	Y += 26.f;

	DrawEventBlock(Operative, Y);
	Y += 12.f;

	// --- performance ---------------------------------------------------
	const float DeltaTime = GetWorld() ? GetWorld()->GetDeltaSeconds() : 0.f;
	const float FPS = (DeltaTime > 0.f) ? (1.f / DeltaTime) : 0.f;
	const float FrameMs = DeltaTime * 1000.f;
	const FIntPoint ViewSize = (GEngine && GEngine->GameViewport && GEngine->GameViewport->Viewport)
		? GEngine->GameViewport->Viewport->GetSizeXY() : FIntPoint::ZeroValue;
	DrawText(FString::Printf(TEXT("FPS %.1f   frame %.2f ms   resolution %dx%d"), FPS, FrameMs, ViewSize.X, ViewSize.Y),
		FLinearColor(0.7f, 0.8f, 0.9f, 1.f), PanelX, Y, GEngine->GetSmallFont());
	Y += 18.f;

	// --- overlays ------------------------------------------------------
	if (Operative->bShowSkeletonOverlay)
	{
		DrawSkeletonOverlay(Operative);
	}
	if (Operative->bShowControlOverlay)
	{
		DrawControlOverlay(Operative);
	}

	// --- help ----------------------------------------------------------
	if (Operative->bShowHelpOverlay)
	{
		DrawHelp(Operative, Y);
	}
}

void AOperativeHUD::DrawStateBlock(AOperativeCharacter* Operative, float& Y)
{
	UOperativeAnimInstance* Anim = Operative->AnimInstance;
	if (!Anim)
	{
		return;
	}

	DrawText(FString::Printf(TEXT("STATE  %s"), *Anim->StateLabel), GAccentColor, 24.f, Y, GEngine->GetSmallFont());
	Y += 16.f;

	DrawText(FString::Printf(TEXT("CLIP   %s"), *Anim->ActiveClipId), GTextColor, 24.f, Y, GEngine->GetSmallFont());
	Y += 16.f;

	DrawText(FString::Printf(TEXT("TIME   %.3f / %.3f s     rate %.2fx"),
		Anim->ActiveClipTime, Anim->ActiveClipDuration, Anim->ActiveClipPlaybackRate), GTextColor, 24.f, Y, GEngine->GetSmallFont());
	Y += 16.f;

	DrawText(FString::Printf(TEXT("MOVE   %.0f cm/s   aim %.0f / %.0f deg   team %s   LOD %d   instances %d"),
		Anim->SpeedCmS, Anim->AimYawDeg, Anim->AimPitchDeg,
		Operative->Team == EOperativeTeam::TeamA ? TEXT("A") : TEXT("B"),
		Operative->ForcedLOD, Operative->InstanceCount), GTextColor, 24.f, Y, GEngine->GetSmallFont());
	Y += 16.f;

	DrawText(FString::Printf(TEXT("VIEW   %s%s"),
		*UEnum::GetValueAsString(Operative->ViewMode),
		Operative->bOutlineEnabled ? TEXT("   outline ON") : TEXT("")), GTextColor, 24.f, Y, GEngine->GetSmallFont());
	Y += 16.f;
}

void AOperativeHUD::DrawTimeline(AOperativeCharacter* Operative, float& Y)
{
	UOperativeAnimInstance* Anim = Operative->AnimInstance;
	if (!Anim)
	{
		return;
	}

	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	const FMorphRigClipMeta* Clip = Manifest->FindClip(Anim->ActiveClipId);
	const float BarWidth = 420.f;
	const float BarHeight = 16.f;
	const float X = 24.f;

	DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.5f), X, Y, BarWidth, BarHeight);

	if (Clip && Clip->DurationS > 0.f)
	{
		for (const FMorphRigEvent& Event : Clip->Events)
		{
			const float MarkerX = X + BarWidth * FMath::Clamp(Event.TimeS / Clip->DurationS, 0.f, 1.f);
			DrawRect(FLinearColor(1.f, 0.8f, 0.2f, 0.9f), MarkerX - 1.f, Y - 3.f, 2.f, BarHeight + 6.f);
		}

		const float Progress = FMath::Clamp(Anim->ActiveClipTime / Clip->DurationS, 0.f, 1.f);
		DrawRect(FLinearColor(0.2f, 0.9f, 1.f, 1.f), X + BarWidth * Progress - 1.f, Y - 4.f, 2.f, BarHeight + 8.f);
	}
	else
	{
		DrawText(TEXT("no timeline (static pose)"), FLinearColor(0.6f, 0.7f, 0.8f, 1.f), X + 4.f, Y, GEngine->GetSmallFont());
	}

	Y += BarHeight + 4.f;
}

void AOperativeHUD::DrawEventBlock(AOperativeCharacter* Operative, float& Y)
{
	UOperativeAnimInstance* Anim = Operative->AnimInstance;
	if (!Anim)
	{
		return;
	}

	DrawText(TEXT("EVENTS"), GEventColor, 24.f, Y, GEngine->GetSmallFont());
	Y += 16.f;

	const int32 Count = FMath::Min(Anim->EventLog.Num(), 6);
	for (int32 Index = Anim->EventLog.Num() - Count; Index < Anim->EventLog.Num(); ++Index)
	{
		if (!Anim->EventLog.IsValidIndex(Index)) { continue; }
		const FMorphRigEventLogEntry& Entry = Anim->EventLog[Index];
		DrawText(FString::Printf(TEXT("  %-16s %-22s %.3f s"), *Entry.EventName, *Entry.ClipId, Entry.TimeS),
			FLinearColor(0.85f, 0.9f, 0.95f, 1.f), 24.f, Y, GEngine->GetSmallFont());
		Y += 14.f;
	}
}

void AOperativeHUD::DrawHelp(AOperativeCharacter* Operative, float& Y)
{
	const float X = 520.f;
	float HelpY = 24.f;

	DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.45f), X - 12.f, HelpY - 8.f, 700.f, 16.f * (AOperativeCharacter::GetHelpLineCount() + 1));

	DrawText(TEXT("CONTROLS (F1 toggles this overlay)"), GAccentColor, X, HelpY, GEngine->GetSmallFont());
	HelpY += 18.f;

	for (int32 Index = 0; Index < AOperativeCharacter::GetHelpLineCount(); ++Index)
	{
		DrawText(MorphRigHelp::Lines[Index], FLinearColor(0.85f, 0.9f, 0.95f, 1.f), X, HelpY, GEngine->GetSmallFont());
		HelpY += 14.f;
	}
}

void AOperativeHUD::DrawSkeletonOverlay(AOperativeCharacter* Operative)
{
	USkeletalMeshComponent* Mesh = Operative->OperativeMesh;
	if (!Mesh || !Mesh->GetSkeletalMeshAsset() || !Canvas)
	{
		return;
	}

	const FReferenceSkeleton& RefSkeleton = Mesh->GetSkeletalMeshAsset()->GetRefSkeleton();
	const int32 NumBones = RefSkeleton.GetNum();

	TArray<FVector2D> ScreenPoints;
	ScreenPoints.Reserve(NumBones);

	for (int32 Index = 0; Index < NumBones; ++Index)
	{
		const FVector World = Mesh->GetBoneTransform(Index).GetLocation();
		FVector2D Screen(-100000.f, -100000.f);
		UGameplayStatics::ProjectWorldToScreen(GetOwningPlayerController(), World, Screen, true);
		ScreenPoints.Add(Screen);
	}

	for (int32 Index = 0; Index < NumBones; ++Index)
	{
		const int32 Parent = RefSkeleton.GetParentIndex(Index);
		if (Parent == INDEX_NONE || !ScreenPoints.IsValidIndex(Index) || !ScreenPoints.IsValidIndex(Parent))
		{
			continue;
		}
		if (ScreenPoints[Index].X < -5000.f || ScreenPoints[Parent].X < -5000.f)
		{
			continue;
		}
		DrawLine(ScreenPoints[Parent].X, ScreenPoints[Parent].Y, ScreenPoints[Index].X, ScreenPoints[Index].Y,
			FLinearColor(0.3f, 1.f, 0.5f, 0.8f), 1.f);
	}
}

void AOperativeHUD::DrawControlOverlay(AOperativeCharacter* Operative)
{
	if (!Canvas || !Operative->AnimInstance)
	{
		return;
	}

	for (int32 Side = 0; Side < 2; ++Side)
	{
		const FMorphRigFootTarget& Target = Operative->AnimInstance->FootTargets[Side];
		if (!Target.bValid)
		{
			continue;
		}
		FVector2D Screen;
		if (UGameplayStatics::ProjectWorldToScreen(GetOwningPlayerController(), Target.WorldLocation, Screen, true))
		{
			DrawRect(FLinearColor(1.f, 0.4f, 0.2f, 1.f), Screen.X - 4.f, Screen.Y - 4.f, 8.f, 8.f);
		}
	}

	if (Operative->AnimInstance->bHasLookAtTarget)
	{
		FVector2D Screen;
		if (UGameplayStatics::ProjectWorldToScreen(GetOwningPlayerController(), Operative->AnimInstance->LookAtTarget, Screen, true))
		{
			DrawRect(FLinearColor(1.f, 0.9f, 0.2f, 1.f), Screen.X - 6.f, Screen.Y - 6.f, 12.f, 12.f);
		}
	}
}
