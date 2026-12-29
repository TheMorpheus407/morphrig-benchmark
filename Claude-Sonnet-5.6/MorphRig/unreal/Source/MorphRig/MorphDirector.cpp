#line 2 "MorphDirector.cpp" // __FILE__ without the build machine's directories
#include "MorphDirector.h"

#include "MorphCharacter.h"
#include "MorphClipLibrary.h"
#include "MorphGameMode.h"
#include "MorphHUD.h"
#include "MorphPanel.h"
#include "MorphPlayerController.h"
#include "MorphRig.h"
#include "MorphTargetActor.h"

#include "Animation/AnimSequence.h"
#include "Components/CapsuleComponent.h"
#include "DynamicRHI.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/SkeletalMesh.h"
#include "EngineUtils.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "InputKeyEventArgs.h"
#include "HAL/IConsoleManager.h"
#include "HAL/PlatformMemory.h"
#include "HAL/PlatformMisc.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "RHI.h"
#include "RenderTimer.h"
#include "UnrealClient.h"

namespace
{
	void Console(const TCHAR* Name, const TCHAR* Value)
	{
		if (IConsoleVariable* Variable = IConsoleManager::Get().FindConsoleVariable(Name))
		{
			Variable->Set(Value, ECVF_SetByConsole);
		}
	}

	FString OutputDir(const TCHAR* Sub)
	{
		FString Dir;
		if (!FParse::Value(FCommandLine::Get(), TEXT("MorphOut="), Dir))
		{
			Dir = FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("MorphShowcase"));
		}
		return Dir / Sub;
	}
}

AMorphDirector::AMorphDirector()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bTickEvenWhenPaused = true;
}

AMorphGameMode* AMorphDirector::Room() const
{
	return GetWorld()->GetAuthGameMode<AMorphGameMode>();
}

AMorphCharacter* AMorphDirector::Operative() const
{
	const AMorphGameMode* GameMode = Room();
	return GameMode ? GameMode->GetOperative() : nullptr;
}

AMorphPlayerController* AMorphDirector::Controller() const
{
	return Cast<AMorphPlayerController>(GetWorld()->GetFirstPlayerController());
}

void AMorphDirector::BeginPlay()
{
	Super::BeginPlay();
	bCommandLinePending = true;
}

void AMorphDirector::RunCommandLine()
{
	FString Kind;
	if (FParse::Value(FCommandLine::Get(), TEXT("MorphCapture="), Kind))
	{
		StartCapture(Kind);
	}
	else if (FParse::Param(FCommandLine::Get(), TEXT("MorphPerf")))
	{
		StartPerf();
	}
	else if (FParse::Param(FCommandLine::Get(), TEXT("MorphTest")))
	{
		StartSelfTest();
	}
	else if (FParse::Param(FCommandLine::Get(), TEXT("MorphInputTest")))
	{
		StartInputTest();
	}
	else if (FParse::Param(FCommandLine::Get(), TEXT("MorphShowcase")))
	{
		StartShowcase();
	}
}

void AMorphDirector::Note(const FString& Text)
{
	const FString Line = FString::Printf(TEXT("t=%8.3f  %s"), Clock, *Text);
	Trace.Add(Line);
	UE_LOG(LogMorph, Display, TEXT("TRACE %s"), *Line);
}

void AMorphDirector::Step(const FString& Label, TFunction<void()> Do)
{
	Steps.Add({ Cursor, Label, MoveTemp(Do) });
}

void AMorphDirector::Home(float Yaw, const FVector& At)
{
	if (AMorphCharacter* C = Operative())
	{
		C->SetMoveInput(FVector::ZeroVector);
		C->GetCharacterMovement()->StopMovementImmediately();
		C->SetActorLocationAndRotation(At, FRotator(0.f, Yaw, 0.f), false, nullptr, ETeleportType::TeleportPhysics);
		C->SetFacingYaw(Yaw);
		C->SetFaceMovement(false);
		C->ResetSecondary();
	}
}

void AMorphDirector::Camera(int32 View)
{
	if (AMorphPlayerController* PC = Controller())
	{
		PC->SelectCamera(static_cast<EMorphCamera>(View));
	}
}

void AMorphDirector::Begin(EMode NewMode, const FString& Label)
{
	Stop();
	Mode = NewMode;
	Status = Label;
	Steps.Reset();
	Trace.Reset();
	NextStep = 0;
	Clock = 0.f;
	Cursor = 0.f;
	EventCounts.Reset();
	if (AMorphGameMode* G = Room())
	{
		G->ResetRoom();
	}
	if (AMorphCharacter* C = Operative())
	{
		C->SetActionRate(1.f);
		C->SetTeam(0);
		C->SetOutline(false);
		C->SetViewMode(EMorphViewMode::Textured);
		C->SetForcedLOD(-1);
		C->SetGait(1);
		C->OnTrace = [this](const FString& Text)
		{
			Note(TEXT("    ") + Text);
			FString Clip, Event, Rest;
			if (Text.Split(TEXT(": "), &Clip, &Rest) && Rest.Split(TEXT(" @"), &Event, nullptr))
			{
				EventCounts.FindOrAdd(FName(*Event))++;
			}
		};
	}
	// identical simulation steps on every run
	if (!FApp::IsBenchmarking() && NewMode != EMode::Perf)
	{
		bUsedFixedStep = true;
		PreviousDelta = FApp::GetFixedDeltaTime();
		FApp::SetUseFixedTimeStep(true);
		FApp::SetFixedDeltaTime(1.0 / 60.0);
		Console(TEXT("t.MaxFPS"), TEXT("60"));
	}
}

void AMorphDirector::Finish()
{
	const EMode Done = Mode;
	Note(TEXT("end of script"));
	if (Done == EMode::Test)
	{
		Note(FString::Printf(TEXT("SELFTEST %s: %d checks, %d failures"), Failures ? TEXT("FAILED") : TEXT("PASSED"), Checks, Failures));
	}
	if (!TracePath.IsEmpty())
	{
		FFileHelper::SaveStringArrayToFile(Trace, *TracePath);
		UE_LOG(LogMorph, Display, TEXT("Trace written to %s"), *TracePath);
	}
	Mode = EMode::None;
	bAllowPlayerInput = false;
	Status = FString::Printf(TEXT("finished, trace in %s"), *TracePath);
	if (AMorphCharacter* C = Operative())
	{
		C->OnTrace = nullptr;
		C->SetMoveInput(FVector::ZeroVector);
	}
	bDriving = false;
	if (bUsedFixedStep)
	{
		bUsedFixedStep = false;
		FApp::SetUseFixedTimeStep(false);
		FApp::SetFixedDeltaTime(PreviousDelta);
		Console(TEXT("t.MaxFPS"), TEXT("0"));
	}
	if (AMorphPlayerController* PC = Controller())
	{
		if (AMorphHUD* HUD = PC->GetHUD<AMorphHUD>())
		{
			HUD->Caption.Empty();
		}
	}
	const bool bBatch = bCapturing || FParse::Param(FCommandLine::Get(), TEXT("MorphExit"));
	if (bCapturing)
	{
		bCapturing = false;
		FString Audio;
		for (int32 Frame : AudioFrames)
		{
			Audio += FString::Printf(TEXT("%d\n"), Frame);
		}
		FFileHelper::SaveStringToFile(Audio, *(CaptureDir / TEXT("audio_frames.txt")));
		UE_LOG(LogMorph, Display, TEXT("Captured %d frames in %s"), FrameIndex, *CaptureDir);
	}
	if (bBatch)
	{
		QuitCountdown = 60;
	}
}

void AMorphDirector::Stop()
{
	if (Mode != EMode::None)
	{
		Finish();
	}
}

void AMorphDirector::Drive(float Angle, int32 Gait)
{
	bDriving = true;
	DriveAngle = Angle;
	if (AMorphCharacter* C = Operative())
	{
		C->SetGait(Gait);
		C->SetFaceMovement(false);
	}
}

void AMorphDirector::StopDriving()
{
	bDriving = false;
	if (AMorphCharacter* C = Operative())
	{
		C->SetMoveInput(FVector::ZeroVector);
	}
}

