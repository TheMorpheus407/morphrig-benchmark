#include "OperativeShowcase.h"
#include "OperativeAnimInstance.h"
#include "OperativeData.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SceneComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/PostProcessComponent.h"
#include "Components/AudioComponent.h"
#include "Camera/CameraComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Materials/MaterialInterface.h"
#include "Animation/AnimSequence.h"
#include "Sound/SoundWave.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Misc/FileHelper.h"
#include "Misc/App.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformMemory.h"
#include "UnrealClient.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Containers/Ticker.h"

static const TCHAR* ClipIdAt(int32 i) { return GOperativeClips[i].Id; }

static FString GetClipLayer(int32 idx)
{
	return idx >= 0 ? FString(GOperativeClips[idx].Layer) : FString();
}
static FString GetClipForm(int32 idx)
{
	return idx >= 0 ? FString(GOperativeClips[idx].Form) : FString();
}

AOperativeShowcase::AOperativeShowcase()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PrePhysics;
	bFindCameraComponentWhenViewTarget = false;
	RootScene = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent = RootScene;
	Capsule = CreateDefaultSubobject<UCapsuleComponent>(TEXT("Capsule"));
	Capsule->InitCapsuleSize(30.f, 90.f);
	Capsule->SetupAttachment(RootScene);
	Capsule->SetRelativeLocation(FVector(0, 0, 90.f));
	Capsule->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	MeshComp = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("OperativeMesh"));
	MeshComp->SetupAttachment(RootScene);
	MeshComp->SetRelativeLocation(FVector(0, 0, 0));
	MeshComp->SetRelativeRotation(FRotator(0, -90.f, 0));
	MeshComp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("ShowcaseCamera"));
	Camera->SetupAttachment(RootScene);
	Camera->SetRelativeLocation(FVector(-300, 80, 180));
	Camera->FieldOfView = 55.f;
	Camera->bUsePawnControlRotation = false;
	SunLight = CreateDefaultSubobject<UDirectionalLightComponent>(TEXT("Sun"));
	SunLight->SetupAttachment(RootScene);
	SunLight->SetRelativeRotation(FRotator(-45.f, 145.f, 0.f));
	SunLight->SetIntensity(5.5f);
	SunLight->SetLightColor(FLinearColor(1.f, 0.96f, 0.9f));
	SunLight->SetMobility(EComponentMobility::Movable);
	KeyLight = CreateDefaultSubobject<UPointLightComponent>(TEXT("KeyLight"));
	KeyLight->SetupAttachment(RootScene);
	KeyLight->SetRelativeLocation(FVector(220, -160, 240));
	KeyLight->SetIntensity(7000.f);
	KeyLight->SetAttenuationRadius(1200.f);
	KeyLight->SetLightColor(FLinearColor(1.f, 0.86f, 0.72f));
	KeyLight->SetMobility(EComponentMobility::Movable);
	KeyLight->SetCastShadows(false);
	FillLight = CreateDefaultSubobject<UPointLightComponent>(TEXT("FillLight"));
	FillLight->SetupAttachment(RootScene);
	FillLight->SetRelativeLocation(FVector(-140, 200, 200));
	FillLight->SetIntensity(4500.f);
	FillLight->SetAttenuationRadius(1200.f);
	FillLight->SetLightColor(FLinearColor(0.55f, 0.75f, 1.f));
	FillLight->SetMobility(EComponentMobility::Movable);
	FillLight->SetCastShadows(false);
	RimLight = CreateDefaultSubobject<UPointLightComponent>(TEXT("RimLight"));
	RimLight->SetupAttachment(RootScene);
	RimLight->SetRelativeLocation(FVector(-240, -120, 230));
	RimLight->SetIntensity(5000.f);
	RimLight->SetAttenuationRadius(1200.f);
	RimLight->SetLightColor(FLinearColor(0.45f, 0.9f, 1.f));
	RimLight->SetMobility(EComponentMobility::Movable);
	RimLight->SetCastShadows(false);
	PostProcess = CreateDefaultSubobject<UPostProcessComponent>(TEXT("PostProcess"));
	PostProcess->SetupAttachment(RootScene);
	PostProcess->bUnbound = true;
	PostProcess->Settings.bOverride_AutoExposureMethod = true;
	PostProcess->Settings.AutoExposureMethod = AEM_Manual;
	PostProcess->Settings.bOverride_AutoExposureBias = true;
	PostProcess->Settings.AutoExposureBias = 0.9f;
	PostProcess->Settings.bOverride_AutoExposureApplyPhysicalCameraExposure = true;
	PostProcess->Settings.AutoExposureApplyPhysicalCameraExposure = false;
	PostProcess->Settings.bOverride_BloomIntensity = true;
	PostProcess->Settings.BloomIntensity = 0.45f;
	PostProcess->Settings.bOverride_AmbientOcclusionIntensity = true;
	PostProcess->Settings.AmbientOcclusionIntensity = 0.7f;
}

void AOperativeShowcase::BuildClipTables()
{
	ClipSeqs.SetNum(GOperativeClipCount);
	for (int32 i = 0; i < GOperativeClipCount; ++i)
	{
		FString Id = GOperativeClips[i].Id;
		FString Path = FString::Printf(TEXT("/Game/Operative/Animations/%s.%s"), *Id, *Id);
		ClipSeqs[i] = LoadObject<UAnimSequence>(nullptr, *Path);
		if (!ClipSeqs[i])
		{
			UE_LOG(LogTemp, Warning, TEXT("SHOWCASE missing clip %s"), *Path);
		}
	}
	FacePresetNames.Reset();
	for (int32 i = 0; i < GOperativeFacePresetCount; ++i) FacePresetNames.Add(FString(GOperativeFacePresets[i].Name));
	VisemeNames.Reset();
	for (int32 i = 0; i < GOperativeVisemeCount; ++i) VisemeNames.Add(FString(GOperativeVisemeNames[i]));
	// collect all morph names referenced anywhere
	TSet<FName> MorphSet;
	for (int32 i = 0; i < GFaceTrackCount; ++i) MorphSet.Add(FName(GFaceTracks[i].Morph));
	for (int32 i = 0; i < GOperativeFacePresetCount; ++i)
	{
		const auto& P = GOperativeFacePresets[i];
		for (int32 k = 0; k < P.WeightCount; ++k) MorphSet.Add(FName(GOperativeMorphWeights[P.WeightStart + k].Morph));
	}
	for (int32 i = 0; i < GOperativeVisemeCount; ++i) MorphSet.Add(FName(GOperativeVisemeNames[i]));
	for (int32 i = 0; i < GOperativePanelMorphCount; ++i) MorphSet.Add(FName(GOperativePanelMorphs[i]));
	AllMorphNames = MorphSet.Array();
}

int32 AOperativeShowcase::FindClipIndex(const FString& Id) const
{
	for (int32 i = 0; i < GOperativeClipCount; ++i)
	{
		if (Id.Equals(GOperativeClips[i].Id, ESearchCase::IgnoreCase)) return i;
	}
	return -1;
}

void AOperativeShowcase::RebuildBrowserMatches()
{
	FString NormSearch = BrowserSearch.ToLower();
	NormSearch.ReplaceInline(TEXT("_"), TEXT(""));
	NormSearch.ReplaceInline(TEXT(" "), TEXT(""));
	BrowserMatches.Reset();
	for (int32 i = 0; i < GOperativeClipCount; ++i)
	{
		FString Id = GOperativeClips[i].Id;
		if (NormSearch.IsEmpty()) { BrowserMatches.Add(Id); continue; }
		FString IdNorm = Id.ToLower();
		IdNorm.ReplaceInline(TEXT("_"), TEXT(""));
		IdNorm.ReplaceInline(TEXT(" "), TEXT(""));
		if (IdNorm.Contains(NormSearch)) BrowserMatches.Add(Id);
	}
	if (BrowserMatches.Num() == 0) BrowserSelection = 0;
	else BrowserSelection = FMath::Clamp(BrowserSelection, 0, BrowserMatches.Num() - 1);
}

FString AOperativeShowcase::GetBrowserSelectedId() const
{
	if (BrowserMatches.Num() == 0) return FString();
	return BrowserMatches[FMath::Clamp(BrowserSelection, 0, BrowserMatches.Num() - 1)];
}

void AOperativeShowcase::BuildRoom()
{
	// Load basic meshes
	CubeMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	SphereMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	CylinderMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	PlaneMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	PowerCellMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Operative/Meshes/PowerCell.PowerCell"));
	BeaconMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Operative/Meshes/Beacon.Beacon"));
	CyanMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/M_Accent_Cyan.M_Accent_Cyan"));
	AmberMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/M_Accent_Amber.M_Accent_Amber"));
	RoomFloorMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/M_RoomFloor.M_RoomFloor"));
	if (!RoomFloorMat) RoomFloorMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/M_Armor.M_Armor"));
	RoomWallMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/M_RoomWall.M_RoomWall"));
	if (!RoomWallMat) RoomWallMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/M_Suit.M_Suit"));
	TargetMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/M_Target.M_Target"));
	if (!TargetMat) TargetMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/M_CyberMetal.M_CyberMetal"));
	AccentMatBase = CyanMat;

	// Floor, backdrop walls, grid lines
	AddBox(TEXT("Floor"), FVector(0, 0, -10), FVector(1800, 1600, 20), FRotator::ZeroRotator, RoomFloorMat, true, &RoomComponents);
	AddBox(TEXT("BackWall"), FVector(-820, 0, 260), FVector(20, 1700, 540), FRotator::ZeroRotator, RoomWallMat, false, &RoomComponents);
	AddBox(TEXT("SideWallL"), FVector(0, -820, 260), FVector(1700, 20, 540), FRotator::ZeroRotator, RoomWallMat, false, &RoomComponents);
	AddBox(TEXT("SideWallR"), FVector(0, 820, 260), FVector(1700, 20, 540), FRotator::ZeroRotator, RoomWallMat, false, &RoomComponents);
	// Arena accent strips
	AddBox(TEXT("ArenaLine1"), FVector(0, -430, 1), FVector(1000, 4, 2), FRotator::ZeroRotator, AccentMatBase, false, &RoomComponents);
	AddBox(TEXT("ArenaLine2"), FVector(0, 430, 1), FVector(1000, 4, 2), FRotator::ZeroRotator, AccentMatBase, false, &RoomComponents);
	// Ramp: 20 degree, rises toward +X, x range [-620,-220], y [-160,160]
	AddBox(TEXT("Ramp"), FVector(-420, 0, 72.8f), FVector(425.7f, 320, 14), FRotator(20.f, 0, 0), RoomFloorMat, false, &RoomComponents);
	AddBox(TEXT("RampEdgeL"), FVector(-420, -162, 78.8f), FVector(425.7f, 4, 6), FRotator(20.f, 0, 0), AccentMatBase, false, &RoomComponents);
	AddBox(TEXT("RampEdgeR"), FVector(-420, 162, 78.8f), FVector(425.7f, 4, 6), FRotator(20.f, 0, 0), AccentMatBase, false, &RoomComponents);
	// Steps: 5 x 20cm steps rising toward +X, x [220,420], y [-120,120]
	for (int32 i = 0; i < 5; ++i)
	{
		float Top = 20.f * (i + 1);
		AddBox(FString::Printf(TEXT("Step%d"), i), FVector(240.f + 40.f * i, 0, Top * 0.5f),
			FVector(40.f, 240.f, Top), FRotator::ZeroRotator, RoomFloorMat, false, &RoomComponents);
		AddBox(FString::Printf(TEXT("StepEdge%d"), i), FVector(240.f + 40.f * i, -121.f, Top + 0.4f),
			FVector(40.f, 3.f, 2.f), FRotator::ZeroRotator, AccentMatBase, false, &RoomComponents);
	}
	// Prop-contact station table near spawn
	AddBox(TEXT("StationTop"), FVector(40, 320, 82), FVector(180, 130, 8), FRotator::ZeroRotator, RoomWallMat, false, &StationComponents);
	for (int32 sx = 0; sx < 4; ++sx)
	{
		float lx = (sx < 2) ? -70.f : 70.f;
		float ly = (sx % 2 == 0) ? -45.f : 45.f;
		AddBox(FString::Printf(TEXT("StationLeg%d"), sx), FVector(40 + lx, 320 + ly, 42), FVector(10, 10, 84), FRotator::ZeroRotator, TargetMat, false, &StationComponents);
	}
	// static power cell + beacon on table
	auto MakeProp = [&](UStaticMesh* Mesh, FVector Loc, FRotator Rot, UMaterialInterface* Mat, TArray<TObjectPtr<UStaticMeshComponent>>* Out)
	{
		if (!Mesh) return;
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
		C->SetStaticMesh(Mesh);
		C->SetupAttachment(RootScene);
		C->SetRelativeLocation(Loc);
		C->SetRelativeRotation(Rot);
		C->RegisterComponent();
		if (Mat) C->SetMaterial(0, Mat);
		if (Out) Out->Add(C);
	};
	MakeProp(PowerCellMesh, FVector(15, 300, 88), FRotator(0, 20, 90), AccentMatBase, &StationComponents);
	MakeProp(BeaconMesh, FVector(70, 340, 86), FRotator(0, -25, 0), TargetMat, &StationComponents);
	// Moving aim targets
	SpawnTarget(FVector(250, -300, 0), FVector(0, 180, 0), 0.0f, 1.0f);
	SpawnTarget(FVector(470, 230, 0), FVector(140, 0, 0), 1.7f, 1.1f);
	SpawnTarget(FVector(650, -80, 0), FVector(0, 220, 0), 3.1f, 1.0f);
	// Tracer + flash FX
	Tracer = NewObject<UStaticMeshComponent>(this);
	if (SphereMesh)
	{
		Tracer->SetStaticMesh(SphereMesh);
		Tracer->SetupAttachment(RootScene);
		Tracer->SetRelativeScale3D(FVector(0.10f, 0.10f, 0.10f));
		Tracer->RegisterComponent();
		Tracer->SetVisibility(false);
		if (CyanMat) Tracer->SetMaterial(0, CyanMat);
	}
	FlashComp = NewObject<UStaticMeshComponent>(this);
	if (SphereMesh)
	{
		FlashComp->SetStaticMesh(SphereMesh);
		FlashComp->SetupAttachment(RootScene);
		FlashComp->SetRelativeScale3D(FVector(0.2f, 0.2f, 0.2f));
		FlashComp->RegisterComponent();
		FlashComp->SetVisibility(false);
		if (CyanMat) FlashComp->SetMaterial(0, CyanMat);
	}
}

