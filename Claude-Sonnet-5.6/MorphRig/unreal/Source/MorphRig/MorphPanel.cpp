#line 2 "MorphPanel.cpp" // __FILE__ without the build machine's directories
#include "MorphPanel.h"

#include "MorphCharacter.h"
#include "MorphClipLibrary.h"
#include "MorphDirector.h"
#include "MorphGameMode.h"
#include "MorphHUD.h"
#include "MorphPlayerController.h"
#include "MorphTargetActor.h"

#include "Animation/AnimSequence.h"
#include "HAL/PlatformMisc.h"
#include "Styling/CoreStyle.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SCheckBox.h"
#include "Widgets/Input/SEditableTextBox.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Layout/SWidgetSwitcher.h"
#include "Widgets/Layout/SWrapBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SOverlay.h"
#include "Widgets/Text/STextBlock.h"

namespace
{
	FSlateFontInfo Font(int32 Size, const TCHAR* Style = TEXT("Regular"))
	{
		return FCoreStyle::GetDefaultFontStyle(Style, Size);
	}
}

AMorphCharacter* SMorphPanel::Operative() const
{
	const AMorphPlayerController* PC = Controller.Get();
	return PC ? PC->Operative() : nullptr;
}

void SMorphPanel::With(const TFunction<void(AMorphCharacter&)>& Action) const
{
	if (AMorphCharacter* Character = Operative())
	{
		Action(*Character);
	}
}

void SMorphPanel::Halt() const
{
	if (Controller.IsValid() && Controller->Director())
	{
		Controller->Director()->StopDriving();
	}
}

TSharedRef<SWidget> SMorphPanel::Button(const FString& Label, TFunction<void(AMorphCharacter&)> Action, TFunction<bool()> Lit) const
{
	return SNew(SButton)
		.IsFocusable(false)
		.ContentPadding(FMargin(6.f, 2.f))
		.ButtonColorAndOpacity_Lambda([Lit]() { return Lit && Lit() ? FSlateColor(FLinearColor(0.15f, 0.75f, 0.9f)) : FSlateColor(FLinearColor::White); })
		.OnClicked_Lambda([this, Action]()
		{
			With(Action);
			return FReply::Handled();
		})
		[
			SNew(STextBlock).Text(FText::FromString(Label)).Font(Font(9))
		];
}

TSharedRef<SWidget> SMorphPanel::Toggle(const FString& Label, TFunction<bool()> Get, TFunction<void(bool)> Set) const
{
	return SNew(SCheckBox)
		.IsFocusable(false)
		.IsChecked_Lambda([Get]() { return Get() ? ECheckBoxState::Checked : ECheckBoxState::Unchecked; })
		.OnCheckStateChanged_Lambda([Set](ECheckBoxState State) { Set(State == ECheckBoxState::Checked); })
		[
			SNew(STextBlock).Text(FText::FromString(Label)).Font(Font(9))
		];
}

TSharedRef<SWidget> SMorphPanel::Slider(const FString& Label, float Min, float Max, TFunction<float()> Get, TFunction<void(float)> Set) const
{
	const float Range = Max - Min;
	return SNew(SHorizontalBox)
		+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
		[
			SNew(SBox).WidthOverride(112.f)
			[
				SNew(STextBlock).Text(FText::FromString(Label)).Font(Font(9))
			]
		]
		+ SHorizontalBox::Slot().FillWidth(1.f).VAlign(VAlign_Center)
		[
			SNew(SSlider)
			.IsFocusable(false)
			.Value_Lambda([Get, Min, Range]() { return (Get() - Min) / Range; })
			.OnValueChanged_Lambda([Set, Min, Range](float V) { Set(Min + V * Range); })
		]
		+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
		[
			SNew(SBox).WidthOverride(44.f)
			[
				SNew(STextBlock).Text_Lambda([Get]() { return FText::FromString(FString::Printf(TEXT(" %.2f"), Get())); }).Font(Font(9))
			]
		];
}

TSharedRef<SWidget> SMorphPanel::Header(const FString& Label) const
{
	return SNew(SBox).Padding(FMargin(0.f, 8.f, 0.f, 3.f))
		[
			SNew(STextBlock).Text(FText::FromString(Label)).Font(Font(10, TEXT("Bold"))).ColorAndOpacity(FLinearColor(0.35f, 0.9f, 1.f))
		];
}

// shorthand for filling wrap boxes
#define MORPH_ROW(Box) TSharedRef<SWrapBox> Box = SNew(SWrapBox).UseAllottedSize(true).InnerSlotPadding(FVector2D(3.f, 3.f))
#define MORPH_ADD(Box, Widget) Box->AddSlot()[Widget]
#define MORPH_PUT(Widget) Column->AddSlot().AutoHeight()[Widget]