// ---------------------------------------------------------------- showcase
void AMorphDirector::ComposeShowcase(bool bCaptions)
{
	const auto Say = [this, bCaptions](const FString& Text)
	{
		Step(Text, [this, Text]()
		{
			Status = Text;
			if (AMorphPlayerController* PC = Controller())
			{
				if (AMorphHUD* HUD = PC->GetHUD<AMorphHUD>())
				{
					HUD->Caption = Text;
				}
			}
		});
	};
	const auto Do = [this](const TCHAR* Label, TFunction<void(AMorphCharacter&)> Action)
	{
		Step(Label, [this, Action]()
		{
			if (AMorphCharacter* C = Operative())
			{
				Action(*C);
			}
		});
	};
	const auto View = [this](EMorphCamera Which) { Step(TEXT("camera"), [this, Which]() { Camera(int32(Which)); }); };
	const auto Recenter = [this](float Yaw = 0.f) { Step(TEXT("recentre"), [this, Yaw]() { Home(Yaw); }); };
	// long straight runs start further back, in the lane between two targets
	const auto Lane = [this](float X) { Step(TEXT("recentre"), [this, X]() { Home(0.f, FVector(X, 125.f, 94.f)); }); };
	const auto Aim = [this](int32 Target)
	{
		Step(TEXT("aim"), [this, Target]()
		{
			AMorphCharacter* C = Operative();
			AMorphGameMode* G = Room();
			if (C && G && G->GetTargets().IsValidIndex(Target))
			{
				const FVector Point = G->GetTargets()[Target]->GetActorLocation();
				C->SetAimPoint(Point);
				C->SetAimHeld(true);
				C->SetFacingYaw((Point - C->GetActorLocation()).Rotation().Yaw);
			}
		});
	};
	const auto NoAim = [this]()
	{
		Step(TEXT("stop aiming"), [this]()
		{
			if (AMorphCharacter* C = Operative())
			{
				C->SetAimHeld(false);
				C->SetAimAngles(0.f, 0.f);
				C->SetFacingYaw(0.f);
			}
		});
	};

	View(EMorphCamera::Orbit);
	Say(TEXT("Idle"));
	Wait(1.5f);
	Do(TEXT("greet"), [](AMorphCharacter& C) { C.RequestSocial(TEXT("greet")); });
	Wait(2.6f);

	// ---- eight way walk and run with fixed facing
	static const TCHAR* Names[8] = { TEXT("forward"), TEXT("forward-left"), TEXT("left"), TEXT("back-left"), TEXT("back"),
		TEXT("back-right"), TEXT("right"), TEXT("forward-right") };
	for (int32 Gait = 0; Gait < 2; ++Gait)
	{
		View(Gait == 0 ? EMorphCamera::Orbit : EMorphCamera::TopDown);
		for (int32 D = 0; D < 8; ++D)
		{
			Say(FString::Printf(TEXT("%s %s (facing held)"), Gait ? TEXT("Run") : TEXT("Walk"), Names[D]));
			Step(TEXT("drive"), [this, D, Gait]() { Drive(45.f * D, Gait); });
			Wait(Gait ? 0.85f : 1.05f);
		}
		Step(TEXT("stop"), [this]() { StopDriving(); });
		Wait(0.9f);
		Recenter();
	}
	View(EMorphCamera::Side);
	Lane(-600.f);
	Say(TEXT("Start, sprint, stop"));
	Wait(0.3f);
	Step(TEXT("sprint"), [this]() { Drive(0.f, 2); });
	Wait(1.9f);
	Step(TEXT("release"), [this]() { StopDriving(); });
	Wait(1.3f);
	Recenter();
	View(EMorphCamera::Orbit);
	Say(TEXT("Turn in place"));
	Do(TEXT("face left"), [](AMorphCharacter& C) { C.SetFacingYaw(-90.f); });
	Wait(1.1f);
	Do(TEXT("face front"), [](AMorphCharacter& C) { C.SetFacingYaw(0.f); });
	Wait(1.1f);
	Say(TEXT("180 degree pivot while running"));
	View(EMorphCamera::TopDown);
	Do(TEXT("run"), [](AMorphCharacter& C) { C.SetGait(1); C.SetFaceMovement(true); C.SetMoveInput(FVector(1, 0, 0)); });
	Wait(1.0f);
	Do(TEXT("reverse"), [](AMorphCharacter& C) { C.SetMoveInput(FVector(-1, 0.02, 0)); });
	Wait(1.4f);
	Do(TEXT("halt"), [](AMorphCharacter& C) { C.SetMoveInput(FVector::ZeroVector); });
	Wait(1.2f);
	Recenter();

	// ---- airborne and mobility
	View(EMorphCamera::Side);
	Say(TEXT("Jump"));
	Do(TEXT("jump"), [](AMorphCharacter& C) { C.RequestJump(); });
	Wait(2.0f);
	Say(TEXT("Long fall and heavy landing"));
	Do(TEXT("drop"), [](AMorphCharacter& C) { C.Drop(520.f); });
	Wait(3.0f);
	Say(TEXT("Dash forward / back / left / right (2 m root motion)"));
	View(EMorphCamera::Orbit);
	for (int32 D = 0; D < 4; ++D)
	{
		Do(TEXT("dash"), [D](AMorphCharacter& C) { C.RequestDash(D); });
		Wait(0.9f);
	}
	Say(TEXT("Blink"));
	Do(TEXT("blink"), [](AMorphCharacter& C) { C.RequestBlink(); });
	Wait(1.4f);
	Recenter();

	// ---- ranged, layered over movement
	View(EMorphCamera::Orbit);
	Say(TEXT("Aim and fire while strafing"));
	Aim(1);
	Wait(0.6f);
	Step(TEXT("strafe left"), [this]() { Drive(90.f, 0); });
	Do(TEXT("fire"), [](AMorphCharacter& C) { C.RequestRanged(false); });
	Wait(0.7f);
	Aim(0);
	Wait(0.3f);
	Do(TEXT("burst"), [](AMorphCharacter& C) { C.RequestRanged(true); });
	Wait(0.9f);
	Step(TEXT("strafe right"), [this]() { Drive(-90.f, 0); });
	Aim(2);
	Wait(0.4f);
	Do(TEXT("fire"), [](AMorphCharacter& C) { C.RequestRanged(false); });
	Wait(0.6f);
	Do(TEXT("burst (0.5x)"), [](AMorphCharacter& C) { C.SetActionRate(0.5f); C.RequestRanged(false); });
	Wait(1.0f);
	Do(TEXT("rate 1x"), [](AMorphCharacter& C) { C.SetActionRate(1.f); });
	Step(TEXT("stop"), [this]() { StopDriving(); });
	NoAim();
	Wait(0.6f);
	Recenter();
	View(EMorphCamera::Hands);
	Say(TEXT("Reload: emitter cell out, turned, reseated"));
	Do(TEXT("reload"), [](AMorphCharacter& C) { C.RequestReload(); });
	Wait(2.5f);

	// ---- melee
	View(EMorphCamera::Orbit);
	Say(TEXT("Melee combo"));
	Do(TEXT("melee"), [](AMorphCharacter& C) { C.RequestMelee(); });
	Wait(0.45f);
	Do(TEXT("melee"), [](AMorphCharacter& C) { C.RequestMelee(); });
	Wait(0.75f);
	Do(TEXT("melee"), [](AMorphCharacter& C) { C.RequestMelee(); });
	Wait(2.1f);
	Say(TEXT("Melee at 1.5x action rate"));
	Do(TEXT("melee fast"), [](AMorphCharacter& C) { C.SetActionRate(1.5f); C.RequestMelee(); });
	Wait(1.0f);
	Do(TEXT("rate 1x"), [](AMorphCharacter& C) { C.SetActionRate(1.f); });

	// ---- casts, channel, charge
	Say(TEXT("Directional cast while walking"));
	Aim(1);
	Step(TEXT("walk"), [this]() { Drive(0.f, 0); });
	Wait(0.4f);
	Do(TEXT("cast"), [](AMorphCharacter& C) { C.RequestCast(0); });
	Wait(1.3f);
	Step(TEXT("stop"), [this]() { StopDriving(); });
	NoAim();
	Wait(0.6f);
	Recenter();
	Say(TEXT("Ground cast, self cast"));
	Do(TEXT("cast ground"), [](AMorphCharacter& C) { C.RequestCast(1); });
	Wait(1.6f);
	Do(TEXT("cast self"), [](AMorphCharacter& C) { C.RequestCast(2); });
	Wait(1.5f);
	Say(TEXT("Channel: start, sustain, finish"));
	Aim(1);
	Do(TEXT("channel"), [](AMorphCharacter& C) { C.RequestChannel(); });
	Wait(1.8f);
	Do(TEXT("finish"), [](AMorphCharacter& C) { C.RequestChannel(); });
	Wait(1.1f);
	Say(TEXT("Channel interrupted midway"));
	Do(TEXT("channel"), [](AMorphCharacter& C) { C.RequestChannel(); });
	Wait(1.1f);
	Do(TEXT("interrupt"), [](AMorphCharacter& C) { C.InterruptChannelOrCharge(); });
	Wait(1.0f);
	Say(TEXT("Charge: hold and release"));
	Do(TEXT("charge"), [](AMorphCharacter& C) { C.RequestCharge(); });
	Wait(2.0f);
	Do(TEXT("release"), [](AMorphCharacter& C) { C.RequestCharge(); });
	Wait(1.2f);
	Say(TEXT("Charge: cancel"));
	Do(TEXT("charge"), [](AMorphCharacter& C) { C.RequestCharge(); });
	Wait(1.2f);
	Do(TEXT("cancel"), [](AMorphCharacter& C) { C.InterruptChannelOrCharge(); });
	Wait(1.0f);
	NoAim();
	Wait(0.4f);
	Recenter();

	// ---- props
	Say(TEXT("Deploy the beacon"));
	Do(TEXT("deploy"), [](AMorphCharacter& C) { C.RequestDeploy(); });
	Wait(2.3f);
	Say(TEXT("Uplink: start, sustain, complete"));
	Do(TEXT("uplink"), [](AMorphCharacter& C) { C.RequestUplink(); });
	Wait(5.3f);
	Say(TEXT("Uplink cancelled"));
	Do(TEXT("uplink"), [](AMorphCharacter& C) { C.RequestUplink(); });
	Wait(1.6f);
	Do(TEXT("cancel"), [](AMorphCharacter& C) { C.InterruptChannelOrCharge(); });
	Wait(1.0f);

	// ---- reactions and disables
	Lane(-420.f);
	Say(TEXT("Additive hits while walking: front, back, left, right"));
	Step(TEXT("walk"), [this]() { Drive(0.f, 0); });
	static const TCHAR* HitNames[4] = { TEXT("f"), TEXT("b"), TEXT("l"), TEXT("r") };
	for (int32 i = 0; i < 4; ++i)
	{
		Wait(0.7f);
		Do(TEXT("hit"), [i](AMorphCharacter& C) { C.RequestHit(FName(HitNames[i])); });
	}
	Wait(0.7f);
	Step(TEXT("stop"), [this]() { StopDriving(); });
	Wait(0.8f);
	Recenter();
	Say(TEXT("Stun"));
	Do(TEXT("stun"), [](AMorphCharacter& C) { C.RequestStun(); });
	Wait(4.6f);
	Say(TEXT("Knockback (host controlled travel)"));
	Do(TEXT("knockback"), [](AMorphCharacter& C) { C.RequestKnockback(); });
	Wait(1.5f);
	Say(TEXT("Knock-up and heavy landing"));
	View(EMorphCamera::Side);
	Do(TEXT("knockup"), [](AMorphCharacter& C) { C.RequestKnockup(); });
	Wait(3.0f);
	Recenter();
	Say(TEXT("Knockdown from the front, prone, get up"));
	Do(TEXT("knockdown front"), [](AMorphCharacter& C) { C.RequestKnockdown(true); });
	Wait(5.0f);
	Say(TEXT("Knockdown from behind"));
	Do(TEXT("knockdown back"), [](AMorphCharacter& C) { C.RequestKnockdown(false); });
	Wait(5.0f);
	Say(TEXT("Sleep, woken by damage"));
	View(EMorphCamera::Orbit);
	Do(TEXT("sleep"), [](AMorphCharacter& C) { C.RequestSleep(); });
	Wait(4.5f);
	Do(TEXT("damage"), [](AMorphCharacter& C) { C.RequestHit(TEXT("f")); });
	Wait(3.0f);
	Say(TEXT("Status flags: rooted can still cast, silenced cannot"));
	Do(TEXT("root"), [](AMorphCharacter& C) { C.bRooted = true; C.SetMoveInput(FVector(1, 0, 0)); C.RequestCast(2); });
	Wait(1.4f);
	Do(TEXT("silence"), [](AMorphCharacter& C) { C.bRooted = false; C.SetMoveInput(FVector::ZeroVector); C.bSilenced = true; C.RequestCast(2); });
	Wait(0.8f);
	Say(TEXT("Stasis holds the pose"));
	Do(TEXT("cast"), [](AMorphCharacter& C) { C.bSilenced = false; C.RequestCast(2); });
	Wait(0.5f);
	Do(TEXT("stasis on"), [](AMorphCharacter& C) { C.bStasis = true; });
	Wait(1.2f);
	Do(TEXT("stasis off"), [](AMorphCharacter& C) { C.bStasis = false; });
	Wait(1.2f);

	// ---- death and respawn
	Say(TEXT("Death during a cast, then respawn"));
	Do(TEXT("cast"), [](AMorphCharacter& C) { C.RequestCast(1); });
	Wait(0.45f);
	Do(TEXT("death front"), [](AMorphCharacter& C) { C.RequestDeath(true); });
	Wait(3.2f);
	Do(TEXT("second death is ignored"), [](AMorphCharacter& C) { C.RequestDeath(false); C.RequestStun(); });
	Wait(0.6f);
	Do(TEXT("respawn"), [](AMorphCharacter& C) { C.RequestRespawn(); });
	Wait(3.4f);
	Recenter();
	Say(TEXT("Death during a jump, then respawn"));
	View(EMorphCamera::Side);
	Do(TEXT("jump"), [](AMorphCharacter& C) { C.RequestJump(); });
	Wait(0.7f);
	Do(TEXT("death back"), [](AMorphCharacter& C) { C.RequestDeath(false); });
	Wait(3.4f);
	Do(TEXT("respawn"), [](AMorphCharacter& C) { C.RequestRespawn(); });
	Wait(3.4f);
	Recenter();

	// ---- social, speech
	View(EMorphCamera::Orbit);
	Say(TEXT("Victory and defeat"));
	Do(TEXT("victory"), [](AMorphCharacter& C) { C.RequestSocial(TEXT("victory")); });
	Wait(3.0f);
	Do(TEXT("defeat"), [](AMorphCharacter& C) { C.RequestSocial(TEXT("defeat")); });
	Wait(3.3f);
	Say(TEXT("Wounded presentation"));
	Do(TEXT("wounded"), [](AMorphCharacter& C) { C.SetIdle(EMorphIdle::Wounded); });
	Wait(1.6f);
	Step(TEXT("walk wounded"), [this]() { Drive(0.f, 0); });
	Wait(1.6f);
	Step(TEXT("stop"), [this]() { StopDriving(); });
	Do(TEXT("relaxed"), [](AMorphCharacter& C) { C.SetIdle(EMorphIdle::Relaxed); });
	Wait(0.6f);
	Recenter();
	Say(TEXT("Team B accent and outline"));
	Do(TEXT("team B"), [](AMorphCharacter& C) { C.SetTeam(1); C.SetOutline(true); });
	Wait(2.0f);
	Do(TEXT("team A"), [](AMorphCharacter& C) { C.SetTeam(0); C.SetOutline(false); });
	Wait(0.5f);
}

void AMorphDirector::StartShowcase()
{
	Begin(EMode::Showcase, TEXT("showcase"));
	TracePath = OutputDir(TEXT("showcase_trace.txt"));
	Note(TEXT("MorphRig deterministic showcase, fixed step"));
	ComposeShowcase(true);
	// finish with the speech sample
	Step(TEXT("speech"), [this]() { if (AMorphCharacter* C = Operative()) { C->RequestDialogue(); Camera(int32(EMorphCamera::Face)); } });
	Wait(16.0f);
	Step(TEXT("done"), [this]() { Camera(int32(EMorphCamera::Orbit)); });
	EndAt = Cursor + 0.5f;
}

