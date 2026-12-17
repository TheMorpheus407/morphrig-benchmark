#include "ShowcaseHUD.h"
#include "OperativeCharacter.h"
#include "OperativeAnimInstance.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "GameFramework/PlayerController.h"

void AShowcaseHUD::PollKeyboardForSearch(APlayerController* PC, AOperativeCharacter* Op)
{
	if (Op) Op->SetSearchInputFocused(bSearchFocused);
	if (!bSearchFocused || !PC) return;

	if (PC->WasInputKeyJustPressed(EKeys::Escape) || PC->WasInputKeyJustPressed(EKeys::Enter))
	{
		bSearchFocused = false;
		if (Op) Op->SetSearchInputFocused(false);
		return;
	}
	if (PC->WasInputKeyJustPressed(EKeys::BackSpace) && BrowserSearchText.Len() > 0)
	{
		BrowserSearchText.LeftChopInline(1);
		BrowserScrollOffset = 0;
		return;
	}

	static const TPair<FKey, TCHAR> CharKeys[] = {
		{EKeys::A,'a'},{EKeys::B,'b'},{EKeys::C,'c'},{EKeys::D,'d'},{EKeys::E,'e'},{EKeys::F,'f'},
		{EKeys::G,'g'},{EKeys::H,'h'},{EKeys::I,'i'},{EKeys::J,'j'},{EKeys::K,'k'},{EKeys::L,'l'},
		{EKeys::M,'m'},{EKeys::N,'n'},{EKeys::O,'o'},{EKeys::P,'p'},{EKeys::Q,'q'},{EKeys::R,'r'},
		{EKeys::S,'s'},{EKeys::T,'t'},{EKeys::U,'u'},{EKeys::V,'v'},{EKeys::W,'w'},{EKeys::X,'x'},
		{EKeys::Y,'y'},{EKeys::Z,'z'},{EKeys::Zero,'0'},{EKeys::One,'1'},{EKeys::Two,'2'},{EKeys::Three,'3'},
		{EKeys::Four,'4'},{EKeys::Five,'5'},{EKeys::Six,'6'},{EKeys::Seven,'7'},{EKeys::Eight,'8'},{EKeys::Nine,'9'},
		{EKeys::Underscore,'_'},{EKeys::Hyphen,'_'}
	};
	for (const auto& K : CharKeys)
	{
		if (PC->WasInputKeyJustPressed(K.Key))
		{
			BrowserSearchText.AppendChar(K.Value);
			BrowserScrollOffset = 0;
		}
	}
}

bool AShowcaseHUD::DrawButton(float X, float Y, float W, float H, const FString& Label, bool bActive, FLinearColor Accent)
{
	const bool bHover = (MousePos.X >= X && MousePos.X <= X + W && MousePos.Y >= Y && MousePos.Y <= Y + H);
	FLinearColor Bg = bActive ? Accent : (bHover ? FLinearColor(0.22f, 0.27f, 0.34f, 0.94f) : FLinearColor(0.11f, 0.13f, 0.17f, 0.88f));
	DrawRect(Bg, X, Y, W, H);
	// Crisp 1px top highlight border
	DrawRect(bActive ? FLinearColor(0.85f, 0.98f, 1.0f, 0.9f) : FLinearColor(0.30f, 0.36f, 0.44f, 0.7f), X, Y, W, 1.5f);
	DrawText(Label, bActive ? FLinearColor(0.02f, 0.04f, 0.06f, 1.0f) : FLinearColor(0.92f, 0.95f, 0.98f, 1.0f), X + 7.0f, Y + (H - 13.0f) * 0.5f, GEngine->GetSmallFont(), 1.0f);
	return bHover && bMouseJustClicked;
}

