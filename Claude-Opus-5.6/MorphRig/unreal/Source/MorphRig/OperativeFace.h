// MORPHRIG - runtime face controller: presets, visemes, individual left/right channels, automatic blinks and gaze.
#pragma once
#include "CoreMinimal.h"
#include "OperativeClipSet.h"

struct MORPHRIG_API FOpFace
{
	/** manual channel values from the control panel (shape name, jaw, tongue_up, tongue_out, tongue_back) */
	TMap<FName, float> Manual;
	FName Expression = TEXT("neutral"); float ExpressionWeight = 0.f;
	FName Viseme = TEXT("sil"); float VisemeWeight = 0.f;
	FVector2f Gaze = FVector2f::ZeroVector; bool bManualGaze = false;
	/** true: the panel replaces the face of the playing clip, false: it is added on top */
	bool bOverride = false; bool bAutoBlink = true; bool bAlive = true;

	void Tick(const UOperativeClipSet* Set, float Dt, FRandomStream& Rng);
	void Reset();
	void BlinkNow() { BlinkT = 0.f; }

	// result
	TArray<float> Add; float Jaw = 0.f, TongueUp = 0.f, TongueOut = 0.f, TongueBack = 0.f, ClipWeight = 1.f, GazeWeight = 0.f;
private:
	TMap<FName, float> Smooth; float BlinkT = -1.f, NextBlink = 2.5f, ExprW = 0.f, VisW = 0.f; FName ShownExpr, ShownVis;
	void Accumulate(const UOperativeClipSet* Set, const TMap<FName, float>& V, float W);
};