TSharedRef<SWidget> SMorphPanel::ActionsTab()
{
	TSharedRef<SVerticalBox> Column = SNew(SVerticalBox);
	const auto Drive = [this](float Angle)
	{
		return [this, Angle](AMorphCharacter& C)
		{
			AMorphPlayerController* PC = Controller.Get();
			if (PC && PC->Director())
			{
				C.SetFacingYaw(C.GetActorRotation().Yaw);
				PC->Director()->Drive(Angle, PC->TreadmillGait);
			}
		};
	};

	MORPH_PUT(Header(TEXT("Locomotion (direction relative to facing)")));
	{
		MORPH_ROW(Speeds);
		static const TCHAR* Names[3] = { TEXT("walk 150"), TEXT("run 400"), TEXT("sprint 650 (forward)") };
		for (int32 G = 0; G < 3; ++G)
		{
			MORPH_ADD(Speeds, Button(Names[G], [this, G](AMorphCharacter& C)
			{
				if (AMorphPlayerController* PC = Controller.Get())
				{
					PC->TreadmillGait = G;
					C.SetGait(G);
				}
			}, [this, G]() { return Controller.IsValid() && Controller->TreadmillGait == G; }));
		}
		MORPH_PUT(Speeds);
	}
	{
		// compass layout: forward at the top
		static const float Angles[9] = { 45.f, 0.f, -45.f, 90.f, -999.f, -90.f, 135.f, 180.f, -135.f };
		static const TCHAR* Labels[9] = { TEXT("fwd-L"), TEXT("forward"), TEXT("fwd-R"), TEXT("left"), TEXT("STOP"), TEXT("right"), TEXT("back-L"), TEXT("back"), TEXT("back-R") };
		for (int32 Row = 0; Row < 3; ++Row)
		{
			TSharedRef<SHorizontalBox> Line = SNew(SHorizontalBox);
			for (int32 Col = 0; Col < 3; ++Col)
			{
				const int32 i = Row * 3 + Col;
				TSharedRef<SWidget> Cell = i == 4
					? Button(Labels[i], [this](AMorphCharacter&) { if (Controller.IsValid() && Controller->Director()) Controller->Director()->StopDriving(); })
					: Button(Labels[i], Drive(Angles[i]));
				Line->AddSlot().FillWidth(1.f).Padding(1.f)[Cell];
			}
			MORPH_PUT(Line);
		}
	}
	MORPH_PUT(Toggle(TEXT("Lock facing (strafe with WASD)"), [this]() { return Controller.IsValid() && Controller->bLockFacing; },
		[this](bool b) { if (Controller.IsValid()) Controller->bLockFacing = b; }));
	{
		MORPH_ROW(Box);
		MORPH_ADD(Box, Button(TEXT("relaxed idle"), [](AMorphCharacter& C) { C.SetIdle(EMorphIdle::Relaxed); }));
		MORPH_ADD(Box, Button(TEXT("combat idle"), [](AMorphCharacter& C) { C.SetIdle(EMorphIdle::Combat); }));
		MORPH_ADD(Box, Button(TEXT("wounded"), [](AMorphCharacter& C) { C.SetIdle(EMorphIdle::Wounded); }));
		MORPH_ADD(Box, Button(TEXT("start clip"), [](AMorphCharacter& C) { C.RequestTransition(TEXT("start_f")); }));
		MORPH_ADD(Box, Button(TEXT("stop clip"), [](AMorphCharacter& C) { C.RequestTransition(TEXT("stop_f")); }));
		MORPH_ADD(Box, Button(TEXT("turn L90"), [](AMorphCharacter& C) { C.SetFacingYaw(C.GetActorRotation().Yaw - 90.f); }));
		MORPH_ADD(Box, Button(TEXT("turn R90"), [](AMorphCharacter& C) { C.SetFacingYaw(C.GetActorRotation().Yaw + 90.f); }));
		MORPH_ADD(Box, Button(TEXT("pivot L180"), [](AMorphCharacter& C) { C.RequestTransition(TEXT("pivot_l180")); C.SetFacingYaw(C.GetActorRotation().Yaw - 180.f); }));
		MORPH_ADD(Box, Button(TEXT("pivot R180"), [](AMorphCharacter& C) { C.RequestTransition(TEXT("pivot_r180")); C.SetFacingYaw(C.GetActorRotation().Yaw + 180.f); }));
		MORPH_PUT(Box);
	}
	MORPH_PUT(Header(TEXT("Mobility")));
	{
		MORPH_ROW(Box);
		MORPH_ADD(Box, Button(TEXT("jump [Space]"), [](AMorphCharacter& C) { C.RequestJump(); }));
		MORPH_ADD(Box, Button(TEXT("drop 5 m (fall, heavy land)"), [](AMorphCharacter& C) { C.Drop(520.f); }));
		MORPH_ADD(Box, Button(TEXT("dash F"), [](AMorphCharacter& C) { C.RequestDash(0); }));
		MORPH_ADD(Box, Button(TEXT("dash B"), [](AMorphCharacter& C) { C.RequestDash(1); }));
		MORPH_ADD(Box, Button(TEXT("dash L"), [](AMorphCharacter& C) { C.RequestDash(2); }));
		MORPH_ADD(Box, Button(TEXT("dash R"), [](AMorphCharacter& C) { C.RequestDash(3); }));
		MORPH_ADD(Box, Button(TEXT("blink [E]"), [](AMorphCharacter& C) { C.RequestBlink(); }));
		MORPH_PUT(Box);
	}
	MORPH_PUT(Header(TEXT("Attack / cast / channel / charge")));
	{
		MORPH_ROW(Box);
		MORPH_ADD(Box, Button(TEXT("melee [1]"), [](AMorphCharacter& C) { C.RequestMelee(); }));
		MORPH_ADD(Box, Button(TEXT("shot [2]"), [](AMorphCharacter& C) { C.RequestRanged(false); }));
		MORPH_ADD(Box, Button(TEXT("burst [3]"), [](AMorphCharacter& C) { C.RequestRanged(true); }));
		MORPH_ADD(Box, Button(TEXT("reload [R]"), [](AMorphCharacter& C) { C.RequestReload(); }));
		MORPH_ADD(Box, Button(TEXT("cast forward [4]"), [](AMorphCharacter& C) { C.RequestCast(0); }));
		MORPH_ADD(Box, Button(TEXT("cast ground [5]"), [this](AMorphCharacter& C) { Halt(); C.RequestCast(1); }));
		MORPH_ADD(Box, Button(TEXT("cast self [6]"), [this](AMorphCharacter& C) { Halt(); C.RequestCast(2); }));
		MORPH_ADD(Box, Button(TEXT("channel start / finish [F]"), [this](AMorphCharacter& C) { Halt(); C.RequestChannel(); },
			[this]() { return Operative() && Operative()->IsChannelling(); }));
		MORPH_ADD(Box, Button(TEXT("charge start / release [C]"), [](AMorphCharacter& C) { C.RequestCharge(); },
			[this]() { return Operative() && Operative()->GetAction() == EMorphAction::Charge; }));
		MORPH_ADD(Box, Button(TEXT("INTERRUPT / cancel [X]"), [](AMorphCharacter& C) { C.InterruptChannelOrCharge(); }));
		MORPH_ADD(Box, Button(TEXT("deploy beacon [G]"), [this](AMorphCharacter& C) { Halt(); C.RequestDeploy(); }));
		MORPH_ADD(Box, Button(TEXT("uplink / cancel [V]"), [this](AMorphCharacter& C) { Halt(); C.RequestUplink(); }));
		MORPH_PUT(Box);
	}
	MORPH_PUT(Header(TEXT("Social / speech")));
	{
		MORPH_ROW(Box);
		MORPH_ADD(Box, Button(TEXT("greet [7]"), [this](AMorphCharacter& C) { Halt(); C.RequestSocial(TEXT("greet")); }));
		MORPH_ADD(Box, Button(TEXT("victory [8]"), [this](AMorphCharacter& C) { Halt(); C.RequestSocial(TEXT("victory")); }));
		MORPH_ADD(Box, Button(TEXT("defeat [9]"), [this](AMorphCharacter& C) { Halt(); C.RequestSocial(TEXT("defeat")); }));
		MORPH_ADD(Box, Button(TEXT("PLAY SPEECH SAMPLE [0]"), [this](AMorphCharacter& C)
		{
			Halt();
			C.RequestDialogue();
			if (Controller.IsValid()) Controller->SelectCamera(EMorphCamera::Face);
		}));
		MORPH_PUT(Box);
	}
	MORPH_PUT(Header(TEXT("Showroom")));
	{
		MORPH_ROW(Box);
		static const TCHAR* Places[4] = { TEXT("motion viewer pad"), TEXT("prop station"), TEXT("20 deg ramp"), TEXT("20 cm steps") };
		for (int32 i = 0; i < 4; ++i)
		{
			MORPH_ADD(Box, Button(Places[i], [this, i](AMorphCharacter&) { if (Controller.IsValid()) Controller->GoTo(i); }));
		}
		MORPH_ADD(Box, Button(TEXT("RESET character [Enter]"), [this](AMorphCharacter& C) { Halt(); C.ResetCharacter(); }));
		MORPH_ADD(Box, Button(TEXT("reset room"), [this](AMorphCharacter&) { if (Controller.IsValid() && Controller->Room()) Controller->Room()->ResetRoom(); }));
		MORPH_PUT(Box);
	}
	return Column;
}

