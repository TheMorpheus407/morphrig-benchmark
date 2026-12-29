// MORPHRIG - automation: text commands, video capture, frame timing and the self test. All optional, started from the command line.
#include "OperativeShowcase.h"
#include "OperativeRoom.h"
#include "OperativePanel.h"
#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/AudioComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "DynamicRHI.h"
#include "Framework/Application/SlateApplication.h"
#include "Widgets/SWindow.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "HAL/PlatformFileManager.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "ImageUtils.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "RHI.h"
#include "RHIStats.h"
#include "RenderTimer.h"
#include "UnrealClient.h"
#include <cstdio>

static void Quit(AOperativeController* C, int32 Code) { FPlatformMisc::RequestExitWithStatus(false, uint8(Code)); }

// ================================================================================================ text commands
bool RunMorphCommand(AOperativeController* O, const FString& Line)
{
	TArray<FString> A; Line.ParseIntoArrayWS(A); if (!A.Num() || A[0].StartsWith(TEXT("#"))) return true; AOperativeCharacter* H = O->Hero; const FString C = A[0].ToLower(); auto S = [&](int32 i) { return A.IsValidIndex(i) ? A[i] : FString(); }; auto F = [&](int32 i, float D = 0.f) { return A.IsValidIndex(i) ? FCString::Atof(*A[i]) : D; };
	if (C == TEXT("cam")) { const FString M = S(1).ToLower(); O->SetCamera(M == TEXT("side") ? EOpCamera::Side : M == TEXT("front") ? EOpCamera::Front : M == TEXT("top") ? EOpCamera::TopDown : M == TEXT("face") ? EOpCamera::Face : M == TEXT("turntable") ? EOpCamera::Turntable : EOpCamera::Close); }
	else if (C == TEXT("camrel")) { O->CamYaw = F(1); O->CamPitch = F(2, O->CamPitch); O->CamDistScale = F(3, 1.f); O->SnapCamera(); } else if (C == TEXT("focus")) { O->CamFocusOffset = FVector(F(1), F(2), F(3)); O->SnapCamera(); }
	else if (C == TEXT("do")) H->Do(*S(1)); else if (C == TEXT("move")) H->SetMove(FVector(F(1), F(2), 0)); else if (C == TEXT("gait")) H->SetGait(S(1) == TEXT("walk") ? EOperativeGait::Walk : S(1) == TEXT("sprint") ? EOperativeGait::Sprint : EOperativeGait::Run); else if (C == TEXT("strafe")) H->SetFacing(F(1) > 0, F(2)); else if (C == TEXT("dash")) H->Dash(FVector(F(1), F(2), 0));
	else if (C == TEXT("goto")) O->GoTo(FVector(F(1), F(2), F(3)), F(4)); else if (C == TEXT("aim")) { if (S(1) == TEXT("off")) { H->SetAim(false); O->SetManualAim(false, 0, 0); } else if (S(1) == TEXT("target")) { H->SetAim(true); O->SelectTarget(int32(F(2))); } else { H->SetAim(true); H->SetAimAngles(F(1), F(2)); } }
	else if (C == TEXT("effect")) O->Effect(*S(1), F(2, 1.5f), F(3)); else if (C == TEXT("hit")) O->HitFrom(F(1)); else if (C == TEXT("kill")) O->KillFrom(F(1)); else if (C == TEXT("respawn")) H->Respawn(); else if (C == TEXT("reset")) O->ResetAll(); else if (C == TEXT("rate")) H->ActionRate = H->ViewRate = F(1, 1.f);
	else if (C == TEXT("view")) { O->OpenViewer(*S(1)); H->bViewPaused = false; } else if (C == TEXT("pause")) H->bViewPaused = F(1, 1.f) > 0; else if (C == TEXT("endview")) H->EndView(); else if (C == TEXT("lod")) O->SetLod(int32(F(1))); else if (C == TEXT("mode")) H->SetViewMode(int32(F(1))); else if (C == TEXT("team")) H->SetTeam(S(1).ToLower() == TEXT("b")); else if (C == TEXT("outline")) H->SetOutline(F(1) > 0); else if (C == TEXT("icon")) H->SetIcon(F(1) > 0); else if (C == TEXT("wire")) H->SetWireframe(F(1) > 0);
	else if (C == TEXT("skeleton")) { if (O->Hud()) O->Hud()->bSkeleton = F(1) > 0; } else if (C == TEXT("contacts")) { if (O->Hud()) O->Hud()->bContacts = F(1) > 0; } else if (C == TEXT("bones")) { if (O->Hud()) O->Hud()->bBoneNames = F(1) > 0; }
	else if (C == TEXT("face")) { H->Face.Manual.Add(*S(1), F(2)); H->Face.bAutoBlink = false; } else if (C == TEXT("override")) H->Face.bOverride = F(1) > 0; else if (C == TEXT("expr")) { H->Face.Expression = *S(1); H->Face.ExpressionWeight = F(2, 1.f); } else if (C == TEXT("viseme")) { H->Face.Viseme = *S(1); H->Face.VisemeWeight = F(2, 1.f); } else if (C == TEXT("gaze")) { H->Face.bManualGaze = true; H->Face.Gaze = FVector2f(F(1), F(2)); } else if (C == TEXT("facereset")) H->Face.Reset(); else if (C == TEXT("speech")) O->PlaySpeech();
	else if (C == TEXT("stance")) H->SetStance(S(1) == TEXT("wounded") ? EOperativeStance::Wounded : S(1) == TEXT("combat") ? EOperativeStance::Combat : S(1) == TEXT("relaxed") ? EOperativeStance::Relaxed : EOperativeStance::Auto); else if (C == TEXT("instances")) O->SetInstances(int32(F(1, 1))); else if (C == TEXT("showcase")) O->StartShowcase(); else if (C == TEXT("panel")) { if (O->Panel) O->Panel->SelectTab(int32(F(1))); } else if (C == TEXT("ui")) { if (O->bPanel != (F(1) > 0)) O->TogglePanel(); } else if (C == TEXT("console")) { FString R = Line.RightChop(8); GEngine->Exec(O->GetWorld(), *R); }
	else if (C == TEXT("ik")) H->bFootIK = F(1) > 0; else if (C == TEXT("secondary")) H->bSecondary = F(1) > 0; else if (C == TEXT("look")) { H->bHasLook = A.Num() > 3; if (H->bHasLook) H->LookPoint = FVector(F(1), F(2), F(3)); } else if (C == TEXT("fov")) O->FovOverride = F(1); else return false;
	return true;
}

static bool SavePng(const FString& Path, int32 W, int32 H, const TArray<FColor>& Px)
{
	TArray<FColor> Q = Px; for (FColor& C : Q) C.A = 255; IImageWrapperModule& M = FModuleManager::LoadModuleChecked<IImageWrapperModule>(TEXT("ImageWrapper")); const TSharedPtr<IImageWrapper> I = M.CreateImageWrapper(EImageFormat::PNG); if (!I->SetRaw(Q.GetData(), int64(Q.Num()) * 4, W, H, ERGBFormat::BGRA, 8)) return false; return FFileHelper::SaveArrayToFile(TArrayView64<const uint8>(I->GetCompressed(3)), *Path);
}