UStaticMeshComponent* AOperativeShowcase::AddBox(const FString& Name, const FVector& Loc, const FVector& SizeCm, const FRotator& Rot, UMaterialInterface* Mat, bool bCollide, TArray<TObjectPtr<UStaticMeshComponent>>* OutList)
{
	UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this, *Name);
	C->SetStaticMesh(CubeMesh);
	C->SetupAttachment(RootScene);
	C->SetRelativeLocation(Loc);
	C->SetRelativeRotation(Rot);
	C->SetRelativeScale3D(SizeCm / 100.f);
	C->SetCollisionEnabled(bCollide ? ECollisionEnabled::QueryAndPhysics : ECollisionEnabled::NoCollision);
	C->RegisterComponent();
	if (Mat) C->SetMaterial(0, Mat);
	if (OutList) OutList->Add(C);
	return C;
}

void AOperativeShowcase::SpawnTarget(const FVector& BaseLoc, const FVector& Path, float Phase, float Scale)
{
	USceneComponent* Root = NewObject<USceneComponent>(this);
	Root->SetupAttachment(RootScene);
	Root->SetRelativeLocation(BaseLoc);
	Root->RegisterComponent();
	TargetRoots.Add(Root);
	TargetBase.Add(BaseLoc);
	TargetPath.Add(Path);
	TargetPhase.Add(Phase);
	auto AddPart = [&](UStaticMesh* Mesh, FVector RelLoc, FVector RelScale, UMaterialInterface* Mat)
	{
		if (!Mesh) return;
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
		C->SetStaticMesh(Mesh);
		C->SetupAttachment(Root);
		C->SetRelativeLocation(RelLoc);
		C->SetRelativeScale3D(RelScale * Scale / 100.f);
		C->RegisterComponent();
		if (Mat) C->SetMaterial(0, Mat);
		TargetComponents.Add(C);
	};
	AddPart(CylinderMesh, FVector(0, 0, 50), FVector(60, 60, 100), RoomWallMat);
	AddPart(SphereMesh, FVector(0, 0, 150), FVector(55, 55, 55), TargetMat);
	AddPart(SphereMesh, FVector(0, -28, 155), FVector(16, 6, 16), CyanMat);
}

void AOperativeShowcase::BuildTeamIcon()
{
	// Floating team-identification marker above the head (secondary team option, shape + colour).
	// Cyan team: diamond outline.  Amber team: upward chevron.  Visible from front and side.
	if (!CubeMesh) return;
	auto AddBar = [&](const FVector& Loc, const FRotator& Rot, const FVector& Scale)
	{
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
		C->SetStaticMesh(CubeMesh);
		C->SetupAttachment(RootScene);
		C->SetRelativeLocation(Loc);
		C->SetRelativeRotation(Rot);
		C->SetRelativeScale3D(Scale);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->RegisterComponent();
		C->SetVisibility(false);
		TeamIconComps.Add(C);
	};
	const float H = 208.f;
	// Four diamond bars in the XZ plane, duplicated in the YZ plane so it reads from all sides.
	struct FBar { FVector2D Center; float Angle; };
	const FBar Diamond[4] = { {FVector2D(0.0f, 7.5f), 45.0f}, {FVector2D(5.3f, 2.2f), -45.0f}, {FVector2D(0.0f, -7.5f), 45.0f}, {FVector2D(-5.3f, 2.2f), -45.0f} };
	const FBar Chevron[2] = { {FVector2D(4.2f, 2.5f), 32.0f}, {FVector2D(-4.2f, 2.5f), -32.0f} };
	for (int32 plane = 0; plane < 2; ++plane)
	{
		FRotator PlaneRot(0.f, plane == 0 ? 0.f : 90.f, 0.f);
		for (int32 i = 0; i < 4; ++i)
		{
			FVector Local(Diamond[i].Center.X, 0.f, Diamond[i].Center.Y);
			FRotator R(0.f, 0.f, Diamond[i].Angle); // roll rotates in XZ plane before yaw
			FVector P = PlaneRot.RotateVector(Local);
			FRotator RR = (PlaneRot.Quaternion() * R.Quaternion()).Rotator();
			// tag diamond bars with index < 8
			AddBar(FVector(P.X, P.Y, H), RR, FVector(0.022f, 0.022f, 0.13f));
		}
		for (int32 i = 0; i < 2; ++i)
		{
			FVector Local(Chevron[i].Center.X, 0.f, Chevron[i].Center.Y);
			FRotator R(0.f, 0.f, Chevron[i].Angle);
			FVector P = PlaneRot.RotateVector(Local);
			FRotator RR = (PlaneRot.Quaternion() * R.Quaternion()).Rotator();
			AddBar(FVector(P.X, P.Y, H), RR, FVector(0.024f, 0.024f, 0.12f));
		}
	}
	UpdateTeamIcon();
}

void AOperativeShowcase::UpdateTeamIcon()
{
	UMaterialInterface* Acc = bTeamAmber ? AmberMat : CyanMat;
	for (int32 i = 0; i < TeamIconComps.Num(); ++i)
	{
		UStaticMeshComponent* C = TeamIconComps[i];
		if (!C) continue;
		bool bDiamond = i < 8;
		C->SetVisibility(bOutlineOn && (bTeamAmber ? !bDiamond : bDiamond));
		if (Acc) C->SetMaterial(0, Acc);
	}
}

void AOperativeShowcase::BuildCharacter()
{
	USkeletalMesh* Skel = LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Operative/Meshes/Operative.Operative"));
	if (!Skel) { UE_LOG(LogTemp, Error, TEXT("SHOWCASE missing skeletal mesh")); return; }
	MeshComp->SetSkeletalMeshAsset(Skel);
	MeshComp->SetAnimationMode(EAnimationMode::AnimationBlueprint);
	MeshComp->SetAnimInstanceClass(UOperativeAnimInstance::StaticClass());
	MeshComp->InitAnim(true);
	Anim = Cast<UOperativeAnimInstance>(MeshComp->GetAnimInstance());
	if (!Anim)
	{
		UE_LOG(LogTemp, Warning, TEXT("SHOWCASE anim instance not ready; retry"));
		MeshComp->SetAnimInstanceClass(UOperativeAnimInstance::StaticClass());
		Anim = Cast<UOperativeAnimInstance>(MeshComp->GetAnimInstance());
	}
	// capture material slots for team switching and extra instances
	MatSlots.Reset();
	const TArray<FSkeletalMaterial>& Mats = Skel->GetMaterials();
	for (const FSkeletalMaterial& SM : Mats)
	{
		MatSlots.Add(SM.MaterialInterface);
	}
	CyanMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/M_Accent_Cyan.M_Accent_Cyan"));
	AmberMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Operative/Materials/M_Accent_Amber.M_Accent_Amber"));
	ExtraSlotMats = MatSlots;
	if (ExtraSlotMats.Num() > 4)
	{
		if (CyanMat) ExtraSlotMats[4] = CyanMat;
	}
	ApplyMaterialSet();
	DialogueSound = LoadObject<USoundWave>(nullptr, TEXT("/Game/Operative/Audio/dialogue.dialogue"));
	// default camera & state
	IdleClipId = TEXT("idle_combat");
	if (Anim && ClipSeqs.Num() > 0)
	{
		int32 IdleIdx = FindClipIndex(IdleClipId);
		if (IdleIdx >= 0) Anim->PlayBase(ClipSeqs[IdleIdx], true, 0.f);
	}
}

void AOperativeShowcase::ApplyMaterialSet()
{
	if (!MeshComp) return;
	for (int32 i = 0; i < MatSlots.Num(); ++i)
	{
		if (MatSlots[i]) MeshComp->SetMaterial(i, MatSlots[i]);
	}
	ApplyTeamAccent();
}

void AOperativeShowcase::ApplyTeamAccent()
{
	UMaterialInterface* Acc = bTeamAmber ? AmberMat : CyanMat;
	if (MeshComp && Acc) MeshComp->SetMaterial(4, Acc);
	for (AActor* A : Extras)
	{
		if (AOperativeExtra* E = Cast<AOperativeExtra>(A))
		{
			if (E->MeshComp && Acc) E->MeshComp->SetMaterial(4, Acc);
		}
	}
	if (Tracer)
	{
		if (Acc) Tracer->SetMaterial(0, Acc);
	}
	if (FlashComp && Acc) FlashComp->SetMaterial(0, Acc);
	UpdateTeamIcon();
}

void AOperativeShowcase::ApplyLOD()
{
	int32 Forced = LODIndex + 1;
	if (MeshComp) MeshComp->SetForcedLOD(Forced);
	for (AActor* A : Extras)
	{
		if (AOperativeExtra* E = Cast<AOperativeExtra>(A))
		{
			if (E->MeshComp) E->MeshComp->SetForcedLOD(Forced);
		}
	}
}

void AOperativeShowcase::BeginPlay()
{
	Super::BeginPlay();
	SpawnLocation = GetActorLocation();
	SpawnYaw = GetActorRotation().Yaw;
	// performance-friendly neutral showcase rendering (direct lighting, no Lumen/VSMs)
	auto SetCVarInt = [](const TCHAR* Name, int32 Value)
	{
		if (IConsoleVariable* CVar = IConsoleManager::Get().FindConsoleVariable(Name))
		{
			CVar->Set(Value, ECVF_SetByGameSetting);
			UE_LOG(LogTemp, Display, TEXT("SHOWCASE_CVAR %s=%d"), Name, CVar->GetInt());
		}
	};
	SetCVarInt(TEXT("r.DynamicGlobalIlluminationMethod"), 0);
	SetCVarInt(TEXT("r.ReflectionMethod"), 0);
	SetCVarInt(TEXT("r.Shadow.Virtual.Enable"), 0);
	SetCVarInt(TEXT("r.Lumen.HardwareRayTracing"), 0);
	SetCVarInt(TEXT("r.ScreenPercentage"), 100);
	SetCVarInt(TEXT("r.AntiAliasingMethod"), 2);
	BuildClipTables();
	BuildRoom();
	BuildTeamIcon();
	BuildCharacter();
	// command line modes
	const TCHAR* Cmd = FCommandLine::Get();
	bAutoSequence = FParse::Param(Cmd, TEXT("AutoSequence"));
	bool bAutoPerf = FParse::Param(Cmd, TEXT("AutoPerf"));
	bAutoShot = FParse::Param(Cmd, TEXT("AutoShot")) || FParse::Value(Cmd, TEXT("-AutoShot="), AutoShotPath);
	bAutoQuit = bAutoSequence || bAutoPerf || bAutoShot;
	int32 StartInstances = 1;
	FParse::Value(Cmd, TEXT("-PerfInstances="), StartInstances);
	if (bAutoPerf && StartInstances > 1)
	{
		SpawnExtraOperatives(StartInstances - 1);
	}
	FString StartClip;
	if (FParse::Value(Cmd, TEXT("-StartClip="), StartClip) && !StartClip.IsEmpty())
	{
		PlayClipById(StartClip);
	}
	int32 StartCam = 0;
	if (FParse::Value(Cmd, TEXT("-StartCam="), StartCam)) SetCameraMode(StartCam);
	if (FParse::Param(Cmd, TEXT("-StartAmber"))) { bTeamAmber = true; ApplyTeamAccent(); }
	if (FParse::Value(Cmd, TEXT("-StartAim="), StartClip) && !StartClip.IsEmpty())
	{
		int32 Idx = FindClipIndex(StartClip);
		if (Idx >= 0 && FString(GOperativeClips[Idx].Id).StartsWith(TEXT("aim_")))
		{
			AimOverrideId = StartClip;
		}
	}
	if (FParse::Param(Cmd, TEXT("-StartPause"))) { bPaused = true; if (Anim) Anim->SetPaused(true); }
	if (bAutoPerf) StartPerfMode();
	if (bAutoSequence) { bSequenceRunning = true; SequenceStep = 0; SequenceStepTime = 0.f; SequenceTrace.Reset(); }
	// ensure camera view
	UpdateCamera(0.f);
}

void AOperativeShowcase::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	StopDialogueAudio();
	Super::EndPlay(EndPlayReason);
}

void AOperativeShowcase::CalcCamera(float DeltaTime, FMinimalViewInfo& OutResult)
{
	if (Camera)
	{
		Camera->GetCameraView(DeltaTime, OutResult);
	}
	else
	{
		Super::CalcCamera(DeltaTime, OutResult);
	}
}

void AOperativeShowcase::SetCameraMode(int32 NewMode)
{
	CameraMode = FMath::Clamp(NewMode, 0, 4);
	AppendEvent(FString::Printf(TEXT("camera=%d"), CameraMode));
}

void AOperativeShowcase::CycleCamera()
{
	SetCameraMode((CameraMode + 1) % 5);
}