TSharedRef<SWidget> SMorphPanel::StatusTab()
{
	TSharedRef<SVerticalBox> Column = SNew(SVerticalBox);
	MORPH_PUT(Header(TEXT("Directional hit (additive)")));
	{
		MORPH_ROW(Box);
		MORPH_ADD(Box, Button(TEXT("front [I]"), [](AMorphCharacter& C) { C.RequestHit(TEXT("f")); }));
		MORPH_ADD(Box, Button(TEXT("back [K]"), [](AMorphCharacter& C) { C.RequestHit(TEXT("b")); }));
		MORPH_ADD(Box, Button(TEXT("left [J]"), [](AMorphCharacter& C) { C.RequestHit(TEXT("l")); }));
		MORPH_ADD(Box, Button(TEXT("right [L]"), [](AMorphCharacter& C) { C.RequestHit(TEXT("r")); }));
		MORPH_PUT(Box);
	}
	MORPH_PUT(Header(TEXT("Disables (priority: death > respawn > knock-up > knockdown > knockback > sleep > stun)")));
	{
		MORPH_ROW(Box);
		MORPH_ADD(Box, Button(TEXT("stun [U]"), [](AMorphCharacter& C) { C.RequestStun(); }));
		MORPH_ADD(Box, Button(TEXT("sleep [O]"), [](AMorphCharacter& C) { C.RequestSleep(); }));
		MORPH_ADD(Box, Button(TEXT("knockback [;]"), [](AMorphCharacter& C) { C.RequestKnockback(); }));
		MORPH_ADD(Box, Button(TEXT("knock-up [']"), [](AMorphCharacter& C) { C.RequestKnockup(); }));
		MORPH_ADD(Box, Button(TEXT("knockdown, hit from front [P]"), [](AMorphCharacter& C) { C.RequestKnockdown(true); }));
		MORPH_ADD(Box, Button(TEXT("knockdown, hit from behind"), [](AMorphCharacter& C) { C.RequestKnockdown(false); }));
		MORPH_PUT(Box);
	}
	MORPH_PUT(Header(TEXT("Death / respawn")));
	{
		MORPH_ROW(Box);
		MORPH_ADD(Box, Button(TEXT("death, hit from front [Z]"), [](AMorphCharacter& C) { C.RequestDeath(true); }));
		MORPH_ADD(Box, Button(TEXT("death, hit from behind"), [](AMorphCharacter& C) { C.RequestDeath(false); }));
		MORPH_ADD(Box, Button(TEXT("respawn [T]"), [](AMorphCharacter& C) { C.RequestRespawn(); }));
		MORPH_ADD(Box, Button(TEXT("reset character"), [this](AMorphCharacter& C) { Halt(); C.ResetCharacter(); }));
		MORPH_PUT(Box);
	}
	MORPH_PUT(Header(TEXT("Restrictions")));
	const auto Flag = [this](const TCHAR* Label, bool AMorphCharacter::* Member)
	{
		return Toggle(Label, [this, Member]() { return Operative() && Operative()->*Member; },
			[this, Member](bool b)
			{
				if (AMorphCharacter* C = Operative())
				{
					// fear, charm and taunt react to the middle aim target
					if (Controller.IsValid() && Controller->Room() && Controller->Room()->GetTargets().IsValidIndex(1))
					{
						C->ControlSource = Controller->Room()->GetTargets()[1]->GetActorLocation();
					}
					C->*Member = b;
					if (!b)
					{
						C->SetMoveInput(FVector::ZeroVector);
					}
				}
			});
	};
	MORPH_PUT(Flag(TEXT("rooted [B]  (no travel, upper body allowed)"), &AMorphCharacter::bRooted));
	MORPH_PUT(Flag(TEXT("silenced [ [ ]  (no casts / channel / charge / uplink)"), &AMorphCharacter::bSilenced));
	MORPH_PUT(Flag(TEXT("disarmed [ ] ]  (no melee / ranged / reload)"), &AMorphCharacter::bDisarmed));
	MORPH_PUT(Flag(TEXT("stasis [ / ]  (holds the current pose)"), &AMorphCharacter::bStasis));
	MORPH_PUT(Flag(TEXT("feared  (runs from the middle target)"), &AMorphCharacter::bFeared));
	MORPH_PUT(Flag(TEXT("charmed  (walks to the middle target)"), &AMorphCharacter::bCharmed));
	MORPH_PUT(Flag(TEXT("taunted  (runs to it and attacks)"), &AMorphCharacter::bTaunted));
	return Column;
}

