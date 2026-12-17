// Slate control panel: clip browser, face controls, team / LOD / view options.
#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"

class AOperativeCharacter;
class SEditableTextBox;
class SSlider;
class ITableRow;

/**
 * The MorphRig control panel.
 *
 * It is added to the game viewport with GEngine->GameViewport->AddViewportWidgetContent
 * so it works in the packaged build (no editor UI is involved).
 */
class MORPHRIG_API SMorphRigControlPanel : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SMorphRigControlPanel)
		: _Operative(nullptr)
	{}
		SLATE_ARGUMENT(AOperativeCharacter*, Operative)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

private:
	TSharedRef<ITableRow> MakeClipRow(TSharedPtr<FString> Item, const TSharedRef<STableViewBase>& OwnerTable);
	void OnClipSelected(TSharedPtr<FString> Item, ESelectInfo::Type SelectInfo);
	void OnSearchTextChanged(const FText& Text);
	void RefreshClipList();
	void RebuildFaceSliders();
	void ApplyFaceChannel(const FString& Channel, float Value);
	void RefreshState();

	AOperativeCharacter* GetOperative() const;

	/** The operative the panel drives. */
	AOperativeCharacter* Operative = nullptr;

	TSharedPtr<SEditableTextBox> SearchBox;
	TSharedPtr<SListView<TSharedPtr<FString>>> ClipListView;
	TArray<TSharedPtr<FString>> AllClips;
	TArray<TSharedPtr<FString>> FilteredClips;

	TArray<FString> FaceChannelNames;
	TArray<TSharedPtr<SSlider>> FaceSliders;
	TSharedPtr<class SVerticalBox> FaceSliderBox;

	TSharedPtr<class STextBlock> StatusText;
};