// ---------------------------------------------------------------- recordings
void AMorphDirector::ComposeTurntable()
{
	// a neutral stage: no room props, targets or signs behind the character
	Step(TEXT("clear the stage"), [this]()
	{
		for (TActorIterator<AActor> It(GetWorld()); It; ++It)
		{
			if (It->ActorHasTag(TEXT("Set")) || It->IsA<AMorphTargetActor>())
			{
				It->SetActorHiddenInGame(true);
			}
		}
		if (AMorphPlayerController* PC = Controller())
		{
			if (AMorphHUD* HUD = PC->GetHUD<AMorphHUD>())
			{
				HUD->bCaptionOnly = true;
			}
		}
	});
	const auto Set = [this](float Rate, float Distance, float Height, float Pitch, int32 Team, const TCHAR* Caption)
	{
		Step(Caption, [this, Rate, Distance, Height, Pitch, Team, Caption]()
		{
			TurnRate = Rate;
			TurnYaw = 180.f;
			TurnDistance = Distance;
			TurnHeight = Height;
			TurnPitch = Pitch;
			if (AMorphCharacter* C = Operative())
			{
				C->SetTeam(Team);
			}
			if (AMorphPlayerController* PC = Controller())
			{
				if (AMorphHUD* HUD = PC->GetHUD<AMorphHUD>())
				{
					HUD->Caption = Caption;
				}
			}
		});
	};
	Set(36.f, 640.f, -2.f, -4.f, 0, TEXT("Turntable - full body, team A (cyan, triangle)"));
	Wait(10.f);
	Set(36.f, 640.f, -2.f, -4.f, 1, TEXT("Turntable - full body, team B (amber, rings)"));
	Wait(10.f);
	Set(45.f, 250.f, 48.f, -6.f, 0, TEXT("Turntable - head and torso"));
	Wait(8.f);
}

void AMorphDirector::ComposeFace()
{
	const auto Speak = [this](EMorphCamera View, const TCHAR* Caption)
	{
		Step(Caption, [this, View, Caption]()
		{
			Camera(int32(View));
			if (AMorphPlayerController* PC = Controller())
			{
				if (AMorphHUD* HUD = PC->GetHUD<AMorphHUD>())
				{
					HUD->Caption = Caption;
				}
			}
			if (AMorphCharacter* C = Operative())
			{
				C->ResetCharacter();
				C->RequestDialogue();
			}
		});
	};
	Speak(EMorphCamera::Face, TEXT("Speech performance - face close-up (real-time LOD0)"));
	Wait(15.8f);
	Speak(EMorphCamera::Bust, TEXT("Speech performance - gestures and gaze"));
	Wait(15.8f);
}

void AMorphDirector::Still(const FString& Name, bool bWithUI)
{
	Step(TEXT("still ") + Name, [this, Name, bWithUI]()
	{
		const FString Path = CaptureDir / (Name + TEXT(".png"));
		FScreenshotRequest::RequestScreenshot(Path, bWithUI, false);
	});
	Wait(0.1f);
}

void AMorphDirector::ComposeStills()
{
	const auto Do = [this](TFunction<void(AMorphCharacter&)> Action)
	{
		Step(TEXT("setup"), [this, Action]()
		{
			if (AMorphCharacter* C = Operative())
			{
				Action(*C);
			}
		});
	};
	const auto View = [this](EMorphCamera Which) { Step(TEXT("camera"), [this, Which]() { Camera(int32(Which)); }); };
	const auto Fresh = [this, &Do]()
	{
		Do([](AMorphCharacter& C) { C.ResetCharacter(); C.SetViewMode(EMorphViewMode::Textured); C.SetForcedLOD(-1); C.SetTeam(0); C.SetOutline(false); });
		Step(TEXT("recentre"), [this]() { Home(); });
		Wait(0.8f);
	};
	Fresh();
	View(EMorphCamera::Orbit); Wait(0.8f); Still(TEXT("orbit"));
	View(EMorphCamera::Front); Wait(0.8f); Still(TEXT("front"));
	View(EMorphCamera::Side); Wait(0.8f); Still(TEXT("side"));
	View(EMorphCamera::TopDown); Wait(0.8f); Still(TEXT("topdown"));
	View(EMorphCamera::Face); Wait(0.8f); Still(TEXT("face"));
	View(EMorphCamera::Hands); Wait(0.8f); Still(TEXT("hands"));
	View(EMorphCamera::Front);
	Do([](AMorphCharacter& C) { C.SetTeam(1); C.SetOutline(true); });
	Wait(0.8f); Still(TEXT("team_b_outline"));
	Do([](AMorphCharacter& C) { C.SetTeam(0); });
	Wait(0.3f); Still(TEXT("team_a_outline"));
	Do([](AMorphCharacter& C) { C.SetOutline(false); C.SetViewMode(EMorphViewMode::Clay); });
	Wait(0.6f); Still(TEXT("view_clay"));
	Do([](AMorphCharacter& C) { C.SetViewMode(EMorphViewMode::Normals); });
	Wait(0.6f); Still(TEXT("view_normals"));
	Do([](AMorphCharacter& C) { C.SetViewMode(EMorphViewMode::Wireframe); });
	Wait(0.6f); Still(TEXT("view_wireframe"));
	Do([](AMorphCharacter& C) { C.SetViewMode(EMorphViewMode::Textured); C.SetForcedLOD(1); });
	Wait(0.6f); Still(TEXT("lod1"));
	Do([](AMorphCharacter& C) { C.SetForcedLOD(2); });
	Wait(0.6f); Still(TEXT("lod2"));
	Do([](AMorphCharacter& C) { C.SetForcedLOD(-1); });
	Step(TEXT("skeleton on"), [this]() { if (AMorphPlayerController* PC = Controller()) PC->SetSkeletonOverlay(true); });
	Wait(0.6f); Still(TEXT("skeleton"));
	Step(TEXT("skeleton off"), [this]() { if (AMorphPlayerController* PC = Controller()) PC->SetSkeletonOverlay(false); });

	View(EMorphCamera::Face);
	static const TCHAR* Expressions[] = { TEXT("exp_neutral"), TEXT("exp_joy"), TEXT("exp_anger"), TEXT("exp_concern"),
		TEXT("exp_surprise"), TEXT("exp_pain"), TEXT("exp_focus"), TEXT("vis_PP"), TEXT("vis_FF"), TEXT("vis_TH"),
		TEXT("vis_AA"), TEXT("vis_E"), TEXT("vis_OU") };
	for (const TCHAR* Name : Expressions)
	{
		const FName Key(Name);
		Do([Key](AMorphCharacter& C) { C.FaceOverrides.Reset(); C.FaceOverrides.Add(Key, 1.f); });
		Wait(0.4f); Still(FString::Printf(TEXT("face_%s"), Name));
	}
	Do([](AMorphCharacter& C) { C.FaceOverrides.Reset(); C.FaceOverrides.Add(TEXT("blink_L"), 1.f); C.EyeYawR = 20.f; C.EyeYawL = 20.f; });
	Wait(0.4f); Still(TEXT("face_wink_look_left"));
	Do([](AMorphCharacter& C) { C.FaceOverrides.Reset(); C.EyeYawR = 0.f; C.EyeYawL = 0.f; C.EyePitchL = 16.f; C.EyePitchR = 16.f; });
	Wait(0.4f); Still(TEXT("face_look_down"));

	Fresh(); View(EMorphCamera::Orbit);
	Do([](AMorphCharacter& C) { C.RequestMelee(); });
	Wait(0.36f); Still(TEXT("state_melee"));
	Fresh();
	Step(TEXT("aim"), [this]() { if (AMorphCharacter* C = Operative()) { C->SetAimPoint(Room()->GetTargets()[1]->GetActorLocation()); C->SetAimHeld(true); C->RequestChannel(); } });
	Wait(1.2f); Still(TEXT("state_channel"));
	Fresh();
	Do([](AMorphCharacter& C) { C.SetAimAngles(0.f, 0.f); C.SetAimHeld(true); C.RequestCharge(); });
	Wait(1.5f); Still(TEXT("state_charge"));
	View(EMorphCamera::Side);
	Wait(0.3f); Still(TEXT("state_charge_side"));
	Fresh(); View(EMorphCamera::Hands);
	Do([](AMorphCharacter& C) { C.RequestReload(); });
	Wait(0.95f); Still(TEXT("state_reload"));
	Fresh(); View(EMorphCamera::Orbit);
	Do([](AMorphCharacter& C) { C.RequestDeploy(); });
	Wait(0.9f); Still(TEXT("state_deploy_hold"));
	Wait(0.9f); Still(TEXT("state_deploy_placed"));
	Step(TEXT("beacon view"), [this]()
	{
		if (AMorphPlayerController* PC = Controller())
		{
			PC->SetFixedView(Operative()->GetActorLocation() + FVector(35.f, 0.f, -70.f), 140.f, -30.f, 190.f, 40.f);
		}
	});
	Wait(0.4f); Still(TEXT("state_beacon_on_floor"));
	Fresh();
	Do([](AMorphCharacter& C) { C.RequestStun(); });
	Wait(1.6f); Still(TEXT("state_stun"));
	Fresh();
	Do([](AMorphCharacter& C) { C.RequestKnockdown(true); });
	Wait(1.8f); Still(TEXT("state_prone_back"));
	Wait(1.6f); Still(TEXT("state_getup"));
	Fresh();
	Do([](AMorphCharacter& C) { C.RequestSleep(); });
	Wait(3.5f); Still(TEXT("state_sleep"));
	Fresh();
	Do([](AMorphCharacter& C) { C.RequestDeath(false); });
	Wait(3.0f); Still(TEXT("state_dead_back"));

	// ---- the nine aim samples through the runtime aim layer (yaw + = character right, pitch + = up)
	Fresh();
	View(EMorphCamera::Front);
	for (int32 P = 0; P < 3; ++P)
	{
		for (int32 Y = 0; Y < 3; ++Y)
		{
			const float Yaw = (Y - 1) * 60.f;
			const float Pitch = (P - 1) * 35.f;
			Do([Yaw, Pitch](AMorphCharacter& C) { C.SetAimAngles(Yaw, Pitch); C.SetAimHeld(true); });
			Wait(0.7f);
			Still(FString::Printf(TEXT("aim_p%d_y%d"), P, Y));
		}
	}

	// ---- ground adaptation
	Fresh(); View(EMorphCamera::Side);
	Step(TEXT("ramp"), [this]() { Home(90.f, FVector(0.f, 640.f, 160.f)); });
	Wait(1.2f); Still(TEXT("ground_ramp_stand"));
	Step(TEXT("steps"), [this]() { Home(-90.f, FVector(0.f, -600.f, 160.f)); });
	Wait(1.2f); Still(TEXT("ground_steps_stand"));
	Fresh();
	Step(TEXT("lineup"), [this]() { Room()->SetInstanceCount(10); Camera(int32(EMorphCamera::Lineup)); });
	Wait(3.0f); Still(TEXT("instances_10"));
	Step(TEXT("single"), [this]() { Room()->SetInstanceCount(1); Camera(int32(EMorphCamera::Orbit)); });
	Wait(0.8f);
	Step(TEXT("panel"), [this]() { if (AMorphPlayerController* PC = Controller()) { PC->SetPanelVisible(true); if (AMorphHUD* HUD = PC->GetHUD<AMorphHUD>()) { HUD->bCompact = false; HUD->Caption.Empty(); } } });
	Wait(1.0f); Still(TEXT("ui_panel"), true);
	Step(TEXT("panel face"), [this]() { if (AMorphPlayerController* PC = Controller()) { PC->SetPanelTab(2); Camera(int32(EMorphCamera::Face)); } });
	Wait(1.0f); Still(TEXT("ui_face"), true);
	Step(TEXT("panel browser"), [this]() { if (AMorphPlayerController* PC = Controller()) { PC->SetPanelTab(4); Camera(int32(EMorphCamera::Orbit)); } });
	Wait(1.0f); Still(TEXT("ui_browser"), true);
	Step(TEXT("panel view"), [this]() { if (AMorphPlayerController* PC = Controller()) { PC->SetPanelTab(3); } });
	Wait(0.6f); Still(TEXT("ui_view"), true);
	Step(TEXT("help"), [this]() { if (AMorphPlayerController* PC = Controller()) { PC->SetPanelVisible(false); if (AMorphHUD* HUD = PC->GetHUD<AMorphHUD>()) { HUD->bShowHelp = true; } } });
	Wait(0.6f); Still(TEXT("ui_help"), true);
}

void AMorphDirector::StartCapture(const FString& Kind)
{
	Begin(EMode::Capture, TEXT("recording ") + Kind);
	CaptureKind = Kind;
	CaptureDir = OutputDir(*Kind);
	TracePath = CaptureDir / TEXT("trace.txt");
	FrameIndex = 0;
	AudioFrames.Reset();
	TurnRate = 0.f;
	bCapturing = Kind != TEXT("stills");
	WarmupFrames = 120;
	Console(TEXT("r.TextureStreaming"), TEXT("0"));
	Console(TEXT("t.MaxFPS"), TEXT("0"));
	if (Kind == TEXT("turntable"))
	{
		ComposeTurntable();
	}
	else if (Kind == TEXT("motion"))
	{
		ComposeShowcase(true);
	}
	else if (Kind == TEXT("face"))
	{
		ComposeFace();
	}
	else
	{
		ComposeStills();
	}
	EndAt = Cursor + 0.2f;
	if (AMorphPlayerController* PC = Controller())
	{
		PC->SetPanelVisible(false);
		if (AMorphHUD* HUD = PC->GetHUD<AMorphHUD>())
		{
			HUD->bCompact = true;
			HUD->Caption.Empty();
		}
	}
}