bool AShowcaseHUD::DrawSlider(float X, float Y, float W, float H, const FString& Label, float& InOutVal, float MinVal, float MaxVal)
{
	const bool bHover = (MousePos.X >= X && MousePos.X <= X + W && MousePos.Y >= Y && MousePos.Y <= Y + H);
	bool bChanged = false;
	if (bHover && bMouseDown)
	{
		const float Frac = FMath::Clamp((MousePos.X - X) / FMath::Max(1.0f, W), 0.0f, 1.0f);
		InOutVal = FMath::Lerp(MinVal, MaxVal, Frac);
		bChanged = true;
	}
	DrawRect(FLinearColor(0.10f, 0.12f, 0.16f, 0.88f), X, Y, W, H);
	const float Norm = FMath::Clamp((InOutVal - MinVal) / FMath::Max(1e-4f, MaxVal - MinVal), 0.0f, 1.0f);
	DrawRect(FLinearColor(0.0f, 0.68f, 0.88f, 0.78f), X, Y, W * Norm, H);
	const FString Txt = FString::Printf(TEXT("%s: %.2f"), *Label, InOutVal);
	DrawText(Txt, FLinearColor::White, X + 6.0f, Y + (H - 12.0f) * 0.5f, GEngine->GetSmallFont(), 0.95f);
	return bChanged;
}

void AShowcaseHUD::DrawHUD()
{
	Super::DrawHUD();
	APlayerController* PC = GetOwningPlayerController();
	AOperativeCharacter* Op = PC ? Cast<AOperativeCharacter>(PC->GetPawn()) : nullptr;
	UOperativeAnimInstance* Anim = Op ? Op->GetOperativeAnim() : nullptr;
	if (!Op || !Anim || !Canvas) return;

	float MX = 0.0f, MY = 0.0f;
	PC->GetMousePosition(MX, MY);
	MousePos = FVector2D(MX, MY);
	bMouseDown = PC->IsInputKeyDown(EKeys::LeftMouseButton);
	bMouseJustClicked = bMouseDown && !bPrevMouseDown;
	bPrevMouseDown = bMouseDown;

	PollKeyboardForSearch(PC, Op);

	DrawTelemetryPanel(Op, Anim);
	DrawEventFeedAndLegend(Op, Anim);

	const float ScreenW = Canvas->SizeX;
	const float ScreenH = Canvas->SizeY;
	const float PanelW = 390.0f;
	const float PanelX = ScreenW - PanelW - 14.0f;
	const float PanelY = 14.0f;

	if (bPanelCollapsed)
	{
		if (DrawButton(ScreenW - 150.0f, 14.0f, 136.0f, 28.0f, TEXT("Open Controls >>"), true))
		{
			bPanelCollapsed = false;
		}
		return;
	}

	const float PanelH = ScreenH - 28.0f;
	DrawRect(FLinearColor(0.05f, 0.06f, 0.09f, 0.86f), PanelX, PanelY, PanelW, PanelH);

	// Tab Header Bar + Collapse button
	const float TabW = (PanelW - 56.0f) / 3.0f;
	if (DrawButton(PanelX + 6.0f, PanelY + 6.0f, TabW - 2.0f, 26.0f, TEXT("Actions/States"), ActiveTab == 0)) { ActiveTab = 0; bSearchFocused = false; }
	if (DrawButton(PanelX + 6.0f + TabW, PanelY + 6.0f, TabW - 2.0f, 26.0f, TEXT("96 Clips"), ActiveTab == 1)) { ActiveTab = 1; }
	if (DrawButton(PanelX + 6.0f + TabW * 2.0f, PanelY + 6.0f, TabW - 2.0f, 26.0f, TEXT("Facial Rig"), ActiveTab == 2)) { ActiveTab = 2; bSearchFocused = false; }
	if (DrawButton(PanelX + PanelW - 44.0f, PanelY + 6.0f, 38.0f, 26.0f, TEXT("Hide"), false)) { bPanelCollapsed = true; bSearchFocused = false; }

	const float BodyY = PanelY + 40.0f;
	const float BodyH = PanelH - 46.0f;
	if (ActiveTab == 0) DrawActionsTab(PanelX + 8.0f, BodyY, PanelW - 16.0f, Op, Anim);
	else if (ActiveTab == 1) DrawBrowserTab(PanelX + 8.0f, BodyY, PanelW - 16.0f, BodyH, Op, Anim);
	else DrawFacialTab(PanelX + 8.0f, BodyY, PanelW - 16.0f, BodyH, Op, Anim);
}

