#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Pawn.h"
#include "MorphShowcasePawn.generated.h"

class USkeletalMeshComponent;
class UCapsuleComponent;
class UCameraComponent;
class UAnimSequence;
class ASkeletalMeshActor;
class USoundWave;

UENUM(BlueprintType)
enum class EMorphState : uint8 {
  Idle, Locomotion, Action, Channel, Stunned, Prone, Death, Dialogue
};

UCLASS()
class MORPHRIG_API AMorphShowcasePawn : public APawn {
  GENERATED_BODY()
public:
  AMorphShowcasePawn();
  virtual void BeginPlay() override;
  virtual void Tick(float DeltaSeconds) override;
  virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;

  UFUNCTION(BlueprintCallable) void PlayClip(const FString& Name, bool bLoop = false, float Rate = 1.0f);
  UFUNCTION(BlueprintCallable) void PlayClipSimple(const FString& Name) { PlayClip(Name); }
  UFUNCTION(BlueprintCallable) void SetView(int32 Mode);
  UFUNCTION(BlueprintCallable) void SetLOD(int32 Lod);
  UFUNCTION(BlueprintCallable) void SetTeam(int32 Team);
  UFUNCTION(BlueprintCallable) void SetInstances(int32 Count);
  UFUNCTION(BlueprintCallable) void RunDemo();
  UFUNCTION(BlueprintCallable) void BrowserNext();
  UFUNCTION(BlueprintCallable) void ResetCharacter();
  UFUNCTION(BlueprintCallable) void StopChannel();
  UFUNCTION(BlueprintCallable) void SetFaceControl(const FString& Name, float Value);
  UFUNCTION(BlueprintCallable) void FacePreset(int32 Index);

  UPROPERTY(VisibleAnywhere, BlueprintReadOnly) TObjectPtr<USkeletalMeshComponent> Body;
  UPROPERTY(VisibleAnywhere, BlueprintReadOnly) TObjectPtr<UCapsuleComponent> Capsule;
  UPROPERTY(VisibleAnywhere, BlueprintReadOnly) TObjectPtr<UCameraComponent> ViewCamera;

  UPROPERTY(BlueprintReadOnly) FName CurrentClip;
  UPROPERTY(BlueprintReadOnly) EMorphState State = EMorphState::Idle;
  UPROPERTY(BlueprintReadOnly) float PlayRate = 1.0f;
  UPROPERTY(BlueprintReadOnly) int32 ViewMode = 0;
  UPROPERTY(BlueprintReadOnly) int32 LODLevel = 0;
  UPROPERTY(BlueprintReadOnly) int32 TeamIndex = 0;
  UPROPERTY(BlueprintReadOnly) int32 ExtraInstances = 0;
  UPROPERTY() TObjectPtr<USoundWave> DialogueSound;

private:
  UAnimSequence* FindAnim(const FString& Name) const;
  void EmitEvent(const FString& What);
  void UpdateCamera(float Dt);
  void UpdateDemo(float Dt);
  void UpdateFps(float Dt);
  void ApplyStateTransition(const FString& Name);
  void InputMove(float Axis);
  void InputStrafe(float Axis);
  void InputClipByKey(FKey Key);
  void InputForward() { InputMove(1.f); }
  void InputBack() { InputMove(-1.f); }
  void InputLeft() { InputStrafe(-1.f); }
  void InputRight() { InputStrafe(1.f); }
  void InputLOD() { SetLOD((LODLevel + 1) % 3); }
  void InputTeam() { SetTeam(TeamIndex + 1); }
  void InputInstances() { SetInstances(ExtraInstances + 1 == 10 ? 1 : 10); }
  void InputView0() { SetView(0); }
  void InputView1() { SetView(1); }
  void InputView2() { SetView(2); }
  void InputView3() { SetView(3); }
  void InputView4() { SetView(4); }

  TMap<FString, TObjectPtr<UAnimSequence>> Anims;
  TArray<TObjectPtr<ASkeletalMeshActor>> Clones;
  TArray<FString> BrowserNames;
  TArray<FString> DemoSteps;
  TArray<FString> TraceLines;
  int32 BrowserIndex = 0;
  int32 DemoIndex = 0;
  float DemoClock = 0.0f;
  bool bDemo = false;
  bool bChannelActive = false;
  bool bCharging = false;
  float FpsClock = 0.0f;
  int32 FpsFrames = 0;
  float FpsAccum = 0.0f;
  float StateClock = 0.0f;
  FString LastEvent = TEXT("none");
  float MoveAxis = 0.0f;
  float StrafeAxis = 0.0f;
};
