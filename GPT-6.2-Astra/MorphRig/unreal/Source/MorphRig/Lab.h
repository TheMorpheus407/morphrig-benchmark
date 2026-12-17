#pragma once
#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "GameFramework/Character.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/HUD.h"
#include "Engine/GameViewportClient.h"
#include "Lab.generated.h"

class UAnimSequence;
class UAudioComponent;
class USoundWave;
class UMaterialInstanceDynamic;
class UCameraComponent;
class UStaticMeshComponent;

struct FMark { FString Name; double At=0; };
struct FClip {
    UAnimSequence* Anim=nullptr;
    TArray<FMark> Marks;
    bool Loop=false, Pose=false, Root=false;
    double Duration=0;
};
struct FTrack {
    FString Id;
    double Time=0;
    int32 Next=0;
};
struct FSample {
    UAnimSequence* Anim=nullptr;
    double Time=0;
};
struct FMix {
    FSample Base, Old, Layer, Hit, Aim[4], AimCenter;
    float BaseBlend=1, UpperWeight=0, AimWeight=0, AimX=0, AimY=0, HitWeight=0;
    float Floor[2]={0,0};
    FVector Normal[2]={FVector::UpVector,FVector::UpVector};
    float EyeYaw[2]={0,0}, EyePitch[2]={0,0};
    FTransform Beacon=FTransform::Identity;
    bool LockBeacon=false, StripOldRoot=false, StripRoot=false, Terrain=false, MaskLayer=false;
};

UCLASS()
class UMorphMotion : public UAnimInstance {
    GENERATED_BODY()
    virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
    virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* Proxy) override;
};

UCLASS()
class ALabOperative : public ACharacter {
    GENERATED_BODY()
public:
    ALabOperative();
    virtual void BeginPlay() override;
    virtual void Tick(float Dt) override;
    virtual void CalcCamera(float Dt, FMinimalViewInfo& View) override;
    virtual void Landed(const FHitResult& Hit) override;
    void Command(const FString& Id, bool Preview=false);
    void ActionKey(FKey Key);
    void ResetLab();
    void PlayBase(const FString& Id, bool PreservePhase=false);
    void SetTeam();
    void SetFace(const FString& Id);
    void UpdateCrowd(bool Crowd);
    void ApplyTeam();
    FSample Sample(const FTrack& Track) const;
    FMix Mix;
    TMap<FString,FClip> Clips;
    TArray<FString> ClipList, Morphs, FaceEntries;
    TMap<FString,float> FaceValues;
    FString LastEvent="Standing by", Condition="Normal", FaceLabel="Neutral";
    FString DisplayClip() const;
    FTrack Base, Previous, Upper, Impact;
    double Rate=1, AimYaw=0, AimPitch=0, Facing=0;
    int32 CameraMode=0, LOD=0, Team=0, ViewTab=0;
    bool bSearch=false,bBones=false,bTen=false,bHelp=false,bDemo=false,bWounded=false,bAiming=false,bGallery=false,bTargetMove=false;
    FString Query;
    int32 Page=0;
    bool bNormals=false;
    bool bReplica=false;
    int32 InstanceNo=0;
    UPROPERTY() TArray<TObjectPtr<UAnimSequence>> Assets;
    UPROPERTY() TObjectPtr<UAudioComponent> Voice;
    UPROPERTY() TObjectPtr<USoundWave> Speech;
    UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> Signal;
    UPROPERTY() TArray<TObjectPtr<ALabOperative>> Replicas;
private:
    void LoadInventory();
    void Move(float Dt);
    void Controls(float Dt);
    void Advance(FTrack& Track,float Dt,bool AllowTransition);
    void Complete(const FString& Id);
    void Event(const FString& Id,const FMark& Mark);
    void Animate(float Dt);
    void Demo(float Dt);
    void LogBenchmark(float Dt);
    bool Terminal() const;
    bool Mobile() const;
    FString Locomotion(const FVector& Velocity) const;
    FTrack NewTrack(const FString& Id);
    TArray<TMap<FString,float>> SpeechFrames;
    TArray<double> BenchFrames;
    double BlendClock=1, UpperWeight=0, UpperTail=0, HitTail=0, Speed=0, DemoClock=0, BenchClock=0;
    int32 DemoStep=0, BenchStage=0, Slash=0, HitIndex=0, DisableIndex=0;
    bool bBenchmark=false,bLock=false,bDead=false,bGrounding=false,bDash=false,bAirborne=false;
    FString Family, Phase, UpperFadeId;
    float TurnAmount=0, CaptureClock=0;
    bool bBeaconPlaced=false;
    FTransform PlacedBeacon=FTransform::Identity;
    int32 CaptureStep=0;
    bool bCapture=false;
    FString FilmDir;
    int32 FilmFrame=-15;
    int32 FilmLength=480;
    void RecordFilmFrame();
    bool bGroundProbe=false;
    int32 GroundRoute=0;
    double GroundElapsed=0,GroundMax=0;
    void CheckTerrain(float Dt);
    FVector DemoMove=FVector::ZeroVector;
    FRotator CameraRot=FRotator::ZeroRotator;
};

UCLASS()
class ALabMode : public AGameModeBase {
    GENERATED_BODY()
public:
    ALabMode();
    virtual void BeginPlay() override;
    virtual void Tick(float Dt) override;
    void PlaceRoom();
    void MoveTarget(bool Enabled) { bMoving=Enabled; }
private:
    UPROPERTY() TArray<TObjectPtr<AActor>> Targets;
    TArray<FVector> TargetBases;
    bool bMoving=false;
    float TargetTime=0;
};
UCLASS()
class ALabHud : public AHUD {
    GENERATED_BODY()
public:
    virtual void DrawHUD() override;
    virtual void NotifyHitBoxClick(FName BoxName) override;
private:
    float S=1;
    void Text(const FString& Content,float X,float Y,float Size,FLinearColor Color);
    void Rect(float X,float Y,float W,float H,FLinearColor Color);
    void Button(FName Action,const FString& Label,float X,float Y,float W,float H,bool Selected=false);
    TArray<FString> Results;
};
UCLASS()
class ULabViewport : public UGameViewportClient {
    GENERATED_BODY()
public:
    virtual bool InputChar(FViewport* Viewport,int32 ControllerId,TCHAR Character) override;
    virtual bool InputKey(const FInputKeyEventArgs& Args) override;
};
