// Game mode: spawns the showcase, runs the deterministic sequence and the
// command line driven perf report / frame capture.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "OperativeGameMode.generated.h"

class AOperativeDirector;
class AOperativeCharacter;

/** Game mode of the MorphRig showcase. */
UCLASS()
class MORPHRIG_API AOperativeGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AOperativeGameMode();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

	/** Run the deterministic showcase sequence. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	void StartShowcaseSequence();

	UPROPERTY()
	TObjectPtr<AOperativeDirector> Director;

protected:
	void ParseCommandLine();
	void UpdatePerfReport(float DeltaSeconds);
	void UpdateCapture(float DeltaSeconds);
	void WritePerfReport();

	FString PerfReportSeconds;
	FString CaptureDirectory;
	bool bShowcaseOnStart = false;

	// Perf sampling.
	bool bPerfWarmup = false;
	float PerfWarmupTime = 0.f;
	float PerfSampleTime = 0.f;
	TArray<double> FrameTimes;
	FString PerfCsvPath;
};
