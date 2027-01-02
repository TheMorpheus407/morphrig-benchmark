#pragma once
#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "MorphRigHUD.generated.h"

UCLASS()
class MORPHRIG_API AMorphRigHUD : public AHUD
{
	GENERATED_BODY()
public:
	virtual void DrawHUD() override;
private:
	void DrawPanel(float X, float Y, float W, float H, const FLinearColor& Color);
	void DrawTeamIcon(float X, float Y, float Size, bool bAmber, const FLinearColor& Color);
};
