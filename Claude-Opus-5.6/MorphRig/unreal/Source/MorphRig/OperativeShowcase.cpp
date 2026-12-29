#include "OperativeShowcase.h"
#include "OperativeRoom.h"
#include "OperativePanel.h"
#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/InputComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "HAL/FileManager.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/Paths.h"
#include "EngineUtils.h"

DEFINE_LOG_CATEGORY(LogMorphRig);

void FOpDirector::Tick(float Dt)
{
	if (!bRun) return; Clock += Dt; Total += Dt; CaptionAge += Dt;
	while (bRun && Index < Steps.Num())
	{
		FOpStep& S = Steps[Index]; if (Clock < S.Delay) return;
		if (S.Until && !S.Until() && Clock < S.Delay + S.Timeout) return;
		Clock = 0.f; if (!S.Label.IsEmpty()) { Caption = S.Label; CaptionAge = 0.f; } ++Index; if (S.Do) S.Do();
	}
	if (Index >= Steps.Num()) bRun = false;
}

AOperativeGameMode::AOperativeGameMode() { DefaultPawnClass = nullptr; PlayerControllerClass = AOperativeController::StaticClass(); HUDClass = AOperativeHud::StaticClass(); }

// ================================================================================================ controller
AOperativeController::AOperativeController() { bShowMouseCursor = true; bEnableClickEvents = false; PrimaryActorTick.bCanEverTick = true; bAutoManageActiveCameraTarget = false; }

void AOperativeController::Log(const TCHAR* Kind, const FString& Text)
{
	FOpTraceLine L; L.Time = GameClock; L.Kind = Kind; L.Text = Text; if (Lines.Num() > 600) Lines.RemoveAt(0, 200); Lines.Add(L);
	const FString Out = FString::Printf(TEXT("[%8.3f] %-9s %s"), GameClock, Kind, *Text); UE_LOG(LogMorphRig, Display, TEXT("%s"), *Out); if (TraceFile) { FTCHARToUTF8 U(*(Out + TEXT("\n"))); TraceFile->Serialize((void*)U.Get(), U.Length()); TraceFile->Flush(); }
}
void AOperativeController::OnTrace(AOperativeCharacter* C, const TCHAR* K, const FString& T) { if (C == Hero) Log(K, T); }

void AOperativeController::BeginPlay()
{
	Super::BeginPlay(); if (FParse::Param(FCommandLine::Get(), TEXT("MorphFixed"))) { FApp::SetUseFixedTimeStep(true); FApp::SetFixedDeltaTime(1.0 / 60.0); } Room = AOperativeRoom::Find(GetWorld()); if (!Room) Room = GetWorld()->SpawnActor<AOperativeRoom>();
	TracePath = FPaths::ProjectSavedDir() / TEXT("MorphRig") / TEXT("trace.txt"); FParse::Value(FCommandLine::Get(), TEXT("MorphTrace="), TracePath); IFileManager::Get().MakeDirectory(*FPaths::GetPath(TracePath), true); TraceFile.Reset(IFileManager::Get().CreateFileWriter(*TracePath, FILEWRITE_AllowRead));
	FActorSpawnParameters P; P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn; Hero = GetWorld()->SpawnActor<AOperativeCharacter>(FVector(0, 0, 92), FRotator::ZeroRotator, P); Hero->OnTrace.AddUObject(this, &AOperativeController::OnTrace); Fx = GetWorld()->SpawnActor<AOperativeFx>(); Fx->Bind(Hero);
	Cam = GetWorld()->SpawnActor<ACameraActor>(FVector(400, 0, 160), FRotator(0, 180, 0)); Cam->GetCameraComponent()->bConstrainAspectRatio = false; SetViewTarget(Cam); SelectTarget(0); SetInputMode(FInputModeGameAndUI().SetHideCursorDuringCapture(false));
	Tool = FOpTool::FromCommandLine(); if (!FParse::Param(FCommandLine::Get(), TEXT("MorphNoUI")) && GetWorld()->GetGameViewport()) { SAssignNew(Panel, SOperativePanel).Controller(this); GetWorld()->GetGameViewport()->AddViewportWidgetContent(Panel.ToSharedRef(), 10); }
	Log(TEXT("READY"), FString::Printf(TEXT("%d clips, trace %s"), Hero->GetClips() ? Hero->GetClips()->Clips.Num() : 0, *FPaths::GetCleanFilename(TracePath))); SetCamera(EOpCamera::Close); if (FParse::Param(FCommandLine::Get(), TEXT("MorphShowcase"))) StartShowcase(); int32 N = 1; if (FParse::Value(FCommandLine::Get(), TEXT("MorphInstances="), N)) SetInstances(N); if (Tool) Tool->Begin(this);
}
void AOperativeController::EndPlay(const EEndPlayReason::Type R) { if (Tool) Tool->End(); Tool.Reset(); if (Panel && GetWorld()->GetGameViewport()) GetWorld()->GetGameViewport()->RemoveViewportWidgetContent(Panel.ToSharedRef()); Panel.Reset(); TraceFile.Reset(); Super::EndPlay(R); }
void AOperativeController::TogglePanel() { bPanel = !bPanel; if (Panel) Panel->SetVisibility(bPanel ? EVisibility::SelfHitTestInvisible : EVisibility::Collapsed); }

void AOperativeController::PlayerTick(float Dt)
{
	Super::PlayerTick(Dt); GameClock += Dt; FrameMs = FMath::Lerp(FrameMs, float(FApp::GetDeltaTime() * 1000.0), .08f); if (!Hero) return;
	if (Tool) Tool->Tick(Dt); const bool bWas = Director.bRun; Director.Tick(Dt); if (bWas && !Director.bRun) StopShowcase();
	if (!bScripted) TickInput(Dt); TickCrowd(Dt); TickCamera(Dt);
	if (Hero->IsAiming() || Hero->GetUpper().Valid() || Hero->GetAimWeight() > 0.f) if (Room && Room->Targets.IsValidIndex(Target) && ManualYaw == 0.f && ManualPitch == 0.f && !bScripted) Hero->SetAimPoint(Room->Targets[Target]->AimPoint());
	if (Room && Hero->IsViewing()) { const FOperativeClip* C = Hero->GetBody().Clip; if (C && C->Speed > 0.f && C->SpeedCurve.IsEmpty()) { static const TMap<FString, float> A = { { TEXT("f"), 0.f }, { TEXT("fr"), 45.f }, { TEXT("r"), 90.f }, { TEXT("br"), 135.f }, { TEXT("b"), 180.f }, { TEXT("bl"), -135.f }, { TEXT("l"), -90.f }, { TEXT("fl"), -45.f } }; FString L, R; C->Id.ToString().Split(TEXT("_"), &L, &R, ESearchCase::IgnoreCase, ESearchDir::FromEnd); const float Ya = Hero->GetActorRotation().Yaw + (A.Contains(R) ? A[R] : 0.f); static FVector Off = FVector::ZeroVector; Off += FRotator(0, Ya, 0).Vector() * C->Speed * Dt * (Hero->bViewPaused ? 0.f : Hero->ViewRate); Room->SetGridScroll(Off); } }
}