/** -MorphScript=<file>: one command per line, additionally "wait s", "shot name", "shotui name", "log text", "quit" */
class FOpScript : public FOpTool
{
public:
	TArray<FString> L; int32 I = 0; float Hold = 0.f; FString Out; bool bWaiting = false; AOperativeController* O = nullptr; FString Shot; int32 Failed = 0;
	virtual void Begin(AOperativeController* C) override
	{
		O = C; O->bScripted = true; FString P; FParse::Value(FCommandLine::Get(), TEXT("MorphScript="), P); FFileHelper::LoadFileToStringArray(L, *P); Out = FPaths::GetPath(P); FParse::Value(FCommandLine::Get(), TEXT("MorphOut="), Out); IFileManager::Get().MakeDirectory(*Out, true); Hold = 1.5f;
		UGameViewportClient::OnScreenshotCaptured().AddLambda([this](int32 W, int32 H, const TArray<FColor>& Px) { if (Shot.IsEmpty()) return; SavePng(Out / (Shot + TEXT(".png")), W, H, Px); Shot.Reset(); bWaiting = false; });
	}
	float Watch = 0.f; int32 Follow = 0, DragLeft = 0; FVector2D DragStep = FVector2D::ZeroVector, DragPos = FVector2D::ZeroVector;
	virtual void Tick(float Dt) override
	{
		if (Watch > 0.f && O->Hero->GetDebug().MaxBoneStep > Watch) { const FOpDebug& D = O->Hero->GetDebug(); O->Log(TEXT("WATCH"), FString::Printf(TEXT("%s %.0f deg  %s phase %.3f speed %.0f  knee %.1f/%.1f reach %.3f/%.3f pull %.1f/%.1f planted %d/%d pelvis %.1f inertia %.2f  %s"), *D.StepBone.ToString(), D.MaxBoneStep, *O->Hero->GetState().ToString(), O->Hero->GetPhase(), O->Hero->GetSpeed2D(), D.KneeOut[0], D.KneeOut[1], D.Reach[0], D.Reach[1], D.Pull[0], D.Pull[1], D.bPlanted[0], D.bPlanted[1], D.PelvisOffset, D.InertiaAlpha, *O->Hero->DescribeLocomotion())); }
		if (Follow > 0) { --Follow; const FOpDebug& D = O->Hero->GetDebug(); O->Log(TEXT("FOLLOW"), FString::Printf(TEXT("x %.0f ph %.2f v %.0f z %.1f gnd %d  heel %.0f,%.0f/%.0f,%.0f plan %.0f/%.0f off %.1f/%.1f want %.1f/%.1f  clear %.1f/%.1f  pl %d/%d reach %.2f/%.2f pull %.1f/%.1f pelvis %.1f slip %.2f/%.2f"), O->Hero->GetActorLocation().X, O->Hero->GetPhase(), O->Hero->GetSpeed2D(), O->Hero->GetActorLocation().Z, O->Hero->GetCharacterMovement()->IsMovingOnGround(), D.HeelWorld[0].X, D.HeelWorld[0].Z, D.HeelWorld[1].X, D.HeelWorld[1].Z, O->Hero->PlannedHeel[0].X, O->Hero->PlannedHeel[1].X, D.Off[0], D.Off[1], D.OffWant[0], D.OffWant[1], D.FootClear[0], D.FootClear[1], D.bPlanted[0], D.bPlanted[1], D.Reach[0], D.Reach[1], D.Pull[0], D.Pull[1], D.PelvisOffset, D.Slip[0], D.Slip[1])); }
		if (DragLeft > 0)
		{
			FSlateApplication& Sl = FSlateApplication::Get(); TSet<FKey> Rm; Rm.Add(EKeys::RightMouseButton); const FVector2D N = DragPos + DragStep; Sl.ProcessMouseMoveEvent(FPointerEvent(0, N, DragPos, DragStep, Rm, FModifierKeysState())); DragPos = N; if (--DragLeft == 0) Sl.ProcessMouseButtonUpEvent(FPointerEvent(0, N, N, TSet<FKey>(), EKeys::RightMouseButton, 0, FModifierKeysState()));
		}
		if (bWaiting) return; Hold -= Dt; while (Hold <= 0.f && I < L.Num() && !bWaiting)
		{
			const FString S = L[I++].TrimStartAndEnd(); FString C, R; if (!S.Split(TEXT(" "), &C, &R)) C = S; if (C == TEXT("wait")) Hold = FCString::Atof(*R); else if (C == TEXT("shot") || C == TEXT("shotui")) { Shot = R; bWaiting = true; FScreenshotRequest::RequestScreenshot(C == TEXT("shotui")); } else if (C == TEXT("log")) O->Log(TEXT("SCRIPT"), R); else if (C == TEXT("quit")) { O->Log(TEXT("SCRIPT"), FString::Printf(TEXT("done, %d unknown commands"), Failed)); Quit(O, Failed ? 3 : 0); I = L.Num(); return; }
			else if (C == TEXT("stat")) { const FOpDebug& D = O->Hero->GetDebug(); O->Log(TEXT("STAT"), FString::Printf(TEXT("%s state=%s speed=%.1f helperErr=%.3f muzzleDir=%s aim=%.1f,%.1f slip=%.3f/%.3f clear=%.2f/%.2f pelvis=%.2f step=%.1f loc=%s lod=%d voice=%d lipsync=%+.3f cam=%s"), *R, *O->Hero->GetState().ToString(), O->Hero->GetSpeed2D(), D.HelperErrorDeg, *D.MuzzleDir.ToString(), O->Hero->GetAim().X, O->Hero->GetAim().Y, D.Slip[0], D.Slip[1], D.FootClear[0], D.FootClear[1], D.PelvisOffset, D.MaxBoneStep, *O->Hero->GetActorLocation().ToString(), O->ShownLod(), O->Hero->Voice->IsPlaying(), O->Hero->LipSyncError(), *O->DescribeCamera().ToCompactString())); }
			else if (C == TEXT("watch")) Watch = FCString::Atof(*R); else if (C == TEXT("follow")) Follow = FCString::Atoi(*R); else if (C == TEXT("interactive")) O->bScripted = FCString::Atoi(*R) == 0; else if (C == TEXT("key")) { FString Nm, Dn; if (!R.Split(TEXT(" "), &Nm, &Dn)) Nm = R; FSlateApplication& Sl = FSlateApplication::Get(); Sl.SetAllUserFocusToGameViewport(); const FKeyEvent Ev(FKey(*Nm), FModifierKeysState(), 0, false, 0, 0); if (Dn != TEXT("up")) Sl.ProcessKeyDownEvent(Ev); if (Dn != TEXT("down")) Sl.ProcessKeyUpEvent(Ev); O->Log(TEXT("UI"), TEXT("key ") + R); } else if (C == TEXT("wheel") || C == TEXT("drag"))
			{	// pointer events over the middle of the picture, through the same path as a real mouse
				FSlateApplication& Sl = FSlateApplication::Get(); FVector2D Sz(1920, 1080); if (GEngine->GameViewport) GEngine->GameViewport->GetViewportSize(Sz); FVector2D P = Sz * .5; if (TSharedPtr<SWindow> Wi = GEngine->GameViewport ? GEngine->GameViewport->GetWindow() : nullptr) P += Wi->GetPositionInScreen(); TSet<FKey> None, Rm; Rm.Add(EKeys::RightMouseButton); FString Dx, Dy; if (!R.Split(TEXT(" "), &Dx, &Dy)) Dx = R; const FVector2D Dl(FCString::Atof(*Dx), FCString::Atof(*Dy)); Sl.ProcessMouseMoveEvent(FPointerEvent(0, P, P, None, EKeys::Invalid, 0, FModifierKeysState()), true);
				if (C == TEXT("wheel")) Sl.ProcessMouseWheelOrGestureEvent(FPointerEvent(0, P, P, None, EKeys::Invalid, float(Dl.X), FModifierKeysState()), nullptr);
				else { Sl.ProcessMouseButtonDownEvent(nullptr, FPointerEvent(0, P, P, Rm, EKeys::RightMouseButton, 0, FModifierKeysState())); DragLeft = 12; DragStep = Dl / 12.0; DragPos = P; }
				O->Log(TEXT("UI"), C + TEXT(" ") + R);
			}
			else if (C == TEXT("fixed")) { FApp::SetUseFixedTimeStep(true); FApp::SetFixedDeltaTime(1.0 / 60.0); } else if (C == TEXT("click")) { if (!O->Panel || !O->Panel->ClickButton(R)) { ++Failed; O->Log(TEXT("SCRIPT"), TEXT("cannot click ") + R); } else O->Log(TEXT("UI"), TEXT("clicked ") + R); } else if (C == TEXT("type")) { if (O->Panel) O->Panel->TypeSearch(R); } else if (!RunMorphCommand(O, S)) { ++Failed; O->Log(TEXT("SCRIPT"), TEXT("unknown: ") + S); }
		}
	}
};

