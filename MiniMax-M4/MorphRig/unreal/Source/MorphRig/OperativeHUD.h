// Canvas HUD: state, clip, events, timeline, performance and the overlays.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "OperativeHUD.generated.h"

class AOperativeCharacter;
class UFont;

/** The MorphRig showcase HUD. */
UCLASS()
class MORPHRIG_API AOperativeHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void DrawHUD() override;

protected:
	void DrawStateBlock(AOperativeCharacter* Operative, float& Y);
	void DrawEventBlock(AOperativeCharacter* Operative, float& Y);
	void DrawTimeline(AOperativeCharacter* Operative, float& Y);
	void DrawHelp(AOperativeCharacter* Operative, float& Y);
	void DrawSkeletonOverlay(AOperativeCharacter* Operative);
	void DrawControlOverlay(AOperativeCharacter* Operative);
};
