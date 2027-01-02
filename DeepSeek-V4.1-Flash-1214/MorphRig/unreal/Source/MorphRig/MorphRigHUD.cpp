#include "MorphRigHUD.h"
#include "MorphRigPlayerController.h"
#include "OperativeShowcase.h"
#include "OperativeData.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"

void AMorphRigHUD::DrawPanel(float X, float Y, float W, float H, const FLinearColor& Color)
{
	DrawRect(Color, X, Y, W, H);
}

void AMorphRigHUD::DrawTeamIcon(float X, float Y, float Size, bool bAmber, const FLinearColor& Color)
{
	if (!bAmber)
	{
		// diamond outline
		float h = Size * 0.5f;
		DrawLine(X, Y + h, X + h, Y, Color, 2.0f);
		DrawLine(X + h, Y, X + Size, Y + h, Color, 2.0f);
		DrawLine(X + Size, Y + h, X + h, Y + Size, Color, 2.0f);
		DrawLine(X + h, Y + Size, X, Y + h, Color, 2.0f);
		DrawRect(Color, X + h - 2, Y + h - 2, 4, 4);
	}
	else
	{
		// chevron/ring outline icon
		float h = Size * 0.5f;
		DrawLine(X, Y + Size * 0.7f, X + h, Y + Size * 0.25f, Color, 2.5f);
		DrawLine(X + h, Y + Size * 0.25f, X + Size, Y + Size * 0.7f, Color, 2.5f);
		DrawLine(X + Size * 0.2f, Y + Size * 0.85f, X + h, Y + Size * 0.55f, Color, 2.5f);
		DrawLine(X + h, Y + Size * 0.55f, X + Size * 0.8f, Y + Size * 0.85f, Color, 2.5f);
	}
}

