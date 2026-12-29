#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "MorphDirector.generated.h"

class AMorphCharacter;
class AMorphGameMode;
class AMorphPlayerController;

/** Scripted demonstrations: the deterministic showcase sequence, recordings, the performance sample,
 *  an automated self-test, the treadmill used by the direction buttons and the animated extra instances. */
UCLASS()
class AMorphDirector : public AActor
{
	GENERATED_BODY()

public:
	AMorphDirector();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	void StartShowcase();
	void StartPerf();
	void StartSelfTest();
	/** Presses the mapped keys and clicks the panel like a user and checks the resulting state. */
	void StartInputTest();
	/** True while the input test runs: the controller must keep listening. */
	bool AllowsPlayerInput() const { return bAllowPlayerInput; }
	void StartCapture(const FString& Kind);
	void Stop();
	bool IsBusy() const { return Mode != EMode::None; }
	FString GetStatus() const { return Status; }
	/** Treadmill: travel in a direction relative to the facing (degrees, + = left). */
	void Drive(float Angle, int32 Gait);
	void StopDriving();
	bool IsDriving() const { return bDriving; }

private:
	enum class EMode : uint8 { None, Showcase, Capture, Perf, Test };
	struct FStep
	{
		float At = 0.f;
		FString Label;
		TFunction<void()> Do;
	};

	EMode Mode = EMode::None;
	TArray<FStep> Steps;
	int32 NextStep = 0;
	float Clock = 0.f;
	float Cursor = 0.f; // build time while composing a script
	float EndAt = 0.f;
	FString Status;
	TArray<FString> Trace;
	FString TracePath;
	bool bDriving = false;
	float DriveAngle = 0.f;
	bool bUsedFixedStep = false;
	double PreviousDelta = 0.0;

	// capture
	FString CaptureKind;
	FString CaptureDir;
	bool bCapturing = false;
	int32 WarmupFrames = 0;
	int32 FrameIndex = 0;
	int32 QuitCountdown = -1;
	bool bCommandLinePending = false;
	bool bAllowPlayerInput = false;
	TSet<FName> Browsed;
	float TurnRate = 0.f;
	float TurnYaw = 0.f;
	float TurnPitch = -4.f;
	float TurnDistance = 520.f;
	float TurnHeight = 0.f;
	TArray<int32> AudioFrames;

	// performance
	struct FFrame { double Frame, Game, Render, Gpu; };
	TArray<FFrame> Samples;
	TArray<FString> PerfRows;
	TArray<FString> PerfSummary;
	int32 PerfPhase = 0;
	double PerfLast = 0.0;
	float PerfClock = 0.f;

	// extra instances
	float ExtraClock = 0.f;
	int32 ExtraStep = 0;

	// self test
	int32 Failures = 0;
	int32 Checks = 0;
	TMap<FName, int32> EventCounts;
	bool bProbe = false;
	bool bWasPlanted[2] = { false, false };
	FVector PlantStart[2];
	float MaxSlip = 0.f, MaxSink = 0.f, MaxFloat = 0.f;
	float StartSlip = 0.f;
	float ProbeTime = 0.f;
	float RestBallHeight = 0.f;
	float RestAnkleHeight = 0.f;
	int32 PlantSamples = 0;

	void RunCommandLine();
	AMorphCharacter* Operative() const;
	AMorphGameMode* Room() const;
	AMorphPlayerController* Controller() const;
	void Begin(EMode NewMode, const FString& Label);
	void Step(const FString& Label, TFunction<void()> Do);
	void Wait(float Seconds) { Cursor += Seconds; }
	void Note(const FString& Text);
	void Finish();
	void Home(float Yaw = 0.f, const FVector& At = FVector(0.f, 0.f, 94.f));
	void Camera(int32 View);
	void ComposeShowcase(bool bCaptions);
	void ComposeTurntable();
	void ComposeFace();
	void ComposeStills();
	void ComposeTest();
	void ComposeInputTest();
	void SendKey(const FKey& Key, bool bPressed);
	void MoveCursor(const FVector2D& Fraction);
	bool Click(const FString& Label);
	void TypeText(const FString& Text);
	void Still(const FString& Name, bool bWithUI = false);
	void Check(const FString& Label, bool bOk, const FString& Detail = FString());
	void Probe();
	void TickPerf(float DeltaSeconds);
	void TickExtras(float DeltaSeconds);
	int32 Count(const TCHAR* Event) const { const int32* N = EventCounts.Find(FName(Event)); return N ? *N : 0; }
};
