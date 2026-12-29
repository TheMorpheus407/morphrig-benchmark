#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"

class AMorphCharacter;
class AMorphPlayerController;
class SVerticalBox;
class SWrapBox;

/** Control panel: actions, states, face, view and a searchable browser of all 96 clips. */
class SMorphPanel : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SMorphPanel) {}
		SLATE_ARGUMENT(AMorphPlayerController*, Controller)
	SLATE_END_ARGS()

	void Construct(const FArguments& Args);
	virtual void Tick(const FGeometry& Geometry, const double CurrentTime, const float DeltaTime) override;
	void SetTab(int32 Index) { Tab = FMath::Clamp(Index, 0, 5); }
	/** The visible text (or hint text of the search box) of a control on the tab bar or the current page. */
	TSharedPtr<SWidget> FindControl(const FString& Label) const;

private:
	TWeakObjectPtr<AMorphPlayerController> Controller;
	int32 Tab = 0;
	bool bBrowserFilled = false;
	FString Filter;
	FName Selected;
	TSharedPtr<SVerticalBox> BrowserList;
	TSharedPtr<SWidget> TabBar;
	TSharedPtr<SWidget> Pages[6];
	TSharedPtr<SWidget> SearchBox;

	AMorphCharacter* Operative() const;
	void With(const TFunction<void(AMorphCharacter&)>& Action) const;
	/** Stops the treadmill: stationary actions would otherwise be interrupted at once. */
	void Halt() const;

	TSharedRef<SWidget> Button(const FString& Label, TFunction<void(AMorphCharacter&)> Action, TFunction<bool()> Lit = nullptr) const;
	TSharedRef<SWidget> Toggle(const FString& Label, TFunction<bool()> Get, TFunction<void(bool)> Set) const;
	TSharedRef<SWidget> Slider(const FString& Label, float Min, float Max, TFunction<float()> Get, TFunction<void(float)> Set) const;
	TSharedRef<SWidget> Header(const FString& Label) const;

	TSharedRef<SWidget> ActionsTab();
	TSharedRef<SWidget> StatusTab();
	TSharedRef<SWidget> FaceTab();
	TSharedRef<SWidget> ViewTab();
	TSharedRef<SWidget> BrowserTab();
	TSharedRef<SWidget> HelpTab();
	void RebuildBrowser();
	void StepBrowser(AMorphCharacter& Character, int32 Delta);
};
