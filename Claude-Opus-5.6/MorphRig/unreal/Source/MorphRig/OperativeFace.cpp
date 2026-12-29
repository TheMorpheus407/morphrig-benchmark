#include "OperativeFace.h"

void FOpFace::Reset() { Manual.Reset(); Expression = TEXT("neutral"); ExpressionWeight = 0.f; Viseme = TEXT("sil"); VisemeWeight = 0.f; Gaze = FVector2f::ZeroVector; bManualGaze = false; bOverride = false; bAutoBlink = true; }

void FOpFace::Accumulate(const UOperativeClipSet* Set, const TMap<FName, float>& V, float W)
{
	static const FName NJaw(TEXT("jaw")), NUp(TEXT("tongue_up")), NOut(TEXT("tongue_out")), NBack(TEXT("tongue_back"));
	for (const TPair<FName, float>& P : V)
	{
		if (P.Key == NJaw) Jaw += P.Value * W; else if (P.Key == NUp) TongueUp += P.Value * W; else if (P.Key == NOut) TongueOut += P.Value * W; else if (P.Key == NBack) TongueBack += P.Value * W;
		else { const int32 I = Set->FaceShapes.IndexOfByKey(P.Key); if (I != INDEX_NONE) Add[I] += P.Value * W; }
	}
}

void FOpFace::Tick(const UOperativeClipSet* Set, float Dt, FRandomStream& Rng)
{
	Add.Init(0.f, Set->FaceShapes.Num()); Jaw = TongueUp = TongueOut = TongueBack = 0.f;
	// presets fade through neutral when the selection changes
	auto Fade = [Dt](float& W, FName& Shown, FName Want, float Target) { if (Shown != Want && W > .02f) W = FMath::FInterpConstantTo(W, 0.f, Dt, 7.f); else { Shown = Want; W = FMath::FInterpConstantTo(W, Target, Dt, 5.f); } };
	Fade(ExprW, ShownExpr, Expression, ExpressionWeight); Fade(VisW, ShownVis, Viseme, VisemeWeight);
	if (const FOperativeFacePose* P = Set->Expressions.Find(ShownExpr)) Accumulate(Set, P->Values, FMath::SmoothStep(0.f, 1.f, ExprW) );
	if (const FOperativeFacePose* P = Set->Visemes.Find(ShownVis)) Accumulate(Set, P->Values, VisW);
	for (const TPair<FName, float>& P : Manual) { float& S = Smooth.FindOrAdd(P.Key); S = FMath::FInterpTo(S, P.Value, Dt, 14.f); }
	for (auto It = Smooth.CreateIterator(); It; ++It) if (!Manual.Contains(It->Key)) { It->Value = FMath::FInterpTo(It->Value, 0.f, Dt, 14.f); if (It->Value < .002f) It.RemoveCurrent(); }
	Accumulate(Set, Smooth, 1.f);
	ClipWeight = FMath::FInterpTo(ClipWeight, bOverride ? 0.f : 1.f, Dt, 8.f); GazeWeight = FMath::FInterpTo(GazeWeight, bManualGaze ? 1.f : 0.f, Dt, 8.f);
	if (!bAutoBlink || !bAlive) { BlinkT = -1.f; return; }
	if (BlinkT < 0.f) { NextBlink -= Dt; if (NextBlink <= 0.f) { BlinkT = 0.f; NextBlink = Rng.FRandRange(2.2f, 5.6f); } }
	if (BlinkT >= 0.f)
	{
		BlinkT += Dt; const float K = BlinkT < .07f ? FMath::SmoothStep(0.f, .07f, BlinkT) : BlinkT < .10f ? 1.f : 1.f - FMath::SmoothStep(.10f, .24f, BlinkT);
		for (const TCHAR* N : { TEXT("blink_l"), TEXT("blink_r") }) { const int32 I = Set->FaceShapes.IndexOfByKey(FName(N)); if (I != INDEX_NONE) Add[I] = FMath::Max(Add[I], K); }
		if (BlinkT > .25f) BlinkT = -1.f;
	}
}