// ================================================================================================ video
/** -MorphCapture=turntable|motion|face -MorphOut=<raw BGRA stream or fifo>: every rendered frame of a fixed 1/30 or 1/60 s step */
class FOpCapture : public FOpTool
{
public:
	FString Kind, Out; AOperativeController* O = nullptr; std::FILE* Fp = nullptr; int32 Frames = 0; float T = -4.f; bool bDone = false, bStarted = false; float EndT = 1e9f; int32 Stage = 0; int32 Skip = 0;
	virtual void Begin(AOperativeController* C) override
	{
		O = C; FParse::Value(FCommandLine::Get(), TEXT("MorphCapture="), Kind); FParse::Value(FCommandLine::Get(), TEXT("MorphOut="), Out); O->bScripted = true; FApp::SetUseFixedTimeStep(true); FApp::SetFixedDeltaTime(1.0 / 60.0); if (O->bPanel) O->TogglePanel(); Fp = std::fopen(TCHAR_TO_UTF8(*Out), "wb"); if (!Fp) { UE_LOG(LogMorphRig, Error, TEXT("cannot open %s"), *Out); Quit(O, 2); return; }
		UGameViewportClient::OnScreenshotCaptured().AddLambda([this](int32 W, int32 H, const TArray<FColor>& Px) { if (!Fp) return; std::fwrite(Px.GetData(), 4, size_t(Px.Num()), Fp); ++Frames; if (Frames == 1) O->Log(TEXT("CAPTURE"), FString::Printf(TEXT("%dx%d BGRA"), W, H)); });
		if (Kind == TEXT("turntable")) { O->ResetAll(); O->SetCamera(EOpCamera::Turntable); O->TurnSpeed = 30.f; O->Hero->SetStance(EOperativeStance::Relaxed); } else if (Kind == TEXT("face")) { O->ResetAll(); O->SetCamera(EOpCamera::Face); O->Hero->SetStance(EOperativeStance::Relaxed); }
	}
	void Say(const TCHAR* C) { O->Director.Caption = C; }
	virtual void Tick(float Dt) override
	{
		if (bDone || !Fp) return; T += Dt; if (T < 0.f) return; AOperativeCharacter* H = O->Hero;
		if (!bStarted) { bStarted = true; if (Kind == TEXT("motion")) O->StartShowcase(); if (Kind == TEXT("face")) H->Do(TEXT("dialogue")); if (Kind == TEXT("turntable")) { O->OrbitYaw = 0.f; Say(TEXT("MORPHRIG Operative, real-time in Unreal Engine")); } }
		if (Kind == TEXT("turntable"))
		{
			auto At = [&](float S, int32 N, TFunction<void()> F) { if (Stage == N && T >= S) { ++Stage; F(); } }; At(3.f, 0, [&]() { O->Director.Caption.Reset(); }); At(12.f, 1, [&]() { H->SetStance(EOperativeStance::Combat); }); At(17.f, 2, [&]() { H->SetOutline(true); Say(TEXT("Team A: cyan accent, triangle icon, solid outline")); }); At(20.f, 3, [&]() { H->SetTeam(true); Say(TEXT("Team B: orange accent, square icon, broken outline")); }); At(24.f, 4, [&]() { H->SetOutline(false); H->SetTeam(false); H->SetViewMode(1); Say(TEXT("Mesh without textures")); }); At(28.f, 5, [&]() { H->SetViewMode(2); Say(TEXT("World normals")); }); At(32.f, 6, [&]() { H->SetViewMode(1); H->SetWireframe(true); O->CamDistScale = .40f; O->CamFocusOffset = FVector(0, 0, 44); Say(TEXT("LOD 0 wireframe, 76,868 triangles")); }); EndT = 36.f;
		}
		else if (Kind == TEXT("face"))
		{
			static const TCHAR* Ex[6] = { TEXT("joy"), TEXT("anger"), TEXT("concern"), TEXT("surprise"), TEXT("pain"), TEXT("focus") }; const float T0 = 17.2f; if (T >= T0 && Stage == 0) { Say(TEXT("Individual left and right controls")); ++Stage; H->Face.bAutoBlink = false; H->Face.Manual.Add(TEXT("blink_l"), 1.f); } auto At = [&](float S, int32 N, TFunction<void()> F) { if (Stage == N && T >= T0 + S) { ++Stage; F(); } };
			At(.45f, 1, [&]() { H->Face.Manual.Reset(); H->Face.Manual.Add(TEXT("blink_r"), 1.f); }); At(.9f, 2, [&]() { H->Face.Manual.Reset(); H->Face.Manual.Add(TEXT("brow_up_l"), 1.f); H->Face.Manual.Add(TEXT("brow_down_r"), .8f); H->Face.Manual.Add(TEXT("smile_l"), .9f); }); At(1.8f, 3, [&]() { H->Face.Manual.Reset(); H->Face.bAutoBlink = true; }); for (int32 i = 0; i < 6; ++i) At(2.4f + 1.3f * i, 4 + i, [&, i]() { H->Face.Expression = Ex[i]; H->Face.ExpressionWeight = 1.f; Say(*FString::Printf(TEXT("Expression preset: %s"), Ex[i])); }); At(10.2f, 10, [&]() { H->Face.ExpressionWeight = 0.f; O->Director.Caption.Reset(); }); EndT = T0 + 11.2f;
		}
		else if (Kind == TEXT("motion") && !O->IsShowcase()) EndT = FMath::Min(EndT, T + .4f);
		if (T >= EndT) { bDone = true; Finish(); return; }
		if ((Skip++ % 2) == 0) FScreenshotRequest::RequestScreenshot(false);                          // 60 Hz simulation, 30 fps film
	}
	void Finish() { O->Log(TEXT("CAPTURE"), FString::Printf(TEXT("%d frames"), Frames)); if (Fp) { std::fclose(Fp); Fp = nullptr; } Quit(O, 0); }
	virtual void End() override { if (Fp) { std::fclose(Fp); Fp = nullptr; } }
};

