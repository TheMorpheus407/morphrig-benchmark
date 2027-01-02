#include "MorphRigPlayerController.h"
#include "OperativeShowcase.h"
#include "InputCoreTypes.h"

AMorphRigPlayerController::AMorphRigPlayerController()
{
	bShowMouseCursor = false;
	bEnableClickEvents = false;
	bEnableMouseOverEvents = false;
}

void AMorphRigPlayerController::PlayerTick(float DeltaTime)
{
	Super::PlayerTick(DeltaTime);
	if (!Showcase) return;
	if (GetViewTarget() != Showcase)
	{
		SetViewTargetWithBlend(Showcase, 0.f);
	}
	if (Showcase->IsBrowserOpen())
	{
		HandleBrowserInput();
		Showcase->SetMovementInput(FVector2D::ZeroVector, false, false, 0.f);
		Showcase->SetManualBlink(true, false);
		Showcase->SetManualBlink(false, false);
		return;
	}
	HandleGameInput(DeltaTime);
}

void AMorphRigPlayerController::HandleBrowserInput()
{
	if (!Showcase) return;
	if (WasInputKeyJustPressed(EKeys::Tab) || WasInputKeyJustPressed(EKeys::Escape))
	{
		Showcase->CloseBrowser();
		return;
	}
	if (WasInputKeyJustPressed(EKeys::BackSpace)) Showcase->BrowserBackspace();
	if (WasInputKeyJustPressed(EKeys::Up)) Showcase->BrowserMove(-1);
	if (WasInputKeyJustPressed(EKeys::Down)) Showcase->BrowserMove(1);
	if (WasInputKeyJustPressed(EKeys::Enter) || WasInputKeyJustPressed(EKeys::SpaceBar)) Showcase->BrowserConfirm();
	static const FKey LetterKeys[26] = {
		EKeys::A,EKeys::B,EKeys::C,EKeys::D,EKeys::E,EKeys::F,EKeys::G,EKeys::H,EKeys::I,EKeys::J,EKeys::K,EKeys::L,EKeys::M,
		EKeys::N,EKeys::O,EKeys::P,EKeys::Q,EKeys::R,EKeys::S,EKeys::T,EKeys::U,EKeys::V,EKeys::W,EKeys::X,EKeys::Y,EKeys::Z };
	for (int32 i = 0; i < 26; ++i)
	{
		if (WasInputKeyJustPressed(LetterKeys[i]))
		{
			Showcase->BrowserAppendChar(TCHAR('a' + i));
		}
	}
	static const FKey NumKeys[10] = { EKeys::Zero,EKeys::One,EKeys::Two,EKeys::Three,EKeys::Four,EKeys::Five,EKeys::Six,EKeys::Seven,EKeys::Eight,EKeys::Nine };
	for (int32 i = 0; i < 10; ++i)
	{
		if (WasInputKeyJustPressed(NumKeys[i])) Showcase->BrowserAppendChar(TCHAR('0' + i));
	}
}

