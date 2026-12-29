#include "OperativeRoom.h"
#include "OperativeCharacter.h"
#include "Components/StaticMeshComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/SpotLightComponent.h"
#include "Components/PostProcessComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/TextRenderComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/TextureCube.h"
#include "Engine/World.h"
#include "Engine/DamageEvents.h"
#include "EngineUtils.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/ConstructorHelpers.h"

const FVector AOperativeRoom::Viewer(-620, -560, 0), AOperativeRoom::Station(-560, 520, 0), AOperativeRoom::RampFoot(-60, 640, 0), AOperativeRoom::StepsFoot(800, 640, 0), AOperativeRoom::Plateau(430, 640, 120), AOperativeRoom::Ledge(-1010, 60, 390);
static UMaterialInterface* RoomMat() { return LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/MorphRig/Materials/M_Room.M_Room")); }

// ------------------------------------------------------------------------------------------------ target
AOperativeTarget::AOperativeTarget()
{
	PrimaryActorTick.bCanEverTick = true; static ConstructorHelpers::FObjectFinder<UStaticMesh> C(TEXT("/Engine/BasicShapes/Cylinder.Cylinder")), S(TEXT("/Engine/BasicShapes/Sphere.Sphere")); RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	Post = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Post")); Post->SetupAttachment(RootComponent); Post->SetStaticMesh(C.Object); Post->SetRelativeLocation(FVector(0, 0, 50)); Post->SetRelativeScale3D(FVector(.07, .07, 1.0)); Post->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Plate = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Plate")); Plate->SetupAttachment(RootComponent); Plate->SetStaticMesh(S.Object); Plate->SetRelativeLocation(FVector(0, 0, 128)); Plate->SetRelativeScale3D(FVector(.46, .46, .62)); Plate->SetCollisionObjectType(ECC_WorldDynamic); Plate->SetCollisionResponseToAllChannels(ECR_Block); Plate->SetCollisionResponseToChannel(ECC_Pawn, ECR_Overlap); Plate->SetCollisionResponseToChannel(ECC_Visibility, ECR_Ignore); Plate->SetMobility(EComponentMobility::Movable);
}
void AOperativeTarget::BeginPlay() { Super::BeginPlay(); if (UMaterialInterface* M = RoomMat()) { Mid = UMaterialInstanceDynamic::Create(M, this); Mid->SetScalarParameterValue(TEXT("Grid"), 0.f); Plate->SetMaterial(0, Mid); UMaterialInstanceDynamic* P = UMaterialInstanceDynamic::Create(M, this); P->SetScalarParameterValue(TEXT("Grid"), 0.f); P->SetVectorParameterValue(TEXT("Color"), FLinearColor(.08f, .085f, .09f)); Post->SetMaterial(0, P); } }
void AOperativeTarget::Tick(float Dt)
{
	const float L = float((RailB - RailA).Size()); if (bMoving && L > 1.f) { Along += Dir * Speed * Dt; if (Along > L) { Along = L; Dir = -1.f; } if (Along < 0.f) { Along = 0.f; Dir = 1.f; } SetActorLocation(RailA + (RailB - RailA) * (Along / L)); }
	Flash = FMath::FInterpTo(Flash, 0.f, Dt, 5.f); if (Mid) { Mid->SetVectorParameterValue(TEXT("Color"), FMath::Lerp(FLinearColor(.72f, .70f, .64f), FLinearColor(1.f, .30f, .08f), FMath::Min(Flash, 1.f))); Mid->SetScalarParameterValue(TEXT("Emissive"), Flash * 2.2f); }
}
float AOperativeTarget::TakeDamage(float A, FDamageEvent const& E, AController* C, AActor* By) { ++Hits; Flash = 1.f; return A; }