// ================================================================================================ frame timing
/** -MorphPerf=<folder>: warmed-up samples with one and ten animated Operatives */
class FOpPerf : public FOpTool
{
public:
	AOperativeController* O = nullptr; FString Dir; float T = 0.f; int32 Phase = 0; TArray<FVector4f> Rows; TArray<float> Rhi; FString Summary; float Warm = 8.f, Len = 20.f;
	virtual void Begin(AOperativeController* C) override
	{
		O = C; FParse::Value(FCommandLine::Get(), TEXT("MorphPerf="), Dir); IFileManager::Get().MakeDirectory(*Dir, true); O->bScripted = true; O->Hero->SetStance(EOperativeStance::Auto); GEngine->Exec(O->GetWorld(), TEXT("t.MaxFPS 0")); GEngine->Exec(O->GetWorld(), TEXT("r.VSync 0")); FParse::Value(FCommandLine::Get(), TEXT("MorphPerfSeconds="), Len);
		const FPlatformMemoryConstants& M = FPlatformMemory::GetConstants(); int64 Tx = 0; FString TexRows; static const TCHAR* Pa[5] = { TEXT("Skin"), TEXT("Eyes"), TEXT("Hair"), TEXT("Suit"), TEXT("Armor") }; static const TCHAR* Ki[4] = { TEXT("BaseColor"), TEXT("Normal"), TEXT("ORM"), TEXT("Mask") };
		for (const TCHAR* P : Pa) for (const TCHAR* K : Ki) { const FString N = FString::Printf(TEXT("T_Operative_%s_%s"), P, K); if ((FCString::Strcmp(K, TEXT("Mask")) == 0) && FCString::Strcmp(P, TEXT("Suit")) != 0 && FCString::Strcmp(P, TEXT("Armor")) != 0) continue; if (UTexture2D* X = LoadObject<UTexture2D>(nullptr, *FString::Printf(TEXT("/Game/MorphRig/Textures/%s.%s"), *N, *N))) { const int64 B = X->CalcTextureMemorySizeEnum(TMC_AllMips); Tx += B; TexRows += FString::Printf(TEXT("%s    {\"name\": \"%s\", \"size\": [%d, %d], \"format\": \"%s\", \"gpu_bytes\": %lld}"), TexRows.IsEmpty() ? TEXT("") : TEXT(",\n"), *N, X->GetSizeX(), X->GetSizeY(), GetPixelFormatString(X->GetPixelFormat()), B); } }
		FFileHelper::SaveStringToFile(FString::Printf(TEXT("{\n  \"cpu\": \"%s\",\n  \"cpu_cores\": %d, \"cpu_threads\": %d,\n  \"ram_gib\": %.1f,\n  \"gpu\": \"%s\",\n  \"driver\": \"%s\",\n  \"rhi\": \"%s\",\n  \"os\": \"%s\",\n  \"build\": \"%s\",\n  \"character_texture_bytes_all_mips\": %lld,\n  \"textures\": [\n%s\n  ]\n}\n"), *FPlatformMisc::GetCPUBrand().TrimStartAndEnd(), FPlatformMisc::NumberOfCores(), FPlatformMisc::NumberOfCoresIncludingHyperthreads(), double(M.TotalPhysical) / 1073741824.0, *GRHIAdapterName, *GRHIAdapterUserDriverVersion, GDynamicRHI ? GDynamicRHI->GetName() : TEXT(""), *FPlatformMisc::GetOSVersion(), LexToString(FApp::GetBuildConfiguration()), Tx, *TexRows), *(Dir / TEXT("host.json")));
		Next();
	}
	void Next() { T = 0.f; Rows.Reset(); Rhi.Reset(); O->SetInstances(Phase == 0 ? 1 : 10); O->SetCamera(EOpCamera::Close); O->CamDistScale = Phase == 0 ? 1.f : 2.1f; O->CamPitch = Phase == 0 ? -10.f : -22.f; O->bCamLockToWorld = true; }
	virtual void Tick(float Dt) override
	{
		if (Phase > 1) return; T += float(FApp::GetDeltaTime()); AOperativeCharacter* H = O->Hero; const float W = FMath::Fmod(T, 8.f); H->SetGait(EOperativeGait::Run); H->SetMove(W < 4.5f ? FVector(FMath::Cos(T * 1.9f), FMath::Sin(T * 1.9f), 0) : FVector::ZeroVector); H->SetAimPoint(FVector(600, -300, 120)); if (int32(T * 60.f) % 95 == 0 && H->GetUpperState().IsNone()) H->Do(TEXT("ranged_fire"));
		if (T > Warm) { Rows.Add(FVector4f(float(FApp::GetDeltaTime() * 1000.0), FPlatformTime::ToMilliseconds(GGameThreadTime), FPlatformTime::ToMilliseconds(GRenderThreadTime), FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles(0)))); Rhi.Add(FPlatformTime::ToMilliseconds(GRHIThreadTime)); }
		if (T > Warm + Len) { Report(); ++Phase; if (Phase <= 1) Next(); else { FFileHelper::SaveStringToFile(TEXT("{\n") + Summary + TEXT("\n}\n"), *(Dir / TEXT("summary.json"))); O->Log(TEXT("PERF"), TEXT("done")); Quit(O, 0); } }
	}
	void Report()
	{
		const int32 N = Phase == 0 ? 1 : 10; FString C = TEXT("frame,frame_ms,game_thread_ms,render_thread_ms,rhi_thread_ms,gpu_ms\n"); for (int32 i = 0; i < Rows.Num(); ++i) C += FString::Printf(TEXT("%d,%.4f,%.4f,%.4f,%.4f,%.4f\n"), i, Rows[i].X, Rows[i].Y, Rows[i].Z, Rhi[i], Rows[i].W); FFileHelper::SaveStringToFile(C, *(Dir / FString::Printf(TEXT("frame_times_%02d_instances.csv"), N)));
		auto Stat = [&](int32 K) { TArray<float> V; for (const FVector4f& R : Rows) V.Add(R[K]); V.Sort(); double S = 0; for (float X : V) S += X; const int32 M = V.Num(); return FString::Printf(TEXT("{\"mean\": %.3f, \"median\": %.3f, \"p95\": %.3f, \"p99\": %.3f, \"max\": %.3f}"), S / FMath::Max(M, 1), V[M / 2], V[int32(M * .95f)], V[int32(M * .99f)], V.Last()); };
		int32 Over = 0; double Sum = 0; for (const FVector4f& R : Rows) { Over += R.X > 16.667f; Sum += R.X; } FIntPoint Vs(0, 0); if (GEngine->GameViewport && GEngine->GameViewport->Viewport) Vs = GEngine->GameViewport->Viewport->GetSizeXY();
		Summary += FString::Printf(TEXT("%s  \"instances_%d\": {\n    \"frames\": %d, \"seconds\": %.2f, \"average_fps\": %.1f, \"frames_over_16_67_ms\": %d,\n    \"resolution\": [%d, %d], \"warm_up_seconds\": %.0f,\n    \"frame_ms\": %s,\n    \"game_thread_ms\": %s,\n    \"render_thread_ms\": %s,\n    \"gpu_ms\": %s,\n    \"process_ram_mib\": %.0f, \"frame_generation\": false\n  }"), Phase ? TEXT(",\n") : TEXT(""), N, Rows.Num(), Sum / 1000.0, Rows.Num() / (Sum / 1000.0), Over, Vs.X, Vs.Y, Warm, *Stat(0), *Stat(1), *Stat(2), *Stat(3), double(FPlatformMemory::GetStats().UsedPhysical) / 1048576.0); O->Log(TEXT("PERF"), FString::Printf(TEXT("%d instances: %.1f fps average over %d frames"), N, Rows.Num() / (Sum / 1000.0), Rows.Num()));
	}
};