void AShowcaseHUD::DrawTelemetryPanel(AOperativeCharacter* Op, UOperativeAnimInstance* Anim)
{
	const float X = 14.0f, Y = 14.0f, W = 560.0f, H = 205.0f;
	DrawRect(FLinearColor(0.05f, 0.06f, 0.09f, 0.84f), X, Y, W, H);
	DrawRect(Op->IsTeamB() ? FLinearColor(1.0f, 0.42f, 0.09f, 0.95f) : FLinearColor(0.0f, 0.85f, 1.0f, 0.95f), X, Y, W, 3.0f);

	UFont* Font = GEngine->GetSmallFont();
	float CY = Y + 10.0f;
	auto Line = [&](const FString& Txt, FLinearColor Col = FLinearColor(0.92f, 0.96f, 1.0f, 1.0f))
	{
		DrawText(Txt, Col, X + 10.0f, CY, Font, 1.0f);
		CY += 17.0f;
	};

	Line(TEXT("MORPHRIG — OPERATIVE (KESTREL) REAL-TIME SHOWCASE"), FLinearColor(0.35f, 0.92f, 1.0f, 1.0f));
	Line(FString::Printf(TEXT("State: %s   |   Clip: %s"), *Anim->GetStateName(), *Anim->GetCurrentClipId().ToString()));
	Line(FString::Printf(TEXT("Time: %.2fs / %.2fs   |   Rate: %.2fx   |   Vel: %.0f cm/s"),
		Anim->GetCurrentClipTime(), Anim->GetCurrentClipDuration(), Anim->GetPlaybackRate(), Op->GetVelocity().Size2D()));
	Line(FString::Printf(TEXT("Aim Yaw/Pitch: %+.1f deg / %+.1f deg (%s)"),
		Op->GetCurrentAimYaw(), Op->GetCurrentAimPitch(), Op->IsTrackingAimTarget() ? TEXT("Track Orb") : TEXT("Manual")));
	Line(FString::Printf(TEXT("Camera: %s"), *Op->GetCameraModeName()));
	Line(FString::Printf(TEXT("LOD: %s (Active LOD%d: %d tris)   |   Team: %s"),
		Op->GetForcedLODMode() < 0 ? TEXT("Auto") : TEXT("Forced"),
		Op->GetActiveLODIndex(), Op->GetActiveTriangleCount(),
		Op->IsTeamB() ? TEXT("B Amber/Hex") : TEXT("A Cyan/Chevron")));
	Line(FString::Printf(TEXT("Instances: %d Operative(s)   |   FPS: %.1f (%.2f ms)"),
		Op->GetActiveOperativeCount(), Op->GetSmoothedFPS(), Op->GetSmoothedFrameMs()),
		Op->GetSmoothedFPS() >= 58.0f ? FLinearColor(0.35f, 1.0f, 0.55f, 1.0f) : FLinearColor(1.0f, 0.78f, 0.25f, 1.0f));

	FString StatusStr;
	if (Op->IsRooted()) StatusStr += TEXT("[ROOT] ");
	if (Op->IsSilenced()) StatusStr += TEXT("[SILENCE] ");
	if (Op->IsDisarmed()) StatusStr += TEXT("[DISARM] ");
	if (Op->IsStasis()) StatusStr += TEXT("[STASIS] ");
	if (Op->IsWounded()) StatusStr += TEXT("[WOUNDED] ");
	if (Op->IsAutoShowcaseRunning()) StatusStr += FString::Printf(TEXT("[AUTO: %s]"), *Op->GetAutoShowcaseStepLabel());
	if (StatusStr.IsEmpty()) StatusStr = TEXT("Status: Active / Healthy");
	Line(StatusStr, FLinearColor(1.0f, 0.85f, 0.40f, 1.0f));

	Line(TEXT("Room: 20deg Ramp (+Y) | 20cm Steps (-Y) | Prop Pad (+X) | Arrows=Move Aim Orb"), FLinearColor(0.68f, 0.75f, 0.82f, 1.0f));
}

