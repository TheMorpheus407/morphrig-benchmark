// Slate control panel implementation.
#include "MorphRigControlPanel.h"

#include "MorphRigAnimInstance.h"
#include "MorphRigManifest.h"
#include "OperativeCharacter.h"
#include "Styling/AppStyle.h"
#include "Widgets/Input/SEditableTextBox.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Input/SSlider.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SGridPanel.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Widgets/Layout/SSeparator.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Text/STextBlock.h"
#include "Widgets/Views/SListView.h"
#include "Widgets/Views/STableRow.h"

#define LOCTEXT_NAMESPACE "MorphRigControlPanel"

AOperativeCharacter* SMorphRigControlPanel::GetOperative() const
{
	return Operative;
}

void SMorphRigControlPanel::Construct(const FArguments& InArgs)
{
	Operative = InArgs._Operative;

	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	for (const FMorphRigClipMeta& Clip : Manifest->Clips)
	{
		AllClips.Add(MakeShared<FString>(Clip.Id));
	}
	FilteredClips = AllClips;

	for (const FMorphRigFaceChannel& Channel : Manifest->FaceChannels)
	{
		FaceChannelNames.Add(Channel.Name);
	}

	ChildSlot
	[
		SNew(SBorder)
		.BorderImage(FAppStyle::GetBrush("ToolPanel.GroupBorder"))
		.Padding(8.f)
		[
			SNew(SBox)
			.WidthOverride(340.f)
			[
				SNew(SScrollBox)
				+ SScrollBox::Slot()
				[
					SNew(STextBlock)
					.Text(LOCTEXT("Title", "MORPHRIG CONTROL PANEL"))
					.Font(FAppStyle::GetFontStyle("HeadingExtraSmall"))
				]
				+ SScrollBox::Slot()
				[
					SNew(SSeparator)
				]
				+ SScrollBox::Slot()
				[
					SNew(STextBlock).Text(LOCTEXT("Search", "Animation browser (type to filter, click to play)"))
				]
				+ SScrollBox::Slot()
				[
					SAssignNew(SearchBox, SEditableTextBox)
					.HintText(LOCTEXT("SearchHint", "e.g. walk or melee"))
					.OnTextChanged_Lambda([this](const FText& Text) { OnSearchTextChanged(Text); })
				]
				+ SScrollBox::Slot()
				[
					SAssignNew(ClipListView, SListView<TSharedPtr<FString>>)
					.ListItemsSource(&FilteredClips)
					.SelectionMode(ESelectionMode::Single)
					.OnGenerateRow(this, &SMorphRigControlPanel::MakeClipRow)
					.OnSelectionChanged(this, &SMorphRigControlPanel::OnClipSelected)
				]
				+ SScrollBox::Slot()
				[
					SNew(SSeparator)
				]
				+ SScrollBox::Slot()
				[
					SNew(STextBlock).Text(LOCTEXT("Options", "DISPLAY / TEAM / LOD"))
				]
				+ SScrollBox::Slot()
				[
					SNew(SGridPanel)
					+ SGridPanel::Slot(0, 0)
					[
						SNew(SButton)
						.Text(LOCTEXT("TeamA", "Team A"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->SetTeam(EOperativeTeam::TeamA); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(1, 0)
					[
						SNew(SButton)
						.Text(LOCTEXT("TeamB", "Team B"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->SetTeam(EOperativeTeam::TeamB); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(0, 1)
					[
						SNew(SButton)
						.Text(LOCTEXT("Outline", "Outline"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->ToggleOutline(); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(1, 1)
					[
						SNew(SButton)
						.Text(LOCTEXT("Reset", "Reset"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->ResetOperative(); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(0, 2)
					[
						SNew(SButton)
						.Text(LOCTEXT("LodAuto", "LOD auto"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->SetForcedLOD(0); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(1, 2)
					[
						SNew(SButton)
						.Text(LOCTEXT("Lod1", "LOD 1"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->SetForcedLOD(1); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(0, 3)
					[
						SNew(SButton)
						.Text(LOCTEXT("Lod2", "LOD 2"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->SetForcedLOD(2); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(1, 3)
					[
						SNew(SButton)
						.Text(LOCTEXT("Lod3", "LOD 3"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->SetForcedLOD(3); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(0, 4)
					[
						SNew(SButton)
						.Text(LOCTEXT("One", "1 operative"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->SetInstanceCount(1); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(1, 4)
					[
						SNew(SButton)
						.Text(LOCTEXT("Ten", "10 operatives"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->SetInstanceCount(10); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(0, 5)
					[
						SNew(SButton)
						.Text(LOCTEXT("ViewThird", "3rd person"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->SetViewMode(EOperativeViewMode::ThirdPerson); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(1, 5)
					[
						SNew(SButton)
						.Text(LOCTEXT("ViewFront", "front"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->SetViewMode(EOperativeViewMode::FrontFullBody); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(0, 6)
					[
						SNew(SButton)
						.Text(LOCTEXT("ViewSide", "side"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->SetViewMode(EOperativeViewMode::SideFullBody); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(1, 6)
					[
						SNew(SButton)
						.Text(LOCTEXT("ViewTop", "top down"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->SetViewMode(EOperativeViewMode::TopDown); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(0, 7)
					[
						SNew(SButton)
						.Text(LOCTEXT("ViewFace", "face close up"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->SetViewMode(EOperativeViewMode::FaceCloseUp); } return FReply::Handled(); })
					]
					+ SGridPanel::Slot(1, 7)
					[
						SNew(SButton)
						.Text(LOCTEXT("Speech", "speech sample"))
						.OnClicked_Lambda([this]() { if (AOperativeCharacter* O = GetOperative()) { O->PlaySpeechSample(); } return FReply::Handled(); })
					]
				]
				+ SScrollBox::Slot()
				[
					SNew(SSeparator)
				]
				+ SScrollBox::Slot()
				[
					SNew(STextBlock).Text(LOCTEXT("RateTitle", "PLAYBACK RATE (0.5x - 1.5x)"))
				]
				+ SScrollBox::Slot()
				[
					SNew(SSlider)
					.MinValue(0.5f)
					.MaxValue(1.5f)
					.Value_Lambda([this]() { AOperativeCharacter* O = GetOperative(); return O ? O->PlaybackRate : 1.f; })
					.OnValueChanged_Lambda([this](float Value) { if (AOperativeCharacter* O = GetOperative()) { O->SetPlaybackRate(Value); } })
				]
				+ SScrollBox::Slot()
				[
					SNew(SSeparator)
				]
				+ SScrollBox::Slot()
				[
					SNew(STextBlock).Text(LOCTEXT("FaceTitle", "FACE CHANNELS (left / right are separate)"))
				]
				+ SScrollBox::Slot()
				[
					SAssignNew(FaceSliderBox, SVerticalBox)
				]
			]
		]
	];

	RebuildFaceSliders();
	RefreshState();
}

TSharedRef<ITableRow> SMorphRigControlPanel::MakeClipRow(TSharedPtr<FString> Item, const TSharedRef<STableViewBase>& OwnerTable)
{
	return SNew(STableRow<TSharedPtr<FString>>, OwnerTable)
		.Padding(2.f)
		[
			SNew(STextBlock).Text(FText::FromString(Item.IsValid() ? *Item : FString()))
		];
}

void SMorphRigControlPanel::OnClipSelected(TSharedPtr<FString> Item, ESelectInfo::Type SelectInfo)
{
	AOperativeCharacter* OperativeChar = GetOperative();
	if (!OperativeChar || !Item.IsValid() || !OperativeChar->AnimInstance)
	{
		return;
	}

	const FString& ClipId = *Item;
	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	const FMorphRigClipMeta* Clip = Manifest->FindClip(ClipId);
	if (!Clip)
	{
		return;
	}

	// Poses play once and hold; loops loop; everything else plays as a one shot.
	const bool bLoop = Clip->bLoop || Clip->Form == TEXT("loop");
	OperativeChar->AnimInstance->PlayDirect(ClipId, bLoop);
	RefreshState();
}

void SMorphRigControlPanel::OnSearchTextChanged(const FText& Text)
{
	RefreshClipList();
}

void SMorphRigControlPanel::RefreshClipList()
{
	const FString Filter = SearchBox.IsValid() ? SearchBox->GetText().ToString() : FString();

	FilteredClips.Reset();
	for (const TSharedPtr<FString>& Clip : AllClips)
	{
		if (Filter.IsEmpty() || (Clip.IsValid() && Clip->Contains(Filter, ESearchCase::IgnoreCase)))
		{
			FilteredClips.Add(Clip);
		}
	}

	if (ClipListView.IsValid())
	{
		ClipListView->RequestListRefresh();
	}
}

void SMorphRigControlPanel::ApplyFaceChannel(const FString& Channel, float Value)
{
	if (AOperativeCharacter* OperativeChar = GetOperative())
	{
		if (OperativeChar->AnimInstance)
		{
			OperativeChar->AnimInstance->SetFaceChannel(Channel, Value);
		}
	}
}

void SMorphRigControlPanel::RebuildFaceSliders()
{
	if (!FaceSliderBox.IsValid())
	{
		return;
	}

	FaceSliderBox->ClearChildren();
	FaceSliders.Reset();

	const UMorphRigManifest* Manifest = UMorphRigManifest::Get();
	for (const FMorphRigFaceChannel& Channel : Manifest->FaceChannels)
	{
		const FString ChannelName = Channel.Name;
		const TSharedRef<SWidget> Row =
			SNew(SVerticalBox)
			+ SVerticalBox::Slot()
			[
				SNew(STextBlock).Text(FText::FromString(Channel.Name))
			]
			+ SVerticalBox::Slot()
			[
				SNew(SSlider)
				.MinValue(Channel.Min)
				.MaxValue(Channel.Max)
				.Value_Lambda([this, ChannelName]()
				{
					AOperativeCharacter* OperativeChar = GetOperative();
					return (OperativeChar && OperativeChar->AnimInstance)
						? OperativeChar->AnimInstance->GetFaceChannel(ChannelName) : 0.f;
				})
				.OnValueChanged_Lambda([this, ChannelName](float Value) { ApplyFaceChannel(ChannelName, Value); })
			];

		FaceSliderBox->AddSlot().Padding(0.f, 1.f)[Row];
	}
}

void SMorphRigControlPanel::RefreshState()
{
	if (StatusText.IsValid())
	{
		AOperativeCharacter* OperativeChar = GetOperative();
		StatusText->SetText(OperativeChar && OperativeChar->AnimInstance
			? FText::FromString(OperativeChar->AnimInstance->StateLabel)
			: FText::GetEmpty());
	}
}

#undef LOCTEXT_NAMESPACE