TSharedRef<SWidget> SMorphPanel::FaceTab()
{
	TSharedRef<SVerticalBox> Column = SNew(SVerticalBox);
	const auto Weight = [this](FName Name)
	{
		return [this, Name]()
		{
			const AMorphCharacter* C = Operative();
			const float* Found = C ? C->FaceOverrides.Find(Name) : nullptr;
			return Found ? *Found : 0.f;
		};
	};
	const auto SetWeight = [this](FName Name)
	{
		return [this, Name](float V)
		{
			if (AMorphCharacter* C = Operative())
			{
				if (V <= 0.001f)
				{
					C->FaceOverrides.Remove(Name);
				}
				else
				{
					C->FaceOverrides.Add(Name, V);
				}
			}
		};
	};
	{
		MORPH_ROW(Box);
		MORPH_ADD(Box, Button(TEXT("face close-up [F5]"), [this](AMorphCharacter&) { if (Controller.IsValid()) Controller->SelectCamera(EMorphCamera::Face); }));
		MORPH_ADD(Box, Button(TEXT("head and hands"), [this](AMorphCharacter&) { if (Controller.IsValid()) Controller->SelectCamera(EMorphCamera::Bust); }));
		MORPH_ADD(Box, Button(TEXT("PLAY SPEECH SAMPLE [0]"), [this](AMorphCharacter& C)
		{
			Halt();
			C.FaceOverrides.Reset();
			C.RequestDialogue();
			if (Controller.IsValid()) Controller->SelectCamera(EMorphCamera::Face);
		}));
		MORPH_ADD(Box, Button(TEXT("clear face"), [](AMorphCharacter& C) { C.FaceOverrides.Reset(); C.EyeYawL = C.EyeYawR = C.EyePitchL = C.EyePitchR = 0.f; }));
		MORPH_PUT(Box);
	}
	const AMorphCharacter* Character = Operative();
	const UMorphClipLibrary* Library = Character ? Character->GetLibrary() : nullptr;
	const auto Presets = [this](const TArray<FName>& Names, int32 Prefix)
	{
		MORPH_ROW(Box);
		for (const FName& Name : Names)
		{
			MORPH_ADD(Box, Button(Name.ToString().RightChop(Prefix), [Name](AMorphCharacter& C)
			{
				const bool bOn = C.FaceOverrides.Contains(Name);
				C.FaceOverrides.Reset();
				if (!bOn)
				{
					C.FaceOverrides.Add(Name, 1.f);
				}
			}, [this, Name]() { return Operative() && Operative()->FaceOverrides.Contains(Name); }));
		}
		return Box;
	};
	// the library may not be loaded yet while the widget is built: names are fixed by the export
	const TArray<FName> Expressions = { TEXT("exp_neutral"), TEXT("exp_joy"), TEXT("exp_anger"), TEXT("exp_concern"), TEXT("exp_surprise"), TEXT("exp_pain"), TEXT("exp_focus") };
	const TArray<FName> Visemes = { TEXT("vis_sil"), TEXT("vis_PP"), TEXT("vis_FF"), TEXT("vis_TH"), TEXT("vis_DD"), TEXT("vis_kk"), TEXT("vis_CH"),
		TEXT("vis_SS"), TEXT("vis_RR"), TEXT("vis_AA"), TEXT("vis_E"), TEXT("vis_IH"), TEXT("vis_OH"), TEXT("vis_OU") };
	MORPH_PUT(Header(TEXT("Expression presets")));
	MORPH_PUT(Presets(Expressions, 4));
	MORPH_PUT(Header(TEXT("Visemes")));
	MORPH_PUT(Presets(Visemes, 4));
	MORPH_PUT(Header(TEXT("Eyes (independent) and jaw")));
	const auto Eye = [this](const TCHAR* Label, float AMorphCharacter::* Member, float Range)
	{
		return Slider(Label, -Range, Range, [this, Member]() { return Operative() ? Operative()->*Member : 0.f; },
			[this, Member](float V) { if (AMorphCharacter* C = Operative()) C->*Member = FMath::Abs(V) < 1.5f ? 0.f : V; });
	};
	MORPH_PUT(Eye(TEXT("left eye yaw"), &AMorphCharacter::EyeYawL, 28.f));
	MORPH_PUT(Eye(TEXT("left eye pitch"), &AMorphCharacter::EyePitchL, 20.f));
	MORPH_PUT(Eye(TEXT("right eye yaw"), &AMorphCharacter::EyeYawR, 28.f));
	MORPH_PUT(Eye(TEXT("right eye pitch"), &AMorphCharacter::EyePitchR, 20.f));
	MORPH_PUT(Slider(TEXT("jaw open"), 0.f, 1.f, Weight(TEXT("jawOpen")), SetWeight(TEXT("jawOpen"))));
	MORPH_PUT(Header(TEXT("Individual shapes (L and R separately)")));
	const TArray<FName> Fallback = { TEXT("blink_L"), TEXT("blink_R"), TEXT("squint_L"), TEXT("squint_R"), TEXT("wide_L"), TEXT("wide_R"),
		TEXT("lidUp_L"), TEXT("lidUp_R"), TEXT("lidDown_L"), TEXT("lidDown_R"), TEXT("browInnerUp"), TEXT("browDown_L"), TEXT("browDown_R"),
		TEXT("browOuterUp_L"), TEXT("browOuterUp_R"), TEXT("cheekPuff"), TEXT("cheekRaise_L"), TEXT("cheekRaise_R"), TEXT("noseSneer_L"),
		TEXT("noseSneer_R"), TEXT("mouthClose"), TEXT("mouthSmile_L"), TEXT("mouthSmile_R"), TEXT("mouthFrown_L"), TEXT("mouthFrown_R"),
		TEXT("mouthWide"), TEXT("mouthPucker"), TEXT("mouthFunnel"), TEXT("mouthUpperUp"), TEXT("mouthLowerDown"), TEXT("lipBite"),
		TEXT("mouthPress"), TEXT("mouthLeft"), TEXT("mouthRight"), TEXT("tongueUp"), TEXT("tongueOut") };
	const TArray<FName>& Morphs = Library && Library->Morphs.Num() ? Library->Morphs : Fallback;
	for (const FName& Name : Morphs)
	{
		MORPH_PUT(Slider(Name.ToString(), 0.f, 1.f, Weight(Name), SetWeight(Name)));
	}
	return Column;
}