// ---------------------------------------------------------------- self test
void AMorphDirector::Check(const FString& Label, bool bOk, const FString& Detail)
{
	++Checks;
	Failures += bOk ? 0 : 1;
	Note(FString::Printf(TEXT("%s  %s  %s"), bOk ? TEXT("PASS") : TEXT("FAIL"), *Label, *Detail));
}

void AMorphDirector::Probe()
{
	AMorphCharacter* C = Operative();
	if (!C)
	{
		return;
	}
	static const FName Balls[2] = { TEXT("ball_l"), TEXT("ball_r") };
	for (int32 S = 0; S < 2; ++S)
	{
		const bool bPlanted = C->IsPlanted(S) && C->GetVelocity().Size2D() > 20.f;
		const FVector Ball = C->GetBoneLocation(Balls[S]);
		float Gap = 0.f; // sole height over the ground under it, for the log
		if (bPlanted)
		{
			if (!bWasPlanted[S])
			{
				PlantStart[S] = Ball;
			}
			else
			{
				float& Worst = ProbeTime < 0.8f ? StartSlip : MaxSlip;
				Worst = FMath::Max(Worst, float(FVector::Dist2D(PlantStart[S], Ball)));
			}
			// heel, ball and toe of the sole against the ground under each of them
			const FVector Ankle = C->GetBoneLocation(S == 0 ? TEXT("foot_l") : TEXT("foot_r"));
			const FVector Along = (Ball - Ankle).GetSafeNormal2D();
			const float BallSole = Ball.Z - RestBallHeight;
			const FVector Points[3] = { FVector(Ankle.X - Along.X * 4.f, Ankle.Y - Along.Y * 4.f, Ankle.Z - RestAnkleHeight),
				FVector(Ball.X, Ball.Y, BallSole), FVector(Ball.X + Along.X * 7.f, Ball.Y + Along.Y * 7.f, BallSole) };
			float Closest = 1.e6f;
			FCollisionQueryParams Params(SCENE_QUERY_STAT(MorphProbe), false, C);
			for (const FVector& Point : Points)
			{
				FHitResult Hit;
				if (GetWorld()->LineTraceSingleByChannel(Hit, Point + FVector(0, 0, 40), Point - FVector(0, 0, 60), ECC_Visibility, Params))
				{
					Closest = FMath::Min(Closest, float(Point.Z - Hit.ImpactPoint.Z));
				}
			}
			Gap = Closest < 1.e5f ? Closest : 0.f;
			if (Closest < 1.e5f && ProbeTime >= 0.8f)
			{
				MaxSink = FMath::Max(MaxSink, -Closest);
				MaxFloat = FMath::Max(MaxFloat, Closest);
				++PlantSamples;
			}
		}
		bWasPlanted[S] = bPlanted;
		if (FParse::Param(FCommandLine::Get(), TEXT("MorphProbeLog")))
		{
			Note(FString::Printf(TEXT("FOOT %d planted=%d gap=%.1f ball=(%.1f, %.1f, %.1f) actor=(%.1f, %.1f, %.1f) v=%.0f clip=%s t=%.3f"), S, bPlanted,
				Gap, Ball.X, Ball.Y, Ball.Z, C->GetActorLocation().X, C->GetActorLocation().Y, C->GetActorLocation().Z, C->GetVelocity().Size2D(),
				*C->GetPrimaryClipId().ToString(), C->GetPrimaryClipTime()));
		}
	}
}

