#pragma once
#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimInstanceProxy.h"
#include "OperativeAnimInstance.generated.h"

class UAnimSequence;

USTRUCT()
struct FOperativeAnimInstanceProxy : public FAnimInstanceProxy
{
	GENERATED_BODY()
public:
	FOperativeAnimInstanceProxy() {}
	FOperativeAnimInstanceProxy(UAnimInstance* InInstance) : FAnimInstanceProxy(InInstance) {}

	virtual void Initialize(UAnimInstance* InAnimInstance) override;
	virtual void PreUpdate(UAnimInstance* InAnimInstance, float DeltaSeconds) override;
	virtual bool Evaluate(FPoseContext& Output) override;

	// copied runtime state
	UAnimSequence* BaseSeq = nullptr;
	UAnimSequence* PrevSeq = nullptr;
	float BaseTime = 0.f;
	float PrevTime = 0.f;
	bool bBaseLoop = true;
	float BaseBlend = 1.f;

	UAnimSequence* OverlaySeq = nullptr;
	UAnimSequence* OverlayPrevSeq = nullptr;
	float OverlayTime = 0.f;
	float OverlayPrevTime = 0.f;
	bool bOverlayLoop = true;
	float OverlayBlend = 1.f;
	float OverlayWeight = 0.f;

	UAnimSequence* AimSeq = nullptr;
	UAnimSequence* AimPrevSeq = nullptr;
	float AimBlend = 1.f;
	float AimWeight = 0.f;

	UAnimSequence* HitSeq = nullptr;
	float HitTime = 0.f;
	float HitWeight = 0.f;
	bool bHitActive = false;

	TArray<float> OverlayBoneWeights;
	TArray<float> HitBoneWeights;
	int32 RootBoneIndex = INDEX_NONE;
};

UCLASS()
class MORPHRIG_API UOperativeAnimInstance : public UAnimInstance
{
	GENERATED_BODY()
public:
	UPROPERTY() UAnimSequence* BaseSeq = nullptr;
	UPROPERTY() UAnimSequence* PrevSeq = nullptr;
	float BaseTime = 0.f;
	float PrevTime = 0.f;
	float BaseDuration = 1.f;
	float PrevDuration = 1.f;
	bool bBaseLoop = true;
	float BaseBlend = 1.f;
	float BaseBlendSpeed = 0.f;
	bool bBaseFinished = false;

	UPROPERTY() UAnimSequence* OverlaySeq = nullptr;
	UPROPERTY() UAnimSequence* OverlayPrevSeq = nullptr;
	float OverlayTime = 0.f;
	float OverlayPrevTime = 0.f;
	float OverlayDuration = 1.f;
	float OverlayPrevDuration = 1.f;
	bool bOverlayLoop = false;
	float OverlayBlend = 1.f;
	float OverlayBlendSpeed = 0.f;
	float OverlayWeight = 0.f;
	float OverlayWeightTarget = 0.f;
	float OverlayFadeSpeed = 5.f;
	bool bOverlayActive = false;

	UPROPERTY() UAnimSequence* AimSeq = nullptr;
	UPROPERTY() UAnimSequence* AimPrevSeq = nullptr;
	float AimBlend = 1.f;
	float AimWeight = 0.f;
	float AimWeightTarget = 0.f;
	float AimBlendSpeed = 8.f;

	UPROPERTY() UAnimSequence* HitSeq = nullptr;
	float HitTime = 0.f;
	float HitDuration = 0.f;
	float HitWeight = 0.f;
	bool bHitActive = false;

	float PlayRate = 1.f;
	bool bPaused = false;

	virtual void NativeUpdateAnimation(float DeltaSeconds) override;
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;

	void PlayBase(UAnimSequence* Seq, bool bLoop, float BlendTime = 0.14f, bool bRestart = false);
	void PlayOverlay(UAnimSequence* Seq, bool bLoop, float BlendTime = 0.12f);
	void StopOverlay(float BlendTime = 0.14f);
	void SetAim(UAnimSequence* Seq, bool bActive, float BlendTime = 0.18f);
	void TriggerHit(UAnimSequence* Seq);
	void SetPlayRate(float Rate) { PlayRate = FMath::Clamp(Rate, 0.1f, 3.0f); }
	void SetPaused(bool bInPaused) { bPaused = bInPaused; }
	bool IsBaseFinished() const { return bBaseFinished; }
	void ResetRuntime();
};