TSharedRef<SWidget> SMorphPanel::ViewTab()
{
	TSharedRef<SVerticalBox> Column = SNew(SVerticalBox);
	MORPH_PUT(Header(TEXT("Camera (middle drag / arrows orbit, wheel zooms)")));
	{
		MORPH_ROW(Box);
		static const TCHAR* Names[8] = { TEXT("orbit [F1]"), TEXT("front [F2]"), TEXT("side [F3]"), TEXT("top-down [F4]"), TEXT("face [F5]"), TEXT("hands [F6]"), TEXT("bust"), TEXT("line-up") };
		for (int32 i = 0; i < 8; ++i)
		{
			const EMorphCamera Camera = static_cast<EMorphCamera>(i);
			MORPH_ADD(Box, Button(Names[i], [this, Camera](AMorphCharacter&) { if (Controller.IsValid()) Controller->SelectCamera(Camera); },
				[this, Camera]() { return Controller.IsValid() && Controller->GetCameraMode() == Camera; }));
		}
		MORPH_PUT(Box);
	}
	MORPH_PUT(Header(TEXT("Team accent and outline")));
	{
		MORPH_ROW(Box);
		MORPH_ADD(Box, Button(TEXT("team A  cyan / triangle"), [](AMorphCharacter& C) { C.SetTeam(0); }, [this]() { return Operative() && Operative()->GetTeam() == 0; }));
		MORPH_ADD(Box, Button(TEXT("team B  amber / rings"), [](AMorphCharacter& C) { C.SetTeam(1); }, [this]() { return Operative() && Operative()->GetTeam() == 1; }));
		MORPH_ADD(Box, Button(TEXT("outline [N] (solid A, dashed B)"), [](AMorphCharacter& C) { C.SetOutline(!C.GetOutline()); }, [this]() { return Operative() && Operative()->GetOutline(); }));
		MORPH_PUT(Box);
	}
	MORPH_PUT(Header(TEXT("Mesh / material view")));
	{
		MORPH_ROW(Box);
		static const TCHAR* Names[4] = { TEXT("textured"), TEXT("clay"), TEXT("normals"), TEXT("wireframe") };
		for (int32 i = 0; i < 4; ++i)
		{
			const EMorphViewMode Mode = static_cast<EMorphViewMode>(i);
			MORPH_ADD(Box, Button(Names[i], [Mode](AMorphCharacter& C) { C.SetViewMode(Mode); }, [this, Mode]() { return Operative() && Operative()->GetViewMode() == Mode; }));
		}
		MORPH_PUT(Box);
	}
	{
		MORPH_ROW(Box);
		static const TCHAR* Names[4] = { TEXT("LOD auto"), TEXT("LOD0"), TEXT("LOD1"), TEXT("LOD2") };
		for (int32 i = 0; i < 4; ++i)
		{
			MORPH_ADD(Box, Button(Names[i], [i](AMorphCharacter& C) { C.SetForcedLOD(i - 1); }, [this, i]() { return Operative() && Operative()->GetForcedLOD() == i - 1; }));
		}
		MORPH_PUT(Box);
	}
	MORPH_PUT(Slider(TEXT("action rate"), 0.5f, 1.5f, [this]() { return Operative() ? Operative()->GetActionRate() : 1.f; },
		[this](float V) { if (AMorphCharacter* C = Operative()) C->SetActionRate(FMath::RoundToFloat(V * 20.f) / 20.f); }));
	MORPH_PUT(Header(TEXT("Overlays and systems")));
	MORPH_PUT(Toggle(TEXT("skeleton and sockets [F7]"), [this]() { return Controller.IsValid() && Controller->GetSkeletonOverlay(); },
		[this](bool b) { if (Controller.IsValid()) Controller->SetSkeletonOverlay(b); }));
	MORPH_PUT(Toggle(TEXT("state / clip / event overlay"), [this]() { const AMorphHUD* H = Controller.IsValid() ? Controller->GetHUD<AMorphHUD>() : nullptr; return H && H->bShowInfo; },
		[this](bool b) { if (AMorphHUD* H = Controller.IsValid() ? Controller->GetHUD<AMorphHUD>() : nullptr) { H->bShowInfo = b; H->bShowLog = b; } }));
	MORPH_PUT(Toggle(TEXT("ponytail simulation"), [this]() { return Operative() && Operative()->bPonytail; }, [this](bool b) { if (AMorphCharacter* C = Operative()) C->bPonytail = b; }));
	MORPH_PUT(Toggle(TEXT("foot IK on slopes and steps"), [this]() { return Operative() && Operative()->bFootIK; }, [this](bool b) { if (AMorphCharacter* C = Operative()) C->bFootIK = b; }));
	MORPH_PUT(Toggle(TEXT("head and eyes follow the cursor"), [this]() { return Controller.IsValid() && Controller->bLookAtCursor; },
		[this](bool b) { if (Controller.IsValid()) Controller->bLookAtCursor = b; }));
	MORPH_PUT(Header(TEXT("Aim offset  (yaw +right, pitch +up)")));
	MORPH_PUT(Toggle(TEXT("hold aim from sliders"), [this]() { return Controller.IsValid() && Controller->bPanelAim; },
		[this](bool b) { if (Controller.IsValid()) Controller->bPanelAim = b; }));
	MORPH_PUT(Slider(TEXT("aim yaw"), -60.f, 60.f, [this]() { return Controller.IsValid() ? Controller->PanelAimYaw : 0.f; },
		[this](float V) { if (Controller.IsValid()) { Controller->PanelAimYaw = V; Controller->bPanelAim = true; } }));
	MORPH_PUT(Slider(TEXT("aim pitch"), -35.f, 35.f, [this]() { return Controller.IsValid() ? Controller->PanelAimPitch : 0.f; },
		[this](float V) { if (Controller.IsValid()) { Controller->PanelAimPitch = V; Controller->bPanelAim = true; } }));
	MORPH_PUT(Header(TEXT("Instances and demonstrations")));
	{
		MORPH_ROW(Box);
		MORPH_ADD(Box, Button(TEXT("1 instance"), [this](AMorphCharacter&) { if (Controller.IsValid() && Controller->Room()) Controller->Room()->SetInstanceCount(1); }));
		MORPH_ADD(Box, Button(TEXT("10 instances [F10]"), [this](AMorphCharacter&)
		{
			if (Controller.IsValid() && Controller->Room())
			{
				Controller->Room()->SetInstanceCount(10);
				Controller->SelectCamera(EMorphCamera::Lineup);
			}
		}));
		const auto Script = [this](TFunction<void(AMorphDirector&)> Run)
		{
			return [this, Run](AMorphCharacter&)
			{
				if (Controller.IsValid() && Controller->Director())
				{
					Run(*Controller->Director());
				}
			};
		};
		MORPH_ADD(Box, Button(TEXT("RUN SHOWCASE [F8]"), Script([](AMorphDirector& D) { D.StartShowcase(); })));
		MORPH_ADD(Box, Button(TEXT("stop script [Esc]"), Script([](AMorphDirector& D) { D.Stop(); })));
		MORPH_ADD(Box, Button(TEXT("self test"), Script([](AMorphDirector& D) { D.StartSelfTest(); })));
		MORPH_ADD(Box, Button(TEXT("performance sample (100 s)"), Script([](AMorphDirector& D) { D.StartPerf(); })));
		MORPH_ADD(Box, Button(TEXT("quit"), [](AMorphCharacter&) { FPlatformMisc::RequestExit(false); }));
		MORPH_PUT(Box);
	}
	return Column;
}