void AShowcaseHUD::DrawEventFeedAndLegend(AOperativeCharacter* Op, UOperativeAnimInstance* Anim)
{
	const float ScreenH = Canvas->SizeY;
	const float X = 14.0f, W = 540.0f, H = 220.0f;
	const float Y = ScreenH - H - 14.0f;
	DrawRect(FLinearColor(0.05f, 0.06f, 0.09f, 0.82f), X, Y, W, H);

	UFont* Font = GEngine->GetSmallFont();
	float CY = Y + 8.0f;
	DrawText(TEXT("ANIMATION EVENT MARKERS (Deduplicated Live Timing)"), FLinearColor(0.35f, 0.92f, 1.0f, 1.0f), X + 10.0f, CY, Font, 1.0f);
	CY += 18.0f;

	const TArray<FOperativeMarkerEvent>& Markers = Anim->GetRecentMarkers();
	const int32 StartIdx = FMath::Max(0, Markers.Num() - 7);
	for (int32 i = StartIdx; i < Markers.Num(); ++i)
	{
		const FOperativeMarkerEvent& M = Markers[i];
		DrawText(FString::Printf(TEXT("  [%.2fs] %s -> %s (t=%.2fs)"), M.WorldTime, *M.ClipId.ToString(), *M.MarkerName.ToString(), M.ClipTime),
			FLinearColor(0.95f, 0.90f, 0.55f, 1.0f), X + 8.0f, CY, Font, 0.95f);
		CY += 15.0f;
	}

	CY = Y + H - 64.0f;
	DrawRect(FLinearColor(0.22f, 0.28f, 0.36f, 0.6f), X + 8.0f, CY - 4.0f, W - 16.0f, 1.0f);
	DrawText(TEXT("Keys: WASD=8-Dir Move | Shift=Sprint | Alt=Walk | Space=Jump | RMB=Orbit"), FLinearColor(0.75f, 0.82f, 0.88f, 1.0f), X + 10.0f, CY, Font, 0.92f);
	DrawText(TEXT("1-4=Cameras | J=Melee | K/L=Fire/Burst | R=Reload | C=Cast | G=Deploy"), FLinearColor(0.75f, 0.82f, 0.88f, 1.0f), X + 10.0f, CY + 15.0f, Font, 0.92f);
	DrawText(TEXT("E=Dash | Q=Blink | V=Channel | B=Charge | U=Uplink | X=Interrupt"), FLinearColor(0.75f, 0.82f, 0.88f, 1.0f), X + 10.0f, CY + 30.0f, Font, 0.92f);
	DrawText(TEXT("F1-F4=Hit F/B/L/R | F5=Dialogue | F6=1/10 Ops | F7=Skel | F9=Auto | Bksp=Reset"), FLinearColor(0.75f, 0.82f, 0.88f, 1.0f), X + 10.0f, CY + 45.0f, Font, 0.92f);
}

