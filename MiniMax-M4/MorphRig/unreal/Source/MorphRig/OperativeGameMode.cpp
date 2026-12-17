// Game mode implementation: showcase sequence, perf report and frame capture.
#include "OperativeGameMode.h"

#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "GenericPlatform/GenericPlatformMisc.h"
#include "HAL/FileManager.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/Parse.h"
#include "RHI.h"
#include "RHIGlobals.h"
#include "UnrealClient.h"

#include "MorphRigManifest.h"
#include "OperativeCharacter.h"
#include "OperativeDirector.h"
#include "OperativeHUD.h"
#include "OperativePlayerController.h"

DEFINE_LOG_CATEGORY_STATIC(LogMorphRigGameMode, Log, All);

AOperativeGameMode::AOperativeGameMode()
{
	PrimaryActorTick.bCanEverTick = true;

	DefaultPawnClass = AOperativeCharacter::StaticClass();
	PlayerControllerClass = AOperativePlayerController::StaticClass();
	HUDClass = AOperativeHUD::StaticClass();
}

void AOperativeGameMode::BeginPlay()
{
	Super::BeginPlay();

	ParseCommandLine();

	FActorSpawnParameters SpawnParams;
	SpawnParams.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	const FVector Location = FVector(0.f, 0.f, 100.f);
	Director = GetWorld()->SpawnActor<AOperativeDirector>(AOperativeDirector::StaticClass(), Location, FRotator::ZeroRotator, SpawnParams);
	if (Director)
	{
		Director->bQuitWhenDone = bShowcaseOnStart;
	}

	if (bShowcaseOnStart)
	{
		StartShowcaseSequence();
	}

	UE_LOG(LogMorphRigGameMode, Log, TEXT("MorphRig: game mode ready (manifest clips: %d)"), UMorphRigManifest::Get()->Clips.Num());
}

void AOperativeGameMode::ParseCommandLine()
{
	const TCHAR* CmdLine = FCommandLine::Get();

	FString Value;
	if (FParse::Value(CmdLine, TEXT("ShowcaseSeq="), Value))
	{
		bShowcaseOnStart = true;
	}
	if (FParse::Param(CmdLine, TEXT("ShowcaseSeq")))
	{
		bShowcaseOnStart = true;
	}

	if (FParse::Value(CmdLine, TEXT("PerfReport="), Value))
	{
		PerfReportSeconds = Value;
		bPerfWarmup = true;
		PerfWarmupTime = 0.f;
		PerfSampleTime = 0.f;
		FrameTimes.Reset();
		PerfCsvPath = FPaths::ProjectSavedDir() / TEXT("Logs") / TEXT("perf_frames.csv");
		IFileManager::Get().MakeDirectory(*FPaths::GetPath(PerfCsvPath), true);
		FFileHelper::SaveStringToFile(TEXT("frame,frame_ms\n"), *PerfCsvPath, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	}

	if (FParse::Value(CmdLine, TEXT("CaptureFrames="), Value))
	{
		CaptureDirectory = Value;
		if (!CaptureDirectory.IsEmpty())
		{
			IFileManager::Get().MakeDirectory(*CaptureDirectory, true);
		}
	}
}

void AOperativeGameMode::StartShowcaseSequence()
{
	if (Director)
	{
		Director->StartSequence();
	}
	else
	{
		UE_LOG(LogMorphRigGameMode, Error, TEXT("MorphRig: no director, cannot run the showcase sequence"));
	}
}

void AOperativeGameMode::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	UpdatePerfReport(DeltaSeconds);
	UpdateCapture(DeltaSeconds);
}

void AOperativeGameMode::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	Super::EndPlay(EndPlayReason);
}

void AOperativeGameMode::UpdateCapture(float DeltaSeconds)
{
	if (CaptureDirectory.IsEmpty())
	{
		return;
	}

	static int32 FrameIndex = 0;
	const FString Filename = FString::Printf(TEXT("%s/frame_%04d"), *CaptureDirectory, FrameIndex++);
	FScreenshotRequest::RequestScreenshot(Filename, /*bInShowUI*/ true, /*bAddUniqueSuffix*/ false);
}

void AOperativeGameMode::UpdatePerfReport(float DeltaSeconds)
{
	if (PerfReportSeconds.IsEmpty())
	{
		return;
	}

	const float Target = FCString::Atof(*PerfReportSeconds);

	if (bPerfWarmup)
	{
		PerfWarmupTime += DeltaSeconds;
		if (PerfWarmupTime < 5.f)
		{
			return;
		}
		bPerfWarmup = false;
		PerfSampleTime = 0.f;
		FrameTimes.Reset();
		UE_LOG(LogMorphRigGameMode, Log, TEXT("MorphRig: perf warmup done, sampling for %.0f s"), Target);
	}

	FrameTimes.Add(DeltaSeconds * 1000.0);
	PerfSampleTime += DeltaSeconds;

	if (!PerfCsvPath.IsEmpty())
	{
		const FString Line = FString::Printf(TEXT("%d,%.4f\n"), FrameTimes.Num() - 1, DeltaSeconds * 1000.0);
		FFileHelper::SaveStringToFile(Line, *PerfCsvPath, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM, &IFileManager::Get(), FILEWRITE_Append);
	}

	if (PerfSampleTime >= Target)
	{
		WritePerfReport();
		UE_LOG(LogMorphRigGameMode, Log, TEXT("MorphRig: perf report written, exiting"));
		FGenericPlatformMisc::RequestExit(false);
	}
}