void SMorphPanel::RebuildBrowser()
{
	if (!BrowserList.IsValid())
	{
		return;
	}
	BrowserList->ClearChildren();
	const AMorphCharacter* Character = Operative();
	const UMorphClipLibrary* Library = Character ? Character->GetLibrary() : nullptr;
	if (!Library)
	{
		BrowserList->AddSlot().AutoHeight()[SNew(STextBlock).Text(FText::FromString(TEXT("(loading)"))).Font(Font(9))];
		return;
	}
	bBrowserFilled = true;
	TArray<FString> Words;
	Filter.ParseIntoArrayWS(Words);
	int32 Shown = 0;
	for (const FMorphClip& Clip : Library->Clips)
	{
		const FName Id = Clip.Id;
		const FString Info = FString::Printf(TEXT("%s    %s  %.2fs  %s%s"), *Id.ToString(), *Clip.Form.ToString(), Clip.Duration,
			*Clip.Layer.ToString(), Clip.bRootMotion ? TEXT("  root motion") : TEXT(""));
		bool bMatch = true;
		for (const FString& Word : Words)
		{
			bMatch &= Info.Contains(Word);
		}
		if (!bMatch)
		{
			continue;
		}
		++Shown;
		BrowserList->AddSlot().AutoHeight().Padding(0.f, 1.f)
		[
			Button(Info, [this, Id](AMorphCharacter& C)
			{
				Selected = Id;
				C.PreviewClip(Id);
			}, [this, Id]() { return Selected == Id; })
		];
	}
	BrowserList->AddSlot().AutoHeight()
	[
		SNew(STextBlock).Text(FText::FromString(FString::Printf(TEXT("%d of %d entries"), Shown, Library->Clips.Num()))).Font(Font(9))
	];
}

