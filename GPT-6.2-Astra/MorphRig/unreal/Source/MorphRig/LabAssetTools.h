#pragma once
#include "Kismet/BlueprintFunctionLibrary.h"
#include "LabAssetTools.generated.h"
class USkeletalMesh;
class UAnimSequence;
UCLASS()
class ULabAssetTools : public UBlueprintFunctionLibrary {
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintCallable,Category="MorphRig")
    static bool SetSourcePath(UObject* ImportData,const FString& SourceFilename);
    UFUNCTION(BlueprintCallable,Category="MorphRig")
    static FVector RootTravel(UAnimSequence* Animation);
    UFUNCTION(BlueprintCallable,Category="MorphRig")
    static bool MakeAttachment(USkeletalMesh* Mesh,FName Name,FName Bone,FVector MeshPosition);
};