void AOperativeGameMode::WritePerfReport()
{
	if (FrameTimes.Num() == 0)
	{
		return;
	}

	TArray<double> Sorted = FrameTimes;
	Sorted.Sort();

	auto Percentile = [&Sorted](double P)
	{
		if (Sorted.Num() == 0) { return 0.0; }
		const int32 Index = FMath::Clamp(FMath::FloorToInt(P * (Sorted.Num() - 1)), 0, Sorted.Num() - 1);
		return Sorted[Index];
	};

	double Sum = 0.0;
	for (double Value : FrameTimes) { Sum += Value; }
	const double Average = Sum / FrameTimes.Num();
	const double Median = Percentile(0.5);
	const double P95 = Percentile(0.95);
	const double P99 = Percentile(0.99);

	// CPU model.
	FString CpuModel = TEXT("unknown");
	{
		FString CpuInfo;
		if (FFileHelper::LoadFileToString(CpuInfo, TEXT("/proc/cpuinfo")))
		{
			TArray<FString> Lines;
			CpuInfo.ParseIntoArrayLines(Lines);
			for (const FString& Line : Lines)
			{
				if (Line.StartsWith(TEXT("model name")))
				{
					int32 Colon = 0;
					if (Line.FindChar(TEXT(':'), Colon))
					{
						CpuModel = Line.Mid(Colon + 1).TrimStartAndEnd();
					}
					break;
				}
			}
		}
	}

	const FPlatformMemoryStats MemStats = FPlatformMemory::GetStats();
	const FIntPoint Resolution = (GEngine && GEngine->GameViewport && GEngine->GameViewport->Viewport)
		? GEngine->GameViewport->Viewport->GetSizeXY() : FIntPoint::ZeroValue;

	const FString RhiName = GDynamicRHI ? FString(GDynamicRHI->GetName()) : TEXT("none");

	// The JSON is assembled from short format strings so the checked format
	// string compiler validation stays happy.
	FString Json;
	Json += TEXT("{\n");
	Json += FString::Printf(TEXT("  \"engine_version\": \"%s\",\n"), *FEngineVersion::Current().ToString());
	Json += FString::Printf(TEXT("  \"build\": \"%s\",\n"), FApp::GetBuildVersion());
	Json += FString::Printf(TEXT("  \"rhi\": \"%s\",\n"), *RhiName);
	Json += FString::Printf(TEXT("  \"gpu\": \"%s\",\n"), *GRHIAdapterName);
	Json += FString::Printf(TEXT("  \"gpu_driver\": \"%s\",\n"), *GRHIAdapterInternalDriverVersion);
	Json += FString::Printf(TEXT("  \"cpu\": \"%s\",\n"), *CpuModel);
	Json += FString::Printf(TEXT("  \"ram_gib\": %.2f,\n"), static_cast<double>(MemStats.TotalPhysical) / (1024.0 * 1024.0 * 1024.0));
	Json += FString::Printf(TEXT("  \"resolution\": \"%dx%d\",\n"), Resolution.X, Resolution.Y);
	Json += FString::Printf(TEXT("  \"samples\": %d,\n"), FrameTimes.Num());
	Json += FString::Printf(TEXT("  \"avg_frame_ms\": %.4f,\n"), Average);
	Json += FString::Printf(TEXT("  \"median_frame_ms\": %.4f,\n"), Median);
	Json += FString::Printf(TEXT("  \"p95_frame_ms\": %.4f,\n"), P95);
	Json += FString::Printf(TEXT("  \"p99_frame_ms\": %.4f,\n"), P99);
	Json += FString::Printf(TEXT("  \"min_frame_ms\": %.4f,\n"), Sorted.Num() > 0 ? Sorted[0] : 0.0);
	Json += FString::Printf(TEXT("  \"max_frame_ms\": %.4f,\n"), Sorted.Num() > 0 ? Sorted.Last() : 0.0);
	Json += FString::Printf(TEXT("  \"avg_fps\": %.2f,\n"), Average > 0.0 ? 1000.0 / Average : 0.0);
	Json += FString::Printf(TEXT("  \"median_fps\": %.2f,\n"), Median > 0.0 ? 1000.0 / Median : 0.0);
	Json += FString::Printf(TEXT("  \"p95_fps\": %.2f,\n"), P95 > 0.0 ? 1000.0 / P95 : 0.0);
	Json += TEXT("  \"settings\": { \"forced_lod\": 0, \"instance_count\": 1, \"shadows\": true, \"motion_blur\": false, \"antialiasing\": \"FXAA\" }\n");
	Json += TEXT("}\n");

	const FString Path = FPaths::ProjectSavedDir() / TEXT("Logs") / TEXT("perf_report.json");
	IFileManager::Get().MakeDirectory(*FPaths::GetPath(Path), true);
	FFileHelper::SaveStringToFile(Json, *Path, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);

	UE_LOG(LogMorphRigGameMode, Log, TEXT("MorphRig: perf report -> %s (avg %.3f ms, p95 %.3f ms, p99 %.3f ms)"),
		*Path, Average, P95, P99);
}