// ------------------------------------------------------------------------------------------------ input
void AOperativeController::SetupInputComponent() { Super::SetupInputComponent(); BindActions(); }
void AOperativeController::BindActions()
{
	auto Key = [this](const FKey& K, TFunction<void()> F, EInputEvent E = IE_Pressed) { FInputKeyBinding B(FInputChord(K, false, false, false, false), E); B.bConsumeInput = false; B.KeyDelegate.GetDelegateForManualSet().BindLambda([this, F]() { if (!bScripted && Hero) F(); }); InputComponent->KeyBindings.Add(B); FInputKeyBinding S(FInputChord(K, true, false, false, false), E); S.bConsumeInput = false; S.KeyDelegate.GetDelegateForManualSet().BindLambda([this, F]() { if (!bScripted && Hero) F(); }); InputComponent->KeyBindings.Add(S); };
	Key(EKeys::SpaceBar, [this]() { Hero->Do(TEXT("jump")); }); Key(EKeys::X, [this]() { Hero->Do(TEXT("dash")); }); Key(EKeys::Z, [this]() { Hero->Do(TEXT("blink")); }); Key(EKeys::V, [this]() { Hero->Do(TEXT("melee")); }); Key(EKeys::G, [this]() { Hero->Do(TEXT("ranged_fire")); }); Key(EKeys::B, [this]() { Hero->Do(TEXT("ranged_burst")); }); Key(EKeys::R, [this]() { Hero->Do(TEXT("reload")); });
	Key(EKeys::One, [this]() { Hero->Do(TEXT("cast_directional")); }); Key(EKeys::Two, [this]() { Hero->Do(TEXT("cast_ground")); }); Key(EKeys::Three, [this]() { Hero->Do(TEXT("cast_self")); }); Key(EKeys::Four, [this]() { if (Hero->GetState() == TEXT("channel_loop") || Hero->GetState() == TEXT("channel_start")) Hero->Do(TEXT("channel_stop")); else Hero->Do(TEXT("channel")); }); Key(EKeys::Five, [this]() { Hero->Do(TEXT("charge")); }); Key(EKeys::Five, [this]() { Hero->Do(TEXT("charge_release")); }, IE_Released); Key(EKeys::Six, [this]() { Hero->Do(TEXT("charge_cancel")); }); Key(EKeys::Seven, [this]() { Hero->Do(TEXT("deploy")); }); Key(EKeys::Eight, [this]() { if (Hero->GetState() == TEXT("uplink_loop")) Hero->Do(TEXT("uplink_cancel")); else Hero->Do(TEXT("uplink")); }); Key(EKeys::Nine, [this]() { Hero->Do(TEXT("interrupt")); });
	Key(EKeys::T, [this]() { ToggleAim(); }); Key(EKeys::Tab, [this]() { SelectTarget(Target + 1); }); Key(EKeys::F, [this]() { Hero->SetFacing(!Hero->IsStrafing(), Hero->GetActorRotation().Yaw); });
	Key(EKeys::H, [this]() { HitFrom(0); }); Key(EKeys::J, [this]() { HitFrom(180); }); Key(EKeys::K, [this]() { HitFrom(-90); }); Key(EKeys::L, [this]() { HitFrom(90); }); Key(EKeys::Y, [this]() { Effect(TEXT("stun"), 1.6f, 0); }); Key(EKeys::U, [this]() { Effect(TEXT("sleep"), 3.f, 0); }); Key(EKeys::I, [this]() { Effect(TEXT("knockback"), 0, 0); }); Key(EKeys::O, [this]() { Effect(TEXT("knockup"), 0, 0); }); Key(EKeys::P, [this]() { Effect(TEXT("knockdown"), 1.f, 0); }); Key(EKeys::LeftBracket, [this]() { Effect(TEXT("knockdown"), 1.f, 180); }); Key(EKeys::BackSpace, [this]() { if (Hero->IsAlive()) KillFrom(0); else Hero->Respawn(); });
	Key(EKeys::F1, [this]() { bHelp = !bHelp; }); Key(EKeys::F2, [this]() { SetCamera(EOpCamera::Close); }); Key(EKeys::F3, [this]() { SetCamera(EOpCamera::Side); }); Key(EKeys::F4, [this]() { SetCamera(EOpCamera::Front); }); Key(EKeys::F5, [this]() { SetCamera(EOpCamera::TopDown); }); Key(EKeys::F6, [this]() { SetCamera(EOpCamera::Face); }); Key(EKeys::F7, [this]() { SetCamera(EOpCamera::Turntable); }); Key(EKeys::F8, [this]() { SetLod((Lod + 1) % 4); }); Key(EKeys::F9, [this]() { Hero->SetTeam(!Hero->IsTeamB()); }); Key(EKeys::F11, [this]() { SetInstances(GetInstances() > 1 ? 1 : 10); }); Key(EKeys::F12, [this]() { ResetAll(); }); Key(EKeys::M, [this]() { PlaySpeech(); }); Key(EKeys::N, [this]() { if (AOperativeHud* U = Hud()) U->bSkeleton = !U->bSkeleton; }); Key(EKeys::C, [this]() { bWalk = !bWalk; }); Key(EKeys::Hyphen, [this]() { TogglePanel(); });
	Key(EKeys::LeftMouseButton, [this]() { bFire = true; Hero->Do(TEXT("ranged_fire")); }); Key(EKeys::LeftMouseButton, [this]() { bFire = false; }, IE_Released); Key(EKeys::RightMouseButton, [this]() { bOrbit = true; }); Key(EKeys::RightMouseButton, [this]() { bOrbit = false; }, IE_Released); Key(EKeys::MouseScrollUp, [this]() { Zoom = FMath::Clamp(Zoom * .88f, .35f, 2.4f); }); Key(EKeys::MouseScrollDown, [this]() { Zoom = FMath::Clamp(Zoom * 1.13f, .35f, 2.4f); });
	{ FInputKeyBinding B(FInputChord(EKeys::F10, false, false, false, false), IE_Pressed); B.KeyDelegate.GetDelegateForManualSet().BindLambda([this]() { if (IsShowcase()) StopShowcase(); else StartShowcase(); }); InputComponent->KeyBindings.Add(B); }
}

