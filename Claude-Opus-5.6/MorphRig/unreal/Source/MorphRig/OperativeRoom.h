// MORPHRIG - neutral demonstration room, movable targets, prop station and the simple effect pieces driven by animation markers.
#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "OperativeRoom.generated.h"

class UStaticMeshComponent;
class UStaticMesh;
class UTextRenderComponent;
class UMaterialInstanceDynamic;
class AOperativeCharacter;
struct FOperativeEvent;

/** Target on a rail. Flashes when a blade contact, shot or cast reaches it. */
UCLASS()
class MORPHRIG_API AOperativeTarget : public AActor
{
	GENERATED_BODY()
public:
	AOperativeTarget();
	virtual void BeginPlay() override;
	virtual void Tick(float Dt) override;
	virtual float TakeDamage(float Amount, struct FDamageEvent const& Event, AController* By, AActor* Causer) override;
	UPROPERTY(EditAnywhere, Category = "Operative") FVector RailA = FVector::ZeroVector;
	UPROPERTY(EditAnywhere, Category = "Operative") FVector RailB = FVector(0, 300, 0);
	UPROPERTY(EditAnywhere, Category = "Operative") float Speed = 90.f;
	UPROPERTY(EditAnywhere, Category = "Operative") bool bMoving = true;
	int32 Hits = 0; float Along = 0.f;
	FVector AimPoint() const { return GetActorLocation() + FVector(0, 0, 128); }
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Plate;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Post;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> Mid;
	float Flash = 0.f, Dir = 1.f;
};

UCLASS()
class MORPHRIG_API AOperativeRoom : public AActor
{
	GENERATED_BODY()
public:
	AOperativeRoom();
	virtual void OnConstruction(const FTransform& T) override;
	virtual void BeginPlay() override;
	UPROPERTY() TArray<TObjectPtr<AOperativeTarget>> Targets;
	void SetTargetsMoving(bool b);
	void SetGridScroll(const FVector& Offset);
	static AOperativeRoom* Find(const UWorld* W);
	// stations (world space)
	/** close-ups of the face put the whole shadow map on the first metres, so lips and lids cast clean shadows */
	void SetCloseUp(bool b);
	static const FVector Viewer, Station, RampFoot, StepsFoot, Plateau, Ledge;
	static constexpr float PlateauHeight = 120.f, LedgeHeight = 390.f;
private:
	UPROPERTY() TObjectPtr<UStaticMesh> Cube; UPROPERTY() TObjectPtr<UStaticMesh> Cylinder;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Boxes; UPROPERTY() TArray<TObjectPtr<UTextRenderComponent>> Labels; UPROPERTY() TObjectPtr<UStaticMeshComponent> Beacon; UPROPERTY() TObjectPtr<UStaticMeshComponent> Cell; UPROPERTY() TArray<TObjectPtr<UMaterialInstanceDynamic>> FloorMids;
	TArray<FLinearColor> Colors; TArray<float> Grids;
	UStaticMeshComponent* Box(const TCHAR* Name, const FVector& Center, const FVector& Size, const FRotator& R, const FLinearColor& Color, float Grid, bool bCylinder = false);
	void Label(const TCHAR* Name, const FString& Text, const FVector& P, float Yaw, float Size, bool bFlat);
};

/** Placed deployable: the same mesh that hangs on the belt. */
UCLASS()
class MORPHRIG_API AOperativeBeacon : public AActor
{
	GENERATED_BODY()
public:
	AOperativeBeacon(); virtual void Tick(float Dt) override; void Setup(bool bTeamB, const FLinearColor& C);
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Mesh; UPROPERTY() TObjectPtr<UStaticMeshComponent> Ring; UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> Mid; float T = 0.f;
};

/** One short-lived glow shape. */
UCLASS()
class MORPHRIG_API AOperativeFxPiece : public AActor
{
	GENERATED_BODY()
public:
	AOperativeFxPiece(); virtual void Tick(float Dt) override;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Mesh; UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> Mid;
	float Life = .2f, Age = 0.f, Gain = 6.f; FVector From = FVector::OneVector, To = FVector::OneVector, Velocity = FVector::ZeroVector; TWeakObjectPtr<AActor> Victim; FVector EndPoint = FVector::ZeroVector; bool bShot = false; TFunction<void()> OnEnd;
	void Init(UStaticMesh* M, const FLinearColor& C, float InGain, float InLife, const FVector& S0, const FVector& S1, float Core);
};

/** Listens to one character and turns markers and states into visible effects. */
UCLASS()
class MORPHRIG_API AOperativeFx : public AActor
{
	GENERATED_BODY()
public:
	AOperativeFx(); void Bind(AOperativeCharacter* C); virtual void Tick(float Dt) override; void Clear();
	int32 Shots = 0; TWeakObjectPtr<AOperativeBeacon> Placed;
private:
	TWeakObjectPtr<AOperativeCharacter> Owner_; UPROPERTY() TObjectPtr<UStaticMesh> Sphere; UPROPERTY() TObjectPtr<UStaticMesh> Cyl; UPROPERTY() TObjectPtr<UStaticMesh> CubeM; UPROPERTY() TObjectPtr<UStaticMesh> PlaneM;
	UPROPERTY() TObjectPtr<UStaticMeshComponent> Beam; UPROPERTY() TObjectPtr<UStaticMeshComponent> Orb; UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> Holo; UPROPERTY() TObjectPtr<UStaticMeshComponent> Disc; UPROPERTY() TArray<TObjectPtr<UMaterialInstanceDynamic>> Mids; float OrbSize = 0.f, HoloW = 0.f, BeamW = 0.f, Clock = 0.f; bool bHolo = false; float TapFlash = 0.f; FVector TrailA = FVector::ZeroVector, TrailB = FVector::ZeroVector; bool bTrail = false;
	void OnEvent(AOperativeCharacter* C, FName State, const FOperativeEvent& E, uint32 Play);
	AOperativeFxPiece* Piece(UStaticMesh* M, const FVector& P, const FRotator& R, float Gain, float Life, const FVector& S0, const FVector& S1, float Core = .5f);
	void Shoot(const FVector& From, float Size, float Speed); UStaticMeshComponent* Comp(const TCHAR* N);
};