// ================================================================================================ self test
struct FOpProbe
{
	TMap<FString, int32> Fired; TMap<FName, int32> Count; int32 Duplicates = 0, Deaths = 0, NaN = 0; float MaxStep = 0.f, ToeIn = 0.f, MaxSlip = 0.f, SlipSum = 0.f; int32 SlipN = 0; float MaxHelper = 0.f, MaxClear = -99.f, MinClear = 99.f; FString StepAt, DupAt, HelperAt, FastBone; FVector Start; TArray<FString> Track; float PelvisJerk = 0.f; int32 Down[2] = { 0, 0 }; double Pz[3] = { 0, 0, 0 }; int32 Pn = 0;
};
struct FOpCase { FString Name; TFunction<void(AOperativeCharacter*)> Setup; FName AtState; float AtTime = 0.f; TFunction<void(AOperativeCharacter*)> Trigger; float Length = 3.f; TFunction<FString(AOperativeCharacter*, FOpProbe&)> Check; float MeasureFrom = 0.f; };
struct FOpLane { AOperativeCharacter* C = nullptr; int32 Case = -1; float T = 0.f, Since = -1.f; bool bTriggered = false; FOpProbe P; FVector Home; };

class FOpTest : public FOpTool
{
public:
	AOperativeController* O = nullptr; TArray<FOpCase> Cases; TArray<FOpLane> Lanes; int32 NextCase = 0, Passed = 0; TArray<FString> Fail, Rows; FString Out; float MaxStepAll = 0.f; TArray<TPair<float, FString>> Steps; double T0 = 0; bool bEnd = false; FString Filter; float HelperAll = 0.f; FString HelperName;
	static constexpr float Dt = 1.f / 60.f;
	virtual void Begin(AOperativeController* C) override
	{
		O = C; T0 = FPlatformTime::Seconds(); FParse::Value(FCommandLine::Get(), TEXT("MorphTest="), Out); FParse::Value(FCommandLine::Get(), TEXT("MorphFilter="), Filter); O->bScripted = true; FApp::SetUseFixedTimeStep(true); FApp::SetFixedDeltaTime(Dt); GEngine->Exec(O->GetWorld(), TEXT("t.MaxFPS 0")); GEngine->Exec(O->GetWorld(), TEXT("r.VSync 0")); if (O->bPanel) O->TogglePanel();
		Build(); if (!Filter.IsEmpty()) Cases.RemoveAll([&](const FOpCase& X) { return !X.Name.Contains(Filter); }); FActorSpawnParameters P; P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn; O->Hero->SetActorLocation(FVector(1300, 1000, 92));
		for (int32 i = 0; i < 16; ++i) { FOpLane L; L.Home = FVector(-700.0 + 90.0 * i, -140.0 + (i % 2) * 90.0, 92); L.C = O->GetWorld()->SpawnActor<AOperativeCharacter>(L.Home, FRotator::ZeroRotator, P); L.C->bMinimalFx = true; L.C->GetCapsuleComponent()->SetCollisionResponseToChannel(ECC_Pawn, ECR_Ignore); L.C->GetCapsuleComponent()->SetCollisionResponseToChannel(ECC_WorldDynamic, ECR_Ignore); L.C->ChannelSeconds = 1.6f; L.C->UplinkSeconds = 1.6f; Lanes.Add(L); }
		for (int32 i = 0; i < Lanes.Num(); ++i) { Lanes[i].C->OnEvent.AddLambda([this, i](AOperativeCharacter*, FName S, const FOperativeEvent& E, uint32 Id) { FOpProbe& Q = Lanes[i].P; if (Id == 0) return; const bool bGait = E.Name.ToString().StartsWith(TEXT("foot_")); if (!bGait) { const int32 Lp = Lanes[i].C->GetUpper().Valid() && Lanes[i].C->GetUpper().Id == Id ? Lanes[i].C->GetUpper().Loop : Lanes[i].C->GetBody().Loop; const FString K = FString::Printf(TEXT("%u/%s/%d/%.4f"), Id, *E.Name.ToString(), Lp, E.Time); if (++Q.Fired.FindOrAdd(K) > 1) { ++Q.Duplicates; Q.DupAt = K; } } Q.Count.FindOrAdd(E.Name)++; if (E.Name == TEXT("death")) ++Q.Deaths; }); Lanes[i].C->OnTrace.AddLambda([this, i](AOperativeCharacter*, const TCHAR* K, const FString& T) { if (Lanes[i].P.Track.Num() < 60 && FCString::Strcmp(K, TEXT("FOOT")) != 0) Lanes[i].P.Track.Add(FString::Printf(TEXT("%.3f %s %s"), Lanes[i].T, K, *T)); }); }
		O->Log(TEXT("TEST"), FString::Printf(TEXT("%d cases on %d lanes"), Cases.Num(), Lanes.Num()));
	}
	static FVector Fw(const AOperativeCharacter* C, float D) { return FRotator(0, C->GetActorRotation().Yaw + D, 0).Vector(); }