void AMorphRigPlayerController::HandleGameInput(float DeltaTime)
{
	if (!Showcase) return;
	auto JP = [this](const FKey& K) { return WasInputKeyJustPressed(K); };
	// movement
	float MX = (IsInputKeyDown(EKeys::W) ? 1.f : 0.f) - (IsInputKeyDown(EKeys::S) ? 1.f : 0.f);
	float MY = (IsInputKeyDown(EKeys::D) ? 1.f : 0.f) - (IsInputKeyDown(EKeys::A) ? 1.f : 0.f);
	float Rot = (IsInputKeyDown(EKeys::E) ? 1.f : 0.f) - (IsInputKeyDown(EKeys::Q) ? 1.f : 0.f);
	bool bAlt = IsInputKeyDown(EKeys::LeftAlt);
	if (bAlt)
	{
		if (JP(EKeys::W)) Showcase->TriggerDash(0);
		if (JP(EKeys::S)) Showcase->TriggerDash(1);
		if (JP(EKeys::A)) Showcase->TriggerDash(2);
		if (JP(EKeys::D)) Showcase->TriggerDash(3);
		MX = MY = 0.f;
	}
	Showcase->SetMovementInput(FVector2D(MX, MY), IsInputKeyDown(EKeys::LeftShift), IsInputKeyDown(EKeys::LeftControl), Rot);
	// face manual blink (hold)
	Showcase->SetManualBlink(true, IsInputKeyDown(EKeys::Hyphen));
	Showcase->SetManualBlink(false, IsInputKeyDown(EKeys::Equals));
	// camera
	if (JP(EKeys::One)) Showcase->SetCameraMode(0);
	if (JP(EKeys::Two)) Showcase->SetCameraMode(1);
	if (JP(EKeys::Three)) Showcase->SetCameraMode(2);
	if (JP(EKeys::Four)) Showcase->SetCameraMode(3);
	if (JP(EKeys::Five)) Showcase->SetCameraMode(4);
	// abilities / state
	if (JP(EKeys::Six)) Showcase->StartCharge();
	if (JP(EKeys::Seven)) Showcase->ReleaseCharge();
	if (JP(EKeys::Eight)) Showcase->CancelCharge();
	if (JP(EKeys::Nine)) Showcase->TriggerDialogue();
	if (JP(EKeys::Zero)) Showcase->TriggerHitCycle();
	if (JP(EKeys::F)) Showcase->TriggerRanged(false);
	if (JP(EKeys::G)) Showcase->TriggerRanged(true);
	if (JP(EKeys::H)) Showcase->TriggerMelee(1);
	if (JP(EKeys::J)) Showcase->TriggerMelee(2);
	if (JP(EKeys::K)) Showcase->TriggerMelee(3);
	if (JP(EKeys::X)) Showcase->ToggleReload();
	if (JP(EKeys::Z)) Showcase->TriggerCast(0);
	if (JP(EKeys::B)) Showcase->TriggerCast(1);
	if (JP(EKeys::N)) Showcase->TriggerCast(2);
	if (JP(EKeys::C)) Showcase->ToggleChannel();
	if (JP(EKeys::BackSpace)) Showcase->InterruptChannel();
	if (JP(EKeys::U)) Showcase->ToggleUplink();
	if (JP(EKeys::M)) Showcase->TriggerDeploy();
	if (JP(EKeys::SpaceBar)) Showcase->TriggerJump();
	if (JP(EKeys::F5)) Showcase->TriggerBlink();
	if (JP(EKeys::Backslash)) Showcase->TriggerRespawn();
	if (JP(EKeys::Comma)) Showcase->ToggleStun();
	if (JP(EKeys::F6)) Showcase->ToggleSleep();
	if (JP(EKeys::F7)) Showcase->TriggerKnockup();
	if (JP(EKeys::Period)) Showcase->ToggleKnockdown(false);
	if (JP(EKeys::Slash)) Showcase->ToggleKnockdown(true);
	if (JP(EKeys::Semicolon)) Showcase->TriggerDeath(false);
	if (JP(EKeys::Quote)) Showcase->TriggerDeath(true);
	if (JP(EKeys::End)) Showcase->ToggleSequence();
	// aim
	if (JP(EKeys::V)) Showcase->ToggleAim();
	if (JP(EKeys::Left)) Showcase->AdjustAim(-1, 0);
	if (JP(EKeys::Right)) Showcase->AdjustAim(1, 0);
	if (JP(EKeys::Up)) Showcase->AdjustAim(0, 1);
	if (JP(EKeys::Down)) Showcase->AdjustAim(0, -1);
	// misc
	if (JP(EKeys::Tab)) Showcase->OpenBrowser();
	if (JP(EKeys::T)) Showcase->ToggleTeam();
	if (JP(EKeys::L)) Showcase->CycleLOD();
	if (JP(EKeys::O)) Showcase->ToggleOutline();
	if (JP(EKeys::I)) Showcase->ToggleInstances();
	if (JP(EKeys::P)) Showcase->TogglePause();
	if (JP(EKeys::R)) Showcase->ResetAll();
	if (JP(EKeys::LeftBracket)) Showcase->ChangePlayRate(-0.1f);
	if (JP(EKeys::RightBracket)) Showcase->ChangePlayRate(0.1f);
	// face panel
	if (JP(EKeys::Home)) Showcase->CycleFacePreset(1);
	if (JP(EKeys::PageUp)) Showcase->CycleViseme(-1);
	if (JP(EKeys::PageDown)) Showcase->CycleViseme(1);
	if (JP(EKeys::Insert)) Showcase->ToggleVisemeHold();
	if (JP(EKeys::Delete)) Showcase->ClearFaceManual();
}
