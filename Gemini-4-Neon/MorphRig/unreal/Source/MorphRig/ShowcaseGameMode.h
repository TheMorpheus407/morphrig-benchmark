#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/PlayerController.h"
#include "ShowcaseGameMode.generated.h"

UCLASS()
class MORPHRIG_API AShowcasePlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	virtual void BeginPlay() override;
};

UCLASS()
class MORPHRIG_API AShowcaseGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AShowcaseGameMode();
	virtual void BeginPlay() override;

	FVector GetMovableAimTargetLocation() const;
	void MoveAimTargetBy(const FVector& Delta);

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	static void AddNamedSocket(class USkeletalMesh* Mesh, FName SocketName, FName BoneName, FVector RelLocation);

protected:
	UPROPERTY()
	TObjectPtr<class UStaticMesh> CachedCubeMesh;

	UPROPERTY()
	TObjectPtr<class UStaticMesh> CachedSphereMesh;

	UPROPERTY(Transient)
	TObjectPtr<AActor> MovableAimTarget;

	void BuildNeutralShowcaseRoom();
	AActor* SpawnRoomBlock(const FString& Label, const FVector& Loc, const FRotator& Rot, const FVector& SizeCm, const FLinearColor& Color);
};