	void Build()
	{
		using P = AOperativeCharacter; struct FAct { const TCHAR* Name; TFunction<void(P*)> Do; const TCHAR* State; TArray<float> At; }; TArray<FAct> A; auto Cmd = [](const TCHAR* N) { const FName X(N); return [X](P* C) { C->Do(X); }; };
		A.Add({ TEXT("channel_start"), Cmd(TEXT("channel")), TEXT("channel_start"), { .1f, .4f } }); A.Add({ TEXT("channel_loop"), Cmd(TEXT("channel")), TEXT("channel_loop"), { .05f, .7f, 1.4f } }); A.Add({ TEXT("charge_start"), Cmd(TEXT("charge")), TEXT("charge_start"), { .2f, .5f } }); A.Add({ TEXT("charge_hold"), Cmd(TEXT("charge")), TEXT("charge_hold"), { .1f, .9f } }); A.Add({ TEXT("uplink_start"), Cmd(TEXT("uplink")), TEXT("uplink_start"), { .3f } }); A.Add({ TEXT("uplink_loop"), Cmd(TEXT("uplink")), TEXT("uplink_loop"), { .1f, 1.1f } });
		A.Add({ TEXT("melee_1"), Cmd(TEXT("melee")), TEXT("melee_1"), { .15f, .36f, .62f } }); A.Add({ TEXT("reload"), Cmd(TEXT("reload")), TEXT("idle"), { .25f, .7f, 1.2f, 1.6f } }); A.Add({ TEXT("ranged_burst"), Cmd(TEXT("ranged_burst")), TEXT("idle"), { .2f, .4f } }); A.Add({ TEXT("cast_directional"), Cmd(TEXT("cast_directional")), TEXT("idle"), { .3f } }); A.Add({ TEXT("cast_ground"), Cmd(TEXT("cast_ground")), TEXT("cast_ground"), { .3f, .7f } }); A.Add({ TEXT("cast_self"), Cmd(TEXT("cast_self")), TEXT("cast_self"), { .3f } }); A.Add({ TEXT("deploy"), Cmd(TEXT("deploy")), TEXT("deploy"), { .25f, .6f, 1.2f } }); A.Add({ TEXT("dialogue"), Cmd(TEXT("dialogue")), TEXT("dialogue"), { 2.f } }); A.Add({ TEXT("greet"), Cmd(TEXT("greet")), TEXT("greet"), { .7f } });
		A.Add({ TEXT("dash"), Cmd(TEXT("dash")), TEXT("dash_f"), { .15f, .35f } }); A.Add({ TEXT("blink"), Cmd(TEXT("blink")), TEXT("blink_out"), { .1f, .3f, .38f } }); A.Add({ TEXT("jump"), Cmd(TEXT("jump")), TEXT("jump_air"), { .02f, .3f, .55f } }); A.Add({ TEXT("run"), [](P* C) { C->SetMove(FVector(1, 0, 0)); }, TEXT("move"), { .3f } }); A.Add({ TEXT("stun"), [](P* C) { C->Apply(TEXT("stun"), 1.2f, Fw(C, 0)); }, TEXT("stun_loop"), { .1f } }); A.Add({ TEXT("sleep"), [](P* C) { C->Apply(TEXT("sleep"), 2.4f, Fw(C, 0)); }, TEXT("sleep_loop"), { .2f } }); A.Add({ TEXT("knockup"), [](P* C) { C->Apply(TEXT("knockup"), 0, Fw(C, 0)); }, TEXT("knockup_air"), { .1f } }); A.Add({ TEXT("knockdown_front"), [](P* C) { C->Apply(TEXT("knockdown"), .6f, Fw(C, 180)); }, TEXT("knockdown_front"), { .3f, .9f } }); A.Add({ TEXT("prone_back"), [](P* C) { C->Apply(TEXT("knockdown"), 1.f, Fw(C, 0)); }, TEXT("prone_back"), { .3f } }); A.Add({ TEXT("getup_back"), [](P* C) { C->Apply(TEXT("knockdown"), .3f, Fw(C, 0)); }, TEXT("getup_back"), { .5f, 1.4f } }); A.Add({ TEXT("idle"), [](P* C) {}, TEXT("idle"), { .4f } });
		struct FInt { const TCHAR* Name; TFunction<void(P*)> Do; bool bDeath; }; TArray<FInt> I; I.Add({ TEXT("interrupt"), Cmd(TEXT("interrupt")), false }); I.Add({ TEXT("move"), [](P* C) { C->SetMove(FVector(0, 1, 0)); }, false }); I.Add({ TEXT("jump"), Cmd(TEXT("jump")), false }); I.Add({ TEXT("dash"), [](P* C) { C->Dash(Fw(C, 90)); }, false }); I.Add({ TEXT("hit"), [](P* C) { C->Hit(Fw(C, 90)); }, false }); I.Add({ TEXT("stun"), [](P* C) { C->Apply(TEXT("stun"), .8f, Fw(C, 0)); }, false }); I.Add({ TEXT("knockdown_f"), [](P* C) { C->Apply(TEXT("knockdown"), .4f, Fw(C, 0)); }, false }); I.Add({ TEXT("knockdown_b"), [](P* C) { C->Apply(TEXT("knockdown"), .4f, Fw(C, 180)); }, false }); I.Add({ TEXT("knockup"), [](P* C) { C->Apply(TEXT("knockup"), 0, Fw(C, 0)); }, false }); I.Add({ TEXT("stasis"), [](P* C) { C->Apply(TEXT("stasis"), .5f, Fw(C, 0)); }, false }); I.Add({ TEXT("death_f"), [](P* C) { C->Kill(Fw(C, 0)); C->Kill(Fw(C, 180)); }, true }); I.Add({ TEXT("death_b"), [](P* C) { C->Kill(Fw(C, 180)); }, true });
		for (const FAct& X : A) for (float T : X.At) for (const FInt& Y : I)
		{
			FOpCase K; K.Name = FString::Printf(TEXT("interrupt/%s@%.2f/%s"), X.Name, T, Y.Name); K.Setup = X.Do; K.AtState = X.State; K.AtTime = T; const bool bMoveI = FCString::Strcmp(Y.Name, TEXT("move")) == 0; K.Trigger = Y.Do; K.Length = Y.bDeath ? 3.6f : 6.4f; const bool bD = Y.bDeath;
			K.Check = [bD](P* C, FOpProbe& Q) { const FString S = C->GetState().ToString(); if (bD) { if (!S.StartsWith(TEXT("dead_"))) return TEXT("not in a dead pose: ") + S; if (Q.Deaths > 1) return FString(TEXT("death fired twice")); if (C->IsAlive()) return FString(TEXT("alive after death")); if (C->GetDebug().MaxBoneStep > 2.5f) return FString::Printf(TEXT("dead body is not still: %s %.1f deg/frame"), *C->GetDebug().StepBone.ToString(), C->GetDebug().MaxBoneStep); return FString(); } if (S != TEXT("idle") && S != TEXT("move") && S != TEXT("dialogue") && S != TEXT("charge_hold")) return TEXT("did not return to a living free state: ") + S; if (!C->IsAlive()) return FString(TEXT("died without a cause")); return FString(); }; Cases.Add(K); (void)bMoveI;
		}
		// ---- markers and travel at three playback rates
		static const TCHAR* Ac[] = { TEXT("melee"), TEXT("ranged_fire"), TEXT("ranged_burst"), TEXT("reload"), TEXT("cast_directional"), TEXT("cast_ground"), TEXT("cast_self"), TEXT("deploy"), TEXT("greet") };
		for (float R : { .5f, 1.f, 1.5f })
		{
			for (const TCHAR* N : Ac) { FOpCase K; const FName X(N); K.Name = FString::Printf(TEXT("rate/%s@%.1fx"), N, R); K.Setup = [X, R](P* C) { C->ActionRate = R; C->Do(X); }; K.Length = 5.5f; const FName Cl = X == TEXT("melee") ? FName(TEXT("melee_1")) : X; K.Check = [Cl](P* C, FOpProbe& Q) { const FOperativeClip* D = C->GetClips()->Find(Cl); TMap<FName, int32> W; for (const FOperativeEvent& E : D->Events) W.FindOrAdd(E.Name)++; for (const TPair<FName, int32>& E : W) if (Q.Count.FindRef(E.Key) != E.Value) return FString::Printf(TEXT("%s fired %d times, expected %d"), *E.Key.ToString(), Q.Count.FindRef(E.Key), E.Value); return FString(); }; Cases.Add(K); }
			for (int32 d = 0; d < 8; ++d) { FOpCase K; const float Dg = d * 45.f; K.Name = FString::Printf(TEXT("dash/%.0fdeg@%.1fx"), Dg, R); K.Setup = [Dg, R](P* C) { C->ActionRate = R; C->Dash(Fw(C, Dg)); }; K.Length = 1.8f; K.Check = [Dg](P* C, FOpProbe& Q) { const FVector M = C->GetActorLocation() - Q.Start; const double L = M.Size2D(), Al = M | FRotator(0, Dg, 0).Vector(); return FMath::Abs(L - 200.0) > 3.0 || Al < L * .999 ? FString::Printf(TEXT("capsule moved %.1f cm, %.1f along the request"), L, Al) : FString(); }; Cases.Add(K); }
		}
		// ---- planted feet: every gait direction at reference speed
		for (int32 g = 0; g < 3; ++g) for (int32 d = 0; d < (g == 2 ? 1 : 8); ++d) { FOpCase K; const EOperativeGait G = EOperativeGait(g); const float Dg = d * 45.f; K.Name = FString::Printf(TEXT("slip/%s/%.0fdeg"), g == 0 ? TEXT("walk") : g == 1 ? TEXT("run") : TEXT("sprint"), Dg); K.Setup = [G, Dg](P* C) { const FVector Dr = FRotator(0, Dg, 0).Vector(); C->SetActorLocation(FVector(-60, -430, 92) - Dr * (G == EOperativeGait::Walk ? 170.0 : G == EOperativeGait::Run ? 470.0 : 700.0), false, nullptr, ETeleportType::ResetPhysics); C->SetGait(G); C->SetFacing(true, C->GetActorRotation().Yaw); C->SetStance(EOperativeStance::Relaxed); C->SetMove(Fw(C, Dg)); }; K.Length = G == EOperativeGait::Sprint ? 2.2f : 2.4f; K.MeasureFrom = 1.1f; K.Check = [](P* C, FOpProbe& Q) { Q.StepAt = FString::Printf(TEXT("slip max %.3f mean %.3f cm/frame at %.0f cm/s"), Q.MaxSlip, Q.SlipSum / FMath::Max(Q.SlipN, 1), C->GetSpeed2D()); return Q.MaxSlip > .6f ? Q.StepAt : FString(); }; Cases.Add(K); }
		// ---- terrain
		for (int32 g = 0; g < 2; ++g) for (int32 w = 0; w < 4; ++w)
		{
			FOpCase K; const EOperativeGait G = EOperativeGait(g); const int32 W = w; K.Name = FString::Printf(TEXT("terrain/%s/%s"), g ? TEXT("run") : TEXT("walk"), w == 0 ? TEXT("ramp_up") : w == 1 ? TEXT("ramp_down") : w == 2 ? TEXT("steps_up") : TEXT("steps_down")); const FVector R = AOperativeRoom::RampFoot; const float Px = 640.f - 60.f - 640.f + R.X + 120.f / FMath::Tan(FMath::DegreesToRadians(20.f)) + 60.f;
			K.Setup = [=](P* C) { const FVector S = W == 0 ? R + FVector(-60, 0, 92) : W == 1 ? FVector(Px + 70, R.Y, 212.5) : W == 2 ? FVector(Px + 220 + 34 * 5 + 60, R.Y, 92) : FVector(Px + 150, R.Y, 212.5); const float Y = W == 0 || W == 3 ? 0.f : 180.f; C->SetActorLocationAndRotation(S, FRotator(0, Y, 0), false, nullptr, ETeleportType::ResetPhysics); C->SetStance(EOperativeStance::Relaxed); C->SetGait(G); C->SetMove(FRotator(0, Y, 0).Vector()); }; K.Length = w > 1 ? (g ? 1.5f : 3.0f) : (g ? 1.05f : 2.3f); K.MeasureFrom = .35f;
			K.Check = [](P* C, FOpProbe& Q) { Q.StepAt = FString::Printf(TEXT("planted sole (lowest of heel, ball and toe tip) above ground %.2f..%.2f cm, toe tip %.2f cm into a riser, slip max %.2f, pelvis second difference %.2f cm"), Q.MinClear, Q.MaxClear, Q.ToeIn, Q.MaxSlip, Q.PelvisJerk); return Q.MinClear < -2.5f || Q.MaxClear > 4.5f || Q.MaxSlip > 1.5f || Q.ToeIn > 1.f ? Q.StepAt : FString(); }; Cases.Add(K);
		}
		// ---- viewer: every one of the 96 entries plays and reports its markers
		if (const UOperativeClipSet* S = UOperativeClipSet::Get()) for (int32 i = 0; i < 96 && i < S->Clips.Num(); ++i) { FOpCase K; const FName Id = S->Clips[i].Id; const float Du = S->Clips[i].Duration; K.Name = TEXT("viewer/") + Id.ToString(); K.Setup = [Id, Du](P* C) { C->ViewRate = Du > 5.f ? 1.5f : 1.f; C->ViewClip(Id, false); }; K.Length = FMath::Min(Du / (Du > 5.f ? 1.5f : 1.f) + .1f, 12.f); K.Check = [Id](P* C, FOpProbe& Q) { const FOperativeClip* D = C->GetClips()->Find(Id); if (C->GetBody().Clip != D) return FString(TEXT("clip not shown")); for (const FOperativeEvent& E : D->Events) if (Q.Count.FindRef(E.Name) < 1) return TEXT("marker missing: ") + E.Name.ToString(); if (Q.MaxHelper > 2.5f) return FString::Printf(TEXT("helper bones differ from the bake by %.2f degrees: %s"), Q.MaxHelper, *Q.HelperAt); return FString(); }; Cases.Add(K); }
	}

