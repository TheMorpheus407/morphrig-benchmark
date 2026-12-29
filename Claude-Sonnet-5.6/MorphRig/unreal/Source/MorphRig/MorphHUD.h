#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "MorphHUD.generated.h"

class AMorphCharacter;

/** Canvas overlay: state, clip, time, speed, marker timeline and event log. */
UCLASS()
class AMorphHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void DrawHUD() override;

	bool bShowInfo = true;
	bool bShowLog = true;
	bool bShowHelp = false;
	/** Caption only (used while recording). */
	bool bCompact = false;
	/** Only the caption, at the bottom (neutral turntable). */
	bool bCaptionOnly = false;
	FString Caption;

	static const TCHAR* HelpText;

private:
	void Line(const FString& Text, float X, float Y, const FLinearColor& Color, float Scale = 1.f);
	void Timeline(const AMorphCharacter& Character, float X, float Y, float Width);
	float Smoothed = 0.f;
};