void AShowcaseHUD::DrawActionsTab(float PX, float PY, float PW, AOperativeCharacter* Op, UOperativeAnimInstance* Anim)
{
	float Y = PY;
	const float BH = 23.0f;
	const float Gap = 4.0f;

	auto Row = [&](std::initializer_list<TPair<FString, TFunction<void()>>> Btns, int32 ActiveIdx = -1)
	{
		const int32 N = (int32)Btns.size();
		const float BW = (PW - Gap * (N - 1)) / FMath::Max(1, N);
		int32 i = 0;
		for (const auto& B : Btns)
		{
			if (DrawButton(PX + i * (BW + Gap), Y, BW, BH, B.Key, i == ActiveIdx))
			{
				B.Value();
			}
			++i;
		}
		Y += BH + Gap;
	};

	// Cameras
	Row({
		{TEXT("1:Close"), [Op]() { Op->SetCameraMode(EShowcaseCameraMode::ThirdPersonClose); }},
		{TEXT("2:FullBody"), [Op]() { Op->SetCameraMode(EShowcaseCameraMode::FullBodyInspect); }},
		{TEXT("3:TopDown"), [Op]() { Op->SetCameraMode(EShowcaseCameraMode::TopDownGameplay); }},
		{TEXT("4:Face"), [Op]() { Op->SetCameraMode(EShowcaseCameraMode::FacialCloseUp); }}
	}, (int32)Op->GetCameraMode());

	// Team, Outline, Render Mode, Skeleton, Crowd 1/10
	Row({
		{TEXT("Team A Cyan"), [Op]() { Op->SetTeamVariant(false); }},
		{TEXT("Team B Amber"), [Op]() { Op->SetTeamVariant(true); }},
		{Op->IsTeamOutlineEnabled() ? TEXT("Icon: ON") : TEXT("Icon: OFF"), [Op]() { Op->ToggleTeamOutline(); }}
	}, Op->IsTeamB() ? 1 : 0);

	Row({
		{TEXT("LOD Auto"), [Op]() { Op->SetForcedLODMode(-1); }},
		{TEXT("LOD0"), [Op]() { Op->SetForcedLODMode(0); }},
		{TEXT("LOD1"), [Op]() { Op->SetForcedLODMode(1); }},
		{TEXT("LOD2"), [Op]() { Op->SetForcedLODMode(2); }}
	}, Op->GetForcedLODMode() + 1);

	Row({
		{Op->GetRenderMode() == EShowcaseRenderMode::Textured ? TEXT("Mat: Textured") : TEXT("Mat: Clay"),
			[Op]() { Op->SetRenderMode(Op->GetRenderMode() == EShowcaseRenderMode::Textured ? EShowcaseRenderMode::ClayNeutral : EShowcaseRenderMode::Textured); }},
		{Op->IsSkeletonOverlayShown() ? TEXT("Skel: ON") : TEXT("Skel: OFF"), [Op]() { Op->ToggleSkeletonOverlay(); }},
		{Op->IsCrowdModeTen() ? TEXT("Ops: 10x") : TEXT("Ops: 1x"), [Op]() { Op->SetCrowdModeTen(!Op->IsCrowdModeTen()); }}
	});

	// Playback Rate (0.5x - 1.5x) & Aim Sliders
	float Rate = Anim->GetPlaybackRate();
	if (DrawSlider(PX, Y, PW, 21.0f, TEXT("Playback Rate (0.5x-1.5x)"), Rate, 0.5f, 1.5f)) Anim->SetPlaybackRate(Rate);
	Y += 25.0f;
	Row({
		{TEXT("0.5x Slow"), [Anim]() { Anim->SetPlaybackRate(0.5f); }},
		{TEXT("1.0x Normal"), [Anim]() { Anim->SetPlaybackRate(1.0f); }},
		{TEXT("1.5x Fast"), [Anim]() { Anim->SetPlaybackRate(1.5f); }},
		{Op->IsTrackingAimTarget() ? TEXT("Aim: Orb") : TEXT("Aim: Manual"), [Op]() { Op->SetTrackTargetEnabled(!Op->IsTrackingAimTarget()); }}
	});

	float Yaw = Op->GetCurrentAimYaw();
	float Pitch = Op->GetCurrentAimPitch();
	if (DrawSlider(PX, Y, PW * 0.49f, 20.0f, TEXT("Aim Yaw"), Yaw, -60.0f, 60.0f)) Op->SetManualAim(Yaw, Pitch);
	if (DrawSlider(PX + PW * 0.51f, Y, PW * 0.49f, 20.0f, TEXT("Aim Pitch"), Pitch, -35.0f, 35.0f)) Op->SetManualAim(Yaw, Pitch);
	Y += 26.0f;

	// Combat & Abilities
	Row({
		{TEXT("Melee 1-3"), [Op]() { Op->TriggerMeleeCombo(); }},
		{TEXT("Ranged Fire"), [Op]() { Op->TriggerRangedFire(); }},
		{TEXT("3-Burst"), [Op]() { Op->TriggerRangedBurst(); }},
		{TEXT("Reload"), [Op]() { Op->TriggerReload(); }}
	});
	Row({
		{TEXT("Cast Dir"), [Op]() { Op->TriggerCast(0); }},
		{TEXT("Cast Ground"), [Op]() { Op->TriggerCast(1); }},
		{TEXT("Cast Self"), [Op]() { Op->TriggerCast(2); }},
		{TEXT("Deploy"), [Op]() { Op->TriggerDeployBeacon(); }}
	});
	Row({
		{TEXT("Channel Start/End"), [Op]() { Op->TriggerChannelToggle(false); }},
		{TEXT("Channel Interrupt!"), [Op]() { Op->TriggerChannelToggle(true); }}
	});
	Row({
		{TEXT("Charge Start/Rel"), [Op]() { Op->TriggerChargeToggle(false); }},
		{TEXT("Charge Cancel"), [Op]() { Op->TriggerChargeToggle(true); }}
	});
	Row({
		{TEXT("Uplink Start/End"), [Op]() { Op->TriggerUplinkToggle(false); }},
		{TEXT("Uplink Cancel"), [Op]() { Op->TriggerUplinkToggle(true); }}
	});
	Row({
		{TEXT("Dash (RootM)"), [Op]() { Op->TriggerDash(); }},
		{TEXT("Blink (Event)"), [Op]() { Op->TriggerBlink(); }},
		{TEXT("Turn L90"), [Op]() { Op->TriggerTurnOrPivot(FName("turn_l90")); }},
		{TEXT("Pivot 180"), [Op]() { Op->TriggerTurnOrPivot(FName("pivot_l180")); }}
	});

	// Additive Hits & Disables / Crowd Control
	Row({
		{TEXT("Hit F"), [Op]() { Op->TriggerHit(FName("hit_f")); }},
		{TEXT("Hit B"), [Op]() { Op->TriggerHit(FName("hit_b")); }},
		{TEXT("Hit L"), [Op]() { Op->TriggerHit(FName("hit_l")); }},
		{TEXT("Hit R"), [Op]() { Op->TriggerHit(FName("hit_r")); }}
	});
	Row({
		{TEXT("Stun"), [Op]() { Op->TriggerStunToggle(); }},
		{TEXT("Sleep"), [Op]() { Op->TriggerSleepToggle(); }},
		{TEXT("Knockback"), [Op]() { Op->TriggerKnockback(); }},
		{TEXT("Knockup"), [Op]() { Op->TriggerKnockup(); }}
	});
	Row({
		{TEXT("KD Front"), [Op]() { Op->TriggerKnockdown(true); }},
		{TEXT("KD Back"), [Op]() { Op->TriggerKnockdown(false); }},
		{TEXT("Auto Getup"), [Op]() { Op->TriggerGetup(); }}
	});
	Row({
		{Op->IsRooted() ? TEXT("Root*") : TEXT("Root"), [Op]() { Op->ToggleRooted(); }},
		{Op->IsSilenced() ? TEXT("Silence*") : TEXT("Silence"), [Op]() { Op->ToggleSilenced(); }},
		{Op->IsDisarmed() ? TEXT("Disarm*") : TEXT("Disarm"), [Op]() { Op->ToggleDisarmed(); }},
		{Op->IsStasis() ? TEXT("Stasis*") : TEXT("Stasis"), [Op]() { Op->ToggleStasis(); }},
		{Op->IsWounded() ? TEXT("Wound*") : TEXT("Wound"), [Op]() { Op->ToggleWounded(); }}
	});

	// Death / Respawn / Social / Speech / Showcase / Reset
	Row({
		{TEXT("Death Front"), [Op]() { Op->TriggerDeath(true); }},
		{TEXT("Death Back"), [Op]() { Op->TriggerDeath(false); }},
		{TEXT("Respawn"), [Op]() { Op->TriggerRespawn(); }}
	});
	Row({
		{TEXT("Greet"), [Op]() { Op->TriggerSocial(FName("greet")); }},
		{TEXT("Victory"), [Op]() { Op->TriggerSocial(FName("victory")); }},
		{TEXT("Defeat"), [Op]() { Op->TriggerSocial(FName("defeat")); }},
		{TEXT("PLAY SPEECH"), [Op]() { Op->SetCameraMode(EShowcaseCameraMode::FacialCloseUp); Op->TriggerDialogueSpeech(); }}
	});
	Row({
		{TEXT("Run Auto Showcase (F9)"), [Op]() { Op->StartDeterministicShowcase(false, false); }},
		{TEXT("RESET ALL"), [Op]() { Op->ResetCharacterAll(); }}
	});
}