TSharedRef<SWidget> SMorphPanel::BrowserTab()
{
	TSharedRef<SVerticalBox> Column = SNew(SVerticalBox);
	MORPH_PUT(Header(TEXT("Animation browser: all named clips and poses")));
	TSharedRef<SEditableTextBox> Search = SNew(SEditableTextBox)
		.HintText(FText::FromString(TEXT("search: name, loop, pose, upper_body ...")))
		.OnTextChanged_Lambda([this](const FText& Text) { Filter = Text.ToString(); RebuildBrowser(); });
	SearchBox = Search;
	MORPH_PUT(Search);
	{
		MORPH_ROW(Box);
		MORPH_ADD(Box, Button(TEXT("replay"), [this](AMorphCharacter& C) { if (!Selected.IsNone()) C.PreviewClip(Selected); }));
		MORPH_ADD(Box, Button(TEXT("stop preview"), [](AMorphCharacter& C) { C.StopPreview(); }));
		MORPH_ADD(Box, Button(TEXT("previous"), [this](AMorphCharacter& C) { StepBrowser(C, -1); }));
		MORPH_ADD(Box, Button(TEXT("next"), [this](AMorphCharacter& C) { StepBrowser(C, 1); }));
		MORPH_PUT(Box);
	}
	BrowserList = SNew(SVerticalBox);
	MORPH_PUT(BrowserList.ToSharedRef());
	RebuildBrowser();
	return Column;
}

void SMorphPanel::StepBrowser(AMorphCharacter& Character, int32 Delta)
{
	const UMorphClipLibrary* Library = Character.GetLibrary();
	if (!Library || Library->Clips.Num() == 0)
	{
		return;
	}
	int32 Index = Library->Clips.IndexOfByPredicate([this](const FMorphClip& Clip) { return Clip.Id == Selected; });
	Index = (FMath::Max(0, Index) + Delta + Library->Clips.Num()) % Library->Clips.Num();
	Selected = Library->Clips[Index].Id;
	Character.PreviewClip(Selected);
}

