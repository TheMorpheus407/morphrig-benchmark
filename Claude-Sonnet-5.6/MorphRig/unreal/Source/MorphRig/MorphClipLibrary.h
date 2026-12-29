#pragma once

#include "CoreMinimal.h"
#include "Engine/DataAsset.h"
#include "MorphTypes.h"
#include "MorphClipLibrary.generated.h"

/** All 96 named clips plus facial tables, filled by tools/ue_import.py from the Blender export. */
UCLASS(BlueprintType)
class UMorphClipLibrary : public UDataAsset
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") TArray<FMorphClip> Clips;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") TArray<FName> Morphs;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") TMap<FName, FMorphWeights> Visemes;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") TMap<FName, FMorphWeights> Expressions;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") float JawDegrees = 20.f;

	const FMorphClip* Find(FName Id) const;

private:
	mutable TMap<FName, int32> Index;
};