// ------------------------------------------------------------------------------------------------ room
AOperativeRoom::AOperativeRoom()
{
	static ConstructorHelpers::FObjectFinder<UStaticMesh> C(TEXT("/Engine/BasicShapes/Cube.Cube")), Y(TEXT("/Engine/BasicShapes/Cylinder.Cylinder")); Cube = C.Object; Cylinder = Y.Object; RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	const FLinearColor Fl(.115f, .118f, .123f), Wall(.165f, .168f, .175f), Block(.21f, .213f, .22f), Dark(.045f, .048f, .052f); const FRotator R0 = FRotator::ZeroRotator;
	Box(TEXT("Floor"), FVector(0, 0, -10), FVector(3000, 2400, 20), R0, Fl, 1.f);
	Box(TEXT("WallN"), FVector(1500, 0, 230), FVector(20, 2400, 500), R0, Wall, .35f); Box(TEXT("WallS"), FVector(-1500, 0, 230), FVector(20, 2400, 500), R0, Wall, .35f); Box(TEXT("WallE"), FVector(0, 1200, 230), FVector(3000, 20, 500), R0, Wall, .35f); Box(TEXT("WallW"), FVector(0, -1200, 230), FVector(3000, 20, 500), R0, Wall, .35f);
	// ramp 20 degrees, plateau, six 20 cm steps
	const float A = FMath::DegreesToRadians(20.f), H = PlateauHeight, Run = H / FMath::Tan(A), Len = H / FMath::Sin(A), Th = 24.f; const FVector Mid(RampFoot.X + Run * .5f, RampFoot.Y, H * .5f), Up(-FMath::Sin(A), 0, FMath::Cos(A));
	Box(TEXT("Ramp"), Mid - Up * (Th * .5f), FVector(Len, 260, Th), FRotator(20, 0, 0), Block, 1.f); const float Px = RampFoot.X + Run; Box(TEXT("Plateau"), FVector(Px + 110, RampFoot.Y, H * .5f), FVector(220, 260, H), R0, Block, 1.f);
	for (int32 i = 0; i < 5; ++i) { const float Hz = H - 20.f * (i + 1); Box(*FString::Printf(TEXT("Step%d"), i), FVector(Px + 220 + 34.f * i + 17.f, RampFoot.Y, Hz * .5f), FVector(34, 260, Hz), R0, i % 2 ? Block : FLinearColor(.15f, .153f, .16f), 0.f); }
	Box(TEXT("Ledge"), FVector(Ledge.X, Ledge.Y, LedgeHeight * .5f), FVector(220, 220, LedgeHeight), R0, Block, 1.f);
	// motion viewer disc and prop station
	Box(TEXT("ViewerDisc"), Viewer + FVector(0, 0, .4), FVector(300, 300, 1.2), R0, FLinearColor(.075f, .078f, .083f), 1.f, true); Box(TEXT("Bench"), Station + FVector(-130, 0, 42), FVector(50, 150, 84), R0, Dark, 0.f); Box(TEXT("Pad"), Station + FVector(52, 20, .3), FVector(70, 70, .9), R0, FLinearColor(.05f, .22f, .26f), 0.f, true);
	Box(TEXT("RailL"), FVector(980, -640, 1), FVector(8, 640, 2), R0, Dark, 0.f); Box(TEXT("RailM"), FVector(1160, -260, 1), FVector(8, 640, 2), R0, Dark, 0.f); Box(TEXT("RailR"), FVector(720, -960, 1), FVector(560, 8, 2), R0, Dark, 0.f);
	auto Prop = [&](const TCHAR* N, const TCHAR* Path, const FVector& P, float S) { UStaticMeshComponent* M = CreateDefaultSubobject<UStaticMeshComponent>(N); M->SetupAttachment(RootComponent); M->SetRelativeLocation(P); M->SetRelativeScale3D(FVector(S)); M->SetCollisionEnabled(ECollisionEnabled::NoCollision); return M; };
	Beacon = Prop(TEXT("ShelfBeacon"), nullptr, Station + FVector(-128, -30, 88.2), 1.6f); Cell = Prop(TEXT("ShelfCell"), nullptr, Station + FVector(-128, 34, 87.2), 1.6f);
	Label(TEXT("LRamp"), TEXT("RAMP 20 deg"), RampFoot + FVector(-60, 0, .6), 180, 26, true); Label(TEXT("LSteps"), TEXT("STEPS 20 cm"), FVector(Px + 220 + 34 * 5 + 70, RampFoot.Y, .6), 0, 26, true); Label(TEXT("LView"), TEXT("MOTION VIEWER"), Viewer + FVector(-205, 0, .6), 0, 26, true); Label(TEXT("LProp"), TEXT("PROP CONTACT"), Station + FVector(150, 20, .6), 0, 26, true); Label(TEXT("LTarget"), TEXT("MOVING TARGETS"), FVector(800, -520, .6), 180, 30, true); Label(TEXT("LLedge"), TEXT("DROP LEDGE"), Ledge * FVector(1, 1, 0) + FVector(160, 0, .6), 0, 26, true);
	// light
	UDirectionalLightComponent* D = CreateDefaultSubobject<UDirectionalLightComponent>(TEXT("Key")); D->SetupAttachment(RootComponent); D->SetRelativeRotation(FRotator(-40, 214, 0)); D->SetIntensity(5.2f); D->SetLightColor(FLinearColor(1.f, .965f, .92f)); D->SetMobility(EComponentMobility::Movable); D->DynamicShadowDistanceMovableLight = 4200.f; D->DynamicShadowCascades = 3; D->CascadeDistributionExponent = 2.6f; D->LightSourceAngle = 1.2f; D->ContactShadowLength = .03f;
	UDirectionalLightComponent* F = CreateDefaultSubobject<UDirectionalLightComponent>(TEXT("Rim")); F->SetupAttachment(RootComponent); F->SetRelativeRotation(FRotator(-24, 28, 0)); F->SetIntensity(2.4f); F->SetLightColor(FLinearColor(.72f, .84f, 1.f)); F->SetCastShadows(false); F->SetMobility(EComponentMobility::Movable); F->ForwardShadingPriority = 0; D->ForwardShadingPriority = 1;
	static ConstructorHelpers::FObjectFinder<UTextureCube> Sky(TEXT("/Engine/MapTemplates/Sky/DaylightAmbientCubemap.DaylightAmbientCubemap")); USkyLightComponent* S = CreateDefaultSubobject<USkyLightComponent>(TEXT("Sky")); S->SetupAttachment(RootComponent); S->SetMobility(EComponentMobility::Movable); S->SourceType = SLS_SpecifiedCubemap; if (Sky.Succeeded()) S->Cubemap = Sky.Object; S->SetIntensity(1.9f); S->SetLightColor(FLinearColor(1.f, .90f, .80f)); S->bLowerHemisphereIsBlack = true; S->LowerHemisphereColor = FLinearColor(.18f, .20f, .22f);          // light bounced by the floor
	// neutral backdrop above the walls; starts far behind every camera distance used here
	UExponentialHeightFogComponent* G = CreateDefaultSubobject<UExponentialHeightFogComponent>(TEXT("Backdrop")); G->SetupAttachment(RootComponent); G->FogDensity = .08f; G->FogHeightFalloff = .001f; G->StartDistance = 5200.f; G->FogMaxOpacity = 1.f; G->SetFogInscatteringColor(FLinearColor(.20f, .215f, .235f)); G->SkyAtmosphereAmbientContributionColorScale = FLinearColor::Black;
	UPostProcessComponent* P = CreateDefaultSubobject<UPostProcessComponent>(TEXT("Post")); P->SetupAttachment(RootComponent); P->bUnbound = true; FPostProcessSettings& Q = P->Settings; Q.bOverride_AutoExposureMethod = true; Q.AutoExposureMethod = AEM_Manual; Q.bOverride_AutoExposureBias = true; Q.AutoExposureBias = 0.35f; Q.bOverride_AutoExposureApplyPhysicalCameraExposure = true; Q.AutoExposureApplyPhysicalCameraExposure = false; Q.bOverride_BloomIntensity = true; Q.BloomIntensity = .35f; Q.bOverride_MotionBlurAmount = true; Q.MotionBlurAmount = 0.f; Q.bOverride_VignetteIntensity = true; Q.VignetteIntensity = .15f; Q.bOverride_AmbientOcclusionIntensity = true; Q.AmbientOcclusionIntensity = .55f; Q.bOverride_AmbientOcclusionRadius = true; Q.AmbientOcclusionRadius = 60.f;
}

