// Copyright Morpheus. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "MorphRigCharacter.generated.h"

class USkeletalMeshComponent;
class UAnimationAsset;
class USoundBase;

UCLASS()
class MORPHRIG_API AMorphRigCharacter : public ACharacter
{
	GENERATED_BODY()

public:
	AMorphRigCharacter();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaTime) override;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "MorphRig|Character")
	TObjectPtr<USkeletalMeshComponent> SkeletalMesh;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "MorphRig|Meshes")
	TArray<TObjectPtr<USkeletalMesh>> LODMeshes;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "MorphRig|Meshes")
	int32 CurrentLOD = 0;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "MorphRig|Anim")
	FString PendingClip;

	UPROPERTY()
	TMap<FName, TObjectPtr<UAnimationAsset>> AnimationMap;

	UFUNCTION(BlueprintCallable, Category = "MorphRig|Meshes")
	void SwitchLOD(int32 LODIndex);

	UFUNCTION(BlueprintCallable, Category = "MorphRig|Anim")
	FString GetCurrentClipName() const { return CurrentClipName; }

	UFUNCTION(BlueprintCallable, Category = "MorphRig|Anim")
	void PlayAnimation(const FName& ClipName, bool bLoop = true);

	UFUNCTION(BlueprintCallable, Category = "MorphRig|Anim")
	void StopAnimation();

	UFUNCTION(BlueprintCallable, Category = "MorphRig|Anim")
	void PlayLocomotion(FVector2D InputDirection, float InputMagnitude);

	UFUNCTION(BlueprintCallable, Category = "MorphRig|Locomotion")
	void SetFacingYaw(float YawDegrees) { FacingYaw = YawDegrees; }

	UFUNCTION(BlueprintCallable, Category = "MorphRig|Locomotion")
	void SetMoveSpeed(float Speed) { MoveSpeed = Speed; }

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "MorphRig|Locomotion")
	float FacingYaw = 0.0f; // degrees

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "MorphRig|Anim")
	FString CurrentClipName;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "MorphRig|Anim")
	float MoveSpeed = 0.0f; // cm/s

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "MorphRig|Locomotion")
	float ActionRate = 1.0f;

	/** World position to look at (for eye look-at). Optional. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "MorphRig|Face")
	FVector EyeLookTarget;

	UFUNCTION(BlueprintCallable, Category = "MorphRig|Face")
	void SetEyeLookTarget(FVector Target);

protected:
	void UpdateAnimation(float DeltaTime);

	FString ClassificationOfDirection(float AngleRelativeDeg);

	void ApplyAnimationSpeed();

private:
	FVector CachedAimDir = FVector::ForwardVector;
};