void AShowcaseHUD::DrawBrowserTab(float PX, float PY, float PW, float PH, AOperativeCharacter* Op, UOperativeAnimInstance* Anim)
{
	float Y = PY;
	const FString SearchLabel = bSearchFocused
		? FString::Printf(TEXT("Search: %s_  (type to filter, Esc done)"), *BrowserSearchText)
		: (BrowserSearchText.IsEmpty() ? TEXT("Click here to search all 96 clips...") : FString::Printf(TEXT("Filter: %s (click to edit)"), *BrowserSearchText));
	if (DrawButton(PX, Y, PW - 64.0f, 24.0f, SearchLabel, bSearchFocused))
	{
		bSearchFocused = !bSearchFocused;
	}
	if (DrawButton(PX + PW - 60.0f, Y, 60.0f, 24.0f, TEXT("Clear"), false))
	{
		BrowserSearchText.Empty();
		BrowserScrollOffset = 0;
	}
	Y += 28.0f;

	if (DrawButton(PX, Y, PW * 0.49f, 22.0f, TEXT("Exit Preview -> Live Ctrl"), false))
	{
		Anim->StopBrowserPreview();
	}
	if (DrawButton(PX + PW * 0.51f, Y, PW * 0.24f, 22.0f, TEXT("<< Up"), false))
	{
		BrowserScrollOffset = FMath::Max(0, BrowserScrollOffset - 12);
	}
	if (DrawButton(PX + PW * 0.76f, Y, PW * 0.24f, 22.0f, TEXT("Down >>"), false))
	{
		BrowserScrollOffset += 12;
	}
	Y += 26.0f;

	TArray<FName> Filtered;
	for (const FName& Id : Anim->GetAll96ClipIds())
	{
		if (BrowserSearchText.IsEmpty() || Id.ToString().Contains(BrowserSearchText, ESearchCase::IgnoreCase))
		{
			Filtered.Add(Id);
		}
	}
	const int32 RowH = 22;
	const int32 MaxRows = FMath::Max(8, (int32)((PH - 60.0f) / (RowH + 2)));
	BrowserScrollOffset = FMath::Clamp(BrowserScrollOffset, 0, FMath::Max(0, Filtered.Num() - MaxRows));

	DrawText(FString::Printf(TEXT("Showing %d-%d of %d matching clips (total 96):"),
		Filtered.Num() > 0 ? BrowserScrollOffset + 1 : 0,
		FMath::Min(Filtered.Num(), BrowserScrollOffset + MaxRows),
		Filtered.Num()), FLinearColor(0.75f, 0.85f, 0.95f, 1.0f), PX + 2.0f, Y, GEngine->GetSmallFont(), 0.95f);
	Y += 16.0f;

	for (int32 i = BrowserScrollOffset; i < FMath::Min(Filtered.Num(), BrowserScrollOffset + MaxRows); ++i)
	{
		const FName ClipId = Filtered[i];
		const bool bCur = (Anim->GetCurrentClipId() == ClipId);
		if (DrawButton(PX, Y, PW, (float)RowH, FString::Printf(TEXT("%02d. %s"), i + 1, *ClipId.ToString()), bCur))
		{
			const FString S = ClipId.ToString();
			const bool bLoop = S.StartsWith(TEXT("idle_")) || S.StartsWith(TEXT("walk_")) || S.StartsWith(TEXT("run_"))
				|| S == TEXT("sprint_f") || S.EndsWith(TEXT("_loop")) || S.EndsWith(TEXT("_air"))
				|| S == TEXT("fall") || S == TEXT("charge_hold") || S.StartsWith(TEXT("prone_"))
				|| S.StartsWith(TEXT("dead_")) || S.StartsWith(TEXT("aim_"));
			if (ClipId == FName("dialogue")) Op->TriggerDialogueSpeech();
			else Anim->PlayBrowserClip(ClipId, bLoop);
		}
		Y += RowH + 2.0f;
	}
}

