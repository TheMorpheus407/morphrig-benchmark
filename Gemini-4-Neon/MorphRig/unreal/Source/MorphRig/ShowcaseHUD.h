#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "ShowcaseHUD.generated.h"

class AOperativeCharacter;
class UOperativeAnimInstance;

UCLASS()
class MORPHRIG_API AShowcaseHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void DrawHUD() override;

protected:
	int32 ActiveTab = 0; // 0 = Actions & States, 1 = 96-Clip Browser, 2 = Facial Rig Panel
	bool bPanelCollapsed = false;
	FString BrowserSearchText;
	bool bSearchFocused = false;
	int32 BrowserScrollOffset = 0;
	int32 FaceScrollOffset = 0;
	bool bPrevMouseDown = false;

	FVector2D MousePos = FVector2D::ZeroVector;
	bool bMouseDown = false;
	bool bMouseJustClicked = false;

	void PollKeyboardForSearch(APlayerController* PC, AOperativeCharacter* Op);

	bool DrawButton(float X, float Y, float W, float H, const FString& Label, bool bActive = false, FLinearColor Accent = FLinearColor(0.0f, 0.72f, 0.90f, 0.92f));
	bool DrawSlider(float X, float Y, float W, float H, const FString& Label, float& InOutVal, float MinVal, float MaxVal);
	void DrawTelemetryPanel(AOperativeCharacter* Op, UOperativeAnimInstance* Anim);
	void DrawEventFeedAndLegend(AOperativeCharacter* Op, UOperativeAnimInstance* Anim);
	void DrawActionsTab(float PX, float PY, float PW, AOperativeCharacter* Op, UOperativeAnimInstance* Anim);
	void DrawBrowserTab(float PX, float PY, float PW, float PH, AOperativeCharacter* Op, UOperativeAnimInstance* Anim);
	void DrawFacialTab(float PX, float PY, float PW, float PH, AOperativeCharacter* Op, UOperativeAnimInstance* Anim);
};
