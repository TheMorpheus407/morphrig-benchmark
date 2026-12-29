// MORPHRIG - control panel of the showcase client (Slate, no assets required).
#pragma once
#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/Views/SListView.h"

class AOperativeController; class SButton; class SWidgetSwitcher; class SVerticalBox; class SEditableTextBox; class SSearchBox;

class SOperativePanel : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SOperativePanel) : _Controller(nullptr) {} SLATE_ARGUMENT(AOperativeController*, Controller) SLATE_END_ARGS()
	void Construct(const FArguments& A);
	virtual void Tick(const FGeometry& G, const double T, const float Dt) override;
	void SelectTab(int32 I);
	/** real pointer events through Slate hit testing; used by the scripted interface test */
	bool ClickButton(const FString& Label);
	void TypeSearch(const FString& Text);

private:
	TWeakObjectPtr<AOperativeController> O; TMap<FString, TWeakPtr<SButton>> Buttons; TSharedPtr<SWidgetSwitcher> Tabs; TSharedPtr<SSearchBox> Search; TArray<TSharedPtr<FName>> All, Shown; TSharedPtr<SListView<TSharedPtr<FName>>> List; FString Filter; float Scale = 1.f; TMap<FName, float> FaceSliders; float ExprW = 1.f, VisW = 1.f;
	AOperativeController* C() const { return O.Get(); }
	TSharedRef<SWidget> Btn(const FString& L, TFunction<void()> F, TFunction<bool()> On = nullptr, const FString& Tip = FString());
	TSharedRef<SWidget> Head(const FString& L); TSharedRef<SWidget> Row(const TArray<TSharedRef<SWidget>>& W, int32 Columns);
	TSharedRef<SWidget> Slide(const FString& L, float Lo, float Hi, TFunction<float()> Get, TFunction<void(float)> Set, int32 Dec = 2);
	TSharedRef<SWidget> TabControl(); TSharedRef<SWidget> TabClips(); TSharedRef<SWidget> TabFace(); TSharedRef<SWidget> TabView(); TSharedRef<SWidget> TabHelp(); TSharedRef<SWidget> Status(); void Refilter();
};