void AMorphDirector::ComposeTest()
{
	const auto Do = [this](TFunction<void(AMorphCharacter&)> Action)
	{
		Step(TEXT("do"), [this, Action]()
		{
			if (AMorphCharacter* C = Operative())
			{
				Action(*C);
			}
		});
	};
	const auto Expect = [this](const FString& Label, TFunction<bool(AMorphCharacter&)> Test)
	{
		Step(Label, [this, Label, Test]()
		{
			AMorphCharacter* C = Operative();
			const bool bOk = C && Test(*C);
			Check(Label, bOk, C ? FString::Printf(TEXT("[%s clip=%s]"), *C->DescribeState(), *C->GetPrimaryClipId().ToString()) : TEXT("no character"));
		});
	};
	const auto Zero = [this]() { Step(TEXT("zero counters"), [this]() { EventCounts.Reset(); }); };
	const auto Clip = [](AMorphCharacter& C, const TCHAR* Id) { return C.GetPrimaryClipId() == FName(Id); };
	const auto Fresh = [this, &Do]()
	{
		Do([](AMorphCharacter& C) { C.ResetCharacter(); C.SetActionRate(1.f); C.SetGait(1); });
		Step(TEXT("recentre"), [this]() { Home(); });
		Wait(0.5f);
	};

	// ---- library
	Step(TEXT("library"), [this]()
	{
		const UMorphClipLibrary* Library = Operative() ? Operative()->GetLibrary() : nullptr;
		Check(TEXT("clip library loaded"), Library != nullptr);
		if (!Library)
		{
			return;
		}
		Check(TEXT("96 named entries"), Library->Clips.Num() == 96, FString::FromInt(Library->Clips.Num()));
		int32 Missing = 0, Wrong = 0, Curves = 0;
		for (const FMorphClip& Entry : Library->Clips)
		{
			if (!Entry.Sequence)
			{
				++Missing;
				continue;
			}
			const float Expected = Entry.Frames / 30.f;
			if (Entry.Form != TEXT("pose") && FMath::Abs(Entry.Sequence->GetPlayLength() - Expected) > 0.04f)
			{
				++Wrong;
				Note(FString::Printf(TEXT("     length %s %.3f expected %.3f"), *Entry.Id.ToString(), Entry.Sequence->GetPlayLength(), Expected));
			}
			for (const FName& Curve : Entry.Curves)
			{
				Curves += Entry.Sequence->HasCurveData(Curve, false) ? 0 : 1;
			}
		}
		Check(TEXT("every entry has a sequence"), Missing == 0, FString::FromInt(Missing));
		Check(TEXT("sequence lengths match the manifest"), Wrong == 0, FString::FromInt(Wrong));
		Check(TEXT("facial curves survived import"), Curves == 0, FString::Printf(TEXT("%d missing"), Curves));
		Check(TEXT("36 morph targets on the mesh"), Operative()->CountMorphTargets() >= Library->Morphs.Num(),
			FString::Printf(TEXT("%d of %d"), Operative()->CountMorphTargets(), Library->Morphs.Num()));
	});

	// ---- every clip can be selected and plays
	Step(TEXT("browser"), [this]()
	{
		AMorphCharacter* C = Operative();
		if (!C || !C->GetLibrary())
		{
			return;
		}
		int32 Refused = 0;
		for (const FMorphClip& Entry : C->GetLibrary()->Clips)
		{
			Refused += C->PreviewClip(Entry.Id) ? 0 : 1;
		}
		C->ResetCharacter();
		Check(TEXT("every clip selectable"), Refused == 0, FString::FromInt(Refused));
	});
	Wait(0.3f);

	// ---- locomotion
	Fresh(); Zero();
	for (int32 D = 0; D < 8; ++D)
	{
		static const TCHAR* Suffix[8] = { TEXT("f"), TEXT("fl"), TEXT("l"), TEXT("bl"), TEXT("b"), TEXT("br"), TEXT("r"), TEXT("fr") };
		for (int32 Gait = 0; Gait < 2; ++Gait)
		{
			Step(TEXT("drive"), [this, D, Gait]() { Home(); Drive(45.f * D, Gait); });
			Wait(0.9f);
			const FString Wanted = FString::Printf(TEXT("%s_%s"), Gait ? TEXT("run") : TEXT("walk"), Suffix[D]);
			Expect(TEXT("locomotion ") + Wanted, [Wanted](AMorphCharacter& C) { return C.GetLocomotionName() == FName(*Wanted); });
			Step(TEXT("stop"), [this]() { StopDriving(); });
			Wait(0.4f);
		}
	}
	Step(TEXT("sprint"), [this]() { Home(); Drive(0.f, 2); });
	Wait(1.2f);
	Expect(TEXT("sprint forward"), [](AMorphCharacter& C) { return C.GetLocomotionName() == TEXT("sprint_f") && C.GetVelocity().Size2D() > 600.f; });
	Step(TEXT("release"), [this]() { StopDriving(); });
	Wait(0.15f);
	Expect(TEXT("stop clip after sprint"), [Clip](AMorphCharacter& C) { return Clip(C, TEXT("stop_f")); });
	Wait(1.2f);
	Expect(TEXT("returns to idle"), [Clip](AMorphCharacter& C) { return Clip(C, TEXT("idle_relaxed")); });

	// ---- jump, fall, land
	Fresh();
	Do([](AMorphCharacter& C) { C.RequestJump(); });
	Wait(0.2f);
	Expect(TEXT("jump start"), [Clip](AMorphCharacter& C) { return Clip(C, TEXT("jump_start")); });
	Wait(0.35f);
	Expect(TEXT("airborne"), [](AMorphCharacter& C) { return C.GetCharacterMovement()->IsFalling(); });
	Wait(2.0f);
	Expect(TEXT("landed and recovered"), [](AMorphCharacter& C) { return C.GetAction() == EMorphAction::None && C.GetCharacterMovement()->IsMovingOnGround(); });
	Do([](AMorphCharacter& C) { C.Drop(520.f); });
	Wait(0.95f);
	Expect(TEXT("long fall clip"), [Clip](AMorphCharacter& C) { return Clip(C, TEXT("fall")); });
	Wait(0.3f);
	Expect(TEXT("heavy landing"), [Clip](AMorphCharacter& C) { return Clip(C, TEXT("land_heavy")); });
	Wait(1.5f);

	// ---- dash root motion drives the capsule
	Fresh();
	static FVector Before;
	for (int32 D = 0; D < 4; ++D)
	{
		Step(TEXT("dash"), [this]() { Home(); Before = Operative()->GetActorLocation(); Operative()->RequestDash(0); });
		Wait(0.05f);
		Step(TEXT("dash dir"), [this, D]() { Operative()->ResetCharacter(); Home(); Before = Operative()->GetActorLocation(); Operative()->RequestDash(D); });
		Wait(0.8f);
		static const FVector Expected[4] = { FVector(200, 0, 0), FVector(-200, 0, 0), FVector(0, -200, 0), FVector(0, 200, 0) };
		Step(TEXT("dash distance"), [this, D]()
		{
			const FVector Moved = Operative()->GetActorLocation() - Before;
			Check(FString::Printf(TEXT("dash %d moves the capsule 2 m"), D), (Moved - Expected[D]).Size2D() < 15.f,
				FString::Printf(TEXT("moved (%.1f, %.1f)"), Moved.X, Moved.Y));
		});
	}
	Fresh();
	Step(TEXT("blink"), [this]() { Before = Operative()->GetActorLocation(); Operative()->RequestBlink(); });
	Wait(1.2f);
	Step(TEXT("blink distance"), [this]()
	{
		const float Moved = FVector::Dist2D(Before, Operative()->GetActorLocation());
		Check(TEXT("blink teleports by event"), FMath::Abs(Moved - 400.f) < 25.f, FString::Printf(TEXT("%.1f cm"), Moved));
	});

	// ---- exactly once events
	for (const float Rate : { 0.5f, 1.f, 1.5f })
	{
		Fresh(); Zero();
		Do([Rate](AMorphCharacter& C) { C.SetActionRate(Rate); C.RequestRanged(true); });
		Wait(0.8f / Rate + 0.3f);
		Expect(FString::Printf(TEXT("burst fires 3 muzzle events at %.1fx"), Rate), [this](AMorphCharacter&) { return Count(TEXT("muzzle")) == 3; });
		Zero();
		Do([](AMorphCharacter& C) { C.RequestMelee(); });
		Wait(0.9f / Rate + 0.3f);
		Expect(FString::Printf(TEXT("one hit window at %.1fx"), Rate), [this](AMorphCharacter&) { return Count(TEXT("hit_start")) == 1 && Count(TEXT("hit_end")) == 1; });
		Zero();
		Do([](AMorphCharacter& C) { C.RequestReload(); });
		Wait(2.0f / Rate + 0.3f);
		Expect(FString::Printf(TEXT("reload hands the cell out and in once at %.1fx"), Rate), [this](AMorphCharacter& C) { return Count(TEXT("cell_out")) == 1 && Count(TEXT("cell_in")) == 1 && C.GetAmmo() == 6; });
	}
	Fresh(); Zero();
	Do([](AMorphCharacter& C) { C.RequestMelee(); });
	Wait(0.3f);
	Do([](AMorphCharacter& C) { C.RequestMelee(); });
	Wait(0.6f);
	Do([](AMorphCharacter& C) { C.RequestMelee(); });
	Wait(2.6f);
	Expect(TEXT("combo plays three swings with one window each"), [this](AMorphCharacter& C) { return Count(TEXT("hit_start")) == 3 && Count(TEXT("hit_end")) == 3 && C.GetAction() == EMorphAction::None; });
	Fresh(); Zero();
	Do([](AMorphCharacter& C) { C.RequestMelee(); });
	Wait(0.2f);
	Do([](AMorphCharacter& C) { C.RequestStun(); });
	Wait(1.0f);
	Expect(TEXT("interrupted swing never opens its window later"), [this](AMorphCharacter&) { return Count(TEXT("hit_start")) == 0; });

	// ---- channel, charge, uplink
	Fresh(); Zero();
	Do([](AMorphCharacter& C) { C.RequestChannel(); });
	Wait(0.25f);
	Do([](AMorphCharacter& C) { C.InterruptChannelOrCharge(); });
	Wait(0.05f);
	Expect(TEXT("channel interrupted during start"), [Clip](AMorphCharacter& C) { return Clip(C, TEXT("channel_interrupt")); });
	Wait(1.0f);
	Expect(TEXT("control returns after interrupt"), [](AMorphCharacter& C) { return C.GetAction() == EMorphAction::None; });
	Do([](AMorphCharacter& C) { C.RequestChannel(); });
	Wait(1.4f);
	Expect(TEXT("channel sustains"), [Clip](AMorphCharacter& C) { return Clip(C, TEXT("channel_loop")); });
	Do([](AMorphCharacter& C) { C.RequestChannel(); });
	Wait(0.1f);
	Expect(TEXT("channel finishes"), [Clip](AMorphCharacter& C) { return Clip(C, TEXT("channel_end")); });
	Wait(1.0f);
	Do([](AMorphCharacter& C) { C.RequestChannel(); });
	Wait(1.1f);
	Do([](AMorphCharacter& C) { C.SetMoveInput(FVector(1, 0, 0)); });
	Wait(0.1f);
	Expect(TEXT("moving interrupts the channel"), [Clip](AMorphCharacter& C) { return Clip(C, TEXT("channel_interrupt")); });
	Wait(0.6f);
	Expect(TEXT("walks away after the interrupt"), [](AMorphCharacter& C) { return C.GetVelocity().Size2D() > 100.f; });
	Do([](AMorphCharacter& C) { C.SetMoveInput(FVector::ZeroVector); });
	Fresh(); Zero();
	Do([](AMorphCharacter& C) { C.RequestCharge(); });
	Wait(0.05f);
	Do([](AMorphCharacter& C) { C.RequestCharge(); });
	Wait(1.4f);
	Expect(TEXT("immediate charge release fires once"), [this](AMorphCharacter& C) { return Count(TEXT("charge_release")) == 1 && C.GetAction() == EMorphAction::None; });
	Zero();
	Do([](AMorphCharacter& C) { C.RequestCharge(); });
	Wait(1.9f);
	Expect(TEXT("charge holds"), [Clip](AMorphCharacter& C) { return Clip(C, TEXT("charge_hold")); });
	Do([](AMorphCharacter& C) { C.RequestCharge(); });
	Wait(1.4f);
	Expect(TEXT("held charge release fires once"), [this](AMorphCharacter&) { return Count(TEXT("charge_release")) == 1; });
	Zero();
	Do([](AMorphCharacter& C) { C.RequestCharge(); });
	Wait(1.0f);
	Do([](AMorphCharacter& C) { C.InterruptChannelOrCharge(); });
	Wait(1.0f);
	Expect(TEXT("charge cancel releases nothing"), [this](AMorphCharacter& C) { return Count(TEXT("charge_release")) == 0 && Count(TEXT("charge_cancelled")) == 1 && C.GetAction() == EMorphAction::None; });
	Zero();
	Do([](AMorphCharacter& C) { C.RequestUplink(); });
	Wait(5.4f);
	Expect(TEXT("uplink completes once"), [this](AMorphCharacter& C) { return Count(TEXT("uplink_complete")) == 1 && C.GetAction() == EMorphAction::None; });
	Zero();
	Do([](AMorphCharacter& C) { C.RequestUplink(); });
	Wait(1.5f);
	Do([](AMorphCharacter& C) { C.RequestUplink(); });
	Wait(1.0f);
	Expect(TEXT("uplink cancels"), [this](AMorphCharacter& C) { return Count(TEXT("uplink_complete")) == 0 && Count(TEXT("uplink_cancelled")) == 1 && C.GetAction() == EMorphAction::None; });

	// ---- layering
	Fresh(); Zero();
	Step(TEXT("strafe"), [this]() { Drive(90.f, 1); });
	Wait(0.7f);
	Do([](AMorphCharacter& C) { C.SetAimAngles(30.f, 10.f); C.SetAimHeld(true); C.RequestRanged(false); });
	Wait(0.15f);
	Expect(TEXT("fires while running sideways"), [](AMorphCharacter& C) { return C.GetAction() == EMorphAction::Ranged && C.GetLocomotionName() == TEXT("run_l") && C.GetVelocity().Size2D() > 300.f; });
	Wait(0.2f);
	Do([](AMorphCharacter& C) { C.RequestHit(TEXT("f")); });
	Wait(0.1f);
	Expect(TEXT("hit while moving keeps moving"), [](AMorphCharacter& C) { return C.GetStatus() == EMorphStatus::None && C.GetVelocity().Size2D() > 300.f; });
	Step(TEXT("stop"), [this]() { StopDriving(); });
	Wait(0.8f);

	// ---- aim accuracy: the emitter muzzle must point where the aim angles say
	static const FVector2D AimSamples[5] = { FVector2D(0.f, 0.f), FVector2D(60.f, 0.f), FVector2D(-60.f, 0.f), FVector2D(30.f, 35.f), FVector2D(-30.f, -35.f) };
	Fresh();
	for (int32 Moving = 0; Moving < 2; ++Moving)
	{
		for (const FVector2D& Sample : AimSamples)
		{
			Step(TEXT("aim"), [this, Moving, &Sample]()
			{
				Home();
				if (Moving)
				{
					Drive(90.f, 0);
				}
				Operative()->SetAimAngles(Sample.X, Sample.Y);
				Operative()->SetAimHeld(true);
			});
			Wait(0.8f);
			Step(TEXT("muzzle"), [this, Moving, &Sample]()
			{
				const AMorphCharacter* C = Operative();
				const FVector Muzzle = C->GetMesh()->GetSocketTransform(TEXT("socket_muzzle")).GetRotation().GetForwardVector();
				const FVector Wanted = FRotator(Sample.Y, C->GetActorRotation().Yaw + Sample.X, 0.f).Vector();
				const float Error = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(float(Muzzle | Wanted), -1.f, 1.f)));
				Check(FString::Printf(TEXT("muzzle follows aim yaw %+.0f pitch %+.0f%s"), Sample.X, Sample.Y, Moving ? TEXT(" while strafing") : TEXT("")),
					Error < (Moving ? 12.f : 8.f), FString::Printf(TEXT("error %.1f deg"), Error));
			});
		}
	}
	Step(TEXT("stop"), [this]() { StopDriving(); });
	Do([](AMorphCharacter& C) { C.SetAimHeld(true); C.SetAimAngles(20.f, 10.f); });
	Wait(0.6f);
	Do([](AMorphCharacter& C) { C.RequestRanged(false); });
	Wait(0.3f);
	Expect(TEXT("firing while aiming: on target when the shot leaves"), [this](AMorphCharacter& C)
	{
		Note(FString::Printf(TEXT("     muzzle error at the marker %.1f deg"), C.GetLastMuzzleError()));
		return C.GetLastMuzzleError() < 5.f;
	});
	Wait(0.8f);
	Step(TEXT("recovered"), [this]()
	{
		const AMorphCharacter* C = Operative();
		const FVector Muzzle = C->GetMesh()->GetSocketTransform(TEXT("socket_muzzle")).GetRotation().GetForwardVector();
		const FVector Wanted = FRotator(10.f, C->GetActorRotation().Yaw + 20.f, 0.f).Vector();
		const float Error = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(float(Muzzle | Wanted), -1.f, 1.f)));
		Check(TEXT("back on target after the recoil"), Error < 5.f, FString::Printf(TEXT("error %.1f deg"), Error));
	});

	// ---- priorities, death and respawn
	Fresh(); Zero();
	Do([](AMorphCharacter& C) { C.RequestKnockdown(true); });
	Wait(0.3f);
	Do([](AMorphCharacter& C) { C.RequestStun(); });
	Expect(TEXT("stun ignored during knockdown"), [](AMorphCharacter& C) { return C.GetStatus() == EMorphStatus::Knockdown; });
	Wait(1.2f);
	Expect(TEXT("front hit ends face up"), [Clip](AMorphCharacter& C) { return Clip(C, TEXT("prone_back")); });
	Wait(4.0f);
	Expect(TEXT("got up"), [](AMorphCharacter& C) { return C.GetStatus() == EMorphStatus::None; });
	Do([](AMorphCharacter& C) { C.RequestKnockdown(false); });
	Wait(1.5f);
	Expect(TEXT("rear hit ends face down"), [Clip](AMorphCharacter& C) { return Clip(C, TEXT("prone_front")); });
	Wait(1.7f);
	Expect(TEXT("matching get up"), [Clip](AMorphCharacter& C) { return Clip(C, TEXT("getup_front")); });
	Wait(2.6f);
	Fresh(); Zero();
	Do([](AMorphCharacter& C) { C.RequestCast(1); });
	Wait(0.3f);
	Do([](AMorphCharacter& C) { C.RequestDeath(true); });
	Expect(TEXT("death overrides a cast"), [](AMorphCharacter& C) { return C.IsDead() && C.GetAction() == EMorphAction::None; });
	Wait(1.0f);
	Expect(TEXT("death happens once"), [](AMorphCharacter& C) { return !C.RequestDeath(false) && !C.RequestKnockback() && !C.RequestMelee(); });
	Wait(2.0f);
	Expect(TEXT("holds the dead pose"), [this, Clip](AMorphCharacter& C) { return Clip(C, TEXT("dead_front")) && Count(TEXT("cast_release")) == 0; });
	Do([](AMorphCharacter& C) { C.RequestRespawn(); });
	Wait(3.4f);
	Expect(TEXT("respawn restores a living state"), [](AMorphCharacter& C) { return C.GetStatus() == EMorphStatus::None && C.GetAmmo() == 6; });
	Do([](AMorphCharacter& C) { C.RequestDeploy(); });
	Wait(2.0f);
	Expect(TEXT("beacon placed in the world"), [](AMorphCharacter& C) { return C.IsBeaconDeployed(); });
	Do([](AMorphCharacter& C) { C.RequestJump(); });
	Wait(0.6f);
	Do([](AMorphCharacter& C) { C.RequestDeath(false); });
	Wait(2.5f);
	Expect(TEXT("death during a jump lands dead"), [Clip](AMorphCharacter& C) { return C.IsDead() && Clip(C, TEXT("dead_back")) && C.GetCharacterMovement()->IsMovingOnGround(); });
	Do([](AMorphCharacter& C) { C.RequestRespawn(); });
	Wait(3.4f);
	Expect(TEXT("props are clean after respawn"), [](AMorphCharacter& C) { return !C.IsBeaconDeployed() && C.GetAmmo() == 6; });

	// ---- restrictions
	Fresh();
	Do([](AMorphCharacter& C) { C.bRooted = true; C.SetMoveInput(FVector(1, 0, 0)); });
	Wait(0.5f);
	Expect(TEXT("root prevents travel"), [](AMorphCharacter& C) { return C.GetVelocity().Size2D() < 5.f; });
	Expect(TEXT("root allows casting"), [](AMorphCharacter& C) { return C.RequestCast(2); });
	Wait(1.5f);
	Fresh();
	Expect(TEXT("silence blocks casts"), [](AMorphCharacter& C) { C.bSilenced = true; return !C.RequestCast(0) && !C.RequestChannel(); });
	Expect(TEXT("silence allows melee"), [](AMorphCharacter& C) { return C.RequestMelee(); });
	Fresh();
	Expect(TEXT("disarm blocks weapons"), [](AMorphCharacter& C) { C.bDisarmed = true; return !C.RequestMelee() && !C.RequestRanged(false); });
	Fresh();
	Do([](AMorphCharacter& C) { C.RequestCast(2); });
	Wait(0.4f);
	static float Held = 0.f;
	Do([](AMorphCharacter& C) { C.bStasis = true; Held = C.GetPrimaryClipTime(); });
	Wait(1.0f);
	Expect(TEXT("stasis holds the pose"), [](AMorphCharacter& C) { return FMath::IsNearlyEqual(C.GetPrimaryClipTime(), Held, 0.001f); });
	Do([](AMorphCharacter& C) { C.bStasis = false; });
	Wait(1.5f);
	Fresh();
	Do([](AMorphCharacter& C) { C.ControlSource = FVector(600, 0, 94); C.bFeared = true; });
	Wait(1.2f);
	Expect(TEXT("fear flees from the source"), [](AMorphCharacter& C) { return C.GetActorLocation().X < -100.f; });
	Do([](AMorphCharacter& C) { C.bFeared = false; C.SetMoveInput(FVector::ZeroVector); C.SetFaceMovement(false); });
	Wait(0.6f);
	Fresh();
	Do([](AMorphCharacter& C) { C.ControlSource = FVector(500, 0, 94); C.bCharmed = true; });
	Wait(1.5f);
	Expect(TEXT("charm walks to the source"), [](AMorphCharacter& C) { return C.GetActorLocation().X > 100.f; });
	Do([](AMorphCharacter& C) { C.bCharmed = false; C.SetMoveInput(FVector::ZeroVector); C.SetFaceMovement(false); });
	Fresh();

	// ---- ground adaptation on flat floor, ramp (20 degrees) and steps (20 cm)
	struct FCourse { const TCHAR* Name; FVector Start; float Yaw; int32 Gait; float Seconds; float Slip; float Sink; };
	static const FCourse Courses[] = {
		{ TEXT("flat walk"), FVector(-400.f, 0.f, 94.f), 0.f, 0, 4.0f, 4.f, 3.f },
		{ TEXT("flat run"), FVector(-600.f, 0.f, 94.f), 0.f, 1, 3.0f, 6.f, 4.f },
		{ TEXT("ramp up"), FVector(-420.f, 650.f, 94.f), 0.f, 0, 4.2f, 7.f, 6.f },
		{ TEXT("ramp down"), FVector(210.f, 650.f, 205.f), 180.f, 0, 4.2f, 7.f, 6.f },
		{ TEXT("steps up"), FVector(-330.f, -620.f, 94.f), 0.f, 0, 3.6f, 9.f, 9.f },
		{ TEXT("steps down"), FVector(190.f, -620.f, 195.f), 180.f, 0, 3.6f, 9.f, 9.f },
	};
	for (const FCourse& Course : Courses)
	{
		Step(Course.Name, [this, &Course]()
		{
			Operative()->ResetCharacter();
			Home(Course.Yaw, Course.Start);
		});
		Wait(0.8f);
		Step(TEXT("probe on"), [this, &Course]()
		{
			MaxSlip = MaxSink = MaxFloat = StartSlip = 0.f;
			ProbeTime = 0.f;
			PlantSamples = 0;
			bWasPlanted[0] = bWasPlanted[1] = false;
			bProbe = true;
			Drive(0.f, Course.Gait);
		});
		Wait(Course.Seconds);
		Step(TEXT("probe off"), [this, &Course]()
		{
			bProbe = false;
			StopDriving();
			const FVector At = Operative()->GetActorLocation();
			Check(FString::Printf(TEXT("%s: planted feet stay put and on the ground"), Course.Name),
				PlantSamples > 10 && MaxSlip <= Course.Slip && MaxSink <= Course.Sink,
				FString::Printf(TEXT("steady: max slip %.1f cm, max sink %.1f cm, max float %.1f cm, %d samples; while starting: slip %.1f cm; ended at (%.0f, %.0f, %.0f)"),
					MaxSlip, MaxSink, MaxFloat, PlantSamples, StartSlip, At.X, At.Y, At.Z));
		});
		Wait(0.6f);
	}
	Fresh();

	// ---- speech
	Zero();
	Do([](AMorphCharacter& C) { C.RequestDialogue(); });
	Wait(3.0f);
	Expect(TEXT("speech starts its audio once and moves the mouth"), [this](AMorphCharacter& C) { return Count(TEXT("audio_start")) == 1 && C.GetMouthActivity() > 0.05f; });
	Wait(13.0f);
	Expect(TEXT("speech ends in control"), [](AMorphCharacter& C) { return C.GetAction() == EMorphAction::None; });

	// ---- instances and LODs
	Step(TEXT("ten"), [this]() { Room()->SetInstanceCount(10); });
	Wait(1.0f);
	Step(TEXT("count"), [this]() { Check(TEXT("ten instances"), Room()->GetInstanceCount() == 10); Room()->SetInstanceCount(1); });
	Wait(0.3f);
	for (int32 LOD = 0; LOD < 3; ++LOD)
	{
		Do([LOD](AMorphCharacter& C) { C.SetForcedLOD(LOD); });
		Wait(0.3f);
		Expect(FString::Printf(TEXT("LOD%d selectable"), LOD), [LOD](AMorphCharacter& C) { return C.GetDisplayedLOD() == LOD; });
	}
	Do([](AMorphCharacter& C) { C.SetForcedLOD(-1); });

	// ---- automatic LOD by camera distance
	static const TPair<EMorphCamera, int32> Distances[4] = { { EMorphCamera::Face, 0 }, { EMorphCamera::Front, 0 },
		{ EMorphCamera::Lineup, 1 }, { EMorphCamera::TopDown, 2 } };
	for (const TPair<EMorphCamera, int32>& Entry : Distances)
	{
		Step(TEXT("camera"), [this, &Entry]() { Home(); Camera(int32(Entry.Key)); });
		Wait(0.8f);
		Step(TEXT("auto LOD"), [this, &Entry]()
		{
			const int32 Shown = Operative()->GetDisplayedLOD();
			Check(FString::Printf(TEXT("camera %d shows LOD%d automatically"), int32(Entry.Key), Entry.Value), Shown == Entry.Value,
				FString::Printf(TEXT("LOD%d"), Shown));
		});
	}
	Step(TEXT("camera"), [this]() { Camera(int32(EMorphCamera::Orbit)); });
}