void AOperativeShowcase::UpdateCamera(float Dt)
{
	if (!Camera) return;
	FVector Loc = GetActorLocation();
	FRotator YawRot(0, GetActorRotation().Yaw, 0);
	FVector Fwd = YawRot.Vector();
	FVector Right = FRotationMatrix(YawRot).GetScaledAxis(EAxis::Y);
	FVector Up = FVector::UpVector;
	FVector CamPos, Target;
	if (CameraMode == 0)
	{
		// close inspection three-quarter view (front-left, cybernetic arm side)
		CamPos = Loc + Fwd * 235.f - Right * 105.f + Up * 152.f;
		Target = Loc + Fwd * 5.f + Up * 108.f;
		Camera->FieldOfView = 50.f;
	}
	else if (CameraMode == 1)
	{
		// full body front inspection
		CamPos = Loc + Fwd * 335.f + Right * 28.f + Up * 105.f;
		Target = Loc + Up * 92.f;
		Camera->FieldOfView = 58.f;
	}
	else if (CameraMode == 2)
	{
		// full body side inspection
		CamPos = Loc + Right * 345.f + Fwd * 12.f + Up * 104.f;
		Target = Loc + Up * 92.f;
		Camera->FieldOfView = 56.f;
	}
	else if (CameraMode == 3)
	{
		// top-down gameplay-ish view (~54 deg pitch down)
		CamPos = Loc - Fwd * 210.f + Up * 320.f;
		Target = Loc + Fwd * 55.f + Up * 70.f;
		Camera->FieldOfView = 52.f;
	}
	else
	{
		// face close-up
		FVector HeadLoc = Loc + Up * 166.f;
		if (MeshComp)
		{
			FVector BoneLoc = MeshComp->GetBoneLocation(FName(TEXT("head")));
			if (!BoneLoc.IsNearlyZero()) HeadLoc = BoneLoc + Fwd * 4.f + Up * 2.f;
		}
		CamPos = HeadLoc + Fwd * 96.f + Right * 12.f + Up * 6.f;
		Target = HeadLoc + Up * 3.f;
		Camera->FieldOfView = 42.f;
	}
	Camera->SetWorldLocation(CamPos);
	Camera->SetWorldRotation((Target - CamPos).Rotation());
}

void AOperativeShowcase::SetMovementInput(const FVector2D& Input, bool bRun, bool bSprint, float RotateDir)
{
	MoveInput = Input;
	bRunHeld = bRun;
	bSprintHeld = bSprint;
	FacingRotateInput = RotateDir;
}

void AOperativeShowcase::ToggleTeam()
{
	bTeamAmber = !bTeamAmber;
	ApplyTeamAccent();
	AppendEvent(FString::Printf(TEXT("team=%s"), *GetTeamName()));
}

void AOperativeShowcase::CycleLOD()
{
	LODIndex = (LODIndex + 1) % 3;
	ApplyLOD();
	AppendEvent(FString::Printf(TEXT("LOD%d forced"), LODIndex));
}

void AOperativeShowcase::ToggleOutline()
{
	bOutlineOn = !bOutlineOn;
	if (MeshComp)
	{
		MeshComp->SetRenderCustomDepth(bOutlineOn);
		MeshComp->SetCustomDepthStencilValue(bOutlineOn ? (bTeamAmber ? 2 : 1) : 0);
	}
	UpdateTeamIcon();
	AppendEvent(FString::Printf(TEXT("team_icon=%d"), bOutlineOn ? 1 : 0));
}

void AOperativeShowcase::ToggleInstances()
{
	if (Extras.Num() > 0) DestroyExtraOperatives();
	else SpawnExtraOperatives(9);
	AppendEvent(FString::Printf(TEXT("instances=%d"), GetInstanceCount()));
}

void AOperativeShowcase::SpawnExtraOperatives(int32 Count)
{
	if (Count <= 0) return;
	UWorld* W = GetWorld();
	USkeletalMesh* Skel = MeshComp ? MeshComp->GetSkeletalMeshAsset() : nullptr;
	if (!W || !Skel) return;
	TArray<FString> ExtraClips = { TEXT("idle_combat"), TEXT("walk_f"), TEXT("run_r"), TEXT("idle_relaxed"), TEXT("melee_1"),
		TEXT("walk_l"), TEXT("idle_wounded"), TEXT("aim_level_center"), TEXT("ranged_fire") };
	for (int32 i = 0; i < Count; ++i)
	{
		int32 idx = i % 9;
		float row = (i / 3);
		float col = (i % 3) - 1.f;
		FVector Loc = SpawnLocation + FVector(-170.f - row * 140.f, col * 180.f, 0.f);
		FRotator Rot(0, GetActorRotation().Yaw, 0);
		FActorSpawnParameters P;
		P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		AOperativeExtra* E = W->SpawnActor<AOperativeExtra>(AOperativeExtra::StaticClass(), Loc, Rot, P);
		if (E)
		{
			UAnimSequence* Seq = nullptr;
			int32 ci = FindClipIndex(ExtraClips[idx]);
			if (ci >= 0 && ClipSeqs.IsValidIndex(ci)) Seq = ClipSeqs[ci];
			E->Setup(Skel, ExtraClips[idx], ExtraSlotMats, (float)i * 0.7f, LODIndex, bTeamAmber, CyanMat, AmberMat, CubeMesh, AccentMatBase);
			Extras.Add(E);
		}
	}
	ApplyTeamAccent();
	ApplyLOD();
}

void AOperativeShowcase::DestroyExtraOperatives()
{
	for (AActor* A : Extras)
	{
		if (A) A->Destroy();
	}
	Extras.Reset();
}

void AOperativeShowcase::TogglePause()
{
	bPaused = !bPaused;
	if (Anim) Anim->SetPaused(bPaused);
	if (DialogueAudio) DialogueAudio->SetPaused(bPaused);
	AppendEvent(FString::Printf(TEXT("paused=%d"), bPaused ? 1 : 0));
}

void AOperativeShowcase::ChangePlayRate(float Delta)
{
	PlayRate = FMath::Clamp(FMath::RoundToFloat((PlayRate + Delta) * 10.f) / 10.f, 0.5f, 1.5f);
	if (Anim) Anim->SetPlayRate(PlayRate);
	AppendEvent(FString::Printf(TEXT("playrate=%.1fx"), PlayRate));
}

bool AOperativeShowcase::IsPaused() const
{
	return bPaused;
}

float AOperativeShowcase::GetEffectivePlayRate() const
{
	return PlayRate;
}

void AOperativeShowcase::StopDialogueAudio()
{
	if (DialogueAudio)
	{
		DialogueAudio->Stop();
		DialogueAudio = nullptr;
	}
}

void AOperativeShowcase::StartDialogueAudio()
{
	StopDialogueAudio();
	if (DialogueSound)
	{
		DialogueAudio = UGameplayStatics::SpawnSound2D(this, DialogueSound, 1.f, 1.f, 0.f, nullptr, false, false);
	}
}

void AOperativeShowcase::StartBaseAction(const FString& ClipId, bool bLoop, bool bLockMove, EMode NewMode)
{
	int32 idx = FindClipIndex(ClipId);
	if (idx < 0 || !Anim || !ClipSeqs.IsValidIndex(idx) || !ClipSeqs[idx])
	{
		AppendEvent(FString::Printf(TEXT("missing clip %s"), *ClipId));
		return;
	}
	Mode = NewMode;
	ActiveClip = ClipId;
	bActiveOverlay = false;
	bActiveLoop = bLoop;
	bActionLockMove = bLockMove;
	ActionPhaseTimer = 0.f;
	TrackedBaseClip = -1;
	FiredBaseMarkers.Reset();
	Anim->PlayBase(ClipSeqs[idx], bLoop, 0.10f, true);
	if (NewMode == EMode::Dialogue) StartDialogueAudio();
}

void AOperativeShowcase::StartOverlayAction(const FString& ClipId, bool bLoop)
{
	int32 idx = FindClipIndex(ClipId);
	if (idx < 0 || !Anim || !ClipSeqs.IsValidIndex(idx) || !ClipSeqs[idx])
	{
		AppendEvent(FString::Printf(TEXT("missing clip %s"), *ClipId));
		return;
	}
	ActiveClip = ClipId;
	bActiveOverlay = true;
	bActiveLoop = bLoop;
	TrackedOverlayClip = -1;
	FiredOverlayMarkers.Reset();
	Anim->PlayOverlay(ClipSeqs[idx], bLoop, 0.10f);
}

void AOperativeShowcase::ClearAction()
{
	ActiveClip.Reset();
	bActiveOverlay = false;
	bActiveLoop = false;
	bActionLockMove = false;
	ActionPhaseTimer = 0.f;
	if (Anim) Anim->StopOverlay(0.12f);
}

void AOperativeShowcase::TeleportForwardBlink()
{
	if (bBlinkTeleported) return;
	bBlinkTeleported = true;
	FVector Fwd = FRotator(0, GetActorRotation().Yaw, 0).Vector();
	FVector NewLoc = GetActorLocation() + Fwd * 200.f;
	SetActorLocation(NewLoc, false);
	AppendEvent(TEXT("blink_teleport_event +200cm"));
}

void AOperativeShowcase::EnterChannel()
{
	if (Mode == EMode::Dead) return;
	StopDialogueAudio();
	bActionLockMove = true;
	Mode = EMode::Channel;
	StartOverlayAction(TEXT("channel_start"), false);
	AppendTrace(TEXT("ACTION channel_start"));
}

void AOperativeShowcase::EnterCharge()
{
	if (Mode == EMode::Dead) return;
	StopDialogueAudio();
	bActionLockMove = true;
	Mode = EMode::Charge;
	StartOverlayAction(TEXT("charge_start"), false);
	AppendTrace(TEXT("ACTION charge_start"));
}

void AOperativeShowcase::EnterUplink()
{
	if (Mode == EMode::Dead) return;
	StopDialogueAudio();
	bActionLockMove = true;
	Mode = EMode::Uplink;
	StartOverlayAction(TEXT("uplink_start"), false);
	AppendTrace(TEXT("ACTION uplink_start"));
}

void AOperativeShowcase::ToggleChannel()
{
	if (Mode == EMode::Channel)
	{
		if (ActiveClip == TEXT("channel_loop") || ActiveClip == TEXT("channel_start"))
		{
			StartOverlayAction(TEXT("channel_end"), false);
			bActionLockMove = true;
			AppendTrace(TEXT("ACTION channel_end"));
		}
	}
	else if (Mode == EMode::Normal || Mode == EMode::Stun || Mode == EMode::Prone)
	{
		Mode = EMode::Normal;
		ActiveClip.Reset();
		EnterChannel();
	}
}

void AOperativeShowcase::InterruptChannel()
{
	if (Mode == EMode::Channel)
	{
		if (ActiveClip != TEXT("channel_interrupt") && ActiveClip != TEXT("channel_end"))
		{
			StartOverlayAction(TEXT("channel_interrupt"), false);
			bActionLockMove = true;
			AppendTrace(TEXT("ACTION channel_interrupt"));
		}
	}
	else if (Mode == EMode::Uplink)
	{
		CancelUplink();
	}
}

void AOperativeShowcase::StartCharge()
{
	if (Mode == EMode::Charge) return;
	if (Mode == EMode::Dead) return;
	StopDialogueAudio();
	Mode = EMode::Normal;
	ActiveClip.Reset();
	EnterCharge();
}

void AOperativeShowcase::ReleaseCharge()
{
	if (Mode != EMode::Charge) return;
	StartOverlayAction(TEXT("charge_release"), false);
	bActionLockMove = true;
	AppendTrace(TEXT("ACTION charge_release"));
}

void AOperativeShowcase::CancelCharge()
{
	if (Mode != EMode::Charge) return;
	StartOverlayAction(TEXT("charge_cancel"), false);
	bActionLockMove = true;
	AppendTrace(TEXT("ACTION charge_cancel"));
}

void AOperativeShowcase::ToggleUplink()
{
	if (Mode == EMode::Uplink)
	{
		if (ActiveClip == TEXT("uplink_loop") || ActiveClip == TEXT("uplink_start"))
		{
			StartOverlayAction(TEXT("uplink_end"), false);
			bActionLockMove = true;
			AppendTrace(TEXT("ACTION uplink_end"));
		}
	}
	else if (Mode != EMode::Dead && Mode != EMode::Dialogue)
	{
		Mode = EMode::Normal;
		ActiveClip.Reset();
		EnterUplink();
	}
}

void AOperativeShowcase::CancelUplink()
{
	if (Mode != EMode::Uplink) return;
	StartOverlayAction(TEXT("uplink_cancel"), false);
	bActionLockMove = true;
	AppendTrace(TEXT("ACTION uplink_cancel"));
}

void AOperativeShowcase::TriggerCast(int32 CastMode)
{
	if (Mode == EMode::Dead || Mode == EMode::Dialogue) StopDialogueAudio();
	if (Mode == EMode::Dead) return;
	Mode = EMode::Normal;
	ActiveClip.Reset();
	Anim->StopOverlay(0.08f);
	if (CastMode == 1)
	{
		// ground cast needs crouch/pelvis -> full-body locked
		StartBaseAction(TEXT("cast_ground"), false, true, EMode::Normal);
		AppendTrace(TEXT("ACTION cast_ground"));
	}
	else
	{
		FString Id = CastMode == 0 ? TEXT("cast_directional") : TEXT("cast_self");
		StartOverlayAction(Id, false);
		bActionLockMove = false;
		AppendTrace(FString::Printf(TEXT("ACTION %s"), *Id));
	}
}

void AOperativeShowcase::TriggerRanged(bool bBurst)
{
	if (Mode == EMode::Dead) return;
	if (Mode == EMode::Dialogue) { StopDialogueAudio(); }
	if (Mode != EMode::Normal) { Mode = EMode::Normal; ActiveClip.Reset(); }
	FString Id = bBurst ? TEXT("ranged_burst") : TEXT("ranged_fire");
	StartOverlayAction(Id, false);
	bActionLockMove = false;
	AppendTrace(FString::Printf(TEXT("ACTION %s"), *Id));
}

void AOperativeShowcase::TriggerMelee(int32 Index)
{
	if (Mode == EMode::Dead) return;
	if (Mode == EMode::Dialogue) StopDialogueAudio();
	Mode = EMode::Normal;
	FString Id = FString::Printf(TEXT("melee_%d"), FMath::Clamp(Index, 1, 3));
	StartBaseAction(Id, false, true, EMode::Normal);
	AppendTrace(FString::Printf(TEXT("ACTION %s"), *Id));
}

