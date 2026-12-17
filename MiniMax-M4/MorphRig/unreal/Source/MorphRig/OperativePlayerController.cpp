// Player controller implementation.
#include "OperativePlayerController.h"

#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Framework/Application/SlateApplication.h"
#include "MorphRigControlPanel.h"
#include "OperativeCharacter.h"
#include "OperativeHUD.h"

AOperativePlayerController::AOperativePlayerController()
{
	PrimaryActorTick.bCanEverTick = true;
}

void AOperativePlayerController::BeginPlay()
{
	Super::BeginPlay();

	Operative = Cast<AOperativeCharacter>(GetPawn());
	CreateControlPanel();
}

void AOperativePlayerController::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	DestroyControlPanel();
	Super::EndPlay(EndPlayReason);
}

void AOperativePlayerController::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	if (!Operative)
	{
		Operative = Cast<AOperativeCharacter>(GetPawn());
	}

	// The control panel is toggled from the character (polled input).
	if (Operative && Operative->bShowControlPanel != bControlPanelVisible)
	{
		bControlPanelVisible = Operative->bShowControlPanel;
		if (bControlPanelVisible)
		{
			CreateControlPanel();
		}
		else
		{
			DestroyControlPanel();
		}
	}
}

void AOperativePlayerController::ToggleControlPanel()
{
	if (Operative)
	{
		Operative->bShowControlPanel = !Operative->bShowControlPanel;
	}
	else
	{
		bControlPanelVisible = !bControlPanelVisible;
	}
}

void AOperativePlayerController::CreateControlPanel()
{
	if (ControlPanelWidget.IsValid() || !GEngine || !GEngine->GameViewport)
	{
		return;
	}

	TSharedRef<SMorphRigControlPanel> Panel = SNew(SMorphRigControlPanel).Operative(Operative);
	ControlPanelWidget = Panel;
	GEngine->GameViewport->AddViewportWidgetContent(ControlPanelWidget.ToSharedRef());
}

void AOperativePlayerController::DestroyControlPanel()
{
	if (ControlPanelWidget.IsValid() && GEngine && GEngine->GameViewport)
	{
		GEngine->GameViewport->RemoveViewportWidgetContent(ControlPanelWidget.ToSharedRef());
	}
	ControlPanelWidget.Reset();
}