void AMorphRigHUD::DrawHUD()
{
	Super::DrawHUD();
	if (!Canvas) return;
	AMorphRigPlayerController* PC = Cast<AMorphRigPlayerController>(GetOwningPlayerController());
	AOperativeShowcase* S = PC ? PC->Showcase.Get() : nullptr;
	if (!S) return;
	const float SW = Canvas->SizeX;
	const float SH = Canvas->SizeY;
	const float Scale = SH / 1080.f;
	const float X0 = 16.f * Scale;
	float Y = 14.f * Scale;
	UFont* Med = GEngine->GetMediumFont();
	UFont* Small = GEngine->GetSmallFont();
	auto Txt = [&](const FString& T, float X, float& YY, UFont* F, float Sc, const FLinearColor& C, float LineH)
	{
		DrawText(T, C, X, YY, F, Sc * Scale, false);
		YY += LineH * Scale;
	};
	const FLinearColor Cyan(0.35f, 0.9f, 1.f, 1.f);
	const FLinearColor Amber(1.f, 0.55f, 0.18f, 1.f);
	const FLinearColor White(0.92f, 0.94f, 0.96f, 1.f);
	const FLinearColor Dim(0.65f, 0.72f, 0.78f, 1.f);
	const FLinearColor Panel(0.015f, 0.022f, 0.032f, 0.78f);
	const FLinearColor Accent = S->IsTeamAmber() ? Amber : Cyan;

	// ---------------- Top-left status panel ----------------
	float PanelX = X0, PanelY = Y;
	float PanelW = 620.f * Scale, PanelH = 248.f * Scale;
	float DY = PanelY + 10.f * Scale;
	// (draw panel after computing; draw before text would cover; draw panel now)
	DrawPanel(PanelX, PanelY, PanelW, PanelH, Panel);
	float TX = PanelX + 12.f * Scale;
	DrawTeamIcon(TX, DY + 2.f * Scale, 20.f * Scale, S->IsTeamAmber(), Accent);
	Txt(FString::Printf(TEXT("MORPHRIG // OPERATIVE VEX-7   [%s]"), *FString(ENGINE_VERSION_STRING)), TX + 30.f * Scale, DY, Med, 1.05f, White, 25.f);
	Txt(FString::Printf(TEXT("STATE: %s"), *S->GetStateLabel()), TX, DY, Small, 1.12f, Accent, 19.f);
	FString ActiveClip = S->GetActiveClipId();
	FString ClipMeta;
	int32 ClipIdx = -1;
	for (int32 i = 0; i < GOperativeClipCount; ++i) if (ActiveClip == GOperativeClips[i].Id) { ClipIdx = i; break; }
	if (ClipIdx >= 0)
	{
		ClipMeta = FString::Printf(TEXT(" [%s/%s/%s%s]"), GOperativeClips[ClipIdx].Form, GOperativeClips[ClipIdx].Layer,
			GOperativeClips[ClipIdx].RootMotion, GOperativeClips[ClipIdx].bLoop ? TEXT("/loop") : TEXT(""));
	}
	Txt(FString::Printf(TEXT("CLIP: %s%s  t=%.2f / %.2fs"), *ActiveClip, *ClipMeta, S->GetActiveClipTime(), S->GetActiveClipDuration()), TX, DY, Small, 1.00f, White, 18.f);
	Txt(FString::Printf(TEXT("FPS %.1f | Instances %d | LOD%d | Rate %.1fx%s | %s"), S->GetFPS(), S->GetInstanceCount(), S->GetLODIndex(), S->GetEffectivePlayRate(),
		S->IsPaused() ? TEXT(" PAUSED") : TEXT(""), *S->GetTeamName()), TX, DY, Small, 0.95f, Dim, 17.f);
	Txt(FString::Printf(TEXT("Camera[%d]: %s | TeamIcon:%s | Aim:%s yaw=%s pitch=%s"), S->GetCameraMode(),
		S->GetCameraMode() == 0 ? TEXT("ThirdPersonClose") : (S->GetCameraMode() == 1 ? TEXT("FullFront") : (S->GetCameraMode() == 2 ? TEXT("FullSide") : (S->GetCameraMode() == 3 ? TEXT("TopDown") : TEXT("FaceCloseUp")))),
		S->IsOutlineOn() ? TEXT("ON") : TEXT("OFF"), S->IsAimActive() ? TEXT("ON") : TEXT("OFF"), *S->GetAimYawName(), *S->GetAimPitchName()), TX, DY, Small, 0.90f, Dim, 17.f);
	FString LastEv = S->GetLastEventText();
	if (LastEv.Len() > 105) LastEv = LastEv.Left(102) + TEXT("...");
	Txt(FString::Printf(TEXT("LAST EVENT: %s"), *LastEv), TX, DY, Small, 0.95f, FLinearColor(1.f, 0.85f, 0.4f, 1.f), 17.f);
	// timeline (up to 2 lines)
	FString TL = S->GetTimelineInfo();
	if (TL.Len() > 150) TL = TL.Left(147) + TEXT("...");
	Txt(FString::Printf(TEXT("MARKERS: %s"), TL.IsEmpty() ? TEXT("(none)") : *TL), TX, DY, Small, 0.82f, Dim, 15.f);
	if (S->IsSequenceRunning())
	{
		Txt(FString::Printf(TEXT("SEQUENCE RUNNING step %d/%d - press End to stop"), S->GetSequenceStepIndex(), S->GetSequenceStepCount()), TX, DY, Small, 0.95f, Amber, 17.f);
	}
	else
	{
		Txt(TEXT("Deterministic sequence: [End]   Speech sample: [9]   Face UI: Camera [5]"), TX, DY, Small, 0.90f, Dim, 17.f);
	}
	// event log lines
	FString EvSummary;
	const auto& Log = S->GetEventLog();
	int32 StartI = FMath::Max(0, Log.Num() - 3);
	for (int32 i = StartI; i < Log.Num(); ++i)
	{
		FString Line = Log[i].Text;
		if (Line.Len() > 122) Line = Line.Left(119) + TEXT("...");
		Txt(Line, TX, DY, Small, 0.78f, Dim, 14.f);
	}

	// ---------------- Controls panel (right) ----------------
	float CX = SW - 448.f * Scale - X0;
	float CY = 14.f * Scale;
	float CH = 708.f * Scale;
	DrawPanel(CX, CY, 448.f * Scale, CH, Panel);
	float CYY = CY + 8.f * Scale;
	float CTX = CX + 10.f * Scale;
	auto CL = [&](const FString& T, const FLinearColor& C = FLinearColor(0.82f, 0.87f, 0.9f, 1.f))
	{
		Txt(T, CTX, CYY, Small, 0.84f, C, 15.f);
	};
	CL(TEXT("CONTROLS  (all keys in-app; also in README)"), Accent);
	CL(TEXT("WASD move (relative facing) | Shift run | Ctrl sprint | Q/E rotate facing"));
	CL(TEXT("Space jump | Alt+W/A/S/D dash f/l/b/r (2m root motion) | F5 blink"));
	CL(TEXT("V toggle aim | Arrows adjust aim yaw/pitch | 1-5 cameras"));
	CL(TEXT("1 ThirdPersonClose  2 FullFront  3 FullSide  4 TopDown  5 FaceCloseUp"));
	CL(TEXT("F ranged_fire | G ranged_burst | H/J/K melee_1/2/3 | X reload"));
	CL(TEXT("Z cast_directional | B cast_ground | N cast_self | M deploy beacon"));
	CL(TEXT("C channel start/end | BackSpace interrupt channel / cancel uplink"));
	CL(TEXT("6 charge_start | 7 charge_release | 8 charge_cancel | 9 dialogue speech"));
	CL(TEXT("U uplink start/end | 0 cycle+trigger additive hit (f/b/l/r)"));
	CL(TEXT("Comma stun toggle | Period knockdown_front/getup | Slash back/getup"));
	CL(TEXT("F6 sleep start/end | F7 knockup -> knockdown -> prone"));
	CL(TEXT("Semicolon death_front | Quote death_back | Backslash respawn"));
	CL(TEXT("T team accent (Cyan/Amber + icon) | L LOD 0/1/2 | O outline option"));
	CL(TEXT("I instances 1/10 | P pause | [ / ] rate 0.5x..1.5x | R reset"));
	CL(TEXT("Tab searchable animation browser (type letters/digits) | End sequence"));
	CL(TEXT("FACE PANEL: Home preset | - hold blink_L | = hold blink_R"));
	CL(TEXT("  PgUp/PgDn viseme select | Ins viseme hold | Del clear manual face"));
	CL(TEXT("  Face morphs also driven by transferred FACE_* curves (dialogue lip-sync)"));
	CYY += 5.f * Scale;
	CL(TEXT("TEAM IDENTIFIERS"), Accent);
	CL(TEXT("Cyan: diamond outline icon; Amber: chevron outline icon (shape + colour)."));
	CL(TEXT("Composite/metal/skin/cloth PBR materials; 3 LODs; 39 morph targets."));
	CYY += 4.f * Scale;
	CL(TEXT("SELECTED CLIP MARKERS"), Accent);
	auto MarkerLines = S->GetCurrentClipMarkerLines();
	if (MarkerLines.Num() == 0) CL(TEXT("  (none)"), Dim);
	else
	{
		int32 MaxShow = FMath::Min(MarkerLines.Num(), 17);
		for (int32 i = 0; i < MaxShow; ++i)
		{
			FString L = MarkerLines[i];
			DrawText(L, FLinearColor(0.75f, 0.82f, 0.86f, 1.f), CTX, CYY, Small, 0.76f * Scale, false);
			CYY += 13.f * Scale;
		}
		if (MarkerLines.Num() > MaxShow) { DrawText(FString::Printf(TEXT("  ... %d more markers (full list in manifest)"), MarkerLines.Num() - MaxShow), Dim, CTX, CYY, Small, 0.74f * Scale, false); CYY += 13.f * Scale; }
	}

	// ---------------- Face control panel (bottom-left) ----------------
	float FX = X0;
	float FH = 224.f * Scale;
	float FY = SH - FH - 16.f * Scale;
	float FW = 620.f * Scale;
	DrawPanel(FX, FY, FW, FH, Panel);
	float FYY = FY + 8.f * Scale;
	float FTX = FX + 10.f * Scale;
	auto FL = [&](const FString& T, const FLinearColor& C)
	{
		Txt(T, FTX, FYY, Small, 0.86f, C, 16.f);
	};
	FL(TEXT("FACIAL CONTROL PANEL — L/R blink + visemes individual + expression presets"), Accent);
	FL(FString::Printf(TEXT("Preset (Home cycles): [%s]  (ClipCurves = use transferred FACE curves)"), *S->GetFacePresetName()), White);
	// preset list
	FString PresetList;
	for (int32 i = 0; i < S->GetFacePresetList().Num(); ++i)
	{
		FString N = S->GetFacePresetList()[i];
		PresetList += (i == S->GetFacePresetIndex()) ? FString::Printf(TEXT(" >%s<"), *N) : FString::Printf(TEXT(" %s"), *N);
	}
	FL(PresetList.Left(100), FLinearColor(0.75f, 0.8f, 0.85f, 1.f));
	// blink sliders
	FString BlinkLine = FString::Printf(TEXT("Blink_L [-] %.2f   Blink_R [=] %.2f   (hold keys to exercise individually)"), S->GetManualBlinkL(), S->GetManualBlinkR());
	FL(BlinkLine, White);
	// draw bars for blink
	auto DrawBar = [&](float X, float YY, float W, float H, float V, const FLinearColor& C)
	{
		DrawRect(FLinearColor(0.15f, 0.18f, 0.22f, 1.f), X, YY, W, H);
		DrawRect(C, X, YY, W * FMath::Clamp(V, 0.f, 1.f), H);
	};
	DrawBar(FTX + 90.f * Scale, FYY - 2.f * Scale, 120.f * Scale, 5.f * Scale, S->GetManualBlinkL(), Accent);
	DrawBar(FTX + 330.f * Scale, FYY - 2.f * Scale, 120.f * Scale, 5.f * Scale, S->GetManualBlinkR(), Accent);
	FString VisLine = FString::Printf(TEXT("Viseme (PgUp/PgDn): <%s>  Hold [Insert]: %s"), *S->GetSelectedVisemeName(), S->IsVisemeHeld() ? TEXT("ON (weight 1.0)") : TEXT("off"));
	FL(VisLine, White);
	// viseme list abbreviated with selected marker
	FString VisList;
	const auto& VNames = S->GetVisemeNames();
	for (int32 i = 0; i < VNames.Num(); ++i)
	{
		if (i == S->GetVisemeIndex()) VisList += FString::Printf(TEXT(" [%s]"), *VNames[i]);
		else VisList += FString::Printf(TEXT(" %s"), *VNames[i]);
	}
	FL(VisList, Dim);
	FL(TEXT("Morphs: 39 targets (blink/squint/brow/cheek/jaw/tongue/lips + 16 visemes)"), Dim);
	FL(TEXT("Dialogue [9] plays WAV + aligned visemes/gaze/expression cues (15.2 s)"), Dim);

	// ---------------- Sequence trace (bottom-center/right) ----------------
	if (S->GetSequenceTrace().Num() > 0)
	{
		float SeqW = 500.f * Scale, SeqH = 180.f * Scale;
		float SeqX = SW - SeqW - X0;
		float SeqY = SH - SeqH - 16.f * Scale;
		DrawPanel(SeqX, SeqY, SeqW, SeqH, FLinearColor(0.02f, 0.015f, 0.01f, 0.82f));
		float SY = SeqY + 6.f * Scale;
		DrawText(TEXT("DETERMINISTIC SEQUENCE TRACE"), Amber, SeqX + 8.f * Scale, SY, Small, 0.86f * Scale, false); SY += 16.f * Scale;
		const auto& Tr = S->GetSequenceTrace();
		int32 MaxLines = 9;
		int32 Start = FMath::Max(0, Tr.Num() - MaxLines);
		for (int32 i = Start; i < Tr.Num(); ++i)
		{
			FString L = Tr[i];
			if (L.Len() > 100) L = L.Left(97) + TEXT("...");
			DrawText(L, FLinearColor(0.85f, 0.8f, 0.65f, 1.f), SeqX + 8.f * Scale, SY, Small, 0.74f * Scale, false);
			SY += 13.f * Scale;
		}
	}

	// ---------------- Browser overlay ----------------
	if (S->IsBrowserOpen())
	{
		float BW = 900.f * Scale, BH = 760.f * Scale;
		float BX = (SW - BW) * 0.5f, BY = (SH - BH) * 0.5f;
		DrawPanel(BX, BY, BW, BH, FLinearColor(0.01f, 0.015f, 0.025f, 0.94f));
		float BYY = BY + 12.f * Scale;
		float BTX = BX + 16.f * Scale;
		DrawText(TEXT("ANIMATION BROWSER — 96 named entries"), Accent, BTX, BYY, Med, 1.0f * Scale, false); BYY += 26.f * Scale;
		DrawText(FString::Printf(TEXT("Search: [%s]   (type letters/digits, Backspace, Up/Down, Enter play, Esc/Tab close)"), *S->GetBrowserSearch()), White, BTX, BYY, Small, 1.0f * Scale, false); BYY += 22.f * Scale;
		const auto& Matches = S->GetBrowserMatches();
		int32 Sel = S->GetBrowserSelection();
		DrawText(FString::Printf(TEXT("%d matches"), Matches.Num()), Dim, BTX, BYY, Small, 0.9f * Scale, false); BYY += 20.f * Scale;
		if (Matches.Num() == 0)
		{
			DrawText(TEXT("No match — Backspace to adjust search."), FLinearColor(1.f, 0.5f, 0.35f, 1.f), BTX, BYY, Small, 1.0f * Scale, false);
		}
		else
		{
			int32 First = FMath::Clamp(Sel - 14, 0, FMath::Max(0, Matches.Num() - 30));
			int32 Last = FMath::Min(Matches.Num(), First + 30);
			for (int32 i = First; i < Last; ++i)
			{
				FString Id = Matches[i];
				FString Meta;
				for (int32 c = 0; c < GOperativeClipCount; ++c)
				{
					if (Id == GOperativeClips[c].Id)
					{
						Meta = FString::Printf(TEXT("  [%s / %s / %s / %.2fs%s]"), GOperativeClips[c].Form, GOperativeClips[c].Layer, GOperativeClips[c].RootMotion,
							GOperativeClips[c].Duration, GOperativeClips[c].bLoop ? TEXT(" loop") : TEXT(""));
						break;
					}
				}
				bool bSel = (i == Sel);
				if (bSel)
				{
					DrawRect(FLinearColor(Accent.R, Accent.G, Accent.B, 0.30f), BTX - 4.f * Scale, BYY - 1.f * Scale, BW - 24.f * Scale, 19.f * Scale);
				}
				DrawText(FString::Printf(TEXT("%s%s%s"), bSel ? TEXT("> ") : TEXT("  "), *Id, *Meta), bSel ? White : Dim, BTX, BYY, Small, 0.88f * Scale, false);
				BYY += 19.f * Scale;
			}
		}
	}
}