void AMorphDirector::StartSelfTest()
{
	Begin(EMode::Test, TEXT("self test"));
	TracePath = OutputDir(TEXT("selftest.txt"));
	Checks = Failures = 0;
	if (const AMorphCharacter* C = Operative())
	{
		if (const USkeletalMesh* Mesh = C->GetMesh()->GetSkeletalMeshAsset())
		{
			// heights of the ball and ankle joints above the sole in the reference pose
			const FReferenceSkeleton& Ref = Mesh->GetRefSkeleton();
			const auto Height = [&Ref](const TCHAR* Name)
			{
				int32 Bone = Ref.FindBoneIndex(Name);
				FTransform T = FTransform::Identity;
				while (Bone != INDEX_NONE)
				{
					T *= Ref.GetRefBonePose()[Bone];
					Bone = Ref.GetParentIndex(Bone);
				}
				return float(T.GetTranslation().Z);
			};
			RestBallHeight = Height(TEXT("ball_l"));
			RestAnkleHeight = Height(TEXT("foot_l"));
		}
	}
	Note(FString::Printf(TEXT("MorphRig self test (ball joint rest height %.2f cm)"), RestBallHeight));
	ComposeTest();
	EndAt = Cursor + 0.5f;
}

// ---------------------------------------------------------------- user input test
void AMorphDirector::SendKey(const FKey& Key, bool bPressed)
{
	if (AMorphPlayerController* PC = Controller())
	{
		// the same entry point device input takes after the platform layer
		PC->InputKey(FInputKeyEventArgs::CreateSimulated(Key, bPressed ? IE_Pressed : IE_Released, bPressed ? 1.f : 0.f));
	}
}

void AMorphDirector::MoveCursor(const FVector2D& Fraction)
{
	if (!GEngine || !GEngine->GameViewport || !GEngine->GameViewport->GetGameViewportWidget().IsValid())
	{
		return;
	}
	const FGeometry& Geometry = GEngine->GameViewport->GetGameViewportWidget()->GetTickSpaceGeometry();
	const FVector2D At = FVector2D(Geometry.GetAbsolutePosition()) + FVector2D(Geometry.GetAbsoluteSize()) * Fraction;
	FSlateApplication& Slate = FSlateApplication::Get();
	Slate.SetCursorPos(At);
	const FPointerEvent Move(0u, At, At - FVector2D(1.0, 0.0), TSet<FKey>(), EKeys::Invalid, 0.f, FModifierKeysState());
	Slate.ProcessMouseMoveEvent(Move);
}

bool AMorphDirector::Click(const FString& Label)
{
	AMorphPlayerController* PC = Controller();
	const TSharedPtr<SWidget> Control = PC && PC->GetPanel().IsValid() ? PC->GetPanel()->FindControl(Label) : nullptr;
	if (!Control.IsValid())
	{
		Note(TEXT("     control not found: ") + Label);
		return false;
	}
	const FGeometry& Geometry = Control->GetTickSpaceGeometry();
	const FVector2D At = FVector2D(Geometry.GetAbsolutePosition()) + FVector2D(Geometry.GetAbsoluteSize()) * 0.5;
	FSlateApplication& Slate = FSlateApplication::Get();
	TSet<FKey> Down;
	Down.Add(EKeys::LeftMouseButton);
	Slate.SetCursorPos(At);
	Slate.ProcessMouseMoveEvent(FPointerEvent(0u, At, At, TSet<FKey>(), EKeys::Invalid, 0.f, FModifierKeysState()));
	Slate.ProcessMouseButtonDownEvent(nullptr, FPointerEvent(0u, At, At, Down, EKeys::LeftMouseButton, 0.f, FModifierKeysState()));
	Slate.ProcessMouseButtonUpEvent(FPointerEvent(0u, At, At, TSet<FKey>(), EKeys::LeftMouseButton, 0.f, FModifierKeysState()));
	return true;
}

void AMorphDirector::TypeText(const FString& Text)
{
	for (const TCHAR Character : Text)
	{
		FSlateApplication::Get().ProcessKeyCharEvent(FCharacterEvent(Character, FModifierKeysState(), 0, false));
	}
}

