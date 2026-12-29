// MORPHRIG - clip library: every named animation entry with its markers, curves and layering data.
#pragma once
#include "CoreMinimal.h"
#include "Engine/DataAsset.h"
#include "Animation/AnimNotifies/AnimNotify.h"
#include "OperativeClipSet.generated.h"

class UAnimSequence;

UENUM(BlueprintType)
enum class EOperativeClipForm : uint8 { Loop, OneShot, Additive, Pose };

/** Named marker on an imported sequence. The controller reads these and dispatches each one exactly once per crossing. */
UCLASS(BlueprintType, meta = (DisplayName = "Operative Event"))
class MORPHRIG_API UOperativeEventNotify : public UAnimNotify
{
	GENERATED_BODY()
public:
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Operative") FName EventName;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Operative") FName Socket;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Operative") int32 Id = 0;
	virtual FString GetNotifyName_Implementation() const override { return EventName.ToString(); }
};

USTRUCT(BlueprintType)
struct MORPHRIG_API FOperativeEvent
{
	GENERATED_BODY()
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") FName Name;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") float Time = 0.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") FName Socket;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") int32 Id = 0;
};

/** Piecewise linear curve, X = seconds, Y = value. */
USTRUCT(BlueprintType)
struct MORPHRIG_API FOperativeKeys
{
	GENERATED_BODY()
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") TArray<FVector2f> Keys;
	bool IsEmpty() const { return Keys.Num() == 0; }
	float Eval(float T, float Default = 0.f) const;
};

USTRUCT(BlueprintType)
struct MORPHRIG_API FOperativeClip
{
	GENERATED_BODY()
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") FName Id;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") EOperativeClipForm Form = EOperativeClipForm::OneShot;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") TObjectPtr<UAnimSequence> Sequence;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") FName Group;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") FName Layer;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") FString Description;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") FString EntryState;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") FString ExitState;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") FString InterruptRule;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") float Duration = 0.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") int32 Frames = 0;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") bool bRootMotion = false;
	/** nominal controller speed (cm/s) the planted feet are authored for */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") float Speed = 0.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") FVector2f AimYawPitch = FVector2f::ZeroVector;
	/** planted intervals in seconds, X = begin, Y = end */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") TArray<FVector2f> ContactL;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") TArray<FVector2f> ContactR;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") FOperativeKeys SpeedCurve;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") FOperativeKeys SpeedCurveBack;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") FOperativeKeys YawCurve;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") FOperativeKeys DissolveCurve;
	/** filled from the notifies stored in the sequence (UOperativeClipSet::Prepare) */
	UPROPERTY(Transient, BlueprintReadOnly, Category = "Operative") TArray<FOperativeEvent> Events;

	/** gaits: phase at which each foot lands, share of the cycle it stays down, and where it lands relative to the capsule (component space) */
	float LandPhase[2] = { 0.f, .5f }, StanceShare[2] = { .35f, .35f }; FVector LandHeel[2] = { FVector::ZeroVector, FVector::ZeroVector }, LandBall[2] = { FVector::ZeroVector, FVector::ZeroVector };

	bool IsLoop() const { return Form == EOperativeClipForm::Loop; }
	bool IsPose() const { return Form == EOperativeClipForm::Pose; }
	float EventTime(FName Name, float Default = -1.f) const;
	bool InContact(bool bLeft, float T) const;
};

USTRUCT(BlueprintType)
struct MORPHRIG_API FOperativeFacePose
{
	GENERATED_BODY()
	/** shape or jaw / tongue_up / tongue_out / tongue_back -> value */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") TMap<FName, float> Values;
};

UCLASS(BlueprintType)
class MORPHRIG_API UOperativeClipSet : public UPrimaryDataAsset
{
	GENERATED_BODY()
public:
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") TArray<FOperativeClip> Clips;
	/** morph target names, order used by the face controller */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") TArray<FName> FaceShapes;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") float JawMaxDegrees = 26.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") TArray<float> TongueUpDegrees;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") float TongueOutCm = 1.15f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") float TongueBackCm = 1.1f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") TMap<FName, FOperativeFacePose> Visemes;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Operative") TMap<FName, FOperativeFacePose> Expressions;

	/** Collect the markers from the sequences and build the lookup. Safe to call repeatedly. */
	void Prepare();
	const FOperativeClip* Find(FName Id) const;
	static UOperativeClipSet* Get();

private:
	void MeasureLanding(FOperativeClip& C) const;
	TMap<FName, int32> Lookup;
};