void AOperativeController::TickInput(float Dt)
{
	if (bOrbit || IsInputKeyDown(EKeys::RightMouseButton)) { float X = 0, Y = 0; GetInputMouseDelta(X, Y); CamYaw += X * 11.f; CamPitch = FMath::Clamp(CamPitch + Y * 8.5f, -78.f, 28.f); }
	FVector2D M(0, 0); if (IsInputKeyDown(EKeys::W)) M.X += 1; if (IsInputKeyDown(EKeys::S)) M.X -= 1; if (IsInputKeyDown(EKeys::D)) M.Y += 1; if (IsInputKeyDown(EKeys::A)) M.Y -= 1; const float Yaw = Cam->GetActorRotation().Yaw; FVector W = FRotator(0, Yaw, 0).Vector() * M.X + FRotator(0, Yaw + 90, 0).Vector() * M.Y;
	if (W.IsNearlyZero() && PadDirection >= 0) W = FRotator(0, (bPadStrafe ? Hero->GetActorRotation().Yaw : 0.f) + PadDirection * 45.f, 0).Vector();
	if (!W.IsNearlyZero() && Hero->IsViewing()) Hero->EndView(); Hero->SetMove(W.GetSafeNormal()); if (IsInputKeyDown(EKeys::LeftShift)) { Hero->SetGait(EOperativeGait::Sprint); bSprint = true; } else if (bSprint) { bSprint = false; Hero->SetGait(bWalk ? EOperativeGait::Walk : EOperativeGait::Run); }
	if (Hero->IsStrafing()) { float T = 0; if (IsInputKeyDown(EKeys::E)) T += 1; if (IsInputKeyDown(EKeys::Q)) T -= 1; if (T != 0) Hero->SetFacing(true, Hero->GetActorRotation().Yaw + T * 150.f * Dt * 2.f); }
	float Ay = 0, Ap = 0; if (IsInputKeyDown(EKeys::Right)) Ay += 1; if (IsInputKeyDown(EKeys::Left)) Ay -= 1; if (IsInputKeyDown(EKeys::Up)) Ap += 1; if (IsInputKeyDown(EKeys::Down)) Ap -= 1; if (Ay != 0 || Ap != 0) SetManualAim(true, ManualYaw + Ay * 70.f * Dt, ManualPitch + Ap * 50.f * Dt);
	if (bFire && Hero->GetUpper().Valid() && Hero->GetUpper().bRecovered) Hero->Do(TEXT("ranged_fire")); if (!IsInputKeyDown(EKeys::LeftMouseButton)) bFire = false;
}

void AOperativeController::SetTraveling(int32 D, bool bS) { PadDirection = D; bPadStrafe = bS; Hero->SetFacing(bS && D >= 0, Hero->GetActorRotation().Yaw); }
void AOperativeController::SelectTarget(int32 I) { if (Room && Room->Targets.Num()) { Target = (I % Room->Targets.Num() + Room->Targets.Num()) % Room->Targets.Num(); ManualYaw = ManualPitch = 0.f; if (Hero) Hero->SetAimPoint(Room->Targets[Target]->AimPoint()); } }
void AOperativeController::ToggleAim() { Hero->SetAim(!Hero->IsAiming()); if (Hero->IsAiming() && ManualYaw == 0.f && ManualPitch == 0.f) SelectTarget(Target); }
void AOperativeController::SetManualAim(bool b, float Y, float P) { if (b) { ManualYaw = FMath::Clamp(Y, -60.f, 60.f); ManualPitch = FMath::Clamp(P, -35.f, 35.f); if (ManualYaw == 0.f && ManualPitch == 0.f) ManualPitch = .01f; Hero->SetAim(true); Hero->SetAimAngles(ManualYaw, ManualPitch); } else { ManualYaw = ManualPitch = 0.f; SelectTarget(Target); } }
static FVector FromAngle(const AActor* A, float Deg) { return FRotator(0, A->GetActorRotation().Yaw + Deg, 0).Vector(); }
void AOperativeController::Effect(FName E, float S, float D) { Hero->Apply(E, S, FromAngle(Hero, D)); } void AOperativeController::HitFrom(float D) { Hero->Hit(FromAngle(Hero, D)); } void AOperativeController::KillFrom(float D) { Hero->Kill(FromAngle(Hero, D)); }
void AOperativeController::GoTo(const FVector& P, float Yaw) { Hero->SetActorLocationAndRotation(P + FVector(0, 0, 92), FRotator(0, Yaw, 0), false, nullptr, ETeleportType::ResetPhysics); Hero->SetFacing(false, Yaw); bSnap = true; }
void AOperativeController::ResetAll() { PadDirection = -1; Hero->SpawnTransform = FTransform(FRotator::ZeroRotator, FVector(0, 0, 92)); Hero->ResetCharacter(true); Hero->SetStance(EOperativeStance::Auto); Hero->SetGait(EOperativeGait::Run); Hero->ActionRate = 1.f; Hero->Face.Reset(); Hero->bHasLook = false; ManualYaw = ManualPitch = 0.f; if (Fx) Fx->Clear(); bSnap = true; }
void AOperativeController::DropTest() { ResetAll(); GoTo(AOperativeRoom::Ledge + FVector(-20, 0, 0), 0.f); }
void AOperativeController::RampTest() { ResetAll(); GoTo(AOperativeRoom::RampFoot + FVector(-80, 0, 0), 0.f); }
void AOperativeController::PlaySpeech() { if (Hero->IsViewing()) Hero->EndView(); Hero->Do(TEXT("dialogue")); SetCamera(EOpCamera::Face); }
void AOperativeController::OpenViewer(FName C) { if (!Hero->IsViewing()) { ResetAll(); GoTo(AOperativeRoom::Viewer, 0.f); } Hero->ViewClip(C, true); }
void AOperativeController::SetLod(int32 L) { Lod = L; Hero->GetMesh()->SetForcedLOD(L); Hero->OutlineMesh->SetForcedLOD(L); Hero->WireMesh->SetForcedLOD(L); for (AOperativeCharacter* C : Crowd) C->GetMesh()->SetForcedLOD(L); }
int32 AOperativeController::ShownLod() const { return Hero->GetMesh()->GetPredictedLODLevel(); }