void AShowcaseHUD::DrawFacialTab(float PX, float PY, float PW, float PH, AOperativeCharacter* Op, UOperativeAnimInstance* Anim)
{
	float Y = PY;
	const float Gap = 4.0f;
	if (DrawButton(PX, Y, PW * 0.49f, 24.0f, TEXT("Focus Face Camera (4)"), Op->GetCameraMode() == EShowcaseCameraMode::FacialCloseUp))
	{
		Op->SetCameraMode(EShowcaseCameraMode::FacialCloseUp);
	}
	if (DrawButton(PX + PW * 0.51f, Y, PW * 0.49f, 24.0f, TEXT("Play Synchronized Speech"), false))
	{
		Op->SetCameraMode(EShowcaseCameraMode::FacialCloseUp);
		Op->TriggerDialogueSpeech();
	}
	Y += 28.0f;

	// 7 Required Facial Presets
	static const TCHAR* Presets[7] = {
		TEXT("neutral"), TEXT("joy_confidence"), TEXT("anger"),
		TEXT("concern_sadness"), TEXT("surprise"), TEXT("pain"), TEXT("focus")
	};
	for (int32 r = 0; r < 2; ++r)
	{
		const int32 Count = (r == 0) ? 4 : 3;
		const float BW = (PW - Gap * (Count - 1)) / Count;
		for (int32 c = 0; c < Count; ++c)
		{
			const int32 Idx = r * 4 + c;
			if (DrawButton(PX + c * (BW + Gap), Y, BW, 22.0f, Presets[Idx], false))
			{
				Anim->ApplyFacialPreset(FName(Presets[Idx]));
			}
		}
		Y += 26.0f;
	}

	// Eye Look Yaw / Pitch sliders
	static float EyeYaw = 0.0f;
	static float EyePitch = 0.0f;
	if (DrawSlider(PX, Y, PW * 0.49f, 20.0f, TEXT("Eye Look X"), EyeYaw, -28.0f, 28.0f)) Anim->SetEyeLook(EyeYaw, EyePitch);
	if (DrawSlider(PX + PW * 0.51f, Y, PW * 0.49f, 20.0f, TEXT("Eye Look Y"), EyePitch, -20.0f, 20.0f)) Anim->SetEyeLook(EyeYaw, EyePitch);
	Y += 24.0f;

	if (DrawButton(PX, Y, PW * 0.49f, 20.0f, TEXT("<< Scroll Face Up"), false)) FaceScrollOffset = FMath::Max(0, FaceScrollOffset - 8);
	if (DrawButton(PX + PW * 0.51f, Y, PW * 0.49f, 20.0f, TEXT("Scroll Face Down >>"), false)) FaceScrollOffset += 8;
	Y += 24.0f;

	// Individual Left/Right Facial Controls + ALL 11 Visemes!
	static const TArray<FName> FaceSliders = {
		FName("eye_blink_l"), FName("eye_blink_r"), FName("eye_squint_l"), FName("eye_squint_r"),
		FName("eye_wide_l"), FName("eye_wide_r"),
		FName("brow_up_inner_l"), FName("brow_up_inner_r"), FName("brow_up_outer_l"), FName("brow_up_outer_r"),
		FName("brow_down_l"), FName("brow_down_r"),
		FName("cheek_raise_l"), FName("cheek_raise_r"), FName("nose_sneer_l"), FName("nose_sneer_r"),
		FName("jaw_open"), FName("mouth_close"), FName("mouth_smile_l"), FName("mouth_smile_r"),
		FName("mouth_frown_l"), FName("mouth_frown_r"), FName("mouth_wide_l"), FName("mouth_wide_r"),
		FName("mouth_pucker"), FName("mouth_funnel"),
		FName("vis_PP"), FName("vis_FF"), FName("vis_TH"), FName("vis_DD"), FName("vis_kk"),
		FName("vis_CH"), FName("vis_SS"), FName("vis_RR"), FName("vis_AA"), FName("vis_EE"), FName("vis_OO")
	};

	const int32 MaxVis = FMath::Max(10, (int32)((PH - 140.0f) / 22.0f));
	FaceScrollOffset = FMath::Clamp(FaceScrollOffset, 0, FMath::Max(0, FaceSliders.Num() - MaxVis));

	for (int32 i = FaceScrollOffset; i < FMath::Min(FaceSliders.Num(), FaceScrollOffset + MaxVis); ++i)
	{
		const FName MName = FaceSliders[i];
		float Val = Anim->GetFacialMorph(MName);
		if (DrawSlider(PX, Y, PW, 19.0f, MName.ToString(), Val, 0.0f, 1.0f))
		{
			Anim->SetFacialMorph(MName, Val);
		}
		Y += 22.0f;
	}
}
