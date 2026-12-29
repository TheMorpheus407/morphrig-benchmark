#line 2 "MorphTargetActor.cpp" // __FILE__ without the build machine's directories
#include "MorphTargetActor.h"

#include "Components/StaticMeshComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/ConstructorHelpers.h"

AMorphTargetActor::AMorphTargetActor()
{
	PrimaryActorTick.bCanEverTick = true;
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Sphere(TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cylinder(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	Ball = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Ball"));
	Ball->SetStaticMesh(Sphere.Object);
	Ball->SetRelativeScale3D(FVector(0.3f));
	Ball->SetMobility(EComponentMobility::Movable);
	Ball->SetCollisionProfileName(TEXT("BlockAllDynamic"));
	Ball->SetCollisionResponseToChannel(ECC_Pawn, ECR_Ignore);
	RootComponent = Ball;
	Post = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Post"));
	Post->SetStaticMesh(Cylinder.Object);
	Post->SetupAttachment(Ball);
	Post->SetUsingAbsoluteScale(true);
	Post->SetCollisionEnabled(ECollisionEnabled::NoCollision);
}

void AMorphTargetActor::BeginPlay()
{
	Super::BeginPlay();
	if (UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/MorphRig/Materials/M_Room.M_Room")))
	{
		Material = UMaterialInstanceDynamic::Create(Base, this);
		Ball->SetMaterial(0, Material);
		Post->SetMaterial(0, Base);
	}
}

void AMorphTargetActor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	FlashTime = FMath::Max(0.f, FlashTime - DeltaSeconds);
	const float Height = GetActorLocation().Z;
	Post->SetWorldLocation(GetActorLocation() - FVector(0.f, 0.f, Height * 0.5f));
	Post->SetWorldScale3D(FVector(0.04f, 0.04f, FMath::Max(0.01f, Height / 100.f)));
	if (Material)
	{
		const FLinearColor Base = bSelected ? FLinearColor(0.9f, 0.55f, 0.05f) : FLinearColor(0.35f, 0.08f, 0.06f);
		Material->SetVectorParameterValue(TEXT("Color"), FlashTime > 0.f ? FLinearColor(3.f, 3.f, 3.f) : Base);
	}
}