// ------------------------------------------------------------------------------------------------ ten animated Operatives
void AOperativeController::SetInstances(int32 N)
{
	N = FMath::Clamp(N, 1, 10); while (Crowd.Num() > N - 1) { Crowd.Pop()->Destroy(); CrowdPhase.Pop(); } FActorSpawnParameters P; P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	while (Crowd.Num() < N - 1) { const int32 I = Crowd.Num(); const float An = 2.f * PI * I / 9.f, X = 330.f * FMath::Cos(An), Y = 400.f * FMath::Sin(An);          // a ring around the main character
		 AOperativeCharacter* C = GetWorld()->SpawnActor<AOperativeCharacter>(FVector(X, Y, 92), FRotator(0, 20.f * (I - 4), 0), P); C->Rng.Initialize(311 + I * 17); C->bMinimalFx = false; C->SetTeam(I % 2 == 1); C->GetMesh()->SetForcedLOD(Lod); Crowd.Add(C); CrowdPhase.Add(-.21f * I); }
	Log(TEXT("SCENE"), FString::Printf(TEXT("%d simultaneous Operatives"), 1 + Crowd.Num())); CrowdClock = 0.f;
}
void AOperativeController::TickCrowd(float Dt)
{	// every instance runs the complete state machine with its own fixed programme
	static const TCHAR* Prog[] = { TEXT("ranged_fire"), TEXT("melee"), TEXT("cast_directional"), TEXT("dash"), TEXT("reload"), TEXT("jump"), TEXT("cast_self"), TEXT("ranged_burst"), TEXT("channel"), TEXT("charge"), TEXT("uplink"), TEXT("cast_ground") };
	for (int32 i = 0; i < Crowd.Num(); ++i)
	{
		AOperativeCharacter* C = Crowd[i]; const float A = CrowdPhase[i], B = A + Dt; CrowdPhase[i] = B; const float Cy = 2.6f; const int32 K0 = FMath::FloorToInt(A / Cy), K1 = FMath::FloorToInt(B / Cy); const FVector Home = C->SpawnTransform.GetLocation(); const float W = B * .9f + i; FVector To = Home + FVector(FMath::Cos(W), FMath::Sin(W), 0) * 85.0 - C->GetActorLocation(); const int32 Sel = ((K1 + i * 5) % UE_ARRAY_COUNT(Prog) + UE_ARRAY_COUNT(Prog)) % UE_ARRAY_COUNT(Prog); const bool bStill = Sel >= 8 || Sel == 6; C->SetGait(i % 3 == 0 ? EOperativeGait::Run : EOperativeGait::Walk); C->SetMove(bStill || To.Size2D() < 25.0 ? FVector::ZeroVector : To.GetSafeNormal2D()); C->SetAimPoint(Home + FVector(500, 100, 40)); if (K0 != K1) { C->Do(Prog[Sel]); if (C->GetState() == TEXT("charge_hold")) C->Do(TEXT("charge_release")); } if (C->GetState() == TEXT("charge_hold") && FMath::Fmod(B + 100.f * Cy, Cy) > 1.8f) C->Do(TEXT("charge_release"));
	}
}

// ------------------------------------------------------------------------------------------------ cameras
void AOperativeController::SetCamera(EOpCamera M) { CamMode = M; Zoom = 1.f; CamYaw = 0.f; CamPitch = M == EOpCamera::Close ? -10.f : 0.f; bSnap = true; if (Hero) OrbitYaw = Hero->GetActorRotation().Yaw; }
void AOperativeController::TickCamera(float Dt)
{
	if (!Cam || !Hero) return; const FVector L = Hero->GetActorLocation() + CamFocusOffset; const float Hy = bCamLockToWorld ? WorldCamYaw : OrbitYaw; FVector Fo = L + FVector(0, 0, 4); float Yaw = 180.f + 28.f, Pitch = -8.f, Dist = 430.f, Fov = 42.f; const bool bLow = Hero->GetState().ToString().StartsWith(TEXT("prone")) || Hero->GetState().ToString().StartsWith(TEXT("dead"));
	switch (CamMode)
	{
	case EOpCamera::Close: Yaw = Hy + 180.f - 32.f; Pitch = -9.f; Dist = 520.f; Fo.Z -= 4; break;
	case EOpCamera::Side: Yaw = Hy + 90.f; Pitch = -4.f; Dist = 680.f; Fov = 34.f; Fo.Z -= 3; break;
	case EOpCamera::Front: Yaw = Hy + 180.f; Pitch = -4.f; Dist = 680.f; Fov = 34.f; Fo.Z -= 3; break;
	case EOpCamera::TopDown: Yaw = bCamLockToWorld ? WorldCamYaw : 0.f; Pitch = -55.f; Dist = 1620.f; Fov = 50.f; Fo.Z -= 10; break;
	case EOpCamera::Face: { const FVector E = Hero->GetMesh()->GetSocketLocation(TEXT("eye_view")); Fo = E + FVector(0, 0, -2.0); Yaw = Hero->GetActorRotation().Yaw + 180.f - 14.f; Pitch = -2.f; Dist = 92.f; Fov = 24.f; break; }
	case EOpCamera::Turntable: OrbitYaw += TurnSpeed * Dt; Yaw = OrbitYaw + 180.f; Pitch = -5.f; Dist = 680.f; Fov = 34.f; Fo.Z -= 3; break;
	}
	if (bLow && CamMode != EOpCamera::TopDown) { Pitch -= 14.f; Fo.Z -= 30; } Yaw += CamYaw; Pitch = FMath::Clamp(Pitch + (CamMode == EOpCamera::Close ? CamPitch + 10.f : CamPitch), -86.f, 40.f); Dist *= Zoom * CamDistScale; if (FovOverride > 0.f) Fov = FovOverride;
	if (Room) Room->SetCloseUp(CamMode == EOpCamera::Face);
	Hero->bHideOutline = CamMode == EOpCamera::Face;          // a hull outline is meant for gameplay distance
	const float K = bSnap ? 1.f : 1.f - FMath::Exp(-(CamMode == EOpCamera::Face ? 9.f : 7.f) * Dt); Focus = bSnap ? Fo : Focus + (Fo - Focus) * K; const FRotator R(Pitch, Yaw, 0); FVector P = Focus - R.Vector() * Dist; if (CamMode != EOpCamera::TopDown) { P.X = FMath::Clamp(P.X, -1470.0, 1470.0); P.Y = FMath::Clamp(P.Y, -1170.0, 1170.0); P.Z = FMath::Max(P.Z, 14.0); }
	CamPos = P; bSnap = false; const FVector Panel_ = FVector::ZeroVector; Cam->SetActorLocationAndRotation(CamPos, (Focus + Panel_ - CamPos).Rotation()); Cam->GetCameraComponent()->SetFieldOfView(Fov);
}

