// Runtime loader for animation_manifest.json and face_rig.json (see docs/asset_contract.md).
#pragma once

#include "CoreMinimal.h"
#include "MorphRigTypes.h"
#include "UObject/Object.h"
#include "MorphRigManifest.generated.h"

/** Manifest + face rig data, loaded once and shared by every Operative. */
UCLASS()
class MORPHRIG_API UMorphRigManifest : public UObject
{
	GENERATED_BODY()

public:
	/** Load (or return the already loaded) manifest.  Never returns null. */
	static UMorphRigManifest* Get();

	/** Force a reload from disk (used by the import script and on hot reload). */
	static UMorphRigManifest* Reload();

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TArray<FMorphRigClipMeta> Clips;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TMap<FString, FMorphRigClipMeta> ClipById;

	// ---- face rig -------------------------------------------------------
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TArray<FMorphRigFaceChannel> FaceChannels;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TMap<FString, FMorphRigFaceWeightMap> FacePresets;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TMap<FString, FMorphRigFaceWeightMap> FaceVisemes;

	/** Face sweep asset for a channel, e.g. "blink_l" -> face_blink_l. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TMap<FString, TObjectPtr<UAnimSequence>> FaceSweeps;

	/** Additive base pose used to compute hit reaction deltas. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	TObjectPtr<UAnimSequence> AdditiveBase = nullptr;

	const FMorphRigClipMeta* FindClip(const FString& Id) const
	{
		return ClipById.Find(Id);
	}

	const FMorphRigFaceChannel* FindFaceChannel(const FString& Name) const
	{
		for (const FMorphRigFaceChannel& C : FaceChannels)
		{
			if (C.Name == Name) { return &C; }
		}
		return nullptr;
	}

	/** Absolute path the manifest was read from (empty when not found). */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString ManifestPath;

	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	FString FaceRigPath;

	/** Number of manifest entries whose asset could not be resolved. */
	UPROPERTY(BlueprintReadOnly, Category = "MorphRig")
	int32 MissingAssetCount = 0;

private:
	void LoadFromDisk();
	void ParseManifest(const FString& Json);
	void ParseFaceRig(const FString& Json);
	FString ResolveDataPath(const TCHAR* FileName) const;
};