void AMorphDirector::ComposeInputTest()
{
	const auto Do = [this](TFunction<void()> Action)
	{
		Step(TEXT("do"), MoveTemp(Action));
	};
	const auto Down = [this, &Do](const FKey& Key) { Do([this, Key]() { SendKey(Key, true); }); };
	const auto Up = [this, &Do](const FKey& Key) { Do([this, Key]() { SendKey(Key, false); }); };
	const auto Tap = [this, &Down, &Up](const FKey& Key)
	{
		Down(Key);
		Wait(0.05f);
		Up(Key);
		Wait(0.05f);
	};
	const auto Expect = [this](const FString& Label, TFunction<bool(AMorphCharacter&, AMorphPlayerController&)> Test)
	{
		Step(Label, [this, Label, Test]()
		{
			AMorphCharacter* C = Operative();
			AMorphPlayerController* PC = Controller();
			const bool bOk = C && PC && Test(*C, *PC);
			Check(Label, bOk, C ? FString::Printf(TEXT("[%s clip=%s]"), *C->DescribeState(), *C->GetPrimaryClipId().ToString()) : FString());
		});
	};
	const auto Press = [this, &Do](const FString& Label) { Do([this, Label]() { Check(TEXT("click ") + Label, Click(Label)); }); Wait(0.1f); };
	const auto Fresh = [this, &Tap]()
	{
		Tap(EKeys::Enter);
		Step(TEXT("recentre"), [this]() { Home(); });
		Wait(0.4f);
	};
	const auto Clip = [](AMorphCharacter& C, const TCHAR* Id) { return C.GetPrimaryClipId() == FName(Id); };

	Step(TEXT("setup"), [this]()
	{
		Home();
		if (AMorphPlayerController* PC = Controller())
		{
			PC->SetPanelVisible(true);
			PC->SetPanelTab(0);
			PC->SelectCamera(EMorphCamera::Orbit);
		}
	});
	Wait(1.0f);

	// ---- keys: attacks, channel interrupted midway, moving while aiming
	Tap(EKeys::One);
	Expect(TEXT("key 1 starts melee"), [](AMorphCharacter& C, AMorphPlayerController&) { return C.GetAction() == EMorphAction::Melee; });
	Tap(EKeys::One);
	Wait(0.7f);
	Expect(TEXT("key 1 again chains the combo"), [Clip](AMorphCharacter& C, AMorphPlayerController&) { return Clip(C, TEXT("melee_2")); });
	Wait(1.5f);
	Fresh();
	Tap(EKeys::F);
	Wait(1.2f);
	Expect(TEXT("key F channels"), [Clip](AMorphCharacter& C, AMorphPlayerController&) { return Clip(C, TEXT("channel_loop")); });
	Tap(EKeys::X);
	Expect(TEXT("key X interrupts the channel midway"), [Clip](AMorphCharacter& C, AMorphPlayerController&) { return Clip(C, TEXT("channel_interrupt")); });
	Wait(1.0f);
	Fresh();
	Down(EKeys::W);
	Wait(1.2f);
	Expect(TEXT("holding W runs"), [](AMorphCharacter& C, AMorphPlayerController&) { return C.GetVelocity().Size2D() > 300.f; });
	Down(EKeys::LeftShift);
	Wait(1.0f);
	Expect(TEXT("Shift sprints"), [](AMorphCharacter& C, AMorphPlayerController&) { return C.GetVelocity().Size2D() > 600.f; });
	Up(EKeys::LeftShift);
	Down(EKeys::LeftControl);
	Wait(0.8f);
	Expect(TEXT("Ctrl walks"), [](AMorphCharacter& C, AMorphPlayerController&) { return FMath::Abs(C.GetVelocity().Size2D() - 150.f) < 20.f; });
	Up(EKeys::LeftControl);
	Up(EKeys::W);
	Wait(1.2f);
	Fresh();
	// right mouse: aim at the cursor while walking sideways
	Do([this]() { MoveCursor(FVector2D(0.12, 0.45)); });
	Down(EKeys::RightMouseButton);
	Down(EKeys::D);
	Wait(1.0f);
	Expect(TEXT("right mouse aims while moving"), [](AMorphCharacter& C, AMorphPlayerController&)
	{
		return C.GetVelocity().Size2D() > 100.f && C.IsAiming();
	});
	Down(EKeys::LeftMouseButton);
	Wait(0.05f);
	Up(EKeys::LeftMouseButton);
	Wait(0.05f);
	Expect(TEXT("left mouse fires while moving"), [](AMorphCharacter& C, AMorphPlayerController&) { return C.GetAction() == EMorphAction::Ranged && C.GetVelocity().Size2D() > 100.f; });
	Up(EKeys::D);
	Up(EKeys::RightMouseButton);
	Wait(1.0f);
	Fresh();

	struct FKeyCase { FKey Key; const TCHAR* Clip; float Before; float After; bool bShift; };
	static const FKeyCase Cases[] = {
		{ EKeys::SpaceBar, TEXT("jump_start"), 0.1f, 2.2f, false }, { EKeys::Q, TEXT("dash_f"), 0.05f, 0.8f, false },
		{ EKeys::E, TEXT("blink_out"), 0.05f, 1.2f, false }, { EKeys::Two, TEXT("ranged_fire"), 0.05f, 0.6f, false },
		{ EKeys::Three, TEXT("ranged_burst"), 0.05f, 0.9f, false }, { EKeys::R, TEXT("reload"), 0.05f, 2.3f, false },
		{ EKeys::Four, TEXT("cast_directional"), 0.05f, 1.2f, false }, { EKeys::Five, TEXT("cast_ground"), 0.05f, 1.5f, false },
		{ EKeys::Six, TEXT("cast_self"), 0.05f, 1.4f, false }, { EKeys::C, TEXT("charge_start"), 0.05f, 0.9f, false },
		{ EKeys::G, TEXT("deploy"), 0.05f, 1.9f, false }, { EKeys::V, TEXT("uplink_start"), 0.05f, 0.4f, false },
		{ EKeys::U, TEXT("stun_start"), 0.05f, 4.3f, false }, { EKeys::O, TEXT("sleep_start"), 0.05f, 0.5f, false },
		{ EKeys::Semicolon, TEXT("knockback"), 0.05f, 1.2f, false }, { EKeys::Apostrophe, TEXT("knockup_start"), 0.05f, 2.8f, false },
		{ EKeys::P, TEXT("knockdown_back"), 0.05f, 4.8f, false }, { EKeys::P, TEXT("knockdown_front"), 0.05f, 4.8f, true },
		{ EKeys::Z, TEXT("death_front"), 0.05f, 2.6f, false }, { EKeys::Seven, TEXT("greet"), 0.05f, 2.3f, false },
		{ EKeys::Eight, TEXT("victory"), 0.05f, 0.5f, false }, { EKeys::Nine, TEXT("defeat"), 0.05f, 0.5f, false },
		{ EKeys::Zero, TEXT("dialogue"), 0.05f, 0.5f, false } };
	for (const FKeyCase& Case : Cases)
	{
		if (Case.bShift)
		{
			Down(EKeys::LeftShift);
		}
		Down(Case.Key);
		Wait(0.05f);
		Up(Case.Key);
		if (Case.bShift)
		{
			Up(EKeys::LeftShift);
		}
		Wait(Case.Before);
		const FString Wanted = Case.Clip;
		Expect(FString::Printf(TEXT("key %s%s -> %s"), Case.bShift ? TEXT("Shift+") : TEXT(""), *Case.Key.ToString(), Case.Clip),
			[Wanted](AMorphCharacter& C, AMorphPlayerController&) { return C.GetPrimaryClipId() == FName(*Wanted); });
		if (Case.Key == EKeys::C)
		{
			Wait(1.2f);
			Tap(EKeys::C);
			Wait(0.1f);
			Expect(TEXT("key C again releases the charge"), [Clip](AMorphCharacter& C, AMorphPlayerController&) { return Clip(C, TEXT("charge_release")); });
		}
		Wait(Case.After);
		if (Case.Key == EKeys::Z)
		{
			Tap(EKeys::T);
			Wait(0.2f);
			Expect(TEXT("key T respawns"), [Clip](AMorphCharacter& C, AMorphPlayerController&) { return Clip(C, TEXT("respawn")); });
			Wait(3.3f);
		}
		Fresh();
	}
	for (const TPair<FKey, const TCHAR*>& Hit : { TPair<FKey, const TCHAR*>(EKeys::I, TEXT("hit_f")), TPair<FKey, const TCHAR*>(EKeys::K, TEXT("hit_b")),
		TPair<FKey, const TCHAR*>(EKeys::J, TEXT("hit_l")), TPair<FKey, const TCHAR*>(EKeys::L, TEXT("hit_r")) })
	{
		const FString Wanted = Hit.Value;
		Step(TEXT("zero"), [this]() { EventCounts.Reset(); });
		Tap(Hit.Key);
		Wait(0.5f);
		Expect(FString::Printf(TEXT("key %s -> %s"), *Hit.Key.ToString(), Hit.Value), [this](AMorphCharacter&, AMorphPlayerController&) { return Count(TEXT("hit_impact")) == 1; });
	}

	// ---- toggles and view keys
	Tap(EKeys::B);
	Expect(TEXT("key B roots"), [](AMorphCharacter& C, AMorphPlayerController&) { return C.bRooted; });
	Tap(EKeys::B);
	Tap(EKeys::LeftBracket);
	Tap(EKeys::RightBracket);
	Tap(EKeys::Slash);
	Expect(TEXT("keys [ ] / set silence, disarm, stasis"), [](AMorphCharacter& C, AMorphPlayerController&) { return C.bSilenced && C.bDisarmed && C.bStasis; });
	Fresh();
	Tap(EKeys::Y);
	Tap(EKeys::N);
	Expect(TEXT("keys Y and N: team B with outline"), [](AMorphCharacter& C, AMorphPlayerController&) { return C.GetTeam() == 1 && C.GetOutline(); });
	Tap(EKeys::Y);
	Tap(EKeys::N);
	Tap(EKeys::M);
	Expect(TEXT("key M changes the material view"), [](AMorphCharacter& C, AMorphPlayerController&) { return C.GetViewMode() == EMorphViewMode::Clay; });
	Tap(EKeys::M);
	Tap(EKeys::M);
	Tap(EKeys::M);
	Tap(EKeys::Period);
	Expect(TEXT("key . selects LOD0"), [](AMorphCharacter& C, AMorphPlayerController&) { return C.GetForcedLOD() == 0; });
	Tap(EKeys::Comma);
	Tap(EKeys::Hyphen);
	Expect(TEXT("key - lowers the action rate"), [](AMorphCharacter& C, AMorphPlayerController&) { return FMath::IsNearlyEqual(C.GetActionRate(), 0.75f); });
	Tap(EKeys::Equals);
	static const FKey CameraKeys[6] = { EKeys::F1, EKeys::F2, EKeys::F3, EKeys::F4, EKeys::F5, EKeys::F6 };
	for (int32 i = 0; i < 6; ++i)
	{
		Tap(CameraKeys[i]);
		Expect(FString::Printf(TEXT("key F%d selects camera %d, rendering stays lit"), i + 1, i), [i](AMorphCharacter&, AMorphPlayerController& PC)
		{
			return int32(PC.GetCameraMode()) == i && GEngine->GameViewport->ViewModeIndex == VMI_Lit;
		});
	}
	Tap(EKeys::F1);
	Tap(EKeys::F7);
	Expect(TEXT("key F7 shows the skeleton"), [](AMorphCharacter&, AMorphPlayerController& PC) { return PC.GetSkeletonOverlay(); });
	Tap(EKeys::F7);
	Tap(EKeys::H);
	Expect(TEXT("key H shows help"), [](AMorphCharacter&, AMorphPlayerController& PC) { const AMorphHUD* HUD = PC.GetHUD<AMorphHUD>(); return HUD && HUD->bShowHelp; });
	Tap(EKeys::H);
	Tap(EKeys::Tab);
	Expect(TEXT("key Tab hides the panel"), [](AMorphCharacter&, AMorphPlayerController& PC) { return !PC.IsPanelVisible(); });
	Tap(EKeys::Tab);
	Tap(EKeys::F10);
	Wait(0.5f);
	Expect(TEXT("key F10 shows ten instances"), [this](AMorphCharacter&, AMorphPlayerController&) { return Room()->GetInstanceCount() == 10; });
	Tap(EKeys::F10);
	Wait(0.3f);

	// ---- panel: the five things a user must be able to do
	Fresh();
	Press(TEXT("channel start / finish [F]"));
	Wait(1.2f);
	Press(TEXT("INTERRUPT / cancel [X]"));
	Expect(TEXT("panel: interrupt a channel midway"), [Clip](AMorphCharacter& C, AMorphPlayerController&) { return Clip(C, TEXT("channel_interrupt")); });
	Wait(0.8f);
	Press(TEXT("forward"));
	Wait(0.8f);
	Press(TEXT("shot [2]"));
	Expect(TEXT("panel: fire while moving"), [](AMorphCharacter& C, AMorphPlayerController&) { return C.GetAction() == EMorphAction::Ranged && C.GetVelocity().Size2D() > 200.f; });
	Press(TEXT("STOP"));
	Wait(0.6f);
	Press(TEXT("RESET character [Enter]"));
	Expect(TEXT("panel: reset the character"), [](AMorphCharacter& C, AMorphPlayerController&) { return C.GetAction() == EMorphAction::None && C.GetStatus() == EMorphStatus::None; });
	Wait(0.3f);
	Press(TEXT("PLAY SPEECH SAMPLE [0]"));
	Wait(0.3f);
	Expect(TEXT("panel: play the speech sample"), [Clip](AMorphCharacter& C, AMorphPlayerController&) { return Clip(C, TEXT("dialogue")); });
	Do([this]() { if (AMorphCharacter* C = Operative()) C->ResetCharacter(); });
	Press(TEXT("Face"));
	Wait(0.2f);
	Press(TEXT("joy"));
	Expect(TEXT("panel: expression preset"), [](AMorphCharacter& C, AMorphPlayerController&) { return C.FaceOverrides.Contains(TEXT("exp_joy")); });
	Press(TEXT("PP"));
	Expect(TEXT("panel: viseme control"), [](AMorphCharacter& C, AMorphPlayerController&) { return C.FaceOverrides.Contains(TEXT("vis_PP")) && !C.FaceOverrides.Contains(TEXT("exp_joy")); });
	Press(TEXT("clear face"));
	Press(TEXT("View"));
	Wait(0.2f);
	Press(TEXT("top-down [F4]"));
	Press(TEXT("team B  amber / rings"));
	Expect(TEXT("panel: camera and team buttons"), [](AMorphCharacter& C, AMorphPlayerController& PC) { return PC.GetCameraMode() == EMorphCamera::TopDown && C.GetTeam() == 1; });
	Press(TEXT("team A  cyan / triangle"));
	Press(TEXT("orbit [F1]"));

	// ---- browser: search by typing, then step through every entry
	Press(TEXT("Browser"));
	Wait(0.3f);
	Press(TEXT("search: name, loop, pose, upper_body ..."));
	Do([this]() { TypeText(TEXT("sleep_st")); });
	Wait(0.3f);
	Press(TEXT("sleep_start"));
	Expect(TEXT("browser: search and select a clip"), [Clip](AMorphCharacter& C, AMorphPlayerController&) { return Clip(C, TEXT("sleep_start")); });
	Step(TEXT("zero"), [this]() { Browsed.Reset(); });
	for (int32 i = 0; i < 96; ++i)
	{
		Do([this]()
		{
			Click(TEXT("next"));
			if (const AMorphCharacter* C = Operative())
			{
				// additive entries play as a hit over the idle pose
				const FName Hit = C->GetAdditiveClipId();
				Browsed.Add(Hit.IsNone() ? C->GetPrimaryClipId() : Hit);
			}
		});
		Wait(0.05f);
	}
	Expect(TEXT("browser: next steps through all 96 entries"), [this](AMorphCharacter& C, AMorphPlayerController&)
	{
		int32 Found = 0;
		for (const FMorphClip& Entry : C.GetLibrary()->Clips)
		{
			Found += Browsed.Contains(Entry.Id) ? 1 : 0;
		}
		Note(FString::Printf(TEXT("     %d of %d"), Found, C.GetLibrary()->Clips.Num()));
		return Found == 96;
	});
	Press(TEXT("stop preview"));
	Fresh();
}

