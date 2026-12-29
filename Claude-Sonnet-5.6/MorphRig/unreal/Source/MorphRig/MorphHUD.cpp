#line 2 "MorphHUD.cpp" // __FILE__ without the build machine's directories
#include "MorphHUD.h"

#include "MorphCharacter.h"
#include "MorphClipLibrary.h"
#include "MorphGameMode.h"

#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "GameFramework/CharacterMovementComponent.h"

const TCHAR* AMorphHUD::HelpText = TEXT(
	"MOVE      W A S D    Shift sprint    Ctrl walk    Space jump    Q dash    E blink    \\ lock facing\n"
	"AIM       hold Right Mouse: face and aim at the cursor      Left Mouse: shoot (drag a target to move it)\n"
	"COMBAT    1 melee combo   2 shot   3 burst   R reload   4 cast forward   5 cast ground   6 cast self\n"
	"          F channel start/finish   C charge start/release   X interrupt / cancel   G deploy   V uplink\n"
	"REACT     I K J L hit front/back/left/right   U stun   O sleep   ; knockback   ' knockup\n"
	"          P knockdown (Shift: from behind)   Z death (Shift: from behind)   T respawn   Enter reset\n"
	"FLAGS     B root   [ silence   ] disarm   / stasis\n"
	"SOCIAL    7 greet   8 victory   9 defeat   0 speech sample\n"
	"CAMERA    F1 orbit  F2 front  F3 side  F4 top-down  F5 face  F6 hands   Middle drag / arrows orbit   Wheel zoom\n"
	"VIEW      Y team   N outline   M material view   F7 skeleton   , . LOD   - = action rate   H help   Tab panel\n"
	"DEMO      F8 showcase sequence   F10 one / ten instances");

void AMorphHUD::Line(const FString& Text, float X, float Y, const FLinearColor& Color, float Scale)
{
	UFont* Font = GEngine->GetMediumFont();
	DrawText(Text, FLinearColor(0.f, 0.f, 0.f, 0.85f), X + 1.f, Y + 1.f, Font, Scale);
	DrawText(Text, Color, X, Y, Font, Scale);
}

void AMorphHUD::Timeline(const AMorphCharacter& Character, float X, float Y, float Width)
{
	const UMorphClipLibrary* Library = Character.GetLibrary();
	const FMorphClip* Clip = Library ? Library->Find(Character.GetPrimaryClipId()) : nullptr;
	if (!Clip || Clip->Duration <= 0.f)
	{
		return;
	}
	const float Time = Character.GetPrimaryClipTime();
	DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.55f), X - 6.f, Y - 4.f, Width + 12.f, 66.f);
	DrawRect(FLinearColor(0.25f, 0.27f, 0.3f, 1.f), X, Y + 8.f, Width, 4.f);
	DrawRect(FLinearColor(0.1f, 0.75f, 0.85f, 1.f), X, Y + 8.f, Width * FMath::Clamp(Time / Clip->Duration, 0.f, 1.f), 4.f);
	int32 Row = 0;
	for (const FMorphEvent& Event : Clip->Events)
	{
		const float At = X + Width * FMath::Clamp(Event.Time / Clip->Duration, 0.f, 1.f);
		const bool bPassed = Time >= Event.Time;
		const bool bNow = bPassed && Time - Event.Time < 0.25f;
		const FLinearColor Color = bNow ? FLinearColor(1.f, 0.85f, 0.1f) : (bPassed ? FLinearColor(0.6f, 0.9f, 0.6f) : FLinearColor(0.8f, 0.8f, 0.8f));
		DrawRect(Color, At - 1.f, Y, 2.f, 20.f);
		const FString Label = Event.Name.ToString();
		Line(Label, FMath::Min(At - 2.f, X + Width - 7.f * Label.Len()), Y + 20.f + 13.f * (Row % 3), Color, 0.8f);
		++Row;
	}
}