	virtual void Tick(float) override
	{
		if (bEnd) return; bool bBusy = false;
		for (FOpLane& L : Lanes)
		{
			AOperativeCharacter* C = L.C;
			if (L.Case >= 0)
			{
				FOpCase& K = Cases[L.Case]; L.T += Dt; const FOpDebug& D = C->GetDebug(); FOpProbe& Q = L.P; if (L.T > .1f) { if (D.bNaN) ++Q.NaN; if (D.MaxBoneStep > Q.MaxStep && C->GetDissolve() < .9f) { Q.MaxStep = D.MaxBoneStep; Q.FastBone = FString::Printf(TEXT("%s t=%.3f"), *D.StepBone.ToString(), L.T); if (!K.MeasureFrom) Q.StepAt = FString::Printf(TEXT("%s %.1f deg/frame at %.3f in %s frame %.1f"), *D.StepBone.ToString(), D.MaxBoneStep, L.T, *C->GetState().ToString(), C->GetBody().Frame()); } if (C->IsViewing() && FMath::Abs(C->GetBody().Frame() - FMath::RoundToFloat(C->GetBody().Frame())) < .06f && D.HelperErrorDeg > Q.MaxHelper) { Q.MaxHelper = D.HelperErrorDeg; Q.HelperAt = FString::Printf(TEXT("%s frame %.1f"), *D.HelperBone.ToString(), C->GetBody().Frame()); } }
				// planted feet are measured after two settling frames; a toe tip below a higher tread is inside the riser and measured horizontally
				if (K.MeasureFrom > 0.f && L.T > K.MeasureFrom) { for (int32 s = 0; s < 2; ++s) if (!D.bPlanted[s]) Q.Down[s] = 0; else if (++Q.Down[s] > 2) {  Q.MaxSlip = FMath::Max(Q.MaxSlip, D.Slip[s]); Q.SlipSum += D.Slip[s]; ++Q.SlipN; FHitResult H1, H2, H3; FCollisionQueryParams Qp(TEXT("probe"), false, C); auto Tr = [&](const FVector& P, FHitResult& H) { return C->GetWorld()->LineTraceSingleByChannel(H, P + FVector(0, 0, 40), P - FVector(0, 0, 80), ECC_Visibility, Qp); }; if (Tr(D.HeelWorld[s], H1) && Tr(D.BallWorld[s], H2) && Tr(D.ToeWorld[s], H3)) { float Lo = float(FMath::Min(D.HeelWorld[s].Z - H1.ImpactPoint.Z, D.BallWorld[s].Z - H2.ImpactPoint.Z)); const FVector Up(0, 0, 3); FHitResult H4; if (H3.ImpactPoint.Z < D.ToeWorld[s].Z + 6.0) Lo = FMath::Min(Lo, float(D.ToeWorld[s].Z - H3.ImpactPoint.Z)); else if (C->GetWorld()->LineTraceSingleByChannel(H4, D.BallWorld[s] + Up, D.ToeWorld[s] + Up, ECC_Visibility, Qp)) Q.ToeIn = FMath::Max(Q.ToeIn, float((D.ToeWorld[s] + Up - H4.ImpactPoint).Size2D())); else Q.ToeIn = 99.f; Q.MaxClear = FMath::Max(Q.MaxClear, Lo); Q.MinClear = FMath::Min(Q.MinClear, Lo); } } const double Z = C->GetMesh()->GetBoneLocation(TEXT("pelvis")).Z; Q.Pz[0] = Q.Pz[1]; Q.Pz[1] = Q.Pz[2]; Q.Pz[2] = Z; if (++Q.Pn > 3) Q.PelvisJerk = FMath::Max(Q.PelvisJerk, float(FMath::Abs(Q.Pz[2] - 2 * Q.Pz[1] + Q.Pz[0]))); }
				if (K.Trigger && !L.bTriggered) { if (C->GetState() == K.AtState || L.Since >= 0.f) { L.Since = L.Since < 0.f ? 0.f : L.Since + Dt; if (L.Since >= K.AtTime) { L.bTriggered = true; L.T = 0.11f; K.Trigger(C); } } if (!L.bTriggered && L.T > 6.f) { Done(L, TEXT("state for the interruption never reached: ") + C->GetState().ToString()); continue; } if (!L.bTriggered) { bBusy = true; continue; } }
				if (L.T >= K.Length) { FString R = K.Check ? K.Check(C, Q) : FString(); if (Q.NaN) R = TEXT("NaN pose"); else if (Q.Duplicates) R = TEXT("duplicate marker ") + Q.DupAt; Done(L, R); } else bBusy = true;
			}
			if (L.Case < 0 && NextCase < Cases.Num())
			{
				L.Case = NextCase++; L.T = 0.f; L.Since = -1.f; L.bTriggered = false; C->EndView(); C->SpawnTransform = FTransform(FRotator::ZeroRotator, L.Home); C->ResetCharacter(true); C->SetStance(EOperativeStance::Auto); C->ActionRate = 1.f; C->SetGait(EOperativeGait::Run); C->SetFacing(false, 0.f); L.P = FOpProbe(); L.P.Start = L.Home; Cases[L.Case].Setup(C); bBusy = true;
			}
		}
		if (!bBusy && NextCase >= Cases.Num()) Finish();
	}
	void Done(FOpLane& L, const FString& Why)
	{
		const FOpCase& K = Cases[L.Case]; if (Why.IsEmpty()) ++Passed; else { FString T; for (const FString& S : L.P.Track) T += TEXT("\n      ") + S; Fail.Add(K.Name + TEXT(": ") + Why + T); } if (L.P.MaxHelper > HelperAll) { HelperAll = L.P.MaxHelper; HelperName = K.Name + TEXT(" ") + L.P.HelperAt; } Steps.Add({ L.P.MaxStep, K.Name + TEXT("  ") + (K.MeasureFrom > 0.f ? L.P.FastBone : L.P.StepAt) }); if (K.MeasureFrom > 0.f) Rows.Add(K.Name + TEXT("  ") + L.P.StepAt); L.Case = -1;
	}
	void Finish()
	{
		bEnd = true; Steps.Sort([](const TPair<float, FString>& A, const TPair<float, FString>& B) { return A.Key > B.Key; }); Rows.Sort(); FString R = FString::Printf(TEXT("MORPHRIG self test: %d cases, %d passed, %d failed, %.1f s\n\n"), Cases.Num(), Passed, Fail.Num(), FPlatformTime::Seconds() - T0); if (Fail.Num()) { R += TEXT("FAILED\n"); for (const FString& S : Fail) R += TEXT("  ") + S + TEXT("\n"); } R += TEXT("\nmeasured travel cases\n"); for (const FString& S : Rows) R += TEXT("  ") + S + TEXT("\n"); R += FString::Printf(TEXT("\nhelper bones recomputed at runtime against the Blender bake: largest difference %.2f degrees (%s)\n"), HelperAll, *HelperName); R += TEXT("\nlargest per-frame joint rotation (60 Hz)\n"); for (int32 i = 0; i < Steps.Num() && i < 40; ++i) R += FString::Printf(TEXT("  %6.1f  %s\n"), Steps[i].Key, *Steps[i].Value); FFileHelper::SaveStringToFile(R, *Out); O->Log(TEXT("TEST"), FString::Printf(TEXT("%d passed, %d failed"), Passed, Fail.Num())); Quit(O, Fail.Num() ? 4 : 0);
	}
};

TSharedPtr<FOpTool> FOpTool::FromCommandLine()
{
	FString S; const TCHAR* C = FCommandLine::Get(); if (FParse::Value(C, TEXT("MorphScript="), S)) return MakeShared<FOpScript>(); if (FParse::Value(C, TEXT("MorphCapture="), S)) return MakeShared<FOpCapture>(); if (FParse::Value(C, TEXT("MorphPerf="), S)) return MakeShared<FOpPerf>(); if (FParse::Value(C, TEXT("MorphTest="), S)) return MakeShared<FOpTest>(); return nullptr;
}