// ================================================================================================ overlay
void AOperativeHud::Skeleton(AOperativeCharacter* C)
{
	USkeletalMeshComponent* M = C->GetMesh(); const FReferenceSkeleton& R = M->GetSkeletalMeshAsset()->GetRefSkeleton(); const TArray<FTransform>& T = M->GetComponentSpaceTransforms(); const FTransform W = M->GetComponentTransform(); if (T.Num() != R.GetNum()) return;
	TArray<FVector> S; for (int32 i = 0; i < T.Num(); ++i) S.Add(Project(W.TransformPosition(T[i].GetLocation())));
	for (int32 i = 1; i < T.Num(); ++i)
	{
		const FString N = R.GetBoneName(i).ToString(); const int32 P = R.GetParentIndex(i); const bool bHelp = N.Contains(TEXT("corr")) || N.Contains(TEXT("twist")) || N.Contains(TEXT("pauldron")), bSec = N.StartsWith(TEXT("hair")) || N.StartsWith(TEXT("strap")), bProp = N.StartsWith(TEXT("emitter")) || N == TEXT("cell") || N == TEXT("beacon") || N.StartsWith(TEXT("blade")); if (S[i].Z <= 0 || S[P].Z <= 0) continue;
		const FLinearColor Col = bHelp ? FLinearColor(.95f, .35f, .8f, .9f) : bSec ? FLinearColor(.3f, .95f, .55f) : bProp ? FLinearColor(1.f, .75f, .15f) : N.EndsWith(TEXT("_l")) ? FLinearColor(.35f, .75f, 1.f) : N.EndsWith(TEXT("_r")) ? FLinearColor(1.f, .5f, .35f) : FLinearColor(.95f, .95f, .95f); if (P > 0) DrawLine(float(S[P].X), float(S[P].Y), float(S[i].X), float(S[i].Y), Col, bHelp ? 1.f : 2.f); DrawRect(Col, float(S[i].X) - 2.f, float(S[i].Y) - 2.f, 4.f, 4.f); if (bBoneNames && !bHelp) DrawText(N, Col, float(S[i].X) + 5.f, float(S[i].Y) - 6.f, GEngine->GetSmallFont(), .8f);
	}
}
void AOperativeHud::DrawHUD()
{
	Super::DrawHUD(); AOperativeController* O = ::Cast<AOperativeController>(PlayerOwner); if (!O || !O->Hero || !Canvas) return; AOperativeCharacter* H = O->Hero;
	if (bSkeleton) { Skeleton(H); for (AOperativeCharacter* C : O->Crowd) Skeleton(C); }
	if (bContacts)
	{
		const FOpDebug& D = H->GetDebug(); for (int32 s = 0; s < 2; ++s) { const FVector A = Project(D.HeelWorld[s]), B = Project(D.BallWorld[s]); const FLinearColor C = D.bPlanted[s] ? FLinearColor(.2f, 1.f, .4f) : FLinearColor(1.f, .35f, .25f); if (A.Z > 0 && B.Z > 0) DrawLine(float(A.X), float(A.Y), float(B.X), float(B.Y), C, 4.f); }
		if (H->GetAimWeight() > .05f) { const FVector A = Project(H->MuzzleWorld()), B = Project(H->AimTarget()), M = Project(H->MuzzleWorld() + H->GetMesh()->GetSocketRotation(TEXT("emitter_muzzle")).Vector() * 160.0); if (A.Z > 0 && B.Z > 0) { DrawLine(float(A.X), float(A.Y), float(B.X), float(B.Y), FLinearColor(1.f, .9f, .2f, .5f), 1.f); DrawLine(float(A.X), float(A.Y), float(M.X), float(M.Y), FLinearColor(1.f, .4f, .1f), 3.f); } }
		// capsule: proves that the mesh stays inside and that dashes move the controller
		const FVector L = H->GetActorLocation(); const double Rr = 32, Hh = 90; for (int32 i = 0; i < 24; ++i) { const float A0 = i * PI / 12.f, A1 = (i + 1) * PI / 12.f; for (double Z : { -Hh, Hh }) { const FVector P = Project(L + FVector(FMath::Cos(A0) * Rr, FMath::Sin(A0) * Rr, Z)), Q = Project(L + FVector(FMath::Cos(A1) * Rr, FMath::Sin(A1) * Rr, Z)); if (P.Z > 0 && Q.Z > 0) DrawLine(float(P.X), float(P.Y), float(Q.X), float(Q.Y), FLinearColor(.9f, .9f, .3f, .7f), 1.f); } } for (int32 i = 0; i < 4; ++i) { const float A = i * PI / 2.f; const FVector P = Project(L + FVector(FMath::Cos(A) * Rr, FMath::Sin(A) * Rr, -Hh)), Q = Project(L + FVector(FMath::Cos(A) * Rr, FMath::Sin(A) * Rr, Hh)); if (P.Z > 0 && Q.Z > 0) DrawLine(float(P.X), float(P.Y), float(Q.X), float(Q.Y), FLinearColor(.9f, .9f, .3f, .5f), 1.f); }
	}
	auto Tag = [&](AOperativeCharacter* C)
	{	// overhead mark: triangle = team A, square = team B, readable without colour; active effects as text
		if (O->GetCamera() == EOpCamera::Face) return; const FVector P = Project(C->GetMesh()->GetSocketLocation(TEXT("head_top")) + FVector(0, 0, 20)); if (P.Z <= 0) return; float Y = float(P.Y); const float X = float(P.X); FLinearColor T = C->TeamColor(); T = FMath::Lerp(T, FLinearColor::White, .25f);
		if (C->IsIconOn() && C->IsOutlined()) { if (C->IsTeamB()) { DrawRect(T, X - 6, Y - 6, 12, 12); DrawRect(FLinearColor(0, 0, 0, .8f), X - 2.5f, Y - 2.5f, 5, 5); } else for (int32 i = 0; i < 7; ++i) DrawLine(X - i, Y - 7 + i * 2, X + i, Y - 7 + i * 2, T, 2.f); Y -= 20; }
		FString E; for (const TPair<FName, float>& K : C->GetEffects()) E += FString::Printf(TEXT("%s %.1f  "), *K.Key.ToString().ToUpper(), K.Value); if (!E.IsEmpty()) { float W = 0, Hg = 0; GetTextSize(E, W, Hg, GEngine->GetSmallFont(), 1.1f); DrawRect(FLinearColor(0, 0, 0, .55f), X - W * .5f - 5, Y - Hg - 3, W + 10, Hg + 6); DrawText(E, FLinearColor(1.f, .92f, .55f), X - W * .5f, Y - Hg, GEngine->GetSmallFont(), 1.1f); }
	};
	Tag(H); for (AOperativeCharacter* C : O->Crowd) Tag(C);
	if (O->bCaptions && !O->Director.Caption.IsEmpty())
	{
		// title and live state in one box
		const float S = Canvas->SizeY / 1080.f; float W = 0, Hg = 0, W2 = 0, H2 = 0; const FString& C = O->Director.Caption; UFont* Big = GEngine->GetMediumFont(); UFont* Fine = GEngine->GetSmallFont();
		const FString St = FString::Printf(TEXT("%s%s   frame %.0f   %.0f cm/s"), *H->GetState().ToString().ToLower(), H->GetUpperState().IsNone() ? TEXT("") : *(TEXT(" + ") + H->GetUpperState().ToString().ToLower()), H->GetBody().Valid() ? H->GetBody().Frame() : 0.f, H->GetSpeed2D()); const bool bLive = O->IsShowcase();
		GetTextSize(C, W, Hg, Big, 1.8f * S); if (bLive) GetTextSize(St, W2, H2, Fine, 1.6f * S); const float Bw = FMath::Max(FMath::Max(W, W2), 420.f * S) + 44.f * S, Bh = Hg + H2 + 26.f * S, X = (Canvas->SizeX - Bw) * .5f, Y = Canvas->SizeY - Bh - 34.f * S;
		DrawRect(FLinearColor(.01f, .012f, .015f, .74f), X, Y, Bw, Bh); DrawText(C, FLinearColor::White, X + (Bw - W) * .5f, Y + 9.f * S, Big, 1.8f * S); if (bLive) DrawText(St, FLinearColor(.45f, .80f, .90f), X + (Bw - W2) * .5f, Y + Hg + 15.f * S, Fine, 1.6f * S);
	}
}