void AOperativeShowcase::ToggleReload()
{
	if (Mode == EMode::Dead) return;
	if (Mode == EMode::Dialogue) StopDialogueAudio();
	if (Mode != EMode::Normal) { Mode = EMode::Normal; ActiveClip.Reset(); }
	StartOverlayAction(TEXT("reload"), false);
	bActionLockMove = false;
	AppendTrace(TEXT("ACTION reload"));
}

void AOperativeShowcase::TriggerDeploy()
{
	if (Mode == EMode::Dead) return;
	if (Mode == EMode::Dialogue) StopDialogueAudio();
	Mode = EMode::Normal;
	ActiveClip.Reset();
	StartBaseAction(TEXT("deploy"), false, true, EMode::Normal);
	AppendTrace(TEXT("ACTION deploy"));
}

void AOperativeShowcase::TriggerDialogue()
{
	if (Mode == EMode::Dead) return;
	StopDialogueAudio();
	Mode = EMode::Normal;
	ActiveClip.Reset();
	StartBaseAction(TEXT("dialogue"), false, true, EMode::Dialogue);
	AppendTrace(TEXT("ACTION dialogue"));
}

void AOperativeShowcase::TriggerBlink()
{
	if (Mode == EMode::Dead) return;
	if (Mode == EMode::Dialogue) StopDialogueAudio();
	Mode = EMode::Normal;
	ActiveClip.Reset();
	bBlinkTeleported = false;
	StartBaseAction(TEXT("blink_out"), false, true, EMode::Normal);
	AppendTrace(TEXT("ACTION blink_out"));
}

void AOperativeShowcase::TriggerJump()
{
	if (Mode == EMode::Dead) return;
	if (Mode == EMode::Dialogue) StopDialogueAudio();
	if (Mode != EMode::Normal) return;
	Mode = EMode::Normal;
	ActiveClip.Reset();
	bJumpActive = true;
	JumpTime = 0.f;
	JumpOffsetZ = 0.f;
	StartBaseAction(TEXT("jump_start"), false, true, EMode::Normal);
	AppendTrace(TEXT("ACTION jump_start"));
}

void AOperativeShowcase::TriggerDash(int32 Dir)
{
	if (Mode == EMode::Dead) return;
	if (Mode == EMode::Dialogue) StopDialogueAudio();
	if (Mode != EMode::Normal) return;
	const TCHAR* Suffix = Dir == 0 ? TEXT("f") : (Dir == 1 ? TEXT("b") : (Dir == 2 ? TEXT("l") : TEXT("r")));
	FString Id = FString::Printf(TEXT("dash_%s"), Suffix);
	int32 idx = FindClipIndex(Id);
	if (idx < 0) return;
	Mode = EMode::Normal;
	ActiveClip.Reset();
	StartBaseAction(Id, false, true, EMode::Normal);
	const FVector RV = GOperativeClips[idx].RootMotionVector;
	DashTotalDelta = FVector(-RV.Y, -RV.X, RV.Z) * 100.f;
	DashDuration = FMath::Max(0.1f, GOperativeClips[idx].Duration);
	DashTimePrev = 0.f;
	bDashActive = true;
	AppendTrace(FString::Printf(TEXT("ACTION %s root_motion=(%.0f,%.0f)cm"), *Id, DashTotalDelta.X, DashTotalDelta.Y));
}

void AOperativeShowcase::TriggerHitCycle()
{
	if (Mode == EMode::Dead) return;
	const TCHAR* Suffixes[4] = { TEXT("f"), TEXT("b"), TEXT("l"), TEXT("r") };
	FString Id = FString::Printf(TEXT("hit_%s"), Suffixes[HitDirIdx % 4]);
	int32 idx = FindClipIndex(Id);
	if (idx >= 0 && ClipSeqs[idx] && Anim)
	{
		Anim->TriggerHit(ClipSeqs[idx]);
		HitFaceTimer = 0.32f;
		FString Impact = FString::Printf(TEXT("hit_%s_impact"), Suffixes[HitDirIdx % 4]);
		// find marker time for log
		float Mt = 0.07f;
		const auto& C = GOperativeClips[idx];
		for (int32 m = 0; m < C.MarkerCount; ++m)
		{
			const auto& M = GOperativeMarkers[C.MarkerStart + m];
			if (FString(M.Name) == Impact) { Mt = M.Time; break; }
		}
		AppendEvent(FString::Printf(TEXT("%s @%.2fs (additive layer)"), *Id, Mt));
		AppendTrace(FString::Printf(TEXT("ACTION %s additive layer over %s"), *Id, *GetActiveClipId()));
		HitDirIdx = (HitDirIdx + 1) % 4;
	}
}

void AOperativeShowcase::ToggleStun()
{
	if (Mode == EMode::Dead) return;
	if (Mode == EMode::Dialogue) StopDialogueAudio();
	if (Mode == EMode::Stun)
	{
		Mode = EMode::Normal;
		StartBaseAction(TEXT("stun_end"), false, true, EMode::Normal);
		AppendTrace(TEXT("ACTION stun_end"));
	}
	else
	{
		Mode = EMode::Normal;
		ActiveClip.Reset();
		StartBaseAction(TEXT("stun_start"), false, true, EMode::Stun);
		AppendTrace(TEXT("ACTION stun_start"));
	}
}

void AOperativeShowcase::ToggleSleep()
{
	if (Mode == EMode::Dead) return;
	if (Mode == EMode::Dialogue) StopDialogueAudio();
	if (Mode == EMode::Sleep)
	{
		Mode = EMode::Normal;
		StartBaseAction(TEXT("sleep_end"), false, true, EMode::Normal);
		AppendTrace(TEXT("ACTION sleep_end"));
	}
	else
	{
		Mode = EMode::Normal;
		ActiveClip.Reset();
		StartBaseAction(TEXT("sleep_start"), false, true, EMode::Sleep);
		AppendTrace(TEXT("ACTION sleep_start"));
	}
}

void AOperativeShowcase::TriggerKnockup()
{
	if (Mode == EMode::Dead) return;
	if (Mode == EMode::Dialogue) StopDialogueAudio();
	if (Mode != EMode::Normal) return;
	Mode = EMode::Normal;
	ActiveClip.Reset();
	StartBaseAction(TEXT("knockup_start"), false, true, EMode::Knockup);
	AppendTrace(TEXT("ACTION knockup_start"));
}

void AOperativeShowcase::ToggleKnockdown(bool bBack)
{
	if (Mode == EMode::Dead) return;
	if (Mode == EMode::Dialogue) StopDialogueAudio();
	if (Mode == EMode::Prone && bProneBack == bBack && ActiveClip.StartsWith(TEXT("prone")))
	{
		Mode = EMode::Normal;
		FString Id = bBack ? TEXT("getup_back") : TEXT("getup_front");
		StartBaseAction(Id, false, true, EMode::Normal);
		AppendTrace(FString::Printf(TEXT("ACTION %s"), *Id));
	}
	else
	{
		Mode = EMode::Normal;
		ActiveClip.Reset();
		bProneBack = bBack;
		FString Id = bBack ? TEXT("knockdown_back") : TEXT("knockdown_front");
		StartBaseAction(Id, false, true, EMode::Prone);
		AppendTrace(FString::Printf(TEXT("ACTION %s"), *Id));
	}
}

void AOperativeShowcase::TriggerDeath(bool bBack)
{
	if (Mode == EMode::Dead) return; // death occurs once
	StopDialogueAudio();
	Mode = EMode::Dead;
	FString Id = bBack ? TEXT("death_back") : TEXT("death_front");
	StartBaseAction(Id, false, true, EMode::Dead);
	AppendTrace(FString::Printf(TEXT("ACTION %s [death override]"), *Id));
}

void AOperativeShowcase::TriggerRespawn()
{
	// clean world props / interaction attachments on respawn
	for (UStaticMeshComponent* B : DeployedBeacons) if (B) B->DestroyComponent();
	DeployedBeacons.Reset();
	if (Mode == EMode::Dead)
	{
		StartBaseAction(TEXT("respawn"), false, true, EMode::Normal);
		AppendTrace(TEXT("ACTION respawn"));
		return;
	}
	StartBaseAction(TEXT("respawn"), false, true, EMode::Normal);
	AppendTrace(TEXT("ACTION respawn"));
}

void AOperativeShowcase::PlayClipById(const FString& Id)
{
	int32 idx = FindClipIndex(Id);
	if (idx < 0) { AppendEvent(FString::Printf(TEXT("unknown clip %s"), *Id)); return; }
	FString Form = GOperativeClips[idx].Form;
	FString Layer = GOperativeClips[idx].Layer;
	AppendEvent(FString::Printf(TEXT("play %s (%s/%s)"), *Id, *Form, *Layer));
	AppendTrace(FString::Printf(TEXT("CLIP %s"), *Id));
	if (Form == TEXT("additive"))
	{
		if (Anim && ClipSeqs[idx]) { Anim->TriggerHit(ClipSeqs[idx]); HitFaceTimer = 0.32f; }
		return;
	}
	if (Id.StartsWith(TEXT("aim_")))
	{
		ResetCharacterInternal();
		AimOverrideId = Id;
		Mode = EMode::Normal;
		bAimActive = false;
		Anim->PlayBase(ClipSeqs[FindClipIndex(TEXT("idle_combat"))], true, 0.1f);
		return;
	}
	if (Id.StartsWith(TEXT("dead_")))
	{
		ResetCharacterInternal();
		Mode = EMode::Dead;
		StartBaseAction(Id, false, true, EMode::Dead);
		return;
	}
	if (Id.StartsWith(TEXT("idle_")))
	{
		ResetCharacterInternal();
		IdleClipId = Id;
		Mode = EMode::Normal;
		return;
	}
	if (Id.StartsWith(TEXT("hit_")))
	{
		Anim->TriggerHit(ClipSeqs[idx]); return;
	}
	if (Id == TEXT("sleep_start"))
	{
		Mode = EMode::Normal; ActiveClip.Reset();
		StartBaseAction(TEXT("sleep_start"), false, true, EMode::Sleep);
		return;
	}
	if (Id == TEXT("sleep_end"))
	{
		Mode = EMode::Normal; ActiveClip.Reset();
		StartBaseAction(TEXT("sleep_end"), false, true, EMode::Normal);
		return;
	}
	if (Id == TEXT("knockup_start"))
	{
		Mode = EMode::Normal; ActiveClip.Reset();
		StartBaseAction(TEXT("knockup_start"), false, true, EMode::Knockup);
		return;
	}
	// stop ongoing modes cleanly
	if (Mode == EMode::Dialogue) StopDialogueAudio();
	Mode = EMode::Normal;
	ActiveClip.Reset();
	Anim->StopOverlay(0.05f);
	bool bLoop = GOperativeClips[idx].bLoop;
	// direct browser selection: upper-body clips play as overlay over combat stance unless ground/deploy need full body
	if (Layer == TEXT("upper_body") && Id != TEXT("deploy") && Id != TEXT("cast_ground"))
	{
		bActionLockMove = false;
		StartOverlayAction(Id, bLoop);
	}
	else
	{
		StartBaseAction(Id, bLoop, true, EMode::Normal);
	}
}

void AOperativeShowcase::OpenBrowser()
{
	bBrowserOpen = true;
	BrowserSearch.Reset();
	BrowserSelection = 0;
	RebuildBrowserMatches();
}

void AOperativeShowcase::CloseBrowser()
{
	bBrowserOpen = false;
}

void AOperativeShowcase::ToggleBrowser()
{
	if (bBrowserOpen) CloseBrowser(); else OpenBrowser();
}

void AOperativeShowcase::BrowserAppendChar(const TCHAR Ch)
{
	if (Ch == TEXT(' ')) return; // spaces ignored in normalized search
	BrowserSearch.AppendChar(Ch);
	BrowserSelection = 0;
	RebuildBrowserMatches();
}

void AOperativeShowcase::BrowserBackspace()
{
	if (BrowserSearch.Len() > 0)
	{
		BrowserSearch.RemoveAt(BrowserSearch.Len() - 1);
		RebuildBrowserMatches();
	}
}

void AOperativeShowcase::BrowserMove(int32 Delta)
{
	if (BrowserMatches.Num() == 0) return;
	BrowserSelection = (BrowserSelection + Delta + BrowserMatches.Num()) % BrowserMatches.Num();
}

void AOperativeShowcase::BrowserConfirm()
{
	FString Id = GetBrowserSelectedId();
	if (!Id.IsEmpty())
	{
		CloseBrowser();
		PlayClipById(Id);
	}
}

void AOperativeShowcase::CycleFacePreset(int32 Dir)
{
	// -1 (clip curves) .. GOperativeFacePresetCount-1
	int32 Count = GOperativeFacePresetCount + 1;
	int32 Val = FacePresetIdx + 1; // 0..Count-1
	Val = (Val + Dir + Count) % Count;
	FacePresetIdx = Val - 1;
	AppendEvent(FString::Printf(TEXT("face preset=%s"), *GetFacePresetName()));
}

void AOperativeShowcase::SetManualBlink(bool bLeft, bool bDown)
{
	if (bLeft) ManualBlinkL = bDown ? 1.f : 0.f;
	else ManualBlinkR = bDown ? 1.f : 0.f;
}

void AOperativeShowcase::CycleViseme(int32 Dir)
{
	if (VisemeNames.Num() == 0) return;
	VisemeIdx = (VisemeIdx + Dir + VisemeNames.Num()) % VisemeNames.Num();
	AppendEvent(FString::Printf(TEXT("viseme select=%s"), *GetSelectedVisemeName()));
}

void AOperativeShowcase::ToggleVisemeHold()
{
	bVisemeHold = !bVisemeHold;
	AppendEvent(FString::Printf(TEXT("viseme %s=%d"), *GetSelectedVisemeName(), bVisemeHold ? 1 : 0));
}

void AOperativeShowcase::ClearFaceManual()
{
	FacePresetIdx = -1;
	ManualBlinkL = 0.f;
	ManualBlinkR = 0.f;
	bVisemeHold = false;
	AppendEvent(TEXT("face manual cleared"));
}