UStaticMeshComponent* AOperativeRoom::Box(const TCHAR* N, const FVector& C, const FVector& S, const FRotator& R, const FLinearColor& Col, float Grid, bool bCyl)
{
	UStaticMeshComponent* M = CreateDefaultSubobject<UStaticMeshComponent>(N); M->SetupAttachment(RootComponent); M->SetStaticMesh(bCyl ? Cylinder : Cube); M->SetRelativeLocationAndRotation(C, R); M->SetRelativeScale3D(S / 100.0); M->SetMobility(EComponentMobility::Static); M->SetCollisionProfileName(TEXT("BlockAll")); if (bCyl && S.Z < 3.0) M->SetCollisionEnabled(ECollisionEnabled::NoCollision); Boxes.Add(M); Colors.Add(Col); Grids.Add(Grid); return M;
}
void AOperativeRoom::Label(const TCHAR* N, const FString& T, const FVector& P, float Yaw, float Size, bool bFlat)
{
	UTextRenderComponent* C = CreateDefaultSubobject<UTextRenderComponent>(N); C->SetupAttachment(RootComponent); C->SetText(FText::FromString(T)); C->SetRelativeLocationAndRotation(P, FRotator(bFlat ? 90 : 0, Yaw, 0)); C->SetWorldSize(Size); C->SetHorizontalAlignment(EHTA_Center); C->SetVerticalAlignment(EVRTA_TextCenter); C->SetTextRenderColor(FColor(150, 160, 168)); C->SetCastShadow(false); Labels.Add(C);
}
void AOperativeRoom::OnConstruction(const FTransform& T) { Super::OnConstruction(T); }
void AOperativeRoom::BeginPlay()
{
	Super::BeginPlay(); UMaterialInterface* M = RoomMat();
	if (M) for (int32 i = 0; i < Boxes.Num(); ++i) { UMaterialInstanceDynamic* D = UMaterialInstanceDynamic::Create(M, this); D->SetVectorParameterValue(TEXT("Color"), Colors[i]); D->SetScalarParameterValue(TEXT("Grid"), Grids[i]); if (Boxes[i]->GetName() == TEXT("Pad")) D->SetScalarParameterValue(TEXT("Emissive"), .6f); Boxes[i]->SetMaterial(0, D); FloorMids.Add(D); }
	if (UStaticMesh* B = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/MorphRig/Props/SM_Operative_Beacon.SM_Operative_Beacon"))) { Beacon->SetMobility(EComponentMobility::Movable); Beacon->SetStaticMesh(B); } if (UStaticMesh* B = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/MorphRig/Props/SM_Operative_Cell.SM_Operative_Cell"))) { Cell->SetMobility(EComponentMobility::Movable); Cell->SetStaticMesh(B); }
	const FVector A[3] = { FVector(980, -940, 0), FVector(1160, -560, 0), FVector(460, -960, 0) }, Z[3] = { FVector(980, -340, 0), FVector(1160, 40, 0), FVector(980, -960, 0) }; const float Sp[3] = { 80.f, 130.f, 55.f };
	for (int32 i = 0; i < 3; ++i) { AOperativeTarget* T = GetWorld()->SpawnActor<AOperativeTarget>(A[i], FRotator::ZeroRotator); T->RailA = A[i]; T->RailB = Z[i]; T->Speed = Sp[i]; T->Along = 200.f * i; Targets.Add(T); }
}
void AOperativeRoom::SetTargetsMoving(bool b) { for (AOperativeTarget* T : Targets) T->bMoving = b; }
void AOperativeRoom::SetGridScroll(const FVector& O) { for (int32 i = 0; i < Boxes.Num(); ++i) if (Boxes[i]->GetName() == TEXT("ViewerDisc") && FloorMids.IsValidIndex(i)) FloorMids[i]->SetVectorParameterValue(TEXT("Scroll"), FLinearColor(float(O.X), float(O.Y), 0, 0)); }
AOperativeRoom* AOperativeRoom::Find(const UWorld* W) { TActorIterator<AOperativeRoom> I(W); return I ? *I : nullptr; }

