#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimNotifies/AnimNotify.h"
#include "MorphAnimNotify.generated.h"

/** Marker stored on the imported sequences so the event timing is visible in the asset editor.
 *  The runtime fires the same markers from the clip library (exactly once per playback instance). */
UCLASS(meta = (DisplayName = "Morph Marker"))
class UMorphAnimNotify : public UAnimNotify
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Morph") FName EventName;

	virtual FString GetNotifyName_Implementation() const override;
};