FString AOperativeShowcase::GetFacePresetName() const
{
	if (FacePresetIdx < 0 || FacePresetIdx >= GOperativeFacePresetCount) return TEXT("ClipCurves");
	return FString(GOperativeFacePresets[FacePresetIdx].Name);
}

FString AOperativeShowcase::GetSelectedVisemeName() const
{
	if (VisemeNames.Num() == 0) return TEXT("none");
	return VisemeNames[FMath::Clamp(VisemeIdx, 0, VisemeNames.Num() - 1)];
}

FString AOperativeShowcase::GetAimYawName() const
{
	static const TCHAR* Names[3] = { TEXT("left(+60)"), TEXT("center(0)"), TEXT("right(-60)") };
	return Names[FMath::Clamp(AimYawIdx, 0, 2)];
}

FString AOperativeShowcase::GetAimPitchName() const
{
	static const TCHAR* Names[3] = { TEXT("down(-35)"), TEXT("level(0)"), TEXT("up(+35)") };
	return Names[FMath::Clamp(AimPitchIdx, 0, 2)];
}

void AOperativeShowcase::ToggleAim()
{
	if (Mode == EMode::Dead) return;
	bAimActive = !bAimActive;
	if (bAimActive) AimOverrideId.Reset();
	AppendEvent(FString::Printf(TEXT("aim=%d yaw=%s pitch=%s"), bAimActive ? 1 : 0, *GetAimYawName(), *GetAimPitchName()));
}

void AOperativeShowcase::AdjustAim(int32 YawDelta, int32 PitchDelta)
{
	if (YawDelta != 0)
	{
		AimYawIdx = (AimYawIdx + YawDelta + 3) % 3;
		bAimActive = true;
		AimOverrideId.Reset();
	}
	if (PitchDelta != 0)
	{
		AimPitchIdx = FMath::Clamp(AimPitchIdx + PitchDelta, 0, 2);
		bAimActive = true;
		AimOverrideId.Reset();
	}
	AppendEvent(FString::Printf(TEXT("aim yaw=%s pitch=%s"), *GetAimYawName(), *GetAimPitchName()));
}

void AOperativeShowcase::AppendEvent(const FString& Line)
{
	FString Full = FString::Printf(TEXT("[%6.2fs] %s"), CurrentTimeSec, *Line);
	EventLog.Add({ Full, CurrentTimeSec });
	if (EventLog.Num() > 40) EventLog.RemoveAt(0, EventLog.Num() - 40);
	LastEventText = Full;
	UE_LOG(LogTemp, Display, TEXT("SHOWCASE_EVENT %s"), *Full);
}

void AOperativeShowcase::AppendTrace(const FString& Line)
{
	FString Full = FString::Printf(TEXT("[seq %.2f step %d] %s | state=%s clip=%s t=%.2f"), CurrentTimeSec, SequenceStep, *Line, *GetStateLabel(), *GetActiveClipId(), GetActiveClipTime());
	if (bSequenceRunning)
	{
		SequenceTrace.Add(Full);
	}
	UE_LOG(LogTemp, Display, TEXT("SHOWCASE_TRACE %s"), *Full);
}

void AOperativeShowcase::OnMarker(const FString& ClipId, const FString& MarkerName, float MarkerTime)
{
	FString Line = FString::Printf(TEXT("%s :: %s @%.2fs"), *ClipId, *MarkerName, MarkerTime);
	LastEventText = FString::Printf(TEXT("[%6.2fs] %s"), CurrentTimeSec, *Line);
	EventLog.Add({ LastEventText, CurrentTimeSec });
	if (EventLog.Num() > 40) EventLog.RemoveAt(0, EventLog.Num() - 40);
	LastEventClip = ClipId;
	if (bSequenceRunning) SequenceTrace.Add(FString::Printf(TEXT("[seq %.2f] EVENT %s"), CurrentTimeSec, *Line));
	UE_LOG(LogTemp, Display, TEXT("SHOWCASE_EVENT_MARKER %s"), *Line);
	if (MarkerName.StartsWith(TEXT("muzzle_fire")))
	{
		SpawnTracerAtEmitter();
	}
	else if (MarkerName.Contains(TEXT("release")) || MarkerName.Contains(TEXT("muzzle_fire")) || MarkerName.Contains(TEXT("channel_emit")))
	{
		FVector MuzzleLoc = GetActorLocation() + FVector(0, 0, 130);
		if (MeshComp)
		{
			FVector ML = MeshComp->GetBoneLocation(FName(TEXT("emitter_L")));
			if (ML.IsNearlyZero()) ML = MeshComp->GetBoneLocation(FName(TEXT("hand_L")));
			if (!ML.IsNearlyZero()) MuzzleLoc = ML;
		}
		if (FlashComp)
		{
			FlashComp->SetWorldLocation(MuzzleLoc);
			FlashComp->SetVisibility(true);
			FlashComp->SetWorldScale3D(FVector(0.25f));
			bFlashActive = true;
			FlashTime = 0.f;
		}
	}
	else if (MarkerName.Contains(TEXT("beacon")) && (MarkerName.Contains(TEXT("placed")) || MarkerName.Contains(TEXT("release"))))
	{
		SpawnDeployedBeacon();
	}
	else if (MarkerName == TEXT("blink_vanish"))
	{
		TeleportForwardBlink();
	}
}

void AOperativeShowcase::SpawnDeployedBeacon()
{
	if (!BeaconMesh) return;
	UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
	C->SetStaticMesh(BeaconMesh);
	C->SetupAttachment(RootScene);
	FVector Fwd = FRotator(0, GetActorRotation().Yaw, 0).Vector();
	FVector Right = FRotationMatrix(FRotator(0, GetActorRotation().Yaw, 0)).GetScaledAxis(EAxis::Y);
	float GZ = GroundZ;
	C->SetWorldLocation(FVector(GetActorLocation().X, GetActorLocation().Y, GZ) + Fwd * 42.f - Right * 18.f);
	C->SetWorldRotation(FRotator(0, GetActorRotation().Yaw, 0));
	C->RegisterComponent();
	if (TargetMat) C->SetMaterial(0, TargetMat);
	if (AccentMatBase) C->SetMaterial(1, bTeamAmber ? AmberMat : CyanMat);
	DeployedBeacons.Add(C);
}

void AOperativeShowcase::SpawnTracerAtEmitter()
{
	if (!Tracer || TargetRoots.Num() == 0) return;
	FVector Start = GetActorLocation() + FVector(0, 0, 130);
	if (MeshComp)
	{
		FVector ML = MeshComp->GetBoneLocation(FName(TEXT("emitter_L")));
		if (ML.IsNearlyZero()) ML = MeshComp->GetBoneLocation(FName(TEXT("hand_L")));
		if (!ML.IsNearlyZero()) Start = ML;
	}
	// choose moving target roughly in front (cycle)
	int32 TIdx = (TracerTargetIdx++) % TargetRoots.Num();
	FVector End = TargetRoots[TIdx] ? TargetRoots[TIdx]->GetComponentLocation() + FVector(0, 0, 150) : Start + FVector(200, 0, 0);
	TracerStart = Start;
	TracerEnd = End;
	TracerTime = 0.f;
	bTracerActive = true;
	Tracer->SetWorldLocation(Start);
	Tracer->SetVisibility(true);
	Tracer->SetWorldScale3D(FVector(0.12f));
	TargetFlash[TIdx] = 0.25f;
	if (bSequenceRunning) SequenceTrace.Add(FString::Printf(TEXT("[seq %.2f] TRACER fired at target %d"), CurrentTimeSec, TIdx));
}

void AOperativeShowcase::ProcessMarkersForClip(int32 ClipIdx, bool bLoop, float PrevT, float CurT, TSet<int32>& Fired, bool bOverlay)
{
	if (ClipIdx < 0 || ClipIdx >= GOperativeClipCount) return;
	const FOperativeClipDef& C = GOperativeClips[ClipIdx];
	if (C.MarkerCount <= 0) return;
	const FString Id = C.Id;
	const float Duration = C.Duration;
	auto FireRange = [&](float From, float To, bool bIncludeZero)
	{
		for (int32 m = 0; m < C.MarkerCount; ++m)
		{
			int32 idx = C.MarkerStart + m;
			if (Fired.Contains(idx)) continue;
			float Mt = GOperativeMarkers[idx].Time;
			if ((bIncludeZero && Mt <= 1e-4f) || (Mt > From + 1e-4f && Mt <= To + 1e-4f))
			{
				Fired.Add(idx);
				OnMarker(Id, GOperativeMarkers[idx].Name, Mt);
			}
		}
	};
	if (PrevT < 0.f)
	{
		FireRange(-1.f, CurT, true);
	}
	else if (CurT + 0.0001f < PrevT)
	{
		// wrap or restart
		if (bLoop)
		{
			FireRange(PrevT, Duration + 0.05f, false);
			Fired.Reset();
			FireRange(-1.f, CurT, true);
		}
		else
		{
			Fired.Reset();
			FireRange(-1.f, CurT, true);
		}
	}
	else
	{
		FireRange(PrevT, CurT, false);
	}
}

void AOperativeShowcase::UpdateMarkers()
{
	if (!Anim) return;
	// base
	{
		int32 idx = -1;
		for (int32 i = 0; i < ClipSeqs.Num(); ++i)
		{
			if (ClipSeqs[i] == Anim->BaseSeq) { idx = i; break; }
		}
		float cur = Anim->BaseTime;
		bool bLoop = Anim->bBaseLoop;
		if (idx >= 0)
		{
			bool bChanged = (idx != TrackedBaseClip);
			if (bChanged)
			{
				TrackedBaseClip = idx;
				TrackedBasePrev = -1.f;
				FiredBaseMarkers.Reset();
			}
			ProcessMarkersForClip(idx, bLoop, TrackedBasePrev, cur, FiredBaseMarkers, false);
			TrackedBasePrev = cur;
		}
		else
		{
			TrackedBaseClip = -1;
			TrackedBasePrev = -1.f;
		}
	}
	// overlay
	{
		int32 idx = -1;
		for (int32 i = 0; i < ClipSeqs.Num(); ++i)
		{
			if (ClipSeqs[i] == Anim->OverlaySeq) { idx = i; break; }
		}
		float cur = Anim->OverlayTime;
		bool bLoop = Anim->bOverlayLoop;
		if (idx >= 0 && Anim->OverlayWeight > 0.3f)
		{
			bool bChanged = (idx != TrackedOverlayClip);
			if (bChanged)
			{
				TrackedOverlayClip = idx;
				TrackedOverlayPrev = -1.f;
				FiredOverlayMarkers.Reset();
			}
			ProcessMarkersForClip(idx, bLoop, TrackedOverlayPrev, cur, FiredOverlayMarkers, true);
			TrackedOverlayPrev = cur;
		}
		else if (idx < 0 || Anim->OverlayWeight <= 0.01f)
		{
			TrackedOverlayClip = -1;
			TrackedOverlayPrev = -1.f;
		}
	}
}

void AOperativeShowcase::FinishBaseAction()
{
	FString Done = ActiveClip;
	Mode = EMode::Normal;
	if (Done == TEXT("jump_start"))
	{
		StartBaseAction(TEXT("jump_air"), true, true, EMode::Normal);
		ActionPhaseTimer = 0.f;
	}
	else if (Done == TEXT("jump_air"))
	{
		StartBaseAction(TEXT("jump_land"), false, true, EMode::Normal);
	}
	else if (Done == TEXT("blink_out"))
	{
		TeleportForwardBlink();
		StartBaseAction(TEXT("blink_in"), false, true, EMode::Normal);
		AppendEvent(TEXT("blink_in plant"));
	}
	else if (Done == TEXT("blink_in"))
	{
		ClearAction();
	}
	else if (Done == TEXT("channel_start"))
	{
		// handled as overlay, but for safety
		StartOverlayAction(TEXT("channel_loop"), true);
	}
	else if (Done == TEXT("stun_start"))
	{
		StartBaseAction(TEXT("stun_loop"), true, true, EMode::Stun);
	}
	else if (Done == TEXT("sleep_start"))
	{
		StartBaseAction(TEXT("sleep_loop"), true, true, EMode::Sleep);
	}
	else if (Done == TEXT("sleep_end"))
	{
		ClearAction();
	}
	else if (Done == TEXT("knockup_start"))
	{
		StartBaseAction(TEXT("knockup_air"), true, true, EMode::Knockup);
		ActionPhaseTimer = 0.f;
	}
	else if (Done == TEXT("knockup_air"))
	{
		bProneBack = true;
		StartBaseAction(TEXT("knockdown_back"), false, true, EMode::Prone);
	}
	else if (Done == TEXT("stun_end"))
	{
		ClearAction();
	}
	else if (Done == TEXT("knockdown_front"))
	{
		Mode = EMode::Prone;
		StartBaseAction(TEXT("prone_front"), true, true, EMode::Prone);
	}
	else if (Done == TEXT("knockdown_back"))
	{
		Mode = EMode::Prone;
		StartBaseAction(TEXT("prone_back"), true, true, EMode::Prone);
	}
	else if (Done == TEXT("getup_front") || Done == TEXT("getup_back"))
	{
		Mode = EMode::Normal;
		ClearAction();
	}
	else if (Done == TEXT("death_front"))
	{
		Mode = EMode::Dead;
		ActiveClip = TEXT("dead_front");
		bActiveLoop = false;
		bActionLockMove = true;
		TrackedBaseClip = -1;
		FiredBaseMarkers.Reset();
		Anim->PlayBase(ClipSeqs[FindClipIndex(TEXT("dead_front"))], false, 0.08f, true);
	}
	else if (Done == TEXT("death_back"))
	{
		Mode = EMode::Dead;
		ActiveClip = TEXT("dead_back");
		bActiveLoop = false;
		bActionLockMove = true;
		TrackedBaseClip = -1;
		FiredBaseMarkers.Reset();
		Anim->PlayBase(ClipSeqs[FindClipIndex(TEXT("dead_back"))], false, 0.08f, true);
	}
	else if (Done.StartsWith(TEXT("dash_")))
	{
		bDashActive = false;
		ClearAction();
	}
	else if (Done == TEXT("dialogue"))
	{
		StopDialogueAudio();
		Mode = EMode::Normal;
		ClearAction();
	}
	else if (Done == TEXT("respawn"))
	{
		Mode = EMode::Normal;
		ClearAction();
		IdleClipId = TEXT("idle_combat");
	}
	else if (Done == TEXT("jump_land"))
	{
		ClearAction();
	}
	else
	{
		ClearAction();
	}
}

