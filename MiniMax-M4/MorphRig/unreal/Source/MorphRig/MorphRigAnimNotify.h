// Animation notifies that carry a manifest event name, plus the editor helper
// that writes them onto imported animation sequences.
#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimNotifies/AnimNotify.h"
#include "MorphRigAnimNotify.generated.h"

class UAnimSequence;
class USkeleton;
class USkeletalMesh;
class UMaterialInterface;

/** One notify to write: the event name and the time in seconds. */
USTRUCT(BlueprintType)
struct MORPHRIG_API FMorphRigNotifySpec
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "MorphRig")
	FString EventName;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "MorphRig")
	float TimeS = 0.f;
};

/**
 * A notify that reports a manifest event name.
 *
 * The animation controller dispatches the authoritative events itself; these
 * notifies exist so the markers are also visible in the animation editor.
 */
UCLASS(meta = (DisplayName = "MorphRig Event"))
class MORPHRIG_API UMorphRigAnimNotify : public UAnimNotify
{
	GENERATED_BODY()

public:
	/** The manifest event name that this notify represents. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "MorphRig")
	FString EventName;

	virtual FString GetNotifyName_Implementation() const override;
};

/** Editor helpers used by tools/ue_import.py. */
UCLASS()
class MORPHRIG_API UMorphRigImportLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/**
	 * Append notify events to an imported animation sequence.
	 * Returns the number of notifies that were written.
	 */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static int32 AddEventNotifies(UAnimSequence* Sequence, const TArray<FMorphRigNotifySpec>& Specs);

	/** Mark a sequence as additive against a base sequence (hit reactions). */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static void MarkAdditive(UAnimSequence* Sequence, UAnimSequence* BaseSequence);

	/** Enable or disable root motion extraction on a sequence. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static void SetRootMotionEnabled(UAnimSequence* Sequence, bool bEnabled);

	/**
	 * Reference pose position of the requested bones, in the space of their
	 * parent bone (the bone's own local +Y is head -> tail).
	 * Used by the import script to verify the imported orientation and size.
	 */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static TMap<FString, FVector> GetBoneLocalPositions(const USkeleton* Skeleton, const TArray<FString>& BoneNames);

	/** Same as above but reads the reference skeleton of a skeletal mesh. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static TMap<FString, FVector> GetMeshBoneLocalPositions(const USkeletalMesh* Mesh, const TArray<FString>& BoneNames);

	/** All bone names of a skeletal mesh reference skeleton. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static TArray<FString> GetMeshBoneNames(const USkeletalMesh* Mesh);

	/**
	 * Assign materials to the material slots of a skeletal mesh.
	 * The python API does not expose USkeletalMesh::SetMaterials, so the import
	 * script calls this helper.  Slot names are taken from SlotNames when it is
	 * given, otherwise the existing slot names are kept.
	 * Returns the number of slots that were written.
	 */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static int32 SetMeshMaterials(USkeletalMesh* Mesh, const TArray<UMaterialInterface*>& Materials, const TArray<FString>& SlotNames);

	/** Number of LOD levels of a skeletal mesh. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static int32 GetMeshLodCount(const USkeletalMesh* Mesh);

	/** Screen size of every LOD level (0 = LOD0). */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static TArray<float> GetMeshLodScreenSizes(const USkeletalMesh* Mesh);

	/** Number of keys (frames) of an imported animation sequence. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static int32 GetAnimNumberOfKeys(const UAnimSequence* Sequence);

	/**
	 * Component space (reference pose) position of the requested bones.
	 * Used to verify the axis mapping of the import: the ground origin has to
	 * sit on the root bone and the left side has to be at +X.
	 */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static TMap<FString, FVector> GetMeshBoneComponentPositions(const USkeletalMesh* Mesh, const TArray<FString>& BoneNames);

	/** Highest bone of the reference pose in cm. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static float GetMeshReferenceTopZ(const USkeletalMesh* Mesh);

	/** Name of the highest bone of the reference pose. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static FString GetMeshReferenceTopBone(const USkeletalMesh* Mesh);

	/** Additive animation type of a sequence (0 = none, 1 = additive). */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static int32 GetAnimAdditiveType(const UAnimSequence* Sequence);

	/** True when root motion extraction is enabled on the sequence. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static bool GetAnimRootMotionEnabled(const UAnimSequence* Sequence);

	/** Number of notifies on the sequence. */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static int32 GetAnimNotifyCount(const UAnimSequence* Sequence);

	/**
	 * Assemble additional imported meshes as LOD levels of the base mesh.
	 * The LOD meshes are copied into the base imported model (their bone
	 * indices are remapped by name) and the asset is rebuilt.
	 * Returns the number of LOD levels that were added.
	 */
	UFUNCTION(BlueprintCallable, Category = "MorphRig|Import")
	static int32 BuildLodChain(USkeletalMesh* BaseMesh, const TArray<USkeletalMesh*>& LodMeshes);
};
