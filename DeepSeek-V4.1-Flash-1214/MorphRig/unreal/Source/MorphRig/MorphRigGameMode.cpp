#include "MorphRigGameMode.h"
#include "MorphRigPlayerController.h"
#include "MorphRigHUD.h"
#include "OperativeShowcase.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"

AMorphRigGameMode::AMorphRigGameMode()
{
	PlayerControllerClass = AMorphRigPlayerController::StaticClass();
	HUDClass = AMorphRigHUD::StaticClass();
	DefaultPawnClass = nullptr;
}

void AMorphRigGameMode::StartPlay()
{
	Super::StartPlay();
	UWorld* W = GetWorld();
	if (!W) return;
	FActorSpawnParameters P;
	P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	Showcase = W->SpawnActor<AOperativeShowcase>(AOperativeShowcase::StaticClass(), FVector(0, 0, 0), FRotator(0, 0, 0), P);
	APlayerController* PC = W->GetFirstPlayerController();
	if (PC && Showcase)
	{
		if (AMorphRigPlayerController* MPC = Cast<AMorphRigPlayerController>(PC))
		{
			MPC->BindShowcase(Showcase);
		}
		PC->SetViewTargetWithBlend(Showcase, 0.f);
	}
}