// ================================================================================================ deterministic sequence
void AOperativeController::StartShowcase(bool bFixed)
{
	ResetAll(); SetInstances(1); Hero->SetTeam(false); Hero->SetOutline(false); Hero->SetViewMode(0); Hero->Rng.Initialize(1701); for (int32 i = 0; Room && i < Room->Targets.Num(); ++i) { Room->Targets[i]->Along = 200.f * i; Room->Targets[i]->Dir = 1.f; Room->Targets[i]->bMoving = true; } bScripted = true; TArray<FOpStep> S; BuildSequence(S);
	if (bFixed) { FApp::SetUseFixedTimeStep(true); FApp::SetFixedDeltaTime(1.0 / 60.0); } GameClock = 0.f; Log(TEXT("SHOWCASE"), FString::Printf(TEXT("begin, %d steps, fixed step 1/60 s"), S.Num())); Director.Start(MoveTemp(S));
}
void AOperativeController::StopShowcase() { if (!bScripted) return; Director.Stop(); bScripted = false; Hero->SetMove(FVector::ZeroVector); Hero->bHasLook = false; CamDistScale = 1.f; bCamLockToWorld = false; CamYaw = CamPitch = 0.f; CamFocusOffset = FVector::ZeroVector; FovOverride = 0.f; if (!FParse::Param(FCommandLine::Get(), TEXT("MorphFixed"))) FApp::SetUseFixedTimeStep(false); Log(TEXT("SHOWCASE"), TEXT("end")); SetCamera(EOpCamera::Close); }

