#pragma once
#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/HUD.h"
#include "StudioMode.generated.h"

struct FStudio;

/** The player is the gallery camera. The unit is driven by the stage controller. */
UCLASS()
class AStudioHUD : public AHUD
{
    GENERATED_BODY()
  public:
    virtual void DrawHUD() override;
};

UCLASS()
class AStudioMode : public AGameModeBase
{
    GENERATED_BODY()
  public:
    AStudioMode();
    virtual void BeginPlay() override;
    virtual void Tick(float Dt) override;
    TSharedPtr<FStudio> Stage;
    UPROPERTY(Transient)
    TArray<TObjectPtr<UObject>> Assets;

    template <typename T> T *Retain(T *Object)
    {
        if (Object)
            Assets.Add(Object);
        return Object;
    }
};