void AOperativeShowcase::FinishOverlayAction()
{
	FString Done = ActiveClip;
	if (Mode == EMode::Channel)
	{
		if (Done == TEXT("channel_start"))
		{
			StartOverlayAction(TEXT("channel_loop"), true);
			bActionLockMove = true;
			return;
		}
		// channel_end or channel_interrupt finished
		Mode = EMode::Normal;
		ClearAction();
		return;
	}
	if (Mode == EMode::Charge)
	{
		if (Done == TEXT("charge_start"))
		{
			StartOverlayAction(TEXT("charge_hold"), true);
			bActionLockMove = true;
			return;
		}
		Mode = EMode::Normal;
		ClearAction();
		return;
	}
	if (Mode == EMode::Uplink)
	{
		if (Done == TEXT("uplink_start"))
		{
			StartOverlayAction(TEXT("uplink_loop"), true);
			bActionLockMove = true;
			return;
		}
		Mode = EMode::Normal;
		ClearAction();
		return;
	}
	// Normal mode overlay one-shot
	ClearAction();
}

void AOperativeShowcase::UpdateStateMachine(float Dt)
{
	if (!Anim) return;
	if (bDashActive && ActiveClip.StartsWith(TEXT("dash_")))
	{
		float cur = Anim->BaseTime;
		float frac = (cur - DashTimePrev) / FMath::Max(0.05f, DashDuration);
		DashTimePrev = cur;
		if (frac > 0.f)
		{
			FVector WorldDelta = GetActorRotation().RotateVector(DashTotalDelta * frac);
			// keep ground height
			FVector NewLoc = GetActorLocation() + WorldDelta;
			NewLoc.X = FMath::Clamp(NewLoc.X, -740.f, 740.f);
			NewLoc.Y = FMath::Clamp(NewLoc.Y, -720.f, 720.f);
			SetActorLocation(NewLoc, false);
		}
	}
	if (bJumpActive)
	{
		JumpTime += Dt;
		JumpOffsetZ = 58.f * FMath::Sin(PI * FMath::Clamp(JumpTime / 0.92f, 0.f, 1.f));
		if (JumpTime >= 0.92f) { JumpOffsetZ = 0.f; }
	}
	// base action completion
	bool bBaseManaged = (Mode == EMode::Stun || Mode == EMode::Prone || Mode == EMode::Dead || Mode == EMode::Dialogue ||
		Mode == EMode::Sleep || Mode == EMode::Knockup) ||
		(Mode == EMode::Normal && !ActiveClip.IsEmpty() && !bActiveOverlay);
	if (bBaseManaged && !ActiveClip.IsEmpty() && !bActiveLoop)
	{
		if (Mode == EMode::Dead && ActiveClip.StartsWith(TEXT("dead_")))
		{
			// held final dead pose, ignore finish
		}
		else if (Anim->IsBaseFinished())
		{
			FinishBaseAction();
		}
	}
	// jump special phases
	if (bActiveLoop && ActiveClip == TEXT("jump_air"))
	{
		ActionPhaseTimer += Dt;
		if (ActionPhaseTimer >= 0.34f)
		{
			StartBaseAction(TEXT("jump_land"), false, true, EMode::Normal);
		}
	}
	if (bActiveLoop && ActiveClip == TEXT("jump_air") && ActionPhaseTimer > 0.35f)
	{
		bJumpActive = false;
	}
	if (bActiveLoop && ActiveClip == TEXT("knockup_air"))
	{
		ActionPhaseTimer += Dt;
		if (ActionPhaseTimer >= 0.75f)
		{
			bProneBack = true;
			StartBaseAction(TEXT("knockdown_back"), false, true, EMode::Prone);
			AppendTrace(TEXT("ACTION knockdown_back"));
		}
	}
	// blink out may complete via marker; ensure
	// overlay completion (one-shots or crossfaded overlay transitions)
	if (bActiveOverlay && !ActiveClip.IsEmpty() && !bActiveLoop)
	{
		if (!Anim->OverlaySeq || Anim->OverlayTime >= Anim->OverlayDuration - 0.001f)
		{
			FinishOverlayAction();
		}
	}
	// dialogue audio completion safety
	if (Mode == EMode::Dialogue && bBaseManaged && ActiveClip.IsEmpty())
	{
		StopDialogueAudio();
		Mode = EMode::Normal;
	}
	// reset hit face timer
	if (HitFaceTimer > 0.f) HitFaceTimer = FMath::Max(0.f, HitFaceTimer - Dt);
	// end jump arc
	if (bJumpActive && !ActiveClip.StartsWith(TEXT("jump_")) && !ActiveClip.StartsWith(TEXT("land_")))
	{
		bJumpActive = false;
		JumpOffsetZ = 0.f;
	}
}

FVector2D GetWorldGround(const FVector& Loc, float& OutGradX, float& OutGradY)
{
	OutGradX = 0.f; OutGradY = 0.f;
	if (Loc.X >= 220.f && Loc.X <= 420.f && FMath::Abs(Loc.Y) <= 120.f)
	{
		int32 idx = FMath::Clamp((int32)((Loc.X - 220.f) / 40.f), 0, 4);
		OutGradX = 0.f; OutGradY = 0.f;
		return FVector2D(20.f * (idx + 1), 0.f); // x unused, y height
	}
	if (Loc.X >= -620.f && Loc.X <= -220.f && FMath::Abs(Loc.Y) <= 160.f)
	{
		float Tan = FMath::Tan(FMath::DegreesToRadians(20.f));
		OutGradX = Tan;
		return FVector2D((Loc.X + 620.f) * Tan, 0.f);
	}
	return FVector2D(0.f, 0.f);
}

void AOperativeShowcase::UpdateGroundAdaptation(float Dt)
{
	FVector Loc = GetActorLocation();
	float GX, GY;
	FVector2D G = GetWorldGround(Loc, GX, GY);
	float TargetZ = G.X;
	float TargetPitch = 0.f, TargetRoll = 0.f;
	if (FMath::Abs(GX) > 0.001f || FMath::Abs(GY) > 0.001f)
	{
		FRotator YawRot(0, GetActorRotation().Yaw, 0);
		FVector Fwd = YawRot.Vector();
		FVector Right = FRotationMatrix(YawRot).GetScaledAxis(EAxis::Y);
		float FSlope = GX * Fwd.X + GY * Fwd.Y;
		float RSlope = GX * Right.X + GY * Right.Y;
		TargetPitch = FMath::RadiansToDegrees(FMath::Atan(FSlope));
		TargetRoll = -FMath::RadiansToDegrees(FMath::Atan(RSlope));
	}
	MeshPitch = FMath::FInterpTo(MeshPitch, TargetPitch, Dt, 8.f);
	MeshRoll = FMath::FInterpTo(MeshRoll, TargetRoll, Dt, 8.f);
	GroundZ = FMath::FInterpTo(GroundZ, TargetZ, Dt, 14.f);
	Loc.Z = GroundZ + JumpOffsetZ;
	SetActorLocation(Loc, false);
	FRotator R = GetActorRotation();
	R.Pitch = MeshPitch;
	R.Roll = MeshRoll;
	SetActorRotation(R);
}

static FString DirectionSuffix(const FVector2D& Input)
{
	float Ang = FMath::RadiansToDegrees(FMath::Atan2(Input.Y, Input.X)); // 0=f, +90=r
	int32 Sector = FMath::RoundToInt(Ang / 45.f);
	Sector = ((Sector % 8) + 8) % 8;
	static const TCHAR* Names[8] = { TEXT("f"), TEXT("fr"), TEXT("r"), TEXT("br"), TEXT("b"), TEXT("bl"), TEXT("l"), TEXT("fl") };
	return Names[Sector];
}

void AOperativeShowcase::UpdateMovement(float Dt)
{
	bool bAllowMove = (Mode == EMode::Normal) && !bActionLockMove;
	if (bSequenceRunning)
	{
		// sequence may simulate forward locomotion + aim
		if (bSequenceMove && bAllowMove)
		{
			MoveInput = FVector2D(1, 0);
			bRunHeld = false; bSprintHeld = false;
		}
		else if (bAllowMove)
		{
			MoveInput = FVector2D::ZeroVector;
		}
	}
	if (bAllowMove)
	{
		float Yaw = GetActorRotation().Yaw;
		if (FMath::Abs(FacingRotateInput) > 0.01f)
		{
			Yaw += FacingRotateInput * 110.f * Dt;
			FRotator R = GetActorRotation();
			R.Yaw = Yaw;
			SetActorRotation(R);
		}
	}
	FVector2D In = MoveInput;
	if (In.Size() > 1.f) In.Normalize();
	bMoving = bAllowMove && In.Size() > 0.12f && !bPaused;
	if (bMoving)
	{
		FRotator Yaw(0, GetActorRotation().Yaw, 0);
		FVector Fwd = Yaw.Vector();
		FVector Right = FRotationMatrix(Yaw).GetScaledAxis(EAxis::Y);
		FVector Dir = Fwd * In.X + Right * In.Y;
		Dir.Z = 0.f; Dir.Normalize();
		FString Suffix = DirectionSuffix(In);
		bool bSprint = bSprintHeld && Suffix == TEXT("f");
		bool bRun = bRunHeld && !bSprint;
		float Speed = bSprint ? 650.f : (bRun ? 400.f : 150.f);
		FVector NewLoc = GetActorLocation() + Dir * Speed * PlayRate * Dt;
		NewLoc.X = FMath::Clamp(NewLoc.X, -740.f, 740.f);
		NewLoc.Y = FMath::Clamp(NewLoc.Y, -720.f, 720.f);
		SetActorLocation(NewLoc, false);
		// gait clip selection is done in UpdateAnimLayers
	}
}

void AOperativeShowcase::UpdateAnimLayers()
{
	if (!Anim || ClipSeqs.Num() == 0) return;
	if (bSequenceRunning)
	{
		bAimActive = bSequenceAim;
	}
	// choose base for idle/gait/aim/overlay modes
	bool bBaseOverridden = (Mode == EMode::Stun || Mode == EMode::Prone || Mode == EMode::Dead || Mode == EMode::Dialogue ||
		Mode == EMode::Sleep || Mode == EMode::Knockup) ||
		(Mode == EMode::Normal && !ActiveClip.IsEmpty() && !bActiveOverlay);
	if (!bBaseOverridden)
	{
		FString DesiredBase;
		if (bMoving)
		{
			FString Suffix = DirectionSuffix(MoveInput.Size() > 1.f ? MoveInput.GetSafeNormal() : MoveInput);
			bool bSprint = bSprintHeld && Suffix == TEXT("f");
			bool bRun = bRunHeld && !bSprint;
			if (bSprint) DesiredBase = TEXT("sprint_f");
			else if (bRun) DesiredBase = TEXT("run_") + Suffix;
			else DesiredBase = TEXT("walk_") + Suffix;
		}
		else
		{
			DesiredBase = (bActiveOverlay || bAimActive || !AimOverrideId.IsEmpty() || Mode == EMode::Channel || Mode == EMode::Charge || Mode == EMode::Uplink) ? TEXT("idle_combat") : IdleClipId;
		}
		int32 DesiredIdx = FindClipIndex(DesiredBase);
		if (DesiredIdx >= 0 && ClipSeqs[DesiredIdx] && Anim->BaseSeq != ClipSeqs[DesiredIdx])
		{
			Anim->PlayBase(ClipSeqs[DesiredIdx], true, 0.14f);
		}
		Anim->SetPlayRate(PlayRate);
	}
	// aim overlay
	bool bAimAllowed = (Mode == EMode::Normal) && (ActiveClip.IsEmpty() || bActiveOverlay) && !bActionLockMove;
	if (!AimOverrideId.IsEmpty())
	{
		int32 idx = FindClipIndex(AimOverrideId);
		if (idx >= 0 && ClipSeqs[idx] && Anim)
		{
			Anim->SetAim(ClipSeqs[idx], true, 0.15f);
		}
	}
	else
	{
		FString AimId = FString::Printf(TEXT("aim_%s_%s"),
			AimPitchIdx == 0 ? TEXT("down") : (AimPitchIdx == 1 ? TEXT("level") : TEXT("up")),
			AimYawIdx == 0 ? TEXT("left") : (AimYawIdx == 1 ? TEXT("center") : TEXT("right")));
		int32 idx = FindClipIndex(AimId);
		if (idx >= 0 && ClipSeqs[idx])
		{
			Anim->SetAim(ClipSeqs[idx], bAimActive && bAimAllowed, 0.18f);
		}
		else
		{
			Anim->SetAim(nullptr, false);
		}
	}
	// cleanup overlay if no active overlay clip and not in special overlay mode
	if (Anim->OverlaySeq && ActiveClip.IsEmpty() && Mode == EMode::Normal)
	{
		Anim->StopOverlay(0.12f);
	}
}

float AOperativeShowcase::SampleMorphFromClip(int32 ClipIdx, const FString& Morph, float Time) const
{
	if (ClipIdx < 0 || ClipIdx >= GOperativeClipCount) return 0.f;
	const FOperativeFaceClipTracks& Range = GFaceClipTracks[ClipIdx];
	for (int32 t = 0; t < Range.TrackCount; ++t)
	{
		const FOperativeFaceTrack& Tr = GFaceTracks[Range.TrackStart + t];
		if (Morph.Equals(Tr.Morph, ESearchCase::CaseSensitive))
		{
			if (Tr.KeyCount <= 0) return 0.f;
			if (Time <= GFaceKeys[Tr.KeyStart].Time) return GFaceKeys[Tr.KeyStart].Value;
			for (int32 k = 0; k < Tr.KeyCount - 1; ++k)
			{
				const FOperativeFaceKey& A = GFaceKeys[Tr.KeyStart + k];
				const FOperativeFaceKey& B = GFaceKeys[Tr.KeyStart + k + 1];
				if (Time >= A.Time && Time <= B.Time)
				{
					float a = (B.Time - A.Time) > 1e-5f ? (Time - A.Time) / (B.Time - A.Time) : 1.f;
					return FMath::Lerp(A.Value, B.Value, a);
				}
			}
			return GFaceKeys[Tr.KeyStart + Tr.KeyCount - 1].Value;
		}
	}
	return 0.f;
}