// ------------------------------------------------------------------------------------------------ effects
AOperativeBeacon::AOperativeBeacon() { PrimaryActorTick.bCanEverTick = true; RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root")); Mesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Mesh")); Mesh->SetupAttachment(RootComponent); Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision); Ring = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Ring")); Ring->SetupAttachment(RootComponent); Ring->SetCollisionEnabled(ECollisionEnabled::NoCollision); Ring->SetCastShadow(false); }
void AOperativeBeacon::Setup(bool bB, const FLinearColor& C)
{
	Mesh->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Game/MorphRig/Props/SM_Operative_Beacon.SM_Operative_Beacon"))); Mesh->SetMaterial(0, LoadObject<UMaterialInterface>(nullptr, bB ? TEXT("/Game/MorphRig/Materials/MI_Operative_Armor_TeamB.MI_Operative_Armor_TeamB") : TEXT("/Game/MorphRig/Materials/MI_Operative_Armor_TeamA.MI_Operative_Armor_TeamA")));
	Ring->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"))); Mid = UMaterialInstanceDynamic::Create(LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/MorphRig/Materials/M_FxRing.M_FxRing")), this); Mid->SetVectorParameterValue(TEXT("Color"), C); Ring->SetMaterial(0, Mid);
}
void AOperativeBeacon::Tick(float Dt) { T += Dt; const float K = FMath::Fmod(T, 1.6f) / 1.6f, S = FMath::Lerp(.12f, .95f, K); Ring->SetWorldScale3D(FVector(S, S, .01)); FVector P = GetActorLocation(); P.Z -= 1.5; Ring->SetWorldLocationAndRotation(P, FRotator::ZeroRotator); if (Mid) { Mid->SetScalarParameterValue(TEXT("Fade"), (1.f - K) * FMath::Min(T * 3.f, 1.f)); Mid->SetScalarParameterValue(TEXT("Gain"), 2.2f); } }

