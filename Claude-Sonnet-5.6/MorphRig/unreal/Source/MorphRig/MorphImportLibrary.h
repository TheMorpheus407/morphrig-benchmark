#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "MorphImportLibrary.generated.h"

class UAnimSequence;
class USkeletalMesh;

/** Helpers for tools/ue_import.py. */
UCLASS()
class UMorphImportLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/** Adds a mesh socket from a position and forward direction given in component space (reference pose). */
	UFUNCTION(BlueprintCallable, Category = "Morph")
	static bool AddSocketFromComponentSpace(USkeletalMesh* Mesh, FName SocketName, FName BoneName, FVector Position, FVector Forward);

	/** Reference pose transform of a bone in component space. */
	UFUNCTION(BlueprintCallable, Category = "Morph")
	static FTransform GetBoneComponentTransform(USkeletalMesh* Mesh, FName BoneName);

	UFUNCTION(BlueprintCallable, Category = "Morph")
	static TArray<FString> DescribeSkeleton(USkeletalMesh* Mesh);

	/** Screen sizes at which each LOD takes over (LOD0 first). Returns the values now stored. */
	UFUNCTION(BlueprintCallable, Category = "Morph")
	static TArray<float> SetLODScreenSizes(USkeletalMesh* Mesh, const TArray<float>& Sizes);

	/**
	 * Empties the "imported from" records of everything saved with an asset. The editor stores the source file of
	 * each import, which would put the build machine's folders into the shipped content. Returns how many records
	 * were replaced; the asset has to be saved afterwards.
	 */
	UFUNCTION(BlueprintCallable, Category = "Morph")
	static int32 ForgetImportSources(UObject* Asset);

	/**
	 * Call around script edits of a sequence's curves. The compression task runs in the background and reads the
	 * curves it was started with: changing them under it can crash the editor. Begin waits for the running task and
	 * opens an edit bracket, End closes it (one recompression with the complete data) and waits for that.
	 */
	UFUNCTION(BlueprintCallable, Category = "Morph")
	static void BeginSequenceEdit(UAnimSequence* Sequence);

	UFUNCTION(BlueprintCallable, Category = "Morph")
	static void EndSequenceEdit(UAnimSequence* Sequence);
};
