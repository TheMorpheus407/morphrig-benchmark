#include "ShowcaseGameMode.h"
#include "OperativeCharacter.h"
#include "ShowcaseHUD.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkeletalMeshSocket.h"
#include "Engine/SkyLight.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/ConstructorHelpers.h"

void AShowcasePlayerController::BeginPlay()
{
	Super::BeginPlay();
	bShowMouseCursor = true;
	bEnableClickEvents = true;
	bEnableMouseOverEvents = true;
	FInputModeGameAndUI Mode;
	Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	Mode.SetHideCursorDuringCapture(false);
	SetInputMode(Mode);
}

AShowcaseGameMode::AShowcaseGameMode()
{
	DefaultPawnClass = AOperativeCharacter::StaticClass();
	PlayerControllerClass = AShowcasePlayerController::StaticClass();
	HUDClass = AShowcaseHUD::StaticClass();

	static ConstructorHelpers::FObjectFinder<UStaticMesh> CubeFinder(TEXT("/Engine/BasicShapes/Cube.Cube"));
	if (CubeFinder.Succeeded()) CachedCubeMesh = CubeFinder.Object;

	static ConstructorHelpers::FObjectFinder<UStaticMesh> SphereFinder(TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	if (SphereFinder.Succeeded()) CachedSphereMesh = SphereFinder.Object;
}

void AShowcaseGameMode::BeginPlay()
{
	Super::BeginPlay();
	BuildNeutralShowcaseRoom();
}

AActor* AShowcaseGameMode::SpawnRoomBlock(const FString& Label, const FVector& Loc, const FRotator& Rot, const FVector& SizeCm, const FLinearColor& Color)
{
	UStaticMesh* CubeMesh = CachedCubeMesh ? CachedCubeMesh.Get() : LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	UMaterialInterface* BaseMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/M_Operative_Clay.M_Operative_Clay"));
	if (!BaseMat)
	{
		BaseMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	}
	if (!CubeMesh) return nullptr;

	FActorSpawnParameters SP;
	SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	AActor* Block = GetWorld()->SpawnActor<AActor>(AActor::StaticClass(), Loc, Rot, SP);
	if (!Block) return nullptr;

	UStaticMeshComponent* SMC = NewObject<UStaticMeshComponent>(Block);
	SMC->RegisterComponent();
	SMC->SetStaticMesh(CubeMesh);
	SMC->SetWorldLocationAndRotation(Loc, Rot);
	SMC->SetWorldScale3D(SizeCm / 100.0f); // BasicShapes/Cube is 100 cm
	SMC->SetCollisionProfileName(TEXT("BlockAll"));
	if (BaseMat)
	{
		if (UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(BaseMat, Block))
		{
			MID->SetVectorParameterValue(TEXT("BaseColor"), Color);
			SMC->SetMaterial(0, MID);
		}
	}
	Block->SetRootComponent(SMC);
	return Block;
}

void AShowcaseGameMode::BuildNeutralShowcaseRoom()
{
	// 1) Neutral Studio Floor (40 m x 40 m, top surface at exact Z = 0.0 cm!)
	SpawnRoomBlock(TEXT("Floor"), FVector(0.0f, 0.0f, -25.0f), FRotator::ZeroRotator, FVector(4000.0f, 4000.0f, 50.0f), FLinearColor(0.18f, 0.19f, 0.21f, 1.0f));

	// Subtle calibration floor strips at 2 m spacing so foot speed & 200 cm dash distance are visually verifiable!
	for (int32 i = -4; i <= 4; ++i)
	{
		const float Pos = (float)i * 200.0f;
		SpawnRoomBlock(TEXT("GridX"), FVector(Pos, 0.0f, 0.1f), FRotator::ZeroRotator, FVector(3.0f, 1800.0f, 0.3f), FLinearColor(0.28f, 0.31f, 0.36f, 1.0f));
		SpawnRoomBlock(TEXT("GridY"), FVector(0.0f, Pos, 0.1f), FRotator::ZeroRotator, FVector(1800.0f, 3.0f, 0.3f), FLinearColor(0.28f, 0.31f, 0.36f, 1.0f));
	}

	// 2) Exact 20-Degree Calibration Ramp (starts at X=280 cm, Y=260 cm, climbs smoothly to Z=110 cm + flat top deck)
	// Pitch = +20 deg tilts +X end upward smoothly!
	SpawnRoomBlock(TEXT("Ramp20Deg"), FVector(450.0f, 280.0f, 48.0f), FRotator(20.0f, 0.0f, 0.0f), FVector(340.0f, 220.0f, 20.0f), FLinearColor(0.24f, 0.27f, 0.32f, 1.0f));
	SpawnRoomBlock(TEXT("RampDeck"), FVector(710.0f, 280.0f, 53.0f), FRotator::ZeroRotator, FVector(220.0f, 220.0f, 106.0f), FLinearColor(0.22f, 0.25f, 0.30f, 1.0f));

	// 3) Exact 20 cm Step Calibration Staircase (5 steps: 20, 40, 60, 80, 100 cm high, Y=-280 cm!)
	for (int32 s = 0; s < 5; ++s)
	{
		const float StepH = 20.0f * (float)(s + 1);
		const float StepX = 320.0f + (float)s * 48.0f;
		SpawnRoomBlock(
			FString::Printf(TEXT("Step20cm_%d"), s + 1),
			FVector(StepX, -280.0f, StepH * 0.5f),
			FRotator::ZeroRotator,
			FVector(48.0f, 220.0f, StepH),
			FLinearColor(0.25f + 0.02f * s, 0.27f + 0.02f * s, 0.31f + 0.02f * s, 1.0f));
	}
	SpawnRoomBlock(TEXT("StairLanding"), FVector(620.0f, -280.0f, 50.0f), FRotator::ZeroRotator, FVector(160.0f, 220.0f, 100.0f), FLinearColor(0.24f, 0.26f, 0.30f, 1.0f));

	// 4) Prop-Contact Station Pad (X=160 cm, Y=0 cm — clearly marked floor pad for deploy & reload inspection)
	SpawnRoomBlock(TEXT("PropPad"), FVector(160.0f, 0.0f, 1.0f), FRotator::ZeroRotator, FVector(130.0f, 130.0f, 2.0f), FLinearColor(0.14f, 0.32f, 0.38f, 1.0f));

	// 5) Movable Aim Target Orb (starts ahead-right at X=340 cm, Y=115 cm, Z=145 cm; Arrow keys move it!)
	UStaticMesh* SphereMesh = CachedSphereMesh ? CachedSphereMesh.Get() : LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	UMaterialInterface* TargetMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/MI_Operative_TeamAccent.MI_Operative_TeamAccent"));
	if (SphereMesh)
	{
		FActorSpawnParameters SP;
		SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		MovableAimTarget = GetWorld()->SpawnActor<AActor>(AActor::StaticClass(), FVector(340.0f, 115.0f, 145.0f), FRotator::ZeroRotator, SP);
		if (MovableAimTarget)
		{
			UStaticMeshComponent* SMC = NewObject<UStaticMeshComponent>(MovableAimTarget);
			SMC->RegisterComponent();
			SMC->SetStaticMesh(SphereMesh);
			SMC->SetWorldLocation(FVector(340.0f, 115.0f, 145.0f));
			SMC->SetWorldScale3D(FVector(0.24f, 0.24f, 0.24f));
			SMC->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			if (TargetMat) SMC->SetMaterial(0, TargetMat);
			MovableAimTarget->SetRootComponent(SMC);
		}
	}

	// 5b) Subtle Neutral Studio Cyclorama Perimeter Walls (prevents harsh void-black background!)
	const FLinearColor WallCol(0.18f, 0.20f, 0.24f, 1.0f);
	SpawnRoomBlock(TEXT("WallNorth"), FVector( 1600.0f,     0.0f, 600.0f), FRotator::ZeroRotator, FVector(40.0f, 3240.0f, 1200.0f), WallCol);
	SpawnRoomBlock(TEXT("WallSouth"), FVector(-1600.0f,     0.0f, 600.0f), FRotator::ZeroRotator, FVector(40.0f, 3240.0f, 1200.0f), WallCol);
	SpawnRoomBlock(TEXT("WallEast"),  FVector(    0.0f,  1600.0f, 600.0f), FRotator::ZeroRotator, FVector(3240.0f, 40.0f, 1200.0f), WallCol);
	SpawnRoomBlock(TEXT("WallWest"),  FVector(    0.0f, -1600.0f, 600.0f), FRotator::ZeroRotator, FVector(3240.0f, 40.0f, 1200.0f), WallCol);

	// 6) Neutral 3-Point Studio Lighting + Soft Floor Bounce (explicit Movable DirectionalLightComponents so rotations apply cleanly!)
	FActorSpawnParameters LP;
	LP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;

	auto SpawnStudioDirLight = [&](const TCHAR* Name, const FRotator& WorldRot, float Intensity, const FLinearColor& Col, bool bShadows)
	{
		AActor* LA = GetWorld()->SpawnActor<AActor>(AActor::StaticClass(), FVector(0.0f, 0.0f, 500.0f), WorldRot, LP);
		if (!LA) return;
		UDirectionalLightComponent* DLC = NewObject<UDirectionalLightComponent>(LA);
		DLC->SetMobility(EComponentMobility::Movable);
		DLC->SetIntensity(Intensity);
		DLC->SetLightColor(Col);
		DLC->SetCastShadows(bShadows);
		DLC->SetWorldLocationAndRotation(FVector(0.0f, 0.0f, 500.0f), WorldRot);
		DLC->RegisterComponent();
		LA->SetRootComponent(DLC);
		UE_LOG(LogTemp, Log, TEXT("MorphRig StudioLight %s: Dir=%s Int=%.2f Shadows=%d"),
			Name, *DLC->GetForwardVector().ToCompactString(), Intensity, bShadows ? 1 : 0);
	};

	// Character faces +X: Yaw=-145 shines FROM front-right (+X, +Y) ONTO face; Yaw=+145 shines FROM front-left (+X, -Y) ONTO face!
	SpawnStudioDirLight(TEXT("KeyFrontRight"), FRotator(-30.0f, -145.0f, 0.0f), 2.8f, FLinearColor(1.00f, 0.98f, 0.95f), true);
	SpawnStudioDirLight(TEXT("FillFrontLeft"), FRotator(-10.0f,  145.0f, 0.0f), 1.65f, FLinearColor(0.88f, 0.94f, 1.00f), false);
	SpawnStudioDirLight(TEXT("FloorBounce"),   FRotator( 18.0f,  180.0f, 0.0f), 0.70f, FLinearColor(0.95f, 0.96f, 0.99f), false);
	SpawnStudioDirLight(TEXT("RimBack"),       FRotator(-24.0f,   20.0f, 0.0f), 1.35f, FLinearColor(0.86f, 0.95f, 1.00f), false);

	if (ASkyLight* Sky = GetWorld()->SpawnActor<ASkyLight>(ASkyLight::StaticClass(), FVector(0, 0, 600), FRotator::ZeroRotator, LP))
	{
		if (USkyLightComponent* SLC = Sky->GetLightComponent())
		{
			SLC->SetMobility(EComponentMobility::Movable);
			SLC->bLowerHemisphereIsBlack = false;
			SLC->LowerHemisphereColor = FLinearColor(0.28f, 0.30f, 0.34f, 1.0f);
			SLC->SetIntensity(0.75f);
			SLC->SetLightColor(FLinearColor(0.88f, 0.91f, 0.96f));
			SLC->RecaptureSky();
		}
	}
}

FVector AShowcaseGameMode::GetMovableAimTargetLocation() const
{
	return MovableAimTarget ? MovableAimTarget->GetActorLocation() : FVector(360.0f, 0.0f, 145.0f);
}

void AShowcaseGameMode::MoveAimTargetBy(const FVector& Delta)
{
	if (!MovableAimTarget) return;
	FVector Loc = MovableAimTarget->GetActorLocation() + Delta;
	Loc.Y = FMath::Clamp(Loc.Y, -450.0f, 450.0f);
	Loc.Z = FMath::Clamp(Loc.Z, 25.0f, 340.0f);
	MovableAimTarget->SetActorLocation(Loc);
}

void AShowcaseGameMode::AddNamedSocket(USkeletalMesh* Mesh, FName SocketName, FName BoneName, FVector RelLocation)
{
#if WITH_EDITOR
	if (!Mesh) return;
	if (Mesh->FindSocket(SocketName) != nullptr) return;
	USkeletalMeshSocket* Sock = NewObject<USkeletalMeshSocket>(Mesh);
	Sock->SocketName = SocketName;
	Sock->BoneName = BoneName;
	Sock->RelativeLocation = RelLocation;
	Sock->RelativeRotation = FRotator::ZeroRotator;
	Sock->RelativeScale = FVector::OneVector;
	Mesh->AddSocket(Sock, true);
#endif
}