void AOperativeShowcase::UpdateFaceMorphs(float Dt)
{
	if (!MeshComp || !Anim) return;
	TMap<FName, float> Values;
	// base clip face curves
	int32 baseIdx = -1;
	for (int32 i = 0; i < ClipSeqs.Num(); ++i) if (ClipSeqs[i] == Anim->BaseSeq) { baseIdx = i; break; }
	if (baseIdx >= 0)
	{
		const FOperativeFaceClipTracks& R = GFaceClipTracks[baseIdx];
		for (int32 t = 0; t < R.TrackCount; ++t)
		{
			const FOperativeFaceTrack& Tr = GFaceTracks[R.TrackStart + t];
			Values.Add(FName(Tr.Morph), SampleMorphFromClip(baseIdx, Tr.Morph, Anim->BaseTime));
		}
	}
	// active overlay action face overrides
	if (bActiveOverlay && !ActiveClip.IsEmpty())
	{
		int32 ovIdx = FindClipIndex(ActiveClip);
		if (ovIdx >= 0)
		{
			const FOperativeFaceClipTracks& R = GFaceClipTracks[ovIdx];
			float T = Anim->OverlayTime;
			for (int32 t = 0; t < R.TrackCount; ++t)
			{
				const FOperativeFaceTrack& Tr = GFaceTracks[R.TrackStart + t];
				Values.Add(FName(Tr.Morph), SampleMorphFromClip(ovIdx, Tr.Morph, T));
			}
		}
	}
	// additive hit pain overlay
	if (HitFaceTimer > 0.f)
	{
		float W = FMath::Clamp(HitFaceTimer / 0.32f, 0.f, 1.f);
		Values.Add(FName(TEXT("squint_L")), FMath::Max(Values.FindRef(FName(TEXT("squint_L"))), 0.75f * W));
		Values.Add(FName(TEXT("squint_R")), FMath::Max(Values.FindRef(FName(TEXT("squint_R"))), 0.75f * W));
		Values.Add(FName(TEXT("jaw_open")), FMath::Max(Values.FindRef(FName(TEXT("jaw_open"))), 0.18f * W));
		Values.Add(FName(TEXT("brow_lower_L")), FMath::Max(Values.FindRef(FName(TEXT("brow_lower_L"))), 0.5f * W));
		Values.Add(FName(TEXT("brow_lower_R")), FMath::Max(Values.FindRef(FName(TEXT("brow_lower_R"))), 0.5f * W));
	}
	// manual face panel controls
	if (FacePresetIdx >= 0 && FacePresetIdx < GOperativeFacePresetCount)
	{
		const FOperativeFacePreset& P = GOperativeFacePresets[FacePresetIdx];
		for (int32 k = 0; k < P.WeightCount; ++k)
		{
			const FOperativeMorphWeight& W = GOperativeMorphWeights[P.WeightStart + k];
			Values.Add(FName(W.Morph), W.Weight);
		}
	}
	if (bVisemeHold && VisemeNames.Num() > 0)
	{
		FString Selected = GetSelectedVisemeName();
		for (int32 i = 0; i < GOperativeVisemeCount; ++i)
		{
			Values.Add(FName(GOperativeVisemeNames[i]), FString(GOperativeVisemeNames[i]) == Selected ? 1.f : 0.f);
		}
	}
	if (ManualBlinkL > 0.f) Values.Add(FName(TEXT("blink_L")), FMath::Max(Values.FindRef(FName(TEXT("blink_L"))), ManualBlinkL));
	if (ManualBlinkR > 0.f) Values.Add(FName(TEXT("blink_R")), FMath::Max(Values.FindRef(FName(TEXT("blink_R"))), ManualBlinkR));
	for (const FName& Morph : AllMorphNames)
	{
		float V = FMath::Clamp(Values.FindRef(Morph), 0.f, 1.f);
		float Prev = LastMorphValues.FindRef(Morph);
		if (FMath::Abs(V - Prev) > 0.002f)
		{
			MeshComp->SetMorphTarget(Morph, V, true);
			if (V <= 0.0001f) LastMorphValues.Remove(Morph);
			else LastMorphValues.Add(Morph, V);
		}
	}
}

void AOperativeShowcase::UpdateTargetsAndFx(float Dt)
{
	ActiveTime += Dt;
	// moving aim targets
	for (int32 i = 0; i < TargetRoots.Num(); ++i)
	{
		if (!TargetRoots[i]) continue;
		float S = FMath::Sin(ActiveTime * 0.45f + TargetPhase[i]);
		FVector Loc = TargetBase[i] + TargetPath[i] * S;
		TargetRoots[i]->SetRelativeLocation(Loc);
		if (TargetFlash[i] > 0.f)
		{
			TargetFlash[i] = FMath::Max(0.f, TargetFlash[i] - Dt);
		}
	}
	// tracer
	if (bTracerActive && Tracer)
	{
		TracerTime += Dt;
		float U = FMath::Clamp(TracerTime / 0.14f, 0.f, 1.f);
		FVector Pos = FMath::Lerp(TracerStart, TracerEnd, U);
		Tracer->SetWorldLocation(Pos);
		if (U >= 1.f)
		{
			bTracerActive = false;
			Tracer->SetVisibility(false);
		}
	}
	if (bFlashActive && FlashComp)
	{
		FlashTime += Dt;
		float U = FMath::Clamp(FlashTime / 0.22f, 0.f, 1.f);
		FlashComp->SetWorldScale3D(FVector(FMath::Lerp(0.32f, 0.02f, U)));
		if (U >= 1.f)
		{
			bFlashActive = false;
			FlashComp->SetVisibility(false);
		}
	}
	// deployed beacon flash pulse via scaling? leave static
}

void AOperativeShowcase::ResetCharacterInternal()
{
	StopDialogueAudio();
	for (UStaticMeshComponent* B : DeployedBeacons) if (B) B->DestroyComponent();
	DeployedBeacons.Reset();
	bDashActive = false;
	bJumpActive = false;
	JumpOffsetZ = 0.f;
	JumpTime = 0.f;
	bBlinkTeleported = false;
	Mode = EMode::Normal;
	ActiveClip.Reset();
	bActiveOverlay = false;
	bActiveLoop = false;
	bActionLockMove = false;
	bAimActive = false;
	AimOverrideId.Reset();
	IdleClipId = TEXT("idle_combat");
	MoveInput = FVector2D::ZeroVector;
	bMoving = false;
	GroundZ = 0.f; MeshPitch = 0.f; MeshRoll = 0.f;
	SetActorLocation(SpawnLocation, false);
	SetActorRotation(FRotator(0, SpawnYaw, 0));
	if (Anim)
	{
		Anim->ResetRuntime();
		Anim->SetPlayRate(PlayRate);
		Anim->SetPaused(bPaused);
		int32 Idx = FindClipIndex(TEXT("idle_combat"));
		if (Idx >= 0 && ClipSeqs[Idx])
		{
			Anim->PlayBase(ClipSeqs[Idx], true, 0.f, true);
		}
	}
	TrackedBaseClip = -1; TrackedOverlayClip = -1; TrackedBasePrev = -1.f; TrackedOverlayPrev = -1.f;
	FiredBaseMarkers.Reset(); FiredOverlayMarkers.Reset();
}

void AOperativeShowcase::ResetAll()
{
	ResetCharacterInternal();
	bPaused = false;
	PlayRate = 1.f;
	if (Anim) { Anim->SetPaused(false); Anim->SetPlayRate(1.f); }
	bRunHeld = false; bSprintHeld = false;
	FacingRotateInput = 0.f;
	FacePresetIdx = -1;
	ManualBlinkL = ManualBlinkR = 0.f;
	bVisemeHold = false;
	VisemeIdx = 0;
	bSequenceRunning = false;
	SequenceStep = 0; SequenceStepTime = 0.f;
	bSequenceMove = false; bSequenceAim = false;
	AppendEvent(TEXT("RESET character to neutral ground origin (idle_combat)"));
}

FString AOperativeShowcase::GetStateLabel() const
{
	switch (Mode)
	{
	case EMode::Stun: return ActiveClip.IsEmpty() ? TEXT("Stun") : FString::Printf(TEXT("Stun / %s"), *ActiveClip);
	case EMode::Prone: return ActiveClip.IsEmpty() ? TEXT("Prone") : FString::Printf(TEXT("Prone / %s"), *ActiveClip);
	case EMode::Dead: return ActiveClip.IsEmpty() ? TEXT("Dead") : FString::Printf(TEXT("Dead / %s"), *ActiveClip);
	case EMode::Channel: return FString::Printf(TEXT("Channel / %s"), *ActiveClip);
	case EMode::Charge: return FString::Printf(TEXT("Charge / %s"), *ActiveClip);
	case EMode::Uplink: return FString::Printf(TEXT("Uplink / %s"), *ActiveClip);
	case EMode::Dialogue: return FString::Printf(TEXT("Dialogue / %s"), *ActiveClip);
	case EMode::Sleep: return ActiveClip.IsEmpty() ? TEXT("Sleep") : FString::Printf(TEXT("Sleep / %s"), *ActiveClip);
	case EMode::Knockup: return ActiveClip.IsEmpty() ? TEXT("Knockup") : FString::Printf(TEXT("Knockup / %s"), *ActiveClip);
	default: break;
	}
	if (bActiveOverlay && !ActiveClip.IsEmpty())
	{
		return FString::Printf(TEXT("UpperLayer / %s over %s"), *ActiveClip, *GetActiveClipId());
	}
	if (!ActiveClip.IsEmpty()) return FString::Printf(TEXT("Action / %s"), *ActiveClip);
	if (!AimOverrideId.IsEmpty()) return FString::Printf(TEXT("Pose / %s"), *AimOverrideId);
	if (bAimActive) return FString::Printf(TEXT("Aim / %s %s over %s"), *GetAimYawName(), *GetAimPitchName(), *GetBaseClipId());
	if (bMoving) return FString::Printf(TEXT("Locomotion / %s"), *GetBaseClipId());
	return FString::Printf(TEXT("Idle / %s"), *GetBaseClipId());
}

FString AOperativeShowcase::GetBaseClipId() const
{
	if (!Anim || !Anim->BaseSeq) return TEXT("none");
	for (int32 i = 0; i < ClipSeqs.Num(); ++i) if (ClipSeqs[i] == Anim->BaseSeq) return GOperativeClips[i].Id;
	return TEXT("none");
}

FString AOperativeShowcase::GetActiveClipId() const
{
	if (Mode == EMode::Normal && !bActiveOverlay && ActiveClip.IsEmpty() && !AimOverrideId.IsEmpty())
		return AimOverrideId;
	if (!ActiveClip.IsEmpty()) return ActiveClip;
	if (bAimActive) return FString::Printf(TEXT("aim_%s_%s"),
		AimPitchIdx == 0 ? TEXT("down") : (AimPitchIdx == 1 ? TEXT("level") : TEXT("up")),
		AimYawIdx == 0 ? TEXT("left") : (AimYawIdx == 1 ? TEXT("center") : TEXT("right")));
	return GetBaseClipId();
}

float AOperativeShowcase::GetActiveClipTime() const
{
	if (!Anim) return 0.f;
	if (!ActiveClip.IsEmpty() && bActiveOverlay) return Anim->OverlayTime;
	if (!ActiveClip.IsEmpty() && !bActiveOverlay) return Anim->BaseTime;
	return Anim->BaseTime;
}

float AOperativeShowcase::GetActiveClipDuration() const
{
	int32 idx = FindClipIndex(GetActiveClipId());
	if (idx >= 0) return GOperativeClips[idx].Duration;
	return Anim ? Anim->BaseDuration : 1.f;
}

TArray<FString> AOperativeShowcase::GetCurrentClipMarkerLines() const
{
	TArray<FString> Lines;
	FString Id = GetActiveClipId();
	int32 idx = FindClipIndex(Id);
	if (idx < 0) return Lines;
	float T = 0.f;
	if (!ActiveClip.IsEmpty() && bActiveOverlay && Anim) T = Anim->OverlayTime;
	else if (Anim) T = Anim->BaseTime;
	const auto& C = GOperativeClips[idx];
	for (int32 m = 0; m < C.MarkerCount; ++m)
	{
		const auto& M = GOperativeMarkers[C.MarkerStart + m];
		Lines.Add(FString::Printf(TEXT("%s %s @%.2fs%s"), M.Time <= T + 0.001f ? TEXT("[x]") : TEXT("[ ]"), M.Name, M.Time, M.Time <= T + 0.001f ? TEXT("") : TEXT("")));
	}
	return Lines;
}

FString AOperativeShowcase::GetTimelineInfo() const
{
	int32 idx = FindClipIndex(GetActiveClipId());
	if (idx < 0) return FString();
	float T = GetActiveClipTime();
	const auto& C = GOperativeClips[idx];
	FString Out;
	for (int32 m = 0; m < C.MarkerCount; ++m)
	{
		const auto& M = GOperativeMarkers[C.MarkerStart + m];
		Out += FString::Printf(TEXT("%s%.2f:%s"), M.Time <= T + 0.001f ? TEXT("*") : TEXT(""), M.Time, M.Name);
		if (m < C.MarkerCount - 1) Out += TEXT(" | ");
	}
	return Out;
}

void AOperativeShowcase::StartPerfMode()
{
	bPerfMode = true;
	PerfPhase = 0;
	PerfPhaseTime = 0.f;
	PerfFrames = 0;
	PerfFrameMs.Reset();
	PerfInfo = TEXT("warmup...");
}

