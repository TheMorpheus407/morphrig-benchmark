#pragma once

#include "CoreMinimal.h"
#include "MorphTypes.generated.h"

class UAnimSequence;

/** A timed marker of a clip (hit windows, muzzle, hand-offs, foot contacts ...). */
USTRUCT(BlueprintType)
struct FMorphEvent
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") FName Name;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") float Time = 0.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") int32 Frame = 0;
};

/** Seconds during which a foot is planted. */
USTRUCT(BlueprintType)
struct FMorphSpan
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") float Start = 0.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") float End = 0.f;
};

USTRUCT(BlueprintType)
struct FMorphClip
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") FName Id;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") TObjectPtr<UAnimSequence> Sequence;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") float Duration = 0.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") int32 Frames = 0;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") FName Form;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") FName Layer;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") bool bLoop = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") bool bRootMotion = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") float SpeedCmS = 0.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") float DirectionDeg = 0.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") TArray<FMorphEvent> Events;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") TArray<FMorphSpan> ContactsL;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") TArray<FMorphSpan> ContactsR;
	/** Nominal actor motion per frame applied by the host, in actor axes at the start of the clip:
	 *  X forward cm, Y right cm, Z yaw degrees (positive = turning right). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") TArray<FVector> Travel;
	/** Morph target curves stored on the sequence. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") TArray<FName> Curves;

	bool IsValid() const { return Sequence != nullptr; }
};

USTRUCT(BlueprintType)
struct FMorphWeights
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") TMap<FName, float> Weights;
};
