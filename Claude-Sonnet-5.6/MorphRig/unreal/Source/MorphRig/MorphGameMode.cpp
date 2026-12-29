#line 2 "MorphGameMode.cpp" // __FILE__ without the build machine's directories
#include "MorphGameMode.h"

#include "MorphCharacter.h"
#include "MorphDirector.h"
#include "MorphHUD.h"
#include "MorphPlayerController.h"
#include "MorphTargetActor.h"

#include "Engine/World.h"
#include "GameFramework/PlayerController.h"

namespace
{
	const FVector TargetHomes[3] = { FVector(560.f, -240.f, 140.f), FVector(620.f, 0.f, 105.f), FVector(560.f, 240.f, 195.f) };
}

AMorphGameMode::AMorphGameMode()
{
	DefaultPawnClass = nullptr;
	PlayerControllerClass = AMorphPlayerController::StaticClass();
	HUDClass = AMorphHUD::StaticClass();
}

void AMorphGameMode::StartPlay()
{
	UWorld* World = GetWorld();
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	Operative = World->SpawnActor<AMorphCharacter>(FVector(0.f, 0.f, 94.f), FRotator::ZeroRotator, Params);
	for (const FVector& Home : TargetHomes)
	{
		Targets.Add(World->SpawnActor<AMorphTargetActor>(Home, FRotator::ZeroRotator, Params));
	}
	Director = World->SpawnActor<AMorphDirector>(FVector::ZeroVector, FRotator::ZeroRotator, Params);
	// scripted and player input reach the character in the same frame
	Operative->AddTickPrerequisiteActor(Director);
	if (APlayerController* PC = World->GetFirstPlayerController())
	{
		Operative->AddTickPrerequisiteActor(PC);
	}
	Super::StartPlay();
}

void AMorphGameMode::SetInstanceCount(int32 Count)
{
	Count = FMath::Clamp(Count, 1, 10);
	while (1 + Extras.Num() > Count)
	{
		if (AMorphCharacter* Extra = Extras.Pop())
		{
			Extra->Destroy();
		}
	}
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	while (1 + Extras.Num() < Count)
	{
		// two arcs behind the Operative so that all of them stay in view
		const int32 i = Extras.Num();
		const int32 Row = i / 5;
		const int32 Column = i % 5;
		const FVector At(-170.f - 170.f * Row, (Column - 2) * 150.f + (Row ? 75.f : 0.f), 94.f);
		AMorphCharacter* Extra = GetWorld()->SpawnActor<AMorphCharacter>(At, FRotator::ZeroRotator, Params);
		if (!Extra)
		{
			break;
		}
		Extra->bIsBot = true;
		Extra->SetTeam(i % 2);
		Extras.Add(Extra);
	}
}

void AMorphGameMode::ResetRoom()
{
	if (Operative)
	{
		Operative->ResetCharacter();
		Operative->SetActorLocationAndRotation(FVector(0.f, 0.f, 94.f), FRotator::ZeroRotator);
		Operative->SetFacingYaw(0.f);
	}
	for (int32 i = 0; i < Targets.Num() && i < 3; ++i)
	{
		Targets[i]->SetActorLocation(TargetHomes[i]);
	}
}
