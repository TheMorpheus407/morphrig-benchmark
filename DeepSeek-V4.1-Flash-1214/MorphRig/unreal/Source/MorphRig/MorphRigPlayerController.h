#pragma once
#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "MorphRigPlayerController.generated.h"

class AOperativeShowcase;

UCLASS()
class MORPHRIG_API AMorphRigPlayerController : public APlayerController
{
	GENERATED_BODY()
public:
	AMorphRigPlayerController();
	virtual void PlayerTick(float DeltaTime) override;
	void BindShowcase(AOperativeShowcase* InShowcase) { Showcase = InShowcase; }
	UPROPERTY() TObjectPtr<AOperativeShowcase> Showcase;
private:
	void HandleBrowserInput();
	void HandleGameInput(float DeltaTime);
};