void AOperativeController::BuildSequence(TArray<FOpStep>& S)
{
	AOperativeCharacter* H = Hero; auto Say = [&S](float D, const TCHAR* L, TFunction<void()> F) { FOpStep X; X.Delay = D; X.Label = L; X.Do = MoveTemp(F); S.Add(MoveTemp(X)); }; auto Then = [&S](float D, TFunction<void()> F) { FOpStep X; X.Delay = D; X.Do = MoveTemp(F); S.Add(MoveTemp(X)); };
	auto Free = [&S, H](float Max, float Pause = .1f) { FOpStep X; X.Until = [H]() { const FOpStateDef* D = AOperativeCharacter::States().Find(H->GetState()); return D && D->Priority == 0 && H->GetUpperState().IsNone() && H->GetSpeed2D() < 20.f; }; X.Timeout = Max; X.Delay = Pause; S.Add(MoveTemp(X)); };
	auto In = [&S, H](FName N, float Max) { FOpStep X; X.Until = [H, N]() { return H->GetState() == N; }; X.Timeout = Max; S.Add(MoveTemp(X)); };
	auto View = [this](EOpCamera M, float Yaw, float Pitch, float Dist, float World) { return [this, M, Yaw, Pitch, Dist, World]() { SetCamera(M); CamYaw = Yaw; CamPitch = (M == EOpCamera::Close ? -10.f : 0.f) + Pitch; CamDistScale = Dist; bCamLockToWorld = true; WorldCamYaw = World; }; };
	const FVector Fw(1, 0, 0), Rt(0, 1, 0); auto Go = [H](FVector D) { return [H, D]() { H->SetMove(D); }; }; auto Cmd = [H](const TCHAR* C) { const FName N(C); return [H, N]() { H->Do(N); }; };

	// ---- presence
	Say(0.f, TEXT("Idle: relaxed, greeting"), View(EOpCamera::Close, 0, 0, 1.f, 0)); Then(1.3f, Cmd(TEXT("greet"))); Free(3.f, .4f);
	// ---- eight directions, facing locked
	const TCHAR* Dn[8] = { TEXT("f"), TEXT("fr"), TEXT("r"), TEXT("br"), TEXT("b"), TEXT("bl"), TEXT("l"), TEXT("fl") };
	Say(.1f, TEXT("Walk, eight directions, facing locked  (150 cm/s)"), [this, H, View]() { View(EOpCamera::Close, 12, -8, 1.25f, 0)(); H->SetGait(EOperativeGait::Walk); H->SetFacing(true, 0.f); }); for (int32 i = 0; i < 8; ++i) { const FVector D = FRotator(0, i * 45.f, 0).Vector(); Then(i ? .85f : .05f, Go(D)); } Then(.85f, Go(FVector::ZeroVector)); (void)Dn;
	Say(.5f, TEXT("Run, eight directions, facing locked  (400 cm/s)"), [H]() { H->SetGait(EOperativeGait::Run); }); for (int32 i = 0; i < 8; ++i) { const FVector D = FRotator(0, i * 45.f, 0).Vector(); Then(i ? .62f : .05f, Go(D)); } Then(.62f, Go(FVector::ZeroVector)); Free(1.5f, .2f);
	// ---- start, sprint, brake, pivot, turns
	Say(.05f, TEXT("Start, run, sprint (650 cm/s), brake"), [this, H, View, Fw]() { H->SetFacing(false, 0.f); GoTo(FVector(-1050, -300, 0), 0.f); View(EOpCamera::Side, 0, -3, 1.05f, 0)(); H->SetMove(Fw); }); Then(1.5f, [H]() { H->SetGait(EOperativeGait::Sprint); }); Then(1.3f, [H]() { H->SetGait(EOperativeGait::Run); }); Then(.45f, Go(FVector::ZeroVector)); Free(2.f, .25f);
	Say(.05f, TEXT("Turn in place 90 deg left and right"), [this, H, View]() { GoTo(FVector(0, -250, 0), 0.f); View(EOpCamera::Close, 0, -4, 1.1f, 0)(); H->SetFacing(true, -90.f); }); Then(1.15f, [H]() { H->SetFacing(true, 0.f); }); Then(1.15f, [H]() { H->SetFacing(false, 0.f); });
	Say(.05f, TEXT("Run and pivot 180 deg"), [H, View, Fw]() { View(EOpCamera::Side, 0, -3, 1.15f, 0)(); H->SetGait(EOperativeGait::Run); H->SetMove(-Fw); H->SetActorRotation(FRotator(0, 180, 0)); }); Then(1.35f, Go(Fw)); Then(1.6f, Go(FVector::ZeroVector)); Free(1.6f, .2f);
	// ---- air
	Say(.05f, TEXT("Jump, soft landing"), Cmd(TEXT("jump"))); Free(2.2f, .7f); Say(.05f, TEXT("Running jump"), Go(-Fw)); Then(1.f, Cmd(TEXT("jump"))); Then(1.2f, Go(FVector::ZeroVector)); Free(1.4f, .2f);
	Say(.05f, TEXT("Long fall, heavy landing"), [this, H, View, Fw]() { GoTo(AOperativeRoom::Ledge + FVector(-10, 0, 0), 0.f); View(EOpCamera::Close, 20, 0, 1.45f, 0)(); H->SetGait(EOperativeGait::Walk); H->SetMove(Fw); }); Then(1.05f, Go(FVector::ZeroVector)); Free(3.2f, 1.2f);
	// ---- evasion
	Say(.05f, TEXT("Root-motion dash: forward, back, left, right  (2 m each, capsule follows)"), [this, H, View]() { GoTo(FVector(-150, 0, 0), 0.f); View(EOpCamera::Close, 0, -14, 1.35f, 0)(); if (AOperativeHud* U = Hud()) U->bContacts = true; H->SetGait(EOperativeGait::Run); H->SetFacing(true, 0.f); }); for (const FVector& D : { Fw, -Fw, -Rt, Rt }) Then(.72f, [H, D]() { H->Dash(D); });
	Say(.85f, TEXT("Blink out / in, teleport on the marker"), [this, H]() { if (AOperativeHud* U = Hud()) U->bContacts = false; H->SetMove(FVector::ZeroVector); H->Do(TEXT("blink")); }); Free(1.6f, 1.0f);
	// ---- aim
	Say(.05f, TEXT("Aim grid: yaw -60..60, pitch -35..35, legs planted"), [this, H, View]() { GoTo(FVector(0, 0, 0), 0.f); View(EOpCamera::Front, 24, -3, .95f, 0)(); H->SetFacing(true, 0.f); H->SetAim(true); H->SetAimAngles(-60, 0); }); const float Gx[] = { -60, 0, 60, 60, 0, -60, -60, 0, 60, 0 }, Gy[] = { 35, 35, 35, 0, 0, 0, -35, -35, -35, 0 }; for (int32 i = 0; i < 10; ++i) { const float A = Gx[i], B = Gy[i]; Then(.42f, [H, A, B]() { H->SetAimAngles(A, B); }); }
	Say(.5f, TEXT("Aim and fire at a moving target while strafing"), [this, H, View, Rt]() { GoTo(FVector(250, -760, 0), 0.f); View(EOpCamera::Close, -30, -6, 1.2f, 0)(); H->SetAim(true); H->SetAimPoint(Room->Targets[0]->AimPoint()); H->SetGait(EOperativeGait::Walk); H->SetMove(Rt); }); { FOpStep X; X.Delay = 0.f; X.Do = [this, H]() {}; S.Add(MoveTemp(X)); }
	for (int32 i = 0; i < 16; ++i) { const int32 K = i; Then(.2f, [this, H, K, Rt, Fw]() { H->SetAimPoint(Room->Targets[0]->AimPoint()); if (K == 1 || K == 4 || K == 7) H->Do(TEXT("ranged_fire")); if (K == 10) H->Do(TEXT("ranged_burst")); if (K == 6) { H->SetGait(EOperativeGait::Run); H->SetMove(-Rt); } if (K == 12) H->SetMove(FVector(-.7, .7, 0)); }); }
	Say(.2f, TEXT("Reload while walking: hand, cell and emitter stay in contact"), [this, H, View, Rt]() { H->SetAim(false); H->SetFacing(true, 0.f); View(EOpCamera::Close, 26, 0, .82f, 0)(); H->SetGait(EOperativeGait::Walk); H->SetMove(Rt); H->Do(TEXT("reload")); }); Then(2.0f, Go(FVector::ZeroVector)); Free(1.2f, .1f);
	// ---- casts
	Say(.05f, TEXT("Directional cast in motion, ground cast, self cast"), [this, H, View, Rt]() { View(EOpCamera::Close, 10, -6, 1.15f, 0)(); H->SetAimPoint(Room->Targets[0]->AimPoint()); H->SetMove(Rt); H->Do(TEXT("cast_directional")); }); Then(1.0f, Go(FVector::ZeroVector)); Then(.4f, Cmd(TEXT("cast_ground"))); Then(1.25f, Cmd(TEXT("cast_self"))); Free(1.6f, .2f);
	Say(.05f, TEXT("Channel: interrupted midway"), Cmd(TEXT("channel"))); Then(1.35f, Cmd(TEXT("interrupt"))); Then(.75f, [this]() { Director.Caption = TEXT("Channel: completed, aim still follows"); Hero->Do(TEXT("channel")); }); for (int32 i = 0; i < 12; ++i) Then(.25f, [this, H]() { H->SetAimPoint(Room->Targets[0]->AimPoint()); }); Free(1.5f, .1f);
	Say(.05f, TEXT("Charge: hold and release, then cancel"), Cmd(TEXT("charge"))); Then(1.5f, Cmd(TEXT("charge_release"))); Then(1.1f, Cmd(TEXT("charge"))); Then(1.05f, Cmd(TEXT("charge_cancel"))); Free(1.2f, .2f);
	// ---- blade
	Say(.05f, TEXT("Blade combo against a target, 1.0x"), [this, H, View]() { AOperativeTarget* T = Room->Targets[2]; T->bMoving = false; GoTo(T->GetActorLocation() + FVector(-92, 0, 0), 0.f); View(EOpCamera::Close, 118, -2, 1.f, 0)(); H->Do(TEXT("melee")); }); Then(.42f, Cmd(TEXT("melee"))); Then(.55f, Cmd(TEXT("melee"))); Free(2.f, .2f);
	Say(.05f, TEXT("Same combo at 0.5x"), [H]() { H->ActionRate = .5f; H->Do(TEXT("melee")); }); Then(.85f, Cmd(TEXT("melee"))); Then(1.1f, Cmd(TEXT("melee"))); Free(4.f, .2f); Say(.05f, TEXT("Same combo at 1.5x"), [H]() { H->ActionRate = 1.5f; H->Do(TEXT("melee")); }); Then(.28f, Cmd(TEXT("melee"))); Then(.36f, Cmd(TEXT("melee"))); Free(1.6f, .3f);
	// ---- prop station, uplink
	Say(.05f, TEXT("Deploy the beacon by hand"), [this, H, View]() { H->ActionRate = 1.f; Room->Targets[2]->bMoving = true; GoTo(AOperativeRoom::Station + FVector(4, 0, 0), 0.f); View(EOpCamera::Close, 34, -4, .95f, 0)(); H->Do(TEXT("deploy")); }); Free(2.6f, .5f);
	Say(.05f, TEXT("Uplink: cancelled by moving"), Cmd(TEXT("uplink"))); Then(1.6f, Go(FVector(.4, -1, 0))); Then(.8f, Go(FVector::ZeroVector)); Free(1.2f, .3f); Say(.05f, TEXT("Uplink: completed, blink is a separate action"), Cmd(TEXT("uplink"))); { FOpStep X; X.Until = [H]() { return H->GetState() == TEXT("uplink_end"); }; X.Timeout = 5.f; S.Add(MoveTemp(X)); } Then(.5f, Cmd(TEXT("blink"))); Free(2.f, .5f);
	// ---- hits and wounded
	Say(.05f, TEXT("Directional hits over idle and motion"), [this, H, View]() { GoTo(FVector(-200, -100, 0), 0.f); View(EOpCamera::Close, 0, 0, 1.05f, 0)(); H->SetGait(EOperativeGait::Run); H->SetFacing(true, 0.f); HitFrom(0); }); for (float D : { 180.f, -90.f, 90.f }) Then(.55f, [this, D]() { HitFrom(D); }); Then(.5f, Go(Fw)); for (float D : { 0.f, 90.f, 180.f }) Then(.45f, [this, D]() { HitFrom(D); }); Then(.3f, Go(FVector::ZeroVector)); Free(1.4f, .2f);
	Say(.05f, TEXT("Wounded: idle and travel"), [H, View]() { H->SetStance(EOperativeStance::Wounded); View(EOpCamera::Close, 0, 0, .95f, 0)(); }); Then(1.6f, Go(-Rt)); Then(1.6f, [H]() { H->SetMove(FVector::ZeroVector); H->SetStance(EOperativeStance::Auto); }); Free(1.2f, .1f);
	// ---- effects
	Say(.05f, TEXT("Root: no travel, firing still allowed"), [this, H, Fw]() { H->SetFacing(true, 0.f); H->SetAimPoint(Room->Targets[1]->AimPoint()); Effect(TEXT("root"), 1.8f, 0); H->SetMove(Fw); }); Then(.35f, Cmd(TEXT("ranged_fire"))); Then(.7f, Cmd(TEXT("ranged_burst"))); Then(.8f, Go(FVector::ZeroVector)); Say(.3f, TEXT("Silence rejects casts"), [this]() { Effect(TEXT("silence"), 1.f, 0); Hero->Do(TEXT("cast_self")); });
	Say(.9f, TEXT("Stasis holds the running pose"), [H, Rt]() { H->SetFacing(false, 0.f); H->SetGait(EOperativeGait::Run); H->SetMove(Rt); }); Then(1.f, [this]() { Effect(TEXT("stasis"), 1.2f, 0); }); Then(1.6f, Go(FVector::ZeroVector)); Free(1.4f, .1f);
	Say(.05f, TEXT("Fear, charm and taunt redirect travel and attention"), [this]() { Effect(TEXT("fear"), 1.f, 0); }); Then(1.1f, [this]() { Effect(TEXT("charm"), 1.3f, 180); }); Then(1.4f, [this]() { Effect(TEXT("taunt"), 1.f, 0); }); Free(2.6f, .8f);
	Say(.05f, TEXT("Stun, then recovery"), [this, H, View]() { GoTo(FVector(0, 0, 0), 0.f); View(EOpCamera::Close, 0, 0, 1.05f, 0)(); H->Face.Reset(); Effect(TEXT("stun"), 1.9f, 0); }); Free(4.6f, .3f); Say(.05f, TEXT("Sleep, woken by a hit"), [this]() { Effect(TEXT("sleep"), 9.f, 0); }); Then(3.4f, [this]() { HitFrom(180); }); Free(2.6f, .3f);
	Say(.05f, TEXT("Knockback: forced travel"), [this, View]() { View(EOpCamera::Side, 0, -3, 1.2f, 0)(); Effect(TEXT("knockback"), 0, 0); }); Free(2.f, .2f); Say(.05f, TEXT("Knock-up, face-up landing, get up"), [this]() { Effect(TEXT("knockup"), 0, 0); }); { FOpStep X; X.Until = [H]() { return H->GetState() == TEXT("idle"); }; X.Timeout = 8.f; X.Delay = .3f; S.Add(MoveTemp(X)); } Say(.1f, TEXT("Hit from behind while running: face-down, get up"), Go(Fw)); Then(.9f, [this]() { Hero->SetMove(FVector::ZeroVector); Effect(TEXT("knockdown"), .9f, 180); }); { FOpStep X; X.Until = [H]() { return H->GetState() == TEXT("idle"); }; X.Timeout = 8.f; X.Delay = .3f; S.Add(MoveTemp(X)); }
	// ---- terrain
	Say(.05f, TEXT("20 degree ramp and 20 cm steps: planted feet, level pelvis"), [this, H, View, Fw]() { GoTo(AOperativeRoom::RampFoot + FVector(-150, 0, 0), 0.f); View(EOpCamera::Side, 180, -5, 1.20f, 0)(); CamFocusOffset = FVector(0, 0, -10); H->SetFacing(false, 0.f); H->SetGait(EOperativeGait::Walk); H->SetMove(Fw); }); Then(2.35f, Go(FVector::ZeroVector)); Then(1.3f, Go(Fw)); Then(3.1f, Go(FVector::ZeroVector)); Then(1.2f, Go(-Fw)); Then(.75f, Go(FVector::ZeroVector)); Then(1.2f, Go(-Fw)); Then(1.5f, [H]() { H->SetGait(EOperativeGait::Run); }); Then(1.2f, Go(FVector::ZeroVector)); Free(1.6f, .1f);
	// ---- death overrides everything
	Say(.05f, TEXT("Death during a jump: once, front impact"), [this, H, View, Fw]() { CamFocusOffset = FVector::ZeroVector; GoTo(FVector(-150, 0, 0), 0.f); View(EOpCamera::Close, 10, -2, 1.25f, 0)(); H->Do(TEXT("jump")); }); Then(.45f, [this]() { KillFrom(0); }); Then(.3f, [this]() { KillFrom(180); }); Then(2.2f, [H]() { H->SpawnTransform = FTransform(FRotator::ZeroRotator, FVector(-150, 0, 92)); H->Respawn(); }); Free(3.2f, .3f);
	Say(.05f, TEXT("Death during a channel: impact from behind"), Cmd(TEXT("channel"))); Then(1.f, [this]() { KillFrom(180); }); Say(2.6f, TEXT("Respawn: living state, clean props"), [H]() { H->Respawn(); }); Free(3.2f, .3f);
	// ---- team variants and social
	Say(.05f, TEXT("Team variant A with solid outline"), [H, View]() { View(EOpCamera::Front, 16, 0, .95f, 0)(); H->SetOutline(true); }); Say(1.5f, TEXT("Team variant B: other icon and broken outline"), [H]() { H->SetTeam(true); }); Then(1.6f, [H]() { H->SetTeam(false); H->SetOutline(false); });
	Say(.1f, TEXT("Victory"), Cmd(TEXT("victory"))); Free(3.6f, .3f); Say(.05f, TEXT("Defeat"), Cmd(TEXT("defeat"))); Free(3.4f, .3f);
	Say(.05f, TEXT("Top-down view, ten Operatives"), [this, View]() { View(EOpCamera::TopDown, 0, 0, .62f, 0)(); Hero->SetMove(FVector::ZeroVector); SetInstances(10); }); Then(6.0f, [this]() { SetInstances(1); });
}
