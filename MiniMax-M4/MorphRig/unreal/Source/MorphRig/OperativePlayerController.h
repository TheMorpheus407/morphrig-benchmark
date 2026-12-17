// Player controller: owns the Slate control panel and the mouse cursor handling.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "OperativePlayerController.generated.h"

class SMorphRigControlPanel;
class AOperativeCharacter;

/** Player controller for the MorphRig showcase. */
UCLASS()
class MORPHRIG_API AOperativePlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	AOperativePlayerController();

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
	virtual void Tick(float DeltaSeconds) override;

	/** The Operative this controller drives. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TObjectPtr<AOperativeCharacter> Operative;

	/** True while the control panel is visible. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	bool bControlPanelVisible = true;

	/** Toggle the Slate control panel. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void ToggleControlPanel();

protected:
	void CreateControlPanel();
	void DestroyControlPanel();

	TSharedPtr<SMorphRigControlPanel> ControlPanelWidget;
};