void AMorphHUD::DrawHUD()
{
	Super::DrawHUD();
	AMorphGameMode* Mode = GetWorld()->GetAuthGameMode<AMorphGameMode>();
	AMorphCharacter* Character = Mode ? Mode->GetOperative() : nullptr;
	if (!Character || !Canvas || !GEngine)
	{
		return;
	}
	const float Delta = GetWorld()->GetDeltaSeconds();
	Smoothed = Smoothed <= 0.f ? Delta : FMath::Lerp(Smoothed, Delta, 0.05f);
	const float Duration = Character->GetPrimaryClipDuration();
	const float Time = Character->GetPrimaryClipTime();
	const FString Clip = FString::Printf(TEXT("%s   %.2f / %.2f s   frame %d / %d   rate %.2fx"),
		*Character->GetPrimaryClipId().ToString(), Time, Duration, FMath::RoundToInt(Time * 30.f),
		FMath::RoundToInt(Duration * 30.f), Character->GetPrimaryPlayRate());

	if (bCaptionOnly)
	{
		Line(Caption, 40.f, Canvas->SizeY - 56.f, FLinearColor(0.9f, 0.9f, 0.9f), 1.2f);
		return;
	}
	if (bCompact)
	{
		// top left, clear of the character
		if (!Caption.IsEmpty())
		{
			Line(Caption, 40.f, 34.f, FLinearColor(1.f, 0.85f, 0.4f), 1.6f);
		}
		Line(Clip, 40.f, 66.f, FLinearColor::White, 1.2f);
		Timeline(*Character, 40.f, 94.f, 520.f);
		return;
	}

	if (bShowInfo)
	{
		const FVector Velocity = Character->GetVelocity();
		const FVector Local = Character->GetActorRotation().UnrotateVector(Velocity);
		const float Heading = Velocity.Size2D() > 5.f ? -FMath::RadiansToDegrees(FMath::Atan2(Local.Y, Local.X)) : 0.f;
		const int32 LOD = Character->GetForcedLOD();
		DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.55f), 14.f, 12.f, 640.f, 138.f);
		float Y = 18.f;
		Line(TEXT("MORPHRIG  -  Operative \"Relay\"       H: controls"), 22.f, Y, FLinearColor(0.35f, 0.9f, 1.f), 1.1f);
		Y += 22.f;
		Line(Character->DescribeState(), 22.f, Y, FLinearColor::White);
		Y += 18.f;
		Line(Clip, 22.f, Y, FLinearColor(1.f, 0.9f, 0.55f));
		Y += 18.f;
		Line(FString::Printf(TEXT("speed %.0f cm/s   travel dir %+.0f deg (+left)   facing %.0f   aim yaw %+.0f (+right) pitch %+.0f (+up)"),
			Velocity.Size2D(), Heading, Character->GetActorRotation().Yaw, Character->GetAimYaw(), Character->GetAimPitch()),
			22.f, Y, FLinearColor::White);
		Y += 18.f;
		Line(FString::Printf(TEXT("ammo %d   team %s%s   LOD %s (showing %d)   instances %d   %.1f fps  %.2f ms"),
			Character->GetAmmo(), Character->GetTeam() ? TEXT("B (rings)") : TEXT("A (triangle)"),
			Character->GetOutline() ? TEXT(" + outline") : TEXT(""),
			LOD < 0 ? TEXT("auto") : *FString::FromInt(LOD), Character->GetDisplayedLOD(), Mode->GetInstanceCount(),
			Smoothed > 0.f ? 1.f / Smoothed : 0.f, Smoothed * 1000.f), 22.f, Y, FLinearColor::White);
		Y += 18.f;
		if (!Caption.IsEmpty())
		{
			Line(Caption, 22.f, Y, FLinearColor(1.f, 0.85f, 0.4f));
		}
		Timeline(*Character, 22.f, 162.f, 620.f);
	}

	if (bShowLog)
	{
		const TArray<FMorphLogEntry>& Log = Character->GetLog();
		const int32 Count = FMath::Min(9, Log.Num());
		if (Count > 0)
		{
			const float Top = Canvas->SizeY - 24.f - 16.f * Count;
			DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.5f), 14.f, Top - 6.f, 470.f, 16.f * Count + 12.f);
			for (int32 i = 0; i < Count; ++i)
			{
				const FMorphLogEntry& Entry = Log[Log.Num() - Count + i];
				Line(FString::Printf(TEXT("%7.2f  %s"), Entry.Time, *Entry.Text), 22.f, Top + 16.f * i,
					i == Count - 1 ? FLinearColor(1.f, 0.9f, 0.55f) : FLinearColor(0.85f, 0.85f, 0.85f), 0.9f);
			}
		}
	}

	if (bShowHelp)
	{
		TArray<FString> Rows;
		FString(HelpText).ParseIntoArray(Rows, TEXT("\n"), false);
		const float Height = 20.f * Rows.Num() + 20.f;
		const float Top = (Canvas->SizeY - Height) * 0.5f;
		DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.9f), 160.f, Top, 940.f, Height);
		for (int32 i = 0; i < Rows.Num(); ++i)
		{
			Line(Rows[i], 176.f, Top + 10.f + 20.f * i, FLinearColor::White, 1.05f);
		}
	}
}
