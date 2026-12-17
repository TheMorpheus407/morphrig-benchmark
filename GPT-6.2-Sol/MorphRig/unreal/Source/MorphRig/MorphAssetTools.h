#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "MorphAssetTools.generated.h"

class USkeletalMesh;
class UAnimSequence;

UCLASS()
class MORPHRIG_API UMorphAssetTools : public UBlueprintFunctionLibrary
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintCallable, Category="MorphRig|Import")
    static bool AddAttachmentSocket(USkeletalMesh* Mesh, FName SocketName, FName BoneName);
    UFUNCTION(BlueprintCallable, Category="MorphRig|Import")
    static double RestoreAnimationRootBinding(UAnimSequence* Animation, bool bTranslateRootMotion);
};