AOperativeFxPiece::AOperativeFxPiece() { PrimaryActorTick.bCanEverTick = true; Mesh = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Mesh")); RootComponent = Mesh; Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision); Mesh->SetCastShadow(false); }
void AOperativeFxPiece::Init(UStaticMesh* M, const FLinearColor& C, float G, float L, const FVector& S0, const FVector& S1, float Core)
{
	Mesh->SetStaticMesh(M); Mid = UMaterialInstanceDynamic::Create(LoadObject<UMaterialInterface>(nullptr, Core < -1.5f ? TEXT("/Game/MorphRig/Materials/M_FxRing.M_FxRing") : TEXT("/Game/MorphRig/Materials/M_Fx.M_Fx")), this); Mid->SetVectorParameterValue(TEXT("Color"), C); Mid->SetScalarParameterValue(TEXT("Core"), Core); Mid->SetScalarParameterValue(TEXT("Gain"), G); Mesh->SetMaterial(0, Mid); Gain = G; Life = L; From = S0; To = S1; SetActorScale3D(S0);
}
void AOperativeFxPiece::Tick(float Dt)
{
	Age += Dt; const float K = FMath::Clamp(Age / Life, 0.f, 1.f); if (!bShot) SetActorScale3D(FMath::Lerp(From, To, 1.f - (1.f - K) * (1.f - K))); if (!Velocity.IsZero()) AddActorWorldOffset(Velocity * Dt); if (Mid) Mid->SetScalarParameterValue(TEXT("Fade"), bShot ? 1.f : 1.f - K * K);
	if (Age >= Life) { if (bShot && Victim.IsValid()) Victim->TakeDamage(5.f, FDamageEvent(), nullptr, this); if (OnEnd) OnEnd(); Destroy(); }
}

AOperativeFx::AOperativeFx()
{
	PrimaryActorTick.bCanEverTick = true; PrimaryActorTick.TickGroup = TG_PostPhysics; RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root")); static ConstructorHelpers::FObjectFinder<UStaticMesh> S(TEXT("/Engine/BasicShapes/Sphere.Sphere")), C(TEXT("/Engine/BasicShapes/Cylinder.Cylinder")), B(TEXT("/Engine/BasicShapes/Cube.Cube")), P(TEXT("/Engine/BasicShapes/Plane.Plane")); Sphere = S.Object; Cyl = C.Object; CubeM = B.Object; PlaneM = P.Object;
	Beam = Comp(TEXT("Beam")); Orb = Comp(TEXT("Orb")); Disc = Comp(TEXT("Disc")); for (int32 i = 0; i < 4; ++i) Holo.Add(Comp(*FString::Printf(TEXT("Holo%d"), i)));
}
UStaticMeshComponent* AOperativeFx::Comp(const TCHAR* N) { UStaticMeshComponent* C = CreateDefaultSubobject<UStaticMeshComponent>(N); C->SetupAttachment(RootComponent); C->SetCollisionEnabled(ECollisionEnabled::NoCollision); C->SetCastShadow(false); C->SetVisibility(false); C->SetUsingAbsoluteLocation(true); C->SetUsingAbsoluteRotation(true); C->SetUsingAbsoluteScale(true); return C; }
void AOperativeFx::Bind(AOperativeCharacter* C)
{
	Owner_ = C; C->OnEvent.AddUObject(this, &AOperativeFx::OnEvent); UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/MorphRig/Materials/M_Fx.M_Fx")); Beam->SetStaticMesh(Cyl); Orb->SetStaticMesh(Sphere); Disc->SetStaticMesh(PlaneM); for (int32 i = 0; i < Holo.Num(); ++i) Holo[i]->SetStaticMesh(i == 0 ? PlaneM : CubeM);
	for (UStaticMeshComponent* X : { Beam.Get(), Orb.Get(), Disc.Get(), Holo[0].Get(), Holo[1].Get(), Holo[2].Get(), Holo[3].Get() }) { UMaterialInstanceDynamic* D = UMaterialInstanceDynamic::Create(X == Disc ? LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/MorphRig/Materials/M_FxRing.M_FxRing")) : M, this); X->SetMaterial(0, D); Mids.Add(D); }
}
void AOperativeFx::Clear() { if (Placed.IsValid()) Placed->Destroy(); bHolo = false; OrbSize = 0.f; }

AOperativeFxPiece* AOperativeFx::Piece(UStaticMesh* M, const FVector& P, const FRotator& R, float G, float L, const FVector& S0, const FVector& S1, float Core)
{
	if (!Owner_.IsValid()) return nullptr; AOperativeFxPiece* X = GetWorld()->SpawnActor<AOperativeFxPiece>(P, R); if (X) X->Init(M, Owner_->TeamColor(), G, L, S0, S1, Core); return X;
}
void AOperativeFx::Shoot(const FVector& From, float Size, float Speed)
{
	++Shots; const FVector To = Owner_->AimTarget(); FVector D = To - From; float L = float(D.Size()); if (L < 40.f) { D = Owner_->GetActorForwardVector(); L = 600.f; } D.Normalize(); FHitResult H; FCollisionQueryParams Q(TEXT("shot"), false, Owner_.Get()); FCollisionObjectQueryParams O; O.AddObjectTypesToQuery(ECC_WorldStatic); O.AddObjectTypesToQuery(ECC_WorldDynamic); AActor* V = nullptr; if (GetWorld()->LineTraceSingleByObjectType(H, From, From + D * 2600.0, O, Q)) { L = H.Distance; V = H.GetActor(); }
	if (AOperativeFxPiece* P = Piece(Sphere, From, D.Rotation(), 9.f, FMath::Max(L / Speed, .02f), FVector(Size * 5, Size, Size), FVector(Size * 5, Size, Size))) { P->bShot = true; P->Velocity = D * Speed; P->Victim = V; const FVector E = From + D * L; TWeakObjectPtr<AOperativeFx> W(this); P->OnEnd = [W, E, Size]() { if (W.IsValid()) W->Piece(W->Sphere, E, FRotator::ZeroRotator, 5.f, .16f, FVector(Size * 1.5), FVector(Size * 6), -1.f); }; }
}

void AOperativeFx::OnEvent(AOperativeCharacter* C, FName S, const FOperativeEvent& E, uint32)
{
	if (C->bMinimalFx) return; const FString N = E.Name.ToString(); auto At = [&](const TCHAR* K) { return C->GetMesh()->GetSocketLocation(K); }; const FVector Fwd = C->GetMesh()->GetSocketRotation(TEXT("emitter_muzzle")).Vector(); const FVector Ground = C->GetActorLocation() - FVector(0, 0, 89);
	if (N.StartsWith(TEXT("muzzle_"))) { Piece(Sphere, At(TEXT("emitter_muzzle")) + Fwd * 5, Fwd.Rotation(), 10.f, .07f, FVector(.16, .07, .07), FVector(.34, .10, .10)); if (!C->IsViewing()) Shoot(At(TEXT("emitter_muzzle")), .045f, 4200.f); }
	else if (N == TEXT("cast_gather")) Piece(Sphere, At(*E.Socket.ToString()), FRotator::ZeroRotator, 3.f, .28f, FVector(.05), FVector(.16), -1.f);
	else if (N == TEXT("cast_release"))
	{
		if (S == TEXT("cast_directional")) { Piece(Sphere, At(TEXT("hand_l")), FRotator::ZeroRotator, 6.f, .14f, FVector(.12), FVector(.42), -1.f); if (!C->IsViewing()) Shoot(At(TEXT("hand_l")) + C->GetActorForwardVector() * 12.0, .11f, 1900.f); }
		else if (S == TEXT("cast_ground")) { const FVector P = Ground + C->GetActorForwardVector() * 190.0; Piece(PlaneM, P + FVector(0, 0, 2), FRotator::ZeroRotator, 4.f, .85f, FVector(.3, .3, 1), FVector(2.4, 2.4, 1), -2.f); Piece(Cyl, P + FVector(0, 0, 60), FRotator::ZeroRotator, 2.2f, .5f, FVector(.5, .5, 1.2), FVector(1.2, 1.2, .2), -1.f); }
		else if (S == TEXT("cast_self")) Piece(Sphere, C->GetActorLocation(), FRotator::ZeroRotator, 2.4f, .75f, FVector(.5), FVector(2.5), -1.f);
	}
	else if (N == TEXT("charge_release")) { Piece(Sphere, At(TEXT("emitter_muzzle")), Fwd.Rotation(), 9.f, .16f, FVector(.3), FVector(1.0, .8, .8), -1.f); if (!C->IsViewing()) Shoot(At(TEXT("emitter_muzzle")), .16f, 2600.f); }
	else if (N == TEXT("charge_vent") || N == TEXT("channel_break")) Piece(Sphere, At(TEXT("emitter_muzzle")), FRotator::ZeroRotator, 3.f, .3f, FVector(.1), FVector(.5), -1.f);
	else if (N == TEXT("channel_release")) Piece(Sphere, At(TEXT("emitter_muzzle")), FRotator::ZeroRotator, 6.f, .25f, FVector(.2), FVector(.7), -1.f);
	else if (N == TEXT("uplink_open")) bHolo = true; else if (N == TEXT("uplink_tap")) TapFlash = 1.f; else if (N == TEXT("uplink_confirm")) { TapFlash = 2.f; Piece(Cyl, Ground + FVector(0, 0, 90), FRotator::ZeroRotator, 1.6f, .6f, FVector(.9, .9, 1.8), FVector(1.1, 1.1, 2.4), -1.f); }
	else if (N == TEXT("blink_teleport") || N == TEXT("dissolve_end_begin") || N == TEXT("respawn_begin")) Piece(Cyl, C->GetActorLocation(), FRotator::ZeroRotator, 2.4f, .35f, FVector(.8, .8, 1.7), FVector(.15, .15, 2.6), -1.f);
	else if (N == TEXT("body_contact") || (N == TEXT("land") && S == TEXT("land_heavy"))) Piece(PlaneM, Ground + FVector(0, 0, 1.5), FRotator::ZeroRotator, .7f, .45f, FVector(.5, .5, 1), FVector(2.2, 2.2, 1), -2.f);
	else if (N == TEXT("beacon_release") && !C->IsViewing()) { if (Placed.IsValid()) Placed->Destroy(); const FTransform T = C->GetMesh()->GetSocketTransform(TEXT("beacon")); AOperativeBeacon* B = GetWorld()->SpawnActor<AOperativeBeacon>(T.GetLocation(), T.Rotator()); if (B) { B->Setup(C->IsTeamB(), C->TeamColor()); Placed = B; } }
	else if (N == TEXT("cell_dropped")) { const FTransform T = C->GetMesh()->GetSocketTransform(TEXT("cell_core")); AOperativeFxPiece* P = GetWorld()->SpawnActor<AOperativeFxPiece>(T.GetLocation(), T.Rotator()); if (P) { UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/MorphRig/Props/SM_Operative_Cell.SM_Operative_Cell")); P->Mesh->SetStaticMesh(M); P->bShot = true; P->Life = 4.f; P->Mesh->SetCollisionProfileName(TEXT("PhysicsActor")); P->Mesh->SetCollisionResponseToChannel(ECC_Pawn, ECR_Ignore); P->Mesh->SetSimulatePhysics(true); P->Mesh->AddImpulse(C->GetActorRightVector() * -60.0 + FVector(0, 0, 40), NAME_None, true); } }
	else if (N == TEXT("props_reset")) Clear();
}

void AOperativeFx::Tick(float Dt)
{
	AOperativeCharacter* C = Owner_.Get(); if (!C || Mids.Num() < 7) return; Clock += Dt; const FName S = C->GetState(); const bool bView = C->IsViewing(); const FName Clip = C->GetBody().Valid() ? C->GetBody().Clip->Id : NAME_None; const FName Q = bView ? Clip : S; auto Show = [&](UStaticMeshComponent* X, int32 I, float Fade, float Gain, float Core) { const bool b = Fade > .01f; X->SetVisibility(b); if (b) { Mids[I]->SetVectorParameterValue(TEXT("Color"), C->TeamColor()); Mids[I]->SetScalarParameterValue(TEXT("Fade"), Fade); Mids[I]->SetScalarParameterValue(TEXT("Gain"), Gain); Mids[I]->SetScalarParameterValue(TEXT("Core"), Core); } };
	const FTransform Mz = C->GetMesh()->GetSocketTransform(TEXT("emitter_muzzle")); const FVector Fw = Mz.GetUnitAxis(EAxis::X); const bool bMin = C->bMinimalFx;
	// channel beam follows the real muzzle axis
	BeamW = FMath::FInterpTo(BeamW, Q == TEXT("channel_loop") ? 1.f : 0.f, Dt, 18.f); if (BeamW > .01f) { double L = 900.0; FHitResult H; FCollisionQueryParams P(TEXT("beam"), false, C); FCollisionObjectQueryParams O; O.AddObjectTypesToQuery(ECC_WorldStatic); O.AddObjectTypesToQuery(ECC_WorldDynamic); if (GetWorld()->LineTraceSingleByObjectType(H, Mz.GetLocation(), Mz.GetLocation() + Fw * 1600.0, O, P)) { L = H.Distance; if (AOperativeTarget* T = ::Cast<AOperativeTarget>(H.GetActor())) T->Flash = FMath::Max(T->Flash, .8f); } if (bView) L = 260.0; const float W = (.020f + .006f * FMath::Sin(Clock * 47.f)) * BeamW; Beam->SetWorldTransform(FTransform(FRotationMatrix::MakeFromZ(Fw).ToQuat(), Mz.GetLocation() + Fw * L * .5, FVector(W, W, L / 100.0))); } Show(Beam, 0, bMin ? 0.f : BeamW, 3.2f, .5f);
	const float Want = Q == TEXT("charge_start") ? FMath::Clamp((C->GetBody().Frame() - 6.f) / 14.f, 0.f, 1.f) : Q == TEXT("charge_hold") ? 1.f + .12f * FMath::Sin(Clock * 14.f) : Q == TEXT("channel_loop") ? .45f + .08f * FMath::Sin(Clock * 33.f) : 0.f; OrbSize = FMath::FInterpTo(OrbSize, Want, Dt, Want > OrbSize ? 14.f : 26.f); Orb->SetWorldTransform(FTransform(FQuat::Identity, Mz.GetLocation() + Fw * 5.0, FVector(.15 * OrbSize + .001))); Show(Orb, 1, bMin ? 0.f : FMath::Min(OrbSize, 1.f), 5.f, .5f);
	const bool bUp = Q == TEXT("uplink_start") || Q == TEXT("uplink_loop") || Q == TEXT("uplink_end"); if (!bUp) bHolo = false; HoloW = FMath::FInterpTo(HoloW, bHolo ? 1.f : 0.f, Dt, 12.f); TapFlash = FMath::FInterpTo(TapFlash, 0.f, Dt, 9.f);
	const FTransform K = C->GetMesh()->GetSocketTransform(TEXT("console")); for (int32 i = 0; i < 4; ++i) { const FVector L = i == 0 ? FVector(0, 0, 2) : FVector((i - 2) * 5.0, 5.2 - 2.6 * i, 2.6); const FVector Sc = i == 0 ? FVector(.19, .13, 1) : FVector(.028, .018 + .010 * FMath::Sin(Clock * 5.f + i), .002); Holo[i]->SetWorldTransform(FTransform(K.GetRotation(), K.TransformPositionNoScale(L), Sc * FMath::Max(HoloW, .01f))); Show(Holo[i], 3 + i, bMin ? 0.f : HoloW, i == 0 ? .5f + .5f * TapFlash : 4.f, .5f); }
	const float DiscW = Q == TEXT("uplink_loop") || Q == TEXT("uplink_end") ? HoloW : 0.f; const float R = 1.15f + .05f * FMath::Sin(Clock * 4.f); Disc->SetWorldTransform(FTransform(FQuat(FVector::UpVector, Clock * .8f), C->GetActorLocation() - FVector(0, 0, 90.4), FVector(R, R, 1))); Show(Disc, 2, bMin ? 0.f : DiscW, 1.2f, -1.f);
	// blade trail only inside the hit window: a dense fan between the last and the current blade position
	bool bNow = false;
	if (!bMin && (Q == TEXT("melee_1") || Q == TEXT("melee_2") || Q == TEXT("melee_3")) && C->GetBody().Valid())
	{
		const FOperativeClip* X = C->GetBody().Clip; const float T = C->GetBody().Time;
		if (T >= X->EventTime(TEXT("hit_window_begin")) - .02f && T <= X->EventTime(TEXT("hit_window_end")) + .02f)
		{
			const FVector A = C->GetMesh()->GetSocketLocation(TEXT("blade_base")), B = C->GetMesh()->GetSocketLocation(TEXT("blade_tip")); bNow = true;
			if (bTrail) { const int32 N = FMath::Clamp(int32((B - TrailB).Size() / 3.0), 1, 14); for (int32 i = 1; i <= N; ++i) { const float Kt = float(i) / N; const FVector P = FMath::Lerp(TrailA, A, Kt), R_ = FMath::Lerp(TrailB, B, Kt), D = (R_ - P).GetSafeNormal() * (B - A).Size(); Piece(CubeM, P + D * .55, D.Rotation(), .55f, .10f + .05f * Kt, FVector(D.Size() / 100.0 * .9, .005, .036), FVector(D.Size() / 100.0 * .9, .003, .020)); } }
			TrailA = A; TrailB = B;
		}
	}
	bTrail = bNow;
}

void AOperativeRoom::SetCloseUp(bool b)
{
	TArray<UDirectionalLightComponent*> L; GetComponents(L); for (UDirectionalLightComponent* D : L) if (D->GetFName() == TEXT("Key")) { const float Want = b ? 420.f : 4200.f; if (D->DynamicShadowDistanceMovableLight != Want) D->SetDynamicShadowDistanceMovableLight(Want); }
}