void AOperativeShowcase::FinishPerfMode()
{
	TArray<float> Sorted = PerfFrameMs;
	Sorted.Sort();
	int32 N = Sorted.Num();
	float Sum = 0.f;
	for (float V : Sorted) Sum += V;
	float AvgMs = N > 0 ? Sum / N : 0.f;
	float MinMs = N > 0 ? Sorted[0] : 0.f;
	float MaxMs = N > 0 ? Sorted.Last() : 0.f;
	float P95 = N > 0 ? Sorted[FMath::Clamp((int32)(N * 0.95f), 0, N - 1)] : 0.f;
	float P99 = N > 0 ? Sorted[FMath::Clamp((int32)(N * 0.99f), 0, N - 1)] : 0.f;
	const TCHAR* Cmd = FCommandLine::Get();
	FString Res = FString::Printf(TEXT("%dx%d"), GSystemResolution.ResX, GSystemResolution.ResY);
	FPlatformMemoryStats Mem = FPlatformMemory::GetStats();
	FString EngineVer(ENGINE_VERSION_STRING);
	FString CpuBrand = FPlatformMisc::GetCPUBrand();
	FString Report = FString::Printf(
		TEXT("MORPHRIG_PERF engine=%s resolution=%s windowed=%d instances=%d frames=%d avg_fps=%.1f avg_ms=%.3f min_ms=%.3f max_ms=%.3f p95_ms=%.3f p99_ms=%.3f cpu=%s ram_used_mb=%.0f"),
		*EngineVer, *Res, 1, GetInstanceCount(), N, AvgMs > 0 ? 1000.f / AvgMs : 0.f,
		AvgMs, MinMs, MaxMs, P95, P99, *CpuBrand, Mem.UsedPhysical / (1024.f * 1024.f));
	PerfInfo = Report;
	UE_LOG(LogTemp, Display, TEXT("%s"), *Report);
	FFileHelper::SaveStringToFile(Report + TEXT("\n"), *(FPaths::ProjectSavedDir() / TEXT("perf_report.txt")));
	bPerfMode = false;
	FGenericPlatformMisc::RequestExit(false);
}

void AOperativeShowcase::UpdateSequence(float Dt)
{
	if (!bSequenceRunning) return;
	SequenceStepTime += Dt;
	static const float StepDurations[] = {
		0.9f, 0.9f, 0.75f, 0.95f, 1.95f, 0.85f, 0.55f, 0.85f, 0.85f, 0.85f, 0.65f,
		1.5f, 0.9f, 1.05f, 0.65f, 0.9f, 0.85f, 0.8f, 1.5f, 1.9f, 1.75f, 15.35f, 1.2f };
	const int32 NumSteps = UE_ARRAY_COUNT(StepDurations);
	if (SequenceStep < 0) SequenceStep = 0;
	if (SequenceStepTime >= StepDurations[FMath::Min(SequenceStep, NumSteps - 1)] && SequenceStep < NumSteps)
	{
		SequenceStep++;
		SequenceStepTime = 0.f;
		if (bSequenceAim && SequenceStep != 1 && SequenceStep != 2) { bSequenceAim = false; }
		if (bSequenceMove && SequenceStep != 1 && SequenceStep != 2) { bSequenceMove = false; }
	}
	if (SequenceStep >= NumSteps)
	{
		bSequenceRunning = false;
		FString Done = TEXT("SEQUENCE_COMPLETE");
		SequenceTrace.Add(Done);
		UE_LOG(LogTemp, Display, TEXT("SHOWCASE_SEQUENCE_COMPLETE trace_lines=%d"), SequenceTrace.Num());
		FString Out;
		for (const FString& L : SequenceTrace) Out += L + TEXT("\n");
		FFileHelper::SaveStringToFile(Out, *(FPaths::ProjectSavedDir() / TEXT("ShowcaseSequenceTrace.txt")));
		if (bAutoQuit)
		{
			FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda([this](float) { FGenericPlatformMisc::RequestExit(false); return false; }), 0.8f);
		}
		return;
	}
	// Execute actions at step start (when SequenceStepTime <= Dt + small)
	bool bStepStart = (SequenceStepTime <= Dt + 1e-4f);
	if (!bStepStart) return;
	auto T = [&](const FString& Msg) { AppendTrace(Msg); };
	switch (SequenceStep)
	{
	case 0:
		// reset clean
		StopDialogueAudio();
		Mode = EMode::Normal; ActiveClip.Reset(); bActiveOverlay = false; bActiveLoop = false; bActionLockMove = false;
		bAimActive = false; AimOverrideId.Reset(); bDashActive = false; bJumpActive = false; JumpOffsetZ = 0.f; JumpTime = 0.f;
		IdleClipId = TEXT("idle_combat"); GroundZ = 0.f; MeshPitch = MeshRoll = 0.f;
		SetActorLocation(SpawnLocation, false); SetActorRotation(FRotator(0, SpawnYaw, 0));
		Anim->ResetRuntime(); { int32 I = FindClipIndex(TEXT("idle_combat")); Anim->PlayBase(ClipSeqs[I], true, 0.f, true); }
		bSequenceMove = false; bSequenceAim = false;
		T(TEXT("SEQ_START deterministic showcase"));
		break;
	case 1:
		bSequenceMove = true; bSequenceAim = true; AimYawIdx = 0; AimPitchIdx = 1;
		T(TEXT("COMBINED move forward + aim_left while walking"));
		break;
	case 2:
		TriggerRanged(true);
		T(TEXT("COMBINED moving ranged_burst over locomotion"));
		break;
	case 3:
		bSequenceMove = false; bSequenceAim = false;
		TriggerMelee(1);
		T(TEXT("melee_1 full-body action"));
		break;
	case 4:
		ToggleReload();
		T(TEXT("reload cell manipulation"));
		break;
	case 5:
		ToggleChannel();
		T(TEXT("channel start -> loop"));
		break;
	case 6:
		InterruptChannel();
		T(TEXT("channel interrupted midway (valid arbitrary point)"));
		break;
	case 7:
		StartCharge();
		T(TEXT("charge_start -> charge_hold"));
		break;
	case 8:
		ReleaseCharge();
		T(TEXT("charge_release with weight transfer"));
		break;
	case 9:
		ToggleUplink();
		T(TEXT("uplink_start -> uplink_loop"));
		break;
	case 10:
		ToggleUplink();
		T(TEXT("uplink_end completion"));
		break;
	case 11:
		TriggerDeploy();
		T(TEXT("deploy beacon prop"));
		break;
	case 12:
		TriggerBlink();
		T(TEXT("blink_out -> teleport event -> blink_in"));
		break;
	case 13:
		TriggerJump();
		T(TEXT("jump_start -> jump_air -> jump_land"));
		break;
	case 14:
		TriggerDash(0);
		T(TEXT("dash_f root_motion 2m drives actor/capsule"));
		break;
	case 15:
		ToggleStun();
		T(TEXT("stun_start -> stun_loop"));
		break;
	case 16:
		ToggleStun();
		T(TEXT("stun_end"));
		break;
	case 17:
		ToggleKnockdown(false);
		T(TEXT("knockdown_front -> prone_front"));
		break;
	case 18:
		ToggleKnockdown(false);
		T(TEXT("getup_front"));
		break;
	case 19:
		TriggerDeath(true);
		T(TEXT("death_back override -> dead_back"));
		break;
	case 20:
		TriggerRespawn();
		T(TEXT("respawn restore ready stance"));
		break;
	case 21:
		TriggerDialogue();
		T(TEXT("dialogue speech performance 15.2s + audio + visemes"));
		break;
	case 22:
		// Reset character state without clearing the sequence runner itself
		ResetCharacterInternal();
		bPaused = false; PlayRate = 1.f;
		if (Anim) { Anim->SetPaused(false); Anim->SetPlayRate(1.f); }
		bRunHeld = false; bSprintHeld = false; FacingRotateInput = 0.f;
		FacePresetIdx = -1; ManualBlinkL = ManualBlinkR = 0.f; bVisemeHold = false; VisemeIdx = 0;
		bSequenceMove = false; bSequenceAim = false;
		T(TEXT("SEQ_END reset ready state"));
		break;
	}
}

void AOperativeShowcase::ToggleSequence()
{
	if (bSequenceRunning) { bSequenceRunning = false; AppendEvent(TEXT("sequence stopped")); return; }
	bSequenceRunning = true;
	SequenceStep = 0;
	SequenceStepTime = 0.f;
	SequenceTrace.Reset();
	AppendEvent(TEXT("deterministic showcase sequence started"));
	UE_LOG(LogTemp, Display, TEXT("SHOWCASE_SEQUENCE_START"));
	// restart first step action immediately
	UpdateSequence(0.001f);
}

void AOperativeShowcase::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	float RawDt = FMath::Clamp(DeltaSeconds, 0.f, 5.f);
	float Dt = FMath::Clamp(RawDt, 0.f, 0.1f);
	CurrentTimeSec += RawDt;
	if (bAutoShot && !bDiagLogged && CurrentTimeSec >= 1.2f)
	{
		bDiagLogged = true;
		APlayerController* PC0 = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
		FString VT = PC0 && PC0->GetViewTarget() ? PC0->GetViewTarget()->GetName() : TEXT("none");
		UE_LOG(LogTemp, Display, TEXT("SHOWCASE_DIAG camMode=%d camLoc=%s camRot=%s vt=%s meshRot=%s showLoc=%s"), CameraMode,
			Camera ? *Camera->GetComponentLocation().ToString() : TEXT("none"),
			Camera ? *Camera->GetComponentRotation().ToString() : TEXT("none"), *VT,
			MeshComp ? *MeshComp->GetComponentRotation().ToString() : TEXT("none"), *GetActorLocation().ToString());
	}
	// FPS smoothing (wall-clock)
	PerfAccumTime += RawDt; PerfFrames++;
	if (PerfAccumTime >= 0.25f)
	{
		float FPS = PerfFrames / PerfAccumTime;
		SmoothedFPS = SmoothedFPS <= 0.f ? FPS : FMath::FInterpTo(SmoothedFPS, FPS, PerfAccumTime, 4.f);
		PerfAccumTime = 0.f; PerfFrames = 0;
	}
	// perf mode: 4 s wall-clock warm-up then 8 s wall-clock sample
	if (bPerfMode)
	{
		PerfPhaseTime += RawDt;
		if (PerfPhase == 0 && PerfPhaseTime >= 4.0f)
		{
			PerfPhase = 1; PerfPhaseTime = 0.f; PerfFrameMs.Reset();
		}
		else if (PerfPhase == 1)
		{
			PerfFrameMs.Add(RawDt * 1000.f);
			if (PerfPhaseTime >= 8.0f)
			{
				FinishPerfMode();
				return;
			}
		}
	}
	// sequence runs on wall-clock time so its trace stays aligned with real-time audio/animation
	if (bSequenceRunning) UpdateSequence(RawDt);
	UpdateMovement(Dt);
	UpdateStateMachine(Dt);
	UpdateAnimLayers();
	UpdateGroundAdaptation(Dt);
	UpdateMarkers();
	UpdateFaceMorphs(Dt);
	UpdateTargetsAndFx(Dt);
	UpdateCamera(Dt);
	// auto screenshot
	if (bAutoShot && CurrentTimeSec >= 2.5f)
	{
		bAutoShot = false;
		FString ShotPath;
		if (!FParse::Value(FCommandLine::Get(), TEXT("-AutoShot="), ShotPath) || ShotPath.IsEmpty())
			ShotPath = FPaths::ProjectSavedDir() / TEXT("AutoShot.png");
		FScreenshotRequest::RequestScreenshot(ShotPath, false, false);
		UE_LOG(LogTemp, Display, TEXT("SHOWCASE_AUTOSHOT %s"), *ShotPath);
		FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda([this](float) { if (bAutoQuit) FGenericPlatformMisc::RequestExit(false); return false; }), 1.0f);
	}
}

// ---------------- Extra instances ----------------
AOperativeExtra::AOperativeExtra()
{
	PrimaryActorTick.bCanEverTick = true;
	MeshComp = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("ExtraMesh"));
	RootComponent = MeshComp;
	MeshComp->SetRelativeRotation(FRotator(0, -90.f, 0));
	MeshComp->SetCollisionEnabled(ECollisionEnabled::NoCollision);
}

void AOperativeExtra::Setup(USkeletalMesh* InMesh, FString ClipId, const TArray<TObjectPtr<UMaterialInterface>>& Mats, float InPhase, int32 InLod, bool bAmber, TObjectPtr<UMaterialInterface> InCyan, TObjectPtr<UMaterialInterface> InAmber, TObjectPtr<UStaticMesh> InCube, TObjectPtr<UMaterialInterface> InAccent)
{
	Phase = InPhase;
	USkeletalMesh* Skel = LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Operative/Meshes/Operative.Operative"));
	if (!Skel) return;
	MeshComp->SetSkeletalMeshAsset(Skel);
	MeshComp->SetAnimationMode(EAnimationMode::AnimationBlueprint);
	MeshComp->SetAnimInstanceClass(UOperativeAnimInstance::StaticClass());
	MeshComp->InitAnim(true);
	Anim = Cast<UOperativeAnimInstance>(MeshComp->GetAnimInstance());
	for (int32 i = 0; i < Mats.Num(); ++i) if (Mats[i]) MeshComp->SetMaterial(i, Mats[i]);
	MeshComp->SetMaterial(4, bAmber ? InAmber : InCyan);
	MeshComp->SetForcedLOD(InLod + 1);
	if (Anim)
	{
		FString Path = FString::Printf(TEXT("/Game/Operative/Animations/%s.%s"), *ClipId, *ClipId);
		UAnimSequence* Seq = LoadObject<UAnimSequence>(nullptr, *Path);
		if (Seq)
		{
			Anim->PlayBase(Seq, true, 0.f, true);
			Anim->BaseTime = InPhase;
		}
	}
}

void AOperativeExtra::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
}