void AMorphDirector::StartInputTest()
{
	Begin(EMode::Test, TEXT("input test"));
	TracePath = OutputDir(TEXT("inputtest.txt"));
	Checks = Failures = 0;
	bAllowPlayerInput = true;
	Note(TEXT("MorphRig input test: simulated key presses through the player controller and clicks on the Slate panel"));
	ComposeInputTest();
	EndAt = Cursor + 0.2f;
}

// ---------------------------------------------------------------- performance
void AMorphDirector::StartPerf()
{
	Begin(EMode::Perf, TEXT("performance sample"));
	TracePath = OutputDir(TEXT("perf_trace.txt"));
	PerfPhase = 0;
	PerfClock = 0.f;
	Samples.Reset();
	PerfRows.Reset();
	PerfSummary.Reset();
	PerfRows.Add(TEXT("instances,frame,frame_ms,game_thread_ms,render_thread_ms,gpu_ms"));
	Console(TEXT("t.MaxFPS"), TEXT("0"));
	Console(TEXT("r.VSync"), TEXT("0"));
	Console(TEXT("r.ScreenPercentage"), TEXT("100"));
	Console(TEXT("t.IdleWhenNotForeground"), TEXT("0"));
	if (AMorphPlayerController* PC = Controller())
	{
		PC->SetPanelVisible(false);
		PC->SelectCamera(EMorphCamera::Lineup);
	}
}

void AMorphDirector::TickPerf(float DeltaSeconds)
{
	const double Now = FPlatformTime::Seconds();
	const double Frame = (Now - PerfLast) * 1000.0;
	PerfLast = Now;
	PerfClock += float(Frame / 1000.0);
	const int32 Instances = PerfPhase < 2 ? 1 : 10;
	const bool bWarmup = PerfPhase % 2 == 0;
	if (bWarmup)
	{
		if (PerfClock > (PerfPhase == 0 ? 15.f : 8.f))
		{
			++PerfPhase;
			PerfClock = 0.f;
			Samples.Reset();
		}
		return;
	}
	FFrame S;
	S.Frame = Frame;
	S.Game = FPlatformTime::ToMilliseconds(GGameThreadTime);
	S.Render = FPlatformTime::ToMilliseconds(GRenderThreadTime);
	S.Gpu = FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles());
	Samples.Add(S);
	if (PerfClock < 30.f)
	{
		return;
	}
	TArray<double> Sorted;
	double Sum = 0.0, Game = 0.0, Render = 0.0, Gpu = 0.0;
	for (int32 i = 0; i < Samples.Num(); ++i)
	{
		const FFrame& F = Samples[i];
		PerfRows.Add(FString::Printf(TEXT("%d,%d,%.3f,%.3f,%.3f,%.3f"), Instances, i, F.Frame, F.Game, F.Render, F.Gpu));
		Sorted.Add(F.Frame);
		Sum += F.Frame;
		Game += F.Game;
		Render += F.Render;
		Gpu += F.Gpu;
	}
	Sorted.Sort();
	const int32 N = Sorted.Num();
	const auto Pct = [&Sorted, N](double P) { return N ? Sorted[FMath::Clamp(int32(P * (N - 1)), 0, N - 1)] : 0.0; };
	int32 Slow = 0;
	for (const double V : Sorted)
	{
		Slow += V > 1000.0 / 60.0 ? 1 : 0;
	}
	PerfSummary.Add(FString::Printf(
		TEXT("instances=%d frames=%d seconds=%.1f avg_ms=%.3f avg_fps=%.1f median_ms=%.3f p95_ms=%.3f p99_ms=%.3f max_ms=%.3f frames_over_16.67ms=%d game_ms=%.3f render_ms=%.3f gpu_ms=%.3f"),
		Instances, N, Sum / 1000.0, Sum / N, 1000.0 * N / Sum, Pct(0.5), Pct(0.95), Pct(0.99), Pct(1.0), Slow, Game / N, Render / N, Gpu / N));
	Note(PerfSummary.Last());
	Samples.Reset();
	++PerfPhase;
	PerfClock = 0.f;
	if (PerfPhase == 2)
	{
		Room()->SetInstanceCount(10);
		return;
	}
	// ---- write the report
	FIntPoint Size(0, 0);
	if (GEngine && GEngine->GameViewport && GEngine->GameViewport->Viewport)
	{
		Size = GEngine->GameViewport->Viewport->GetSizeXY();
	}
	const auto CVar = [](const TCHAR* Name) -> FString
	{
		const IConsoleVariable* V = IConsoleManager::Get().FindConsoleVariable(Name);
		return V ? V->GetString() : FString(TEXT("n/a"));
	};
	const FPlatformMemoryConstants& Memory = FPlatformMemory::GetConstants();
	TArray<FString> Report;
	Report.Add(TEXT("# MorphRig performance sample"));
	Report.Add(FString::Printf(TEXT("cpu=%s (%d cores / %d threads)"), *FPlatformMisc::GetCPUBrand(), FPlatformMisc::NumberOfCores(), FPlatformMisc::NumberOfCoresIncludingHyperthreads()));
	Report.Add(FString::Printf(TEXT("ram_gib=%llu"), Memory.TotalPhysicalGB));
	Report.Add(FString::Printf(TEXT("gpu=%s driver=%s rhi=%s"), *GRHIAdapterName, *GRHIAdapterUserDriverVersion, GDynamicRHI ? GDynamicRHI->GetName() : TEXT("?")));
	Report.Add(FString::Printf(TEXT("os=%s"), *FPlatformMisc::GetOSVersion()));
	Report.Add(FString::Printf(TEXT("build=%s resolution=%dx%d offscreen=%d"), LexToString(FApp::GetBuildConfiguration()), Size.X, Size.Y,
		FParse::Param(FCommandLine::Get(), TEXT("RenderOffScreen")) ? 1 : 0));
	for (const TCHAR* Name : { TEXT("r.ScreenPercentage"), TEXT("r.VSync"), TEXT("t.MaxFPS"), TEXT("r.AntiAliasingMethod"),
		TEXT("r.DynamicGlobalIlluminationMethod"), TEXT("r.ReflectionMethod"), TEXT("r.Shadow.Virtual.Enable"),
		TEXT("sg.ShadowQuality"), TEXT("sg.PostProcessQuality"), TEXT("sg.TextureQuality") })
	{
		Report.Add(FString::Printf(TEXT("%s=%s"), Name, *CVar(Name)));
	}
	Report.Add(TEXT("frame generation: none; warm-up 15 s (1 instance) and 8 s (10 instances), then 30 s samples"));
	Report.Append(PerfSummary);
	FFileHelper::SaveStringArrayToFile(Report, *OutputDir(TEXT("perf_summary.txt")));
	FFileHelper::SaveStringArrayToFile(PerfRows, *OutputDir(TEXT("perf_frames.csv")));
	Room()->SetInstanceCount(1);
	Finish();
}

// ---------------------------------------------------------------- tick
void AMorphDirector::TickExtras(float DeltaSeconds)
{
	AMorphGameMode* G = Room();
	if (!G || (G->GetExtras().Num() == 0 && Mode != EMode::Perf))
	{
		ExtraClock = 0.f;
		return;
	}
	ExtraClock -= DeltaSeconds;
	if (ExtraClock > 0.f)
	{
		return;
	}
	ExtraClock = 3.0f;
	static const TCHAR* Pool[] = { TEXT("run_f"), TEXT("victory"), TEXT("melee_1"), TEXT("walk_l"), TEXT("greet"), TEXT("cast_self"),
		TEXT("sprint_f"), TEXT("idle_combat"), TEXT("reload"), TEXT("run_br"), TEXT("dialogue"), TEXT("uplink_loop"), TEXT("melee_3"),
		TEXT("stun_loop"), TEXT("walk_f"), TEXT("channel_loop"), TEXT("defeat"), TEXT("charge_hold") };
	const int32 Num = UE_ARRAY_COUNT(Pool);
	for (int32 i = 0; i < G->GetExtras().Num(); ++i)
	{
		if (AMorphCharacter* Extra = G->GetExtras()[i])
		{
			Extra->PreviewClip(FName(Pool[(i * 5 + ExtraStep) % Num]));
		}
	}
	if (Mode == EMode::Perf && G->GetOperative())
	{
		G->GetOperative()->PreviewClip(FName(Pool[(ExtraStep * 7 + 3) % Num]));
	}
	++ExtraStep;
}

void AMorphDirector::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (QuitCountdown >= 0 && QuitCountdown-- == 0)
	{
		FPlatformMisc::RequestExit(false);
	}
	AMorphCharacter* C = Operative();
	if (!C)
	{
		return;
	}
	if (bCommandLinePending)
	{
		bCommandLinePending = false;
		RunCommandLine();
	}
	TickExtras(DeltaSeconds);
	if (bDriving)
	{
		const float Yaw = C->GetDesiredYaw() - DriveAngle;
		C->SetMoveInput(FRotator(0.f, Yaw, 0.f).Vector());
		// stay on the floor: jump back to the middle like a film cut
		if (Mode != EMode::Test && C->GetActorLocation().Size2D() > 1100.f)
		{
			C->SetActorLocation(FVector(0.f, 0.f, C->GetActorLocation().Z), false, nullptr, ETeleportType::TeleportPhysics);
			C->ResetSecondary();
		}
	}
	if (Mode == EMode::None)
	{
		return;
	}
	if (Mode == EMode::Perf)
	{
		if (PerfLast <= 0.0)
		{
			PerfLast = FPlatformTime::Seconds();
		}
		TickPerf(DeltaSeconds);
		return;
	}
	if (Mode == EMode::Capture && WarmupFrames > 0)
	{
		--WarmupFrames;
		return;
	}
	if (bProbe)
	{
		ProbeTime += DeltaSeconds;
		Probe();
	}
	while (NextStep < Steps.Num() && Steps[NextStep].At <= Clock + 1e-4f)
	{
		const FStep Current = Steps[NextStep++];
		if (Mode != EMode::Test && Current.Label != TEXT("camera") && Current.Label != TEXT("setup"))
		{
			Note(Current.Label);
		}
		Current.Do();
		if (Mode == EMode::None)
		{
			return;
		}
	}
	if (bCapturing)
	{
		if (TurnRate != 0.f)
		{
			TurnYaw += TurnRate * DeltaSeconds;
			if (AMorphPlayerController* PC = Controller())
			{
				PC->SetFixedView(C->GetActorLocation() + FVector(0.f, 0.f, TurnHeight), TurnYaw, TurnPitch, TurnDistance, 34.f);
			}
		}
		if (C->ConsumeAudioStarted())
		{
			AudioFrames.Add(FMath::Max(0, FrameIndex - 1));
		}
		FScreenshotRequest::RequestScreenshot(CaptureDir / FString::Printf(TEXT("frame_%05d.png"), FrameIndex), false, false);
		++FrameIndex;
	}
	Clock += DeltaSeconds;
	if (Clock >= EndAt && NextStep >= Steps.Num())
	{
		Finish();
	}
}
