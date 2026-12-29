// MORPHRIG - editor helpers called by unreal/Scripts/import_operative.py
#pragma once
#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "MorphRigEditorLibrary.generated.h"

class UAnimSequence;
class USkeletalMesh;
class UOperativeClipSet;

UCLASS()
class UMorphRigEditorLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()
public:
	/** Fill the clip library from docs/animation_manifest.json and docs/face_map.json. Returns the number of clips. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	static int32 BuildClipSet(UOperativeClipSet* Set, const FString& ManifestJson, const FString& FaceMapJson, const FString& AnimationFolder);

	/** Create / replace the sockets listed in docs/skeleton_and_sockets.json. Returns "name;bone;error_cm" lines. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	static TArray<FString> BuildSockets(USkeletalMesh* Mesh, const FString& SkeletonJson);

	/** Reference pose in component space: "bone;parent;x;y;z;qx;qy;qz;qw" */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	static TArray<FString> DescribeSkeleton(USkeletalMesh* Mesh);

	/** Flag the listed curves as morph target curves on the skeleton and the mesh. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	static void FlagMorphCurves(USkeletalMesh* Mesh, const TArray<FName>& Names);

	/** Triangles / vertices / sections / max influences / required bones for each LOD. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	static TArray<FString> DescribeLods(USkeletalMesh* Mesh);

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	static void SetLodScreenSizes(USkeletalMesh* Mesh, const TArray<float>& Sizes);

	/** Cooked GPU size in bytes of a texture on the running platform. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	static int64 TextureBytes(UTexture2D* Texture);

	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	static void SetLocalAdditive(UAnimSequence* Sequence);

	/** Store the import source files relative to the asset, so that the project can be moved and reimport still works. Returns the number of changed links. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig")
	static int32 MakeImportPathsRelative(UObject* Asset);
};