TSharedRef<SWidget> SMorphPanel::HelpTab()
{
	TSharedRef<SVerticalBox> Column = SNew(SVerticalBox);
	MORPH_PUT(Header(TEXT("Controls (press H for the large overlay)")));
	MORPH_PUT(SNew(STextBlock).Text(FText::FromString(AMorphHUD::HelpText)).Font(Font(9)).AutoWrapText(true));
	return Column;
}

TSharedPtr<SWidget> SMorphPanel::FindControl(const FString& Label) const
{
	if (Tab == 4 && SearchBox.IsValid() && Label.StartsWith(TEXT("search:")))
	{
		return SearchBox;
	}
	TArray<TSharedRef<SWidget>> Open;
	if (TabBar.IsValid())
	{
		Open.Add(TabBar.ToSharedRef());
	}
	if (Pages[Tab].IsValid())
	{
		Open.Add(Pages[Tab].ToSharedRef());
	}
	while (Open.Num())
	{
		const TSharedRef<SWidget> Widget = Open.Pop();
		if (Widget->GetTypeAsString() == TEXT("STextBlock"))
		{
			const FString Text = StaticCastSharedRef<STextBlock>(Widget)->GetText().ToString();
			// browser rows are "name    form ...": match those by name
			if (Text.Equals(Label, ESearchCase::CaseSensitive) || Text.StartsWith(Label + TEXT("    "), ESearchCase::CaseSensitive))
			{
				return Widget;
			}
		}
		FChildren* Children = Widget->GetChildren();
		for (int32 i = 0; i < Children->Num(); ++i)
		{
			Open.Add(Children->GetChildAt(i));
		}
	}
	return nullptr;
}

void SMorphPanel::Tick(const FGeometry& Geometry, const double CurrentTime, const float DeltaTime)
{
	SCompoundWidget::Tick(Geometry, CurrentTime, DeltaTime);
	// the clip library is loaded after the widget is built
	if (Tab == 4 && !bBrowserFilled)
	{
		RebuildBrowser();
	}
}

void SMorphPanel::Construct(const FArguments& Args)
{
	Controller = Args._Controller;
	SetVisibility(EVisibility::SelfHitTestInvisible);
	const auto Page = [](TSharedRef<SWidget> Content)
	{
		return SNew(SScrollBox) + SScrollBox::Slot()[Content];
	};
	TSharedRef<SWrapBox> Tabs = SNew(SWrapBox).UseAllottedSize(true).InnerSlotPadding(FVector2D(3.f, 3.f));
	static const TCHAR* Names[6] = { TEXT("Actions"), TEXT("Status"), TEXT("Face"), TEXT("View"), TEXT("Browser"), TEXT("Help") };
	for (int32 i = 0; i < 6; ++i)
	{
		Tabs->AddSlot()
		[
			SNew(SButton).IsFocusable(false)
			.ButtonColorAndOpacity_Lambda([this, i]() { return Tab == i ? FSlateColor(FLinearColor(0.15f, 0.75f, 0.9f)) : FSlateColor(FLinearColor::White); })
			.OnClicked_Lambda([this, i]()
			{
				Tab = i;
				if (i == 4)
				{
					RebuildBrowser();
				}
				return FReply::Handled();
			})
			[
				SNew(STextBlock).Text(FText::FromString(Names[i])).Font(Font(10, TEXT("Bold")))
			]
		];
	}
	TabBar = Tabs;
	Pages[0] = Page(ActionsTab());
	Pages[1] = Page(StatusTab());
	Pages[2] = Page(FaceTab());
	Pages[3] = Page(ViewTab());
	Pages[4] = Page(BrowserTab());
	Pages[5] = Page(HelpTab());
	ChildSlot
	[
		SNew(SOverlay)
		+ SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Fill).Padding(8.f)
		[
			SNew(SBox).WidthOverride(372.f)
			[
				SNew(SBorder)
				.BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
				.BorderBackgroundColor(FLinearColor(0.012f, 0.014f, 0.022f, 0.9f))
				.Padding(8.f)
				[
					SNew(SVerticalBox)
					+ SVerticalBox::Slot().AutoHeight()[Tabs]
					+ SVerticalBox::Slot().FillHeight(1.f).Padding(0.f, 4.f, 0.f, 0.f)
					[
						SNew(SWidgetSwitcher)
						.WidgetIndex_Lambda([this]() { return Tab; })
						+ SWidgetSwitcher::Slot()[Pages[0].ToSharedRef()]
						+ SWidgetSwitcher::Slot()[Pages[1].ToSharedRef()]
						+ SWidgetSwitcher::Slot()[Pages[2].ToSharedRef()]
						+ SWidgetSwitcher::Slot()[Pages[3].ToSharedRef()]
						+ SWidgetSwitcher::Slot()[Pages[4].ToSharedRef()]
						+ SWidgetSwitcher::Slot()[Pages[5].ToSharedRef()]
					]
				]
			]
		]
	];
}
