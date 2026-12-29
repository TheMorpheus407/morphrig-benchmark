#include "OperativeCharacter.h"
#include "OperativeMovementComponent.h"
#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/AudioComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "Engine/DamageEvents.h"
#include "Engine/OverlapResult.h"
#include "Sound/SoundWave.h"
#include "Misc/App.h"

DEFINE_LOG_CATEGORY_STATIC(LogOperative, Log, All);
using namespace EOpFlag;
static float Curve01(float A, float B, float X) { return FMath::SmoothStep(A, B, X); }

// ================================================================================================ state table (documented in docs/animation_state_contract.md)
const TMap<FName, FOpStateDef>& AOperativeCharacter::States()
{
	static TMap<FName, FOpStateDef> T; if (T.Num()) return T;
	auto A = [&](const TCHAR* S, const TCHAR* Next, int32 Prio, uint32 Fl, float In, const TCHAR* Interrupt = nullptr) { FOpStateDef D; D.Clip = S; D.Next = Next; D.Priority = Prio; D.Flags = Fl; D.BlendIn = In; if (Interrupt) D.Interrupt = Interrupt; T.Add(S, D); };
	// locomotion: anything may replace it
	A(TEXT("idle"), TEXT("idle"), 0, AnyExit | FreeFacing | Planted, .26f); A(TEXT("move"), TEXT("move"), 0, AnyExit | FreeFacing, .20f);
	A(TEXT("start_f"), TEXT("move"), 0, AnyExit | FreeFacing, .12f); A(TEXT("stop_f"), TEXT("idle"), 0, AnyExit, .10f);
	A(TEXT("turn_l90"), TEXT("idle"), 0, AnyExit, .14f); A(TEXT("turn_r90"), TEXT("idle"), 0, AnyExit, .14f); A(TEXT("pivot_l180"), TEXT("move"), 0, AnyExit, .10f); A(TEXT("pivot_r180"), TEXT("move"), 0, AnyExit, .10f);
	A(TEXT("jump_start"), TEXT("jump_air"), 30, FreeFacing, .09f); A(TEXT("jump_air"), TEXT("jump_air"), 30, Airborne | FreeFacing, .20f); A(TEXT("fall"), TEXT("fall"), 30, Airborne | FreeFacing, .32f); A(TEXT("jump_land"), TEXT("idle"), 20, MoveExit | ActExit | Planted, .07f); A(TEXT("land_heavy"), TEXT("idle"), 40, MoveExit | ActExit | Planted, .07f);
	// evasion
	for (const TCHAR* N : { TEXT("dash_f"), TEXT("dash_b"), TEXT("dash_l"), TEXT("dash_r") }) A(N, TEXT("idle"), 30, ActExit | MoveExit, .07f);
	A(TEXT("blink_out"), TEXT("blink_in"), 35, Spell, .08f); A(TEXT("blink_in"), TEXT("idle"), 35, ActExit | MoveExit | Planted, 0.f);
	// weapon and casts
	A(TEXT("melee_1"), TEXT("idle"), 20, Weapon | ActExit | MoveExit, .10f); A(TEXT("melee_2"), TEXT("idle"), 20, Weapon | ActExit | MoveExit, .12f); A(TEXT("melee_3"), TEXT("idle"), 20, Weapon | ActExit | MoveExit, .12f);
	A(TEXT("ranged_fire"), TEXT("idle"), 20, Weapon | Layered | Aimed | FreeFacing | ActExit, .09f); A(TEXT("ranged_burst"), TEXT("idle"), 20, Weapon | Layered | Aimed | FreeFacing | ActExit, .09f); A(TEXT("reload"), TEXT("idle"), 20, Weapon | Layered | FreeFacing | ActExit, .16f);
	A(TEXT("cast_directional"), TEXT("idle"), 20, Spell | Layered | Aimed | FreeFacing | ActExit, .12f); A(TEXT("cast_ground"), TEXT("idle"), 20, Spell | ActExit | MoveExit | Planted, .14f); A(TEXT("cast_self"), TEXT("idle"), 20, Spell | ActExit | MoveExit | Planted, .14f);
	A(TEXT("channel_start"), TEXT("channel_loop"), 20, Spell | Aimed | MoveBreak | Planted | Grip, .14f, TEXT("channel_interrupt")); A(TEXT("channel_loop"), TEXT("channel_loop"), 20, Spell | Aimed | MoveBreak | Planted | Grip, .10f, TEXT("channel_interrupt")); A(TEXT("channel_end"), TEXT("idle"), 20, Aimed | ActExit | MoveExit | Planted, .12f); A(TEXT("channel_interrupt"), TEXT("idle"), 20, ActExit | MoveExit | Planted, .10f);
	A(TEXT("charge_start"), TEXT("charge_hold"), 20, Spell | Planted, .14f, TEXT("charge_cancel")); A(TEXT("charge_hold"), TEXT("charge_hold"), 20, Spell | Planted, .10f, TEXT("charge_cancel")); A(TEXT("charge_release"), TEXT("idle"), 20, Aimed | ActExit | MoveExit, .08f); A(TEXT("charge_cancel"), TEXT("idle"), 20, ActExit | MoveExit | Planted, .12f);
	A(TEXT("deploy"), TEXT("idle"), 20, ActExit | MoveExit | Planted, .14f);
	A(TEXT("uplink_start"), TEXT("uplink_loop"), 20, Spell | MoveBreak | Planted, .16f, TEXT("uplink_cancel")); A(TEXT("uplink_loop"), TEXT("uplink_loop"), 20, Spell | MoveBreak | Planted, .10f, TEXT("uplink_cancel")); A(TEXT("uplink_end"), TEXT("idle"), 20, ActExit | MoveExit | Planted, .10f); A(TEXT("uplink_cancel"), TEXT("idle"), 20, ActExit | MoveExit | Planted, .10f);
	// social
	for (const TCHAR* N : { TEXT("greet"), TEXT("victory"), TEXT("defeat") }) A(N, TEXT("idle"), 10, Social | AnyExit | MoveBreak | Planted | NoLook, .28f);
	A(TEXT("dialogue"), TEXT("idle"), 10, Social | AnyExit | MoveBreak | Planted | NoLook, .30f);
	// forced
	A(TEXT("knockback"), TEXT("idle"), 55, Forced | ActExit | MoveExit | NoLook, .07f);
	A(TEXT("stun_start"), TEXT("stun_loop"), 60, Forced | NoLook | Planted, .10f); A(TEXT("stun_loop"), TEXT("stun_loop"), 60, Forced | NoLook | Planted, .16f); A(TEXT("stun_end"), TEXT("idle"), 60, Forced | ActExit | MoveExit | NoLook | Planted, .16f);
	A(TEXT("sleep_start"), TEXT("sleep_loop"), 58, Forced | NoLook, .16f); A(TEXT("sleep_loop"), TEXT("sleep_loop"), 58, Forced | NoLook, .16f); A(TEXT("sleep_end"), TEXT("idle"), 58, Forced | ActExit | MoveExit | NoLook, .16f);
	A(TEXT("knockup_start"), TEXT("knockup_air"), 70, Forced | NoLook | Airborne, .07f); A(TEXT("knockup_air"), TEXT("knockup_air"), 70, Forced | NoLook | Airborne, .16f);
	for (const TCHAR* S : { TEXT("front"), TEXT("back") })
	{
		A(*FString::Printf(TEXT("knockdown_%s"), S), *FString::Printf(TEXT("prone_%s"), S), 70, Forced | NoLook | Floor, .08f); A(*FString::Printf(TEXT("prone_%s"), S), *FString::Printf(TEXT("prone_%s"), S), 70, Forced | NoLook | Floor, .16f); A(*FString::Printf(TEXT("getup_%s"), S), TEXT("idle"), 70, Forced | NoLook | Floor | ActExit | MoveExit, .14f);
		A(*FString::Printf(TEXT("death_%s"), S), *FString::Printf(TEXT("dead_%s"), S), 100, Forced | NoLook | Floor, .08f); A(*FString::Printf(TEXT("dead_%s"), S), *FString::Printf(TEXT("dead_%s"), S), 100, Forced | NoLook | Floor, .20f);
	}
	A(TEXT("respawn"), TEXT("idle"), 110, Forced | ActExit | MoveExit | NoLook | Planted, 0.f);
	T[TEXT("idle")].Clip = NAME_None; T[TEXT("move")].Clip = NAME_None;
	return T;
}

// ================================================================================================ setup
AOperativeCharacter::AOperativeCharacter(const FObjectInitializer& Init) : Super(Init.SetDefaultSubobjectClass<UOperativeMovementComponent>(ACharacter::CharacterMovementComponentName))
{
	PrimaryActorTick.bCanEverTick = false; GetCapsuleComponent()->InitCapsuleSize(32.f, 90.f); bUseControllerRotationYaw = false; GetCapsuleComponent()->SetCollisionResponseToChannel(ECC_Visibility, ECR_Ignore);
	USkeletalMeshComponent* S = GetMesh();
	S->SetRelativeLocationAndRotation(FVector(0, 0, -90), FRotator(0, -90, 0)); S->SetAnimInstanceClass(UOperativeAnimInstance::StaticClass()); S->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones; S->SetCollisionEnabled(ECollisionEnabled::NoCollision); S->bEnableUpdateRateOptimizations = false; S->SetBoundsScale(1.6f); S->bPerBoneMotionBlur = false;
	auto Follower = [&](const TCHAR* N) { USkeletalMeshComponent* C = CreateDefaultSubobject<USkeletalMeshComponent>(N); C->SetupAttachment(S); C->SetCollisionEnabled(ECollisionEnabled::NoCollision); C->SetCastShadow(false); C->SetVisibility(false); C->SetBoundsScale(1.6f); return C; };
	OutlineMesh = Follower(TEXT("OutlineMesh")); WireMesh = Follower(TEXT("WireMesh")); Voice = CreateDefaultSubobject<UAudioComponent>(TEXT("Voice")); Voice->SetupAttachment(S); Voice->bAutoActivate = false;
	Rng.Initialize(1701);
}

/** The mesh is loaded per instance, not by the class default object: assets loaded at start-up are pinned and could not be re-imported. */
void AOperativeCharacter::OnConstruction(const FTransform& T)
{
	Super::OnConstruction(T); if (GetMesh()->GetSkeletalMeshAsset()) return;
	if (USkeletalMesh* M = LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/MorphRig/Character/SK_Operative.SK_Operative"))) for (USkeletalMeshComponent* C : { GetMesh(), OutlineMesh.Get(), WireMesh.Get() }) C->SetSkeletalMesh(M);
}

UOperativeMovementComponent* AOperativeCharacter::Move() const { return CastChecked<UOperativeMovementComponent>(GetCharacterMovement()); }

void AOperativeCharacter::BeginPlay()
{
	Super::BeginPlay(); Set = UOperativeClipSet::Get(); SpawnTransform = GetActorTransform(); FacingYaw = GetActorRotation().Yaw; OutlineMesh->SetLeaderPoseComponent(GetMesh()); WireMesh->SetLeaderPoseComponent(GetMesh());
	if (USoundBase* S = LoadObject<USoundBase>(nullptr, TEXT("/Game/MorphRig/Audio/S_dialogue.S_dialogue"))) { Voice->SetSound(S); Voice->OnAudioPlaybackPercentNative.AddUObject(this, &AOperativeCharacter::OnVoice); }
	if (UMaterialInterface* W = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/MorphRig/Materials/M_Wire.M_Wire"))) for (int32 i = 0; i < WireMesh->GetNumMaterials(); ++i) WireMesh->SetMaterial(i, W);
	if (UMaterialInterface* O = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/MorphRig/Materials/M_Outline.M_Outline"))) { OutlineMid = UMaterialInstanceDynamic::Create(O, this); for (int32 i = 0; i < OutlineMesh->GetNumMaterials(); ++i) OutlineMesh->SetMaterial(i, OutlineMid); }
	LastZ = GetActorLocation().Z; SetTeam(false); if (!Set) UE_LOG(LogOperative, Error, TEXT("clip library missing - run tools/import_unreal.py"));
}

static FString Low(FName N) { return N.ToString().ToLower(); }          // engine names ignore case; print them exactly as in the manifest
void AOperativeCharacter::Trace(const TCHAR* Kind, const FString& Text) { OnTrace.Broadcast(this, Kind, Text); }
bool AOperativeCharacter::Grounded() const { return Move()->IsMovingOnGround(); }
float AOperativeCharacter::GetSpeed2D() const { return float(GetVelocity().Size2D()); }
float AOperativeCharacter::LocalAngle(const FVector& W) const { return FMath::FindDeltaAngleDegrees(float(GetActorRotation().Yaw), float(W.Rotation().Yaw)); }
bool AOperativeCharacter::IsActionable() const { return !bDead && !HasEffect(TEXT("stasis")) && !Has(Forced); }
const FOpDebug& AOperativeCharacter::GetDebug() const { static const FOpDebug Empty; const UOperativeAnimInstance* I = Cast<UOperativeAnimInstance>(GetMesh()->GetAnimInstance()); return I ? I->Debug : Empty; }
bool AOperativeCharacter::IsOutlined() const { return OutlineMesh->IsVisible(); }
FVector AOperativeCharacter::MuzzleWorld() const { return GetMesh()->GetSocketLocation(TEXT("emitter_muzzle")); }
EOperativeStance AOperativeCharacter::ShownStance() const { return Stance != EOperativeStance::Auto ? Stance : CombatTimer > 0.f || bAiming ? EOperativeStance::Combat : EOperativeStance::Relaxed; }
FVector AOperativeCharacter::AimTarget() const { return bManualAim ? MuzzleWorld() + GetMesh()->GetComponentTransform().TransformVectorNoScale(OpMath::AimDir(ManualAim.X, ManualAim.Y)) * 600.0 : AimPoint; }

// ================================================================================================ state machine
bool AOperativeCharacter::Refuse(FName S, const TCHAR* Why) { Trace(TEXT("REJECT"), FString::Printf(TEXT("%s in %s: %s"), *Low(S), *Low(State), Why)); return false; }

bool AOperativeCharacter::Enter(FName S, float Blend, float StartFrame, const TCHAR* Why)
{
	const FOpStateDef* D = Def(S); if (!D || !Set) return false; const FName Old = State;
	// ---- leave: open windows close, manipulated props get a defined place
	if (HitWindow) { Trace(TEXT("WINDOW"), FString::Printf(TEXT("hit window %d closed by leaving %s"), HitWindow, *Low(Old))); HitWindow = 0; }
	if (Old == TEXT("deploy") && bBeaconHome && Body.Valid() && Body.Time > Body.Clip->EventTime(TEXT("beacon_attach"), 99.f) && !Body.bDone) { BeaconShow = 0.f; Trace(TEXT("PROP"), TEXT("beacon returned to the belt dock")); }
	if (Old == TEXT("dialogue") && S != Old) Voice->FadeOut(.15f, 0.f);
	if ((D->Flags & (Forced | Floor)) || (S != TEXT("idle") && S != TEXT("move") && !(D->Flags & (Airborne | AnyExit)) && Upper.Valid())) StopUpper(*FString::Printf(TEXT("replaced by %s"), *Low(S)));
	for (const TCHAR* E : { TEXT("sleep"), TEXT("stun") }) if (Effects.Contains(E) && Old.ToString().StartsWith(E) && (!S.ToString().StartsWith(E) || S.ToString().EndsWith(TEXT("_end")))) Effects.Remove(E);          // the tag ends together with the state
	State = S; StateTime = 0.f; HoldTimer = 0.f; Body = FOpPlay(); Body.Id = NextPlay++; YawDone = 0.f;
	if (!D->Clip.IsNone()) { Body.Clip = Set->Find(D->Clip); Body.Time = StartFrame / 30.f; }
	const float Bl = Blend < 0.f ? D->BlendIn : Blend; if (Bl > 0.f) { TransitionTime = Bl; Change(); }
	Trace(TEXT("STATE"), FString::Printf(TEXT("%s -> %s%s%s"), *Low(Old), *Low(S), *Why ? TEXT("  ") : TEXT(""), Why));
	if (D->Priority >= 20 && !(D->Flags & Social)) CombatTimer = 6.f;
	Move()->bDriven = false;
	if (S == TEXT("dialogue")) { Voice->Stop(); Voice->SetVolumeMultiplier(1.f); Voice->SetPitchMultiplier(ActionRate); Voice->Play(StartFrame / 30.f); }
	if (S == TEXT("blink_out")) DriveDir = MoveInput.IsNearlyZero(.05) ? GetActorForwardVector() : MoveInput.GetSafeNormal2D();
	if (S == TEXT("start_f") || S == TEXT("stop_f") || S == TEXT("pivot_l180") || S == TEXT("pivot_r180")) DriveDir = S == TEXT("start_f") ? GetActorForwardVector() : GetVelocity().GetSafeNormal2D(SMALL_NUMBER, GetActorForwardVector());
	return true;
}

void AOperativeCharacter::ToLocomotion(float Blend, const TCHAR* Why)
{
	if (!Grounded()) { if (State != TEXT("jump_air") && State != TEXT("fall")) Enter(GetVelocity().Z < -650.0 ? TEXT("fall") : TEXT("jump_air"), Blend, 0.f, Why); return; }
	const bool bGo = GetSpeed2D() > 60.f; if (bGo) { Phase = 0.f; PrevPhase = 0.f; } Enter(bGo ? TEXT("move") : TEXT("idle"), Blend, 0.f, Why);
}

bool AOperativeCharacter::StartUpper(FName Clip, float StartFrame)
{
	const FOperativeClip* C = Set->Find(Clip); if (!C) return false; if (Upper.Valid()) StopUpper(TEXT("replaced"));
	Upper = FOpPlay(); Upper.Clip = C; Upper.Time = StartFrame / 30.f; Upper.Id = NextPlay++; TransitionTime = Def(Clip)->BlendIn; Change(); CombatTimer = 6.f;
	Trace(TEXT("LAYER"), FString::Printf(TEXT("%s over %s"), *Low(Clip), *Low(State))); return true;
}

void AOperativeCharacter::StopUpper(const TCHAR* Why)
{
	if (!Upper.Valid()) return; const FOperativeClip* C = Upper.Clip; const float T = Upper.Time; const bool bDone = Upper.bDone; Upper = FOpPlay(); TransitionTime = bDone ? .14f : .18f; Change();
	Trace(TEXT("LAYER"), FString::Printf(TEXT("%s ends at frame %.1f: %s"), *Low(C->Id), T * 30.f, Why));
	if (C->Id == TEXT("reload") && T > C->EventTime(TEXT("cell_detach"), 99.f) && T < C->EventTime(TEXT("cell_insert"), 0.f) ) { bCellSeated = false; CellShow = 0.f; FOperativeEvent E; E.Name = TEXT("cell_dropped"); E.Socket = TEXT("hand_l"); Trace(TEXT("PROP"), TEXT("power cell dropped, emitter empty until the next reload")); OnEvent.Broadcast(this, C->Id, E, 0); }
}

/** voluntary actions */
bool AOperativeCharacter::Request(FName S, const TCHAR* Why)
{
	const FOpStateDef* D = Def(S); if (!D) return false;
	if (bDead) return Refuse(S, TEXT("dead")); if (HasEffect(TEXT("stasis"))) return Refuse(S, TEXT("stasis"));
	const FOpStateDef* C = Def(State); if (bViewing) EndView();
	if (C && (C->Flags & Forced) && !(Body.bRecovered && (C->Flags & ActExit))) return Refuse(S, *Low(State));
	if ((D->Flags & Spell) && HasEffect(TEXT("silence"))) return Refuse(S, TEXT("silenced")); if ((D->Flags & Weapon) && HasEffect(TEXT("disarm"))) return Refuse(S, TEXT("disarmed"));
	if (HasEffect(TEXT("fear")) || HasEffect(TEXT("charm")) || HasEffect(TEXT("taunt"))) return Refuse(S, TEXT("not in control"));
	const bool bTravel = S == TEXT("jump_start") || S == TEXT("blink_out") || S.ToString().StartsWith(TEXT("dash_")); if (bTravel && HasEffect(TEXT("root"))) return Refuse(S, TEXT("rooted"));
	if (S.ToString().StartsWith(TEXT("ranged")) && !bCellSeated) { Trace(TEXT("PROP"), TEXT("emitter is empty: reload first")); return Request(TEXT("reload"), TEXT("empty emitter")); }
	const bool bUp = (D->Flags & Layered) != 0;
	if (!bUp && !Grounded()) return Refuse(S, TEXT("airborne"));
	if (Upper.Valid() && !Upper.bRecovered && D->Priority <= 20) { Queued = S; QueuedAge = 0.f; return true; }
	const bool bFree = !C || (C->Flags & (AnyExit | Airborne)) || (Body.bRecovered && (C->Flags & ActExit)) || C->Priority < D->Priority;
	if (!bFree || (bUp && State == TEXT("jump_start"))) { Queued = S; QueuedAge = 0.f; Trace(TEXT("QUEUE"), FString::Printf(TEXT("%s after %s"), *Low(S), *Low(State))); return true; }
	if (bUp) { if (C && !(C->Flags & (AnyExit | Airborne))) ToLocomotion(.16f, TEXT("layered action")); else if (C && (C->Flags & Social)) ToLocomotion(.2f, TEXT("layered action")); return StartUpper(S, S == TEXT("reload") && !bCellSeated ? 20.f : bAiming && S != TEXT("reload") && S != TEXT("cast_directional") ? 3.f : 0.f); }
	if (Upper.Valid()) StopUpper(*FString::Printf(TEXT("cancelled by %s"), *Low(S)));
	return Enter(S, -1.f, S == TEXT("jump_start") && GetSpeed2D() > 180.f ? 4.f : 0.f, Why);
}

bool AOperativeCharacter::InterruptAction(const TCHAR* Why)
{
	if (Upper.Valid()) { StopUpper(Why); return true; }
	const FOpStateDef* D = Def(State); if (!D || (D->Flags & Forced) || (D->Flags & AnyExit && !(D->Flags & Social))) return false;
	Trace(TEXT("INTERRUPT"), FString::Printf(TEXT("%s at frame %.1f loop %d: %s"), *Low(State), Body.Frame(), Body.Loop, Why));
	if (!D->Interrupt.IsNone()) return Enter(D->Interrupt, -1.f, 0.f, Why); ToLocomotion(.18f, Why); return true;
}

bool AOperativeCharacter::Do(FName C)
{
	if (C == TEXT("jump")) return Request(TEXT("jump_start"), TEXT("input")); if (C == TEXT("dash")) return Dash(MoveInput.IsNearlyZero(.05) ? GetActorForwardVector() : MoveInput); if (C == TEXT("blink")) return Request(TEXT("blink_out"), TEXT("input"));
	if (C == TEXT("melee"))
	{
		static const FName Seq[3] = { TEXT("melee_1"), TEXT("melee_2"), TEXT("melee_3") }; for (int32 i = 0; i < 2; ++i) if (State == Seq[i]) { if (Body.Time >= Body.Clip->EventTime(TEXT("combo_window"), 99.f)) return Enter(Seq[i + 1], -1.f, 0.f, TEXT("combo")); Queued = Seq[i + 1]; QueuedAge = 0.f; Trace(TEXT("QUEUE"), TEXT("combo")); return true; }
		return Request(Seq[0], TEXT("input"));
	}
	if (C == TEXT("channel")) return Request(TEXT("channel_start"), TEXT("input")); if (C == TEXT("channel_stop")) { if (State == TEXT("channel_loop")) return Enter(TEXT("channel_end"), -1.f, 0.f, TEXT("released")); return State == TEXT("channel_start") ? InterruptAction(TEXT("released early")) : false; }
	if (C == TEXT("charge")) return Request(TEXT("charge_start"), TEXT("input")); if (C == TEXT("charge_release")) { if (State == TEXT("charge_hold")) return Enter(TEXT("charge_release"), -1.f, 0.f, TEXT("released")); if (State == TEXT("charge_start")) { bLeaving = true; return true; } return false; } if (C == TEXT("charge_cancel")) return State == TEXT("charge_hold") || State == TEXT("charge_start") ? InterruptAction(TEXT("cancelled")) : false;
	if (C == TEXT("uplink")) return Request(TEXT("uplink_start"), TEXT("input")); if (C == TEXT("uplink_cancel")) return State == TEXT("uplink_start") || State == TEXT("uplink_loop") ? InterruptAction(TEXT("cancelled")) : false;
	if (C == TEXT("interrupt")) return InterruptAction(TEXT("user interrupt")); if (C == TEXT("respawn")) return Respawn();
	if (C == TEXT("deploy") && !bBeaconHome) return Refuse(C, TEXT("beacon already deployed"));
	return Request(C, TEXT("input"));
}

bool AOperativeCharacter::Dash(FVector W)
{
	W.Z = 0; if (W.IsNearlyZero()) W = GetActorForwardVector(); const float A = LocalAngle(W); const FName S = FMath::Abs(A) <= 45.f ? TEXT("dash_f") : FMath::Abs(A) >= 135.f ? TEXT("dash_b") : A > 0.f ? TEXT("dash_r") : TEXT("dash_l");
	const FVector Dir = W.GetSafeNormal(); if (!Request(S, TEXT("input"))) return false; DriveDir = Dir; return true;
}

bool AOperativeCharacter::Hit(FVector From, float Strength)
{
	if (bDead || HasEffect(TEXT("stasis")) || State == TEXT("respawn")) { Trace(TEXT("REJECT"), FString::Printf(TEXT("hit ignored in %s"), *Low(State))); return false; }
	From.Z = 0; const float A = LocalAngle(From.IsNearlyZero() ? GetActorForwardVector() : From); const FName N = FMath::Abs(A) <= 45.f ? TEXT("hit_f") : FMath::Abs(A) >= 135.f ? TEXT("hit_b") : A > 0.f ? TEXT("hit_r") : TEXT("hit_l"); CombatTimer = 6.f;
	if (State == TEXT("sleep_start") || State == TEXT("sleep_loop")) { Trace(TEXT("INTERRUPT"), TEXT("woken by a hit")); return Enter(TEXT("sleep_end"), -1.f, 0.f, TEXT("damage")); }
	if (State.ToString().StartsWith(TEXT("uplink_")) && (Def(State)->Flags & MoveBreak)) InterruptAction(TEXT("damage"));
	if (Has(Floor)) return false;                                                                   // lying or falling bodies keep their full-body reaction
	const FOperativeClip* C = Set->Find(N); HitClip = N; HitPlay = FOpSample(); HitPlay.Seq = C->Sequence; HitTime = 0.f; HitPower = FMath::Clamp(Strength, .2f, 1.3f); StatusC = FLinearColor(1.f, .9f, .8f); StatusW = FMath::Max(StatusW, .7f);
	Trace(TEXT("HIT"), FString::Printf(TEXT("%s additive over %s"), *Low(N), *Low(State))); return true;
}

bool AOperativeCharacter::Apply(FName E, float Sec, FVector From)
{
	if (bDead) { Trace(TEXT("REJECT"), FString::Printf(TEXT("%s: dead"), *Low(E))); return false; } if (bViewing) EndView();
	if (HasEffect(TEXT("stasis")) && E != TEXT("stasis")) return Refuse(E, TEXT("stasis")); if (State == TEXT("respawn")) return Refuse(E, TEXT("respawning"));
	From.Z = 0; if (From.IsNearlyZero()) From = GetActorForwardVector(); From.Normalize(); const float A = LocalAngle(From); const bool bFront = FMath::Abs(A) < 90.f; EffectSource = GetActorLocation() + From * 700.0; const int32 Now = Def(State) ? Def(State)->Priority : 0; auto Can = [&](const TCHAR* S) { return Def(S)->Priority > Now || (Def(S)->Priority == Now && Def(State)->Flags & Forced && Body.bRecovered) || !(Def(State)->Flags & Forced); };
	auto Brk = [&]() { if (Def(State) && !Def(State)->Interrupt.IsNone()) Trace(TEXT("INTERRUPT"), FString::Printf(TEXT("%s at frame %.1f loop %d: %s"), *Low(State), Body.Frame(), Body.Loop, *Low(E))); };
	if (E == TEXT("stun")) { if (!Can(TEXT("stun_start")) || !Grounded()) return Refuse(E, TEXT("higher priority state")); Brk(); Enter(TEXT("stun_start"), -1.f, 0.f, TEXT("stun")); Effects.Add(TEXT("stun"), Sec); return true; }
	if (E == TEXT("sleep")) { if (!Can(TEXT("sleep_start")) || !Grounded()) return Refuse(E, TEXT("higher priority state")); Brk(); Enter(TEXT("sleep_start"), -1.f, 0.f, TEXT("sleep")); Effects.Add(TEXT("sleep"), Sec); return true; }
	if (E == TEXT("knockback")) { if (!Can(TEXT("knockback"))) return Refuse(E, TEXT("higher priority state")); Brk(); SetActorRotation(From.Rotation()); FacingYaw = From.Rotation().Yaw; DriveDir = -From; return Enter(TEXT("knockback"), -1.f, 0.f, TEXT("forced travel")); }
	if (E == TEXT("knockup")) { if (Now >= 70) return Refuse(E, TEXT("already down")); Brk(); DriveDir = -From; return Enter(TEXT("knockup_start"), -1.f, 0.f, TEXT("forced launch")); }
	if (E == TEXT("knockdown")) { if (Now >= 70) return Refuse(E, TEXT("already down")); Brk(); ProneSeconds = Sec > 0.f ? Sec : 1.1f; return Enter(bFront ? TEXT("knockdown_back") : TEXT("knockdown_front"), -1.f, 0.f, bFront ? TEXT("impact from the front: falls onto the back") : TEXT("impact from behind: falls onto the front")); }
	if (E == TEXT("stasis") || E == TEXT("root") || E == TEXT("silence") || E == TEXT("disarm") || E == TEXT("fear") || E == TEXT("charm") || E == TEXT("taunt"))
	{
		if ((E == TEXT("silence") || E == TEXT("fear") || E == TEXT("charm") || E == TEXT("taunt")) && Def(State) && (Def(State)->Flags & Spell)) InterruptAction(*Low(E)); if ((E == TEXT("silence") || E == TEXT("disarm")) && Upper.Valid() && (Def(Upper.Clip->Id)->Flags & (E == TEXT("silence") ? Spell : Weapon))) StopUpper(*Low(E));
		for (const TCHAR* X : { TEXT("fear"), TEXT("charm"), TEXT("taunt") }) if (E == TEXT("fear") || E == TEXT("charm") || E == TEXT("taunt")) Effects.Remove(X);
		Effects.Add(E, Sec); Trace(TEXT("EFFECT"), FString::Printf(TEXT("%s %.1fs"), *Low(E), Sec)); return true;
	}
	return Refuse(E, TEXT("unknown effect"));
}

bool AOperativeCharacter::Kill(FVector From)
{
	if (bDead) { Trace(TEXT("REJECT"), TEXT("death ignored: already dead")); return false; } if (bViewing) EndView();
	From.Z = 0; if (From.IsNearlyZero()) From = GetActorForwardVector(); const bool bFront = FMath::Abs(LocalAngle(From)) < 90.f; bDead = true; Effects.Reset(); Queued = NAME_None; HitTime = -1.f; Face.bAlive = false;
	if (Def(State) && (Def(State)->Flags & (Spell | Layered | Weapon))) Trace(TEXT("INTERRUPT"), FString::Printf(TEXT("%s at frame %.1f loop %d: death"), *Low(State), Body.Frame(), Body.Loop));
	// a body that is already down dies where it lies: the terminal pose with the same side on the floor
	if (State == TEXT("prone_back") || State == TEXT("knockdown_back") || State == TEXT("getup_back")) return Enter(TEXT("death_front"), .30f, 21.f, TEXT("killed while lying on the back"));
	if (State == TEXT("prone_front") || State == TEXT("knockdown_front") || State == TEXT("getup_front")) return Enter(TEXT("death_back"), .30f, 37.f, TEXT("killed while lying face down"));
	if (State == TEXT("sleep_loop") || State == TEXT("sleep_start")) return Enter(TEXT("death_back"), .25f, 18.f, TEXT("killed while kneeling asleep")); if (State == TEXT("knockup_air") || State == TEXT("knockup_start")) return Enter(TEXT("death_front"), .20f, 10.f, TEXT("killed while launched"));
	return Enter(bFront ? TEXT("death_front") : TEXT("death_back"), -1.f, 0.f, bFront ? TEXT("impact from the front") : TEXT("impact from behind"));
}

bool AOperativeCharacter::Respawn()
{
	if (!bDead) return Refuse(TEXT("respawn"), TEXT("alive")); ResetCharacter(true); Dissolve = 1.f; return Enter(TEXT("respawn"), 0.f, 0.f, TEXT("reconstruct"));
}

void AOperativeCharacter::ResetCharacter(bool bToSpawn)
{
	if (bToSpawn) { TeleportTo(SpawnTransform.GetLocation(), SpawnTransform.Rotator(), false, true); LastZ = GetActorLocation().Z; }
	bDead = false; bViewing = false; Face.bAlive = true; Effects.Reset(); Queued = NAME_None; HitTime = -1.f; HitWindow = 0; if (Upper.Valid()) Upper = FOpPlay(); Move()->StopMovementImmediately(); Move()->SetMovementMode(MOVE_Walking); Move()->bDriven = false; MoveInput = FVector::ZeroVector; bBeaconHome = bCellSeated = true; BeaconShow = CellShow = 1.f; Dissolve = 0.f; bStrafing = false; bAiming = false; bManualAim = false; FacingYaw = GetActorRotation().Yaw; Phase = 0.f; bResetSim = true; CombatTimer = 0.f; Voice->Stop(); StatusW = 0.f; LandDip = LandDipV = 0.f;
	Enter(TEXT("idle"), 0.f, 0.f, TEXT("reset")); Change(); TransitionTime = .01f; FOperativeEvent E; E.Name = TEXT("props_reset"); OnEvent.Broadcast(this, State, E, 0);
}

bool AOperativeCharacter::ViewClip(FName Id, bool bLoop)
{
	const FOperativeClip* C = Set ? Set->Find(Id) : nullptr; if (!C || !C->Sequence) return false; if (bDead) ResetCharacter(false); if (Upper.Valid()) Upper = FOpPlay(); Voice->Stop(); Effects.Reset(); HitTime = -1.f; Move()->bDriven = false; Move()->StopMovementImmediately();
	bViewing = true; bViewLoop = bLoop; State = TEXT("viewer"); Body = FOpPlay(); Body.Clip = C; Body.Id = NextPlay++; StateTime = 0.f; TransitionTime = .15f; Change(); Trace(TEXT("VIEW"), Low(Id)); if (Id == TEXT("dialogue")) { Voice->SetVolumeMultiplier(1.f); Voice->SetPitchMultiplier(ViewRate); Voice->Play(0.f); } return true;
}
void AOperativeCharacter::EndView() { if (!bViewing) return; bViewing = false; Dissolve = 0.f; Voice->Stop(); Enter(TEXT("idle"), .25f, 0.f, TEXT("viewer closed")); }

// ================================================================================================ clip clock
void AOperativeCharacter::Advance(FOpPlay& P, float Dt, bool bUp)
{
	if (!P.Valid() || P.bDone || P.Clip->IsPose()) return;
	const FOperativeClip& C = *P.Clip; const uint32 Id = P.Id; const FOpStateDef* D = Def(bUp ? C.Id : State); float Rate = bViewing ? (bViewPaused ? 0.f : ViewRate) : (D && D->Priority == 0) ? 1.f : ActionRate; if (!bUp && Rate > 0.f && !FApp::UseFixedTimeStep()) { const float Er = LipSyncError(); if (FMath::Abs(Er) > .02f && FMath::Abs(Er) < 1.5f) Rate *= 1.f - FMath::Clamp(Er * 4.f, -.2f, .2f); }
	float T0 = P.Time, T1 = T0 + Dt * Rate; if (Rate <= 0.f) return;
	if (!bUp && bDead && !Grounded()) { const float Hold = State == TEXT("death_front") ? 13.f / 30.f : 16.f / 30.f; if (T0 <= Hold) T1 = FMath::Min(T1, Hold); }       // the body may not settle in mid air
	auto Range = [&](float A, float B) { for (int32 i = 0; i < C.Events.Num(); ++i) { const FOperativeEvent E = C.Events[i]; if ((E.Time > A || (P.bFresh && E.Time >= A)) && E.Time <= B) { P.Time = E.Time; Fire(E, P, bUp); if (P.Id != Id) return false; } } P.bFresh = false; return true; };
	while (T1 >= C.Duration)
	{
		if (!Range(T0, C.Duration)) return;
		if (!C.IsLoop()) { P.Time = C.Duration; P.bDone = true; if (bUp) StopUpper(TEXT("finished")); else Finished(); return; }
		++P.Loop; T1 -= C.Duration; T0 = 0.f; P.bFresh = true;
	}
	if (!Range(T0, T1)) return; P.Time = T1;
}

void AOperativeCharacter::OnVoice(const UAudioComponent*, const USoundWave* W, float P) { if (W && P > 0.f) { VoicePos = P * W->Duration; VoiceStamp = SelfTime; } }
float AOperativeCharacter::LipSyncError() const { return Body.Valid() && Body.Clip->Id == TEXT("dialogue") && Voice->IsPlaying() && SelfTime - VoiceStamp < .5f ? Body.Time - (VoicePos + (SelfTime - VoiceStamp) * Voice->PitchMultiplier) : 0.f; }

void AOperativeCharacter::Fire(const FOperativeEvent& E, FOpPlay& P, bool bUp)
{
	const FName Clip = P.Clip->Id, N = E.Name; Trace(N.ToString().StartsWith(TEXT("foot_")) ? TEXT("FOOT") : TEXT("EVENT"), FString::Printf(TEXT("%s  clip=%s frame=%.0f loop=%d play=%u"), *Low(N), *Low(Clip), E.Time * 30.f, P.Loop, P.Id));
	OnEvent.Broadcast(this, Clip, E, P.Id); if (bViewing) return;
	if (N == TEXT("recovery") || N == TEXT("dash_end")) P.bRecovered = true;
	else if (N == TEXT("takeoff")) { LaunchCharacter(FVector(0, 0, 440), false, true); AirTime = 0.f; }
	else if (N == TEXT("launch")) { LaunchCharacter(DriveDir * 130.0 + FVector(0, 0, 560), true, true); AirTime = 0.f; }
	else if (N == TEXT("hit_window_begin")) { HitWindow = FMath::Max(1, E.Id); HitThisWindow.Reset(); }
	else if (N == TEXT("hit_window_end")) HitWindow = 0;
	else if (N == TEXT("combo_window")) { if (!Queued.IsNone() && Queued.ToString().StartsWith(TEXT("melee_"))) { const FName Q = Queued; Queued = NAME_None; Enter(Q, -1.f, 0.f, TEXT("combo")); } }
	else if (N == TEXT("cell_insert")) { bCellSeated = true; CellShow = 1.f; }
	else if (N == TEXT("beacon_release")) { bBeaconHome = false; BeaconShow = 0.f; Trace(TEXT("PROP"), TEXT("beacon released on the ground")); }
	else if (N == TEXT("blink_teleport"))
	{
		const FVector A = GetActorLocation(); FVector B = A + DriveDir * BlinkDistance; FHitResult H; FCollisionQueryParams Q(TEXT("blink"), false, this); const FCollisionShape Sh = FCollisionShape::MakeCapsule(30.f, 86.f);
		if (GetWorld()->SweepSingleByChannel(H, A + FVector(0, 0, 40), B + FVector(0, 0, 40), FQuat::Identity, ECC_Pawn, Sh, Q)) B = A + DriveDir * FMath::Max(0.0, H.Distance - 12.0);
		if (GetWorld()->SweepSingleByChannel(H, B + FVector(0, 0, 60), B - FVector(0, 0, 160), FQuat::Identity, ECC_Pawn, Sh, Q)) B.Z = H.Location.Z + 4.2; SetActorLocation(B, false, nullptr, ETeleportType::ResetPhysics); LastZ = B.Z; bResetSim = true; Trace(TEXT("TELEPORT"), FString::Printf(TEXT("%.0f cm"), (B - A).Size2D()));
	}
}

void AOperativeCharacter::Finished()
{
	const FName S = State;
	if (bViewing) { if (Body.Clip->DissolveCurve.IsEmpty()) {} if (bViewLoop) StateTime = -.45f; return; }
	const FOpStateDef* D = Def(S); const FName Next = D->Next; if (Next == TEXT("idle") || Next == TEXT("move")) { if (S == TEXT("start_f")) { Phase = PrevPhase = 0.f; Enter(TEXT("move"), .10f, 0.f, TEXT("start done")); return; } if (S.ToString().StartsWith(TEXT("pivot"))) { Phase = PrevPhase = .5f; Enter(TEXT("move"), .10f, 0.f, TEXT("pivot done")); return; } ToLocomotion(-1.f, TEXT("finished")); return; }
	if (S == TEXT("jump_start") && Grounded()) { ToLocomotion(.15f, TEXT("no takeoff")); return; }
	if (S == TEXT("charge_start") && bLeaving) { bLeaving = false; Enter(TEXT("charge_release"), -1.f, 0.f, TEXT("early release at full charge")); return; }
	Enter(Next, S.ToString().StartsWith(TEXT("death")) ? 0.f : .06f, 0.f, TEXT("sustain"));
}

// ================================================================================================ frame
void AOperativeCharacter::StepState(float Dt)
{
	if (!Set || Dt <= 0.f) return; SelfTime += Dt; LastDt = Dt; const bool bFrozen = HasEffect(TEXT("stasis"));
	TickEffects(Dt); if (bFrozen) { Move()->bDriven = true; Move()->Driven = FVector::ZeroVector; TickMaterials(Dt); return; } if (Move()->bDriven && Def(State) && Def(State)->Priority == 0 && State != TEXT("start_f") && State != TEXT("stop_f") && !State.ToString().StartsWith(TEXT("pivot"))) Move()->bDriven = false;
	StateTime += Dt; CombatTimer = FMath::Max(0.f, CombatTimer - Dt); if (HitTime >= 0.f) { HitTime += Dt * ActionRate; if (HitTime >= .4f) HitTime = -1.f; }
	if (!Queued.IsNone()) { QueuedAge += Dt; if (QueuedAge > .55f) Queued = NAME_None; else if (!Queued.ToString().StartsWith(TEXT("melee_")) || State.ToString().StartsWith(TEXT("melee_")) == false) { const FName Q = Queued; const FOpStateDef* C = Def(State); if ((!Upper.Valid() || Upper.bRecovered) && (!C || (C->Flags & AnyExit) || (Body.bRecovered && (C->Flags & ActExit)))) { Queued = NAME_None; Request(Q, TEXT("buffered")); } } }

	if (bViewing)
	{
		if (Body.bDone && bViewLoop && StateTime >= 0.f) { const FOperativeClip* C = Body.Clip; if (C->bRootMotion) SetActorLocation(FaceDir, false, nullptr, ETeleportType::ResetPhysics); Body = FOpPlay(); Body.Clip = C; Body.Id = NextPlay++; Change(); TransitionTime = .12f; if (C->Id == TEXT("dialogue")) Voice->Play(0.f); }
		if (Body.bFresh) FaceDir = GetActorLocation(); const float T0 = Body.Time; Advance(Body, Dt, false); Dissolve = Body.Clip->DissolveCurve.Eval(Body.Time, 0.f);
		if (Body.Clip->bRootMotion && Dt > 0.f) { Move()->bDriven = true; const FTransform R = Body.Clip->Sequence->ExtractRootMotionFromRange(T0, Body.Time, FAnimExtractContext()); Move()->Driven = GetMesh()->GetComponentQuat().RotateVector(R.GetTranslation()) / Dt; } else { Move()->bDriven = false; Move()->Wanted = FVector::ZeroVector; }
		Face.Tick(Set, Dt, Rng); TickMaterials(Dt); return;
	}

	// ---- airborne transitions
	if (!Grounded())
	{
		AirTime += Dt; const float Vz = float(GetVelocity().Z); const FOpStateDef* D = Def(State);
		if (!bDead && D && !(D->Flags & (Airborne | Forced)) && State != TEXT("jump_start") && AirTime > .08f && !State.ToString().StartsWith(TEXT("dash_")) && !State.ToString().StartsWith(TEXT("blink_"))) { Trace(TEXT("AIR"), TEXT("left the ground")); Enter(Vz < -650.f ? TEXT("fall") : TEXT("jump_air"), -1.f, 0.f, TEXT("no floor")); }
		else if (State == TEXT("jump_air") && Vz < -560.f) Enter(TEXT("fall"), -1.f, 0.f, TEXT("long fall"));
	}
	else { AirTime = 0.f; if ((State == TEXT("jump_air") || State == TEXT("fall")) && StateTime > .1f) ToLocomotion(.12f, TEXT("floor")); if (State == TEXT("knockup_air") && StateTime > .1f) Enter(TEXT("knockdown_back"), .10f, 9.f, TEXT("ground contact")); }

	TickLocomotion(Dt);
	const float T0 = Body.Time; const uint32 Id = Body.Id; Advance(Body, Dt, false); const bool bSame = Body.Id == Id; if (Upper.Valid()) Advance(Upper, Dt, true);
	if (bSame && Body.Valid())
	{	// ---- the playing clip may own the capsule
		const FOperativeClip& C = *Body.Clip; UOperativeMovementComponent* M = Move();
		if (C.bRootMotion && Dt > 0.f)
		{
			const FVector L = C.Sequence->ExtractRootMotionFromRange(T0, Body.Time, FAnimExtractContext()).GetTranslation(); const FVector W = GetMesh()->GetComponentQuat().RotateVector(L); M->bDriven = true; M->Driven = DriveDir * (W.Size2D() * ((W | DriveDir) < -0.01 ? -1.0 : 1.0)) / Dt;
		}
		else if (!C.SpeedCurve.IsEmpty())
		{
			const float Ex = State == TEXT("stop_f") || State.ToString().StartsWith(TEXT("pivot")) ? FMath::Max(0.f, GetSpeed2D() - 400.f) * FMath::Exp(-10.f * Dt) * (Body.Time < .25f ? 1.f : 0.f) : 0.f; M->bDriven = true; M->Driven = DriveDir * (C.SpeedCurve.Eval(Body.Time) + Ex);
			if (State == TEXT("start_f")) { DriveDir = GetActorForwardVector(); const float Sp = RequestSpeed(); M->Driven = DriveDir * FMath::Min(C.SpeedCurve.Eval(Body.Time), FMath::Max(Sp, 200.f)); }
		}
		else if (!C.SpeedCurveBack.IsEmpty()) { M->bDriven = true; M->Driven = DriveDir * C.SpeedCurveBack.Eval(Body.Time); }
		if (!C.YawCurve.IsEmpty()) { const float Y = C.YawCurve.Eval(Body.Time) * TurnScale; AddActorWorldRotation(FRotator(0, -(Y - YawDone), 0)); YawDone = Y; if (!bStrafing) FacingYaw = GetActorRotation().Yaw; }
	}
	// ---- sustained states end by their timers
	const FName S = State; if (S == TEXT("channel_loop") || S == TEXT("uplink_loop") || S == TEXT("prone_front") || S == TEXT("prone_back")) HoldTimer += Dt * (S == TEXT("channel_loop") || S == TEXT("uplink_loop") ? ActionRate : 1.f);
	if (S == TEXT("channel_loop") && HoldTimer >= ChannelSeconds) Enter(TEXT("channel_end"), -1.f, 0.f, TEXT("completed")); else if (S == TEXT("uplink_loop") && HoldTimer >= UplinkSeconds) Enter(TEXT("uplink_end"), -1.f, 0.f, TEXT("completed")); else if (S == TEXT("prone_front") && HoldTimer >= ProneSeconds) Enter(TEXT("getup_front"), -1.f, 0.f, TEXT("recover")); else if (S == TEXT("prone_back") && HoldTimer >= ProneSeconds) Enter(TEXT("getup_back"), -1.f, 0.f, TEXT("recover"));
	else if (S == TEXT("stun_loop") && !HasEffect(TEXT("stun"))) Enter(TEXT("stun_end"), -1.f, 0.f, TEXT("expired")); else if (S == TEXT("sleep_loop") && !HasEffect(TEXT("sleep"))) Enter(TEXT("sleep_end"), -1.f, 0.f, TEXT("expired"));

	if (HitWindow) SweepBlade();
	TickFacing(Dt); TickAim(Dt); Face.Tick(Set, Dt, Rng); Dissolve = Body.Valid() ? Body.Clip->DissolveCurve.Eval(Body.Time, 0.f) : 0.f; TickMaterials(Dt);
	if (bBeaconHome) BeaconShow = FMath::FInterpConstantTo(BeaconShow, 1.f, Dt, 4.f); if (bCellSeated) CellShow = FMath::FInterpConstantTo(CellShow, 1.f, Dt, 8.f);
	const float Ac = -LandDip * 260.f - LandDipV * 26.f; LandDipV += Ac * Dt; LandDip += LandDipV * Dt;
}

void AOperativeCharacter::TickEffects(float Dt)
{
	for (auto It = Effects.CreateIterator(); It; ++It) { It->Value -= Dt; if (It->Value <= 0.f) { Trace(TEXT("EFFECT"), Low(It->Key) + TEXT(" ended")); It.RemoveCurrent(); } }
}

void AOperativeCharacter::Landed(const FHitResult& H)
{
	Super::Landed(H); const float V = FMath::Abs(float(GetVelocity().Z)); if (bViewing || !Set) return;
	if (State == TEXT("knockup_air") || State == TEXT("knockup_start")) { Enter(TEXT("knockdown_back"), .10f, 9.f, TEXT("ground contact")); return; }
	if (bDead || Has(Forced)) return;
	const bool bAir = State == TEXT("jump_air") || State == TEXT("fall") || State == TEXT("jump_start"); if (!bAir) return;
	Trace(TEXT("LAND"), FString::Printf(TEXT("impact %.0f cm/s"), V)); const bool bMoving = MoveInput.Size() > .1 && GetSpeed2D() > 120.f;
	if (V > 820.f) { if (Upper.Valid()) StopUpper(TEXT("heavy landing")); Enter(TEXT("land_heavy"), -1.f, 0.f, TEXT("hard impact")); }
	else if (bMoving || Upper.Valid()) { LandDipV = FMath::Min(V, 700.f) * .16f; Phase = PrevPhase = 0.f; Enter(bMoving ? TEXT("move") : TEXT("idle"), .16f, 0.f, TEXT("landed in motion")); }
	else Enter(TEXT("jump_land"), -1.f, 0.f, TEXT("soft landing"));
}

// ================================================================================================ travel
float AOperativeCharacter::RequestSpeed() const
{
	if (HasEffect(TEXT("fear")) || HasEffect(TEXT("taunt"))) return 400.f; if (HasEffect(TEXT("charm"))) return 150.f; if (ShownStance() == EOperativeStance::Wounded) return 105.f;
	if (Upper.Valid() && Upper.Clip->Id == TEXT("reload")) return 150.f; return Gait == EOperativeGait::Walk ? 150.f : Gait == EOperativeGait::Run ? 400.f : 650.f;
}

void AOperativeCharacter::TickLocomotion(float Dt)
{
	UOperativeMovementComponent* M = Move(); const float Sp = GetSpeed2D(); FVector In = MoveInput;
	if (HasEffect(TEXT("fear"))) In = (GetActorLocation() - EffectSource).GetSafeNormal2D(); else if (HasEffect(TEXT("charm")) || HasEffect(TEXT("taunt"))) { const FVector To = EffectSource - GetActorLocation(); In = To.Size2D() > 150.0 ? To.GetSafeNormal2D() : FVector::ZeroVector; }
	const FOpStateDef* D = Def(State); const uint32 Fl = D ? D->Flags : 0; const bool bLoco = D && D->Priority == 0; const bool bTravelOk = !HasEffect(TEXT("root")) && !bDead && !(Fl & Forced && !(Body.bRecovered && Fl & MoveExit)); const bool bInput = In.Size() > .05 && bTravelOk;
	if (!bLoco && bInput)
	{	// ---- leaving an action by moving
		if ((Fl & MoveBreak)) InterruptAction(TEXT("movement input")); else if ((Fl & MoveExit) && Body.bRecovered && StateTime > .1f) { Trace(TEXT("CANCEL"), FString::Printf(TEXT("%s recovery by movement"), *Low(State))); Phase = PrevPhase = 0.f; Enter(TEXT("move"), .20f, 0.f, TEXT("moved out of recovery")); }
	}
	D = Def(State); if (D && D->Flags & Social && bInput) ToLocomotion(.2f, TEXT("moved"));
	const FName S = State; const bool bAir = !Grounded(); const float Want = bInput ? RequestSpeed() * float(FMath::Min(1.0, In.Size())) * FMath::Lerp(1.f, .62f, Stairs) : 0.f; const FVector Dir = In.GetSafeNormal2D();
	// target velocity of the capsule for all states that do not own it
	if (S == TEXT("idle") || S == TEXT("move") || S == TEXT("start_f") || S.ToString().StartsWith(TEXT("turn_"))) { M->Wanted = Dir * Want; float Lim = Want; if (S == TEXT("move") && bStrafing && Want > 400.f && FMath::Abs(LocalAngle(Dir)) > 50.f) Lim = 400.f; M->Wanted = Dir * Lim; M->Rate = bInput ? (Want > 420.f ? 700.f : 1250.f) : 900.f; if (!bInput && Sp > 200.f && StopWait > 0.f) { M->Wanted = GetVelocity().GetSafeNormal2D() * FMath::Max(Sp - 60.f * Dt, 380.f); } }
	else if (bAir) { M->Wanted = bInput ? Dir * FMath::Max(Want, 220.f) : GetVelocity() * FVector(1, 1, 0); M->Rate = 420.f; }
	else { M->Wanted = FVector::ZeroVector; M->Rate = 2200.f; }

	if (S == TEXT("idle") && !bAir)
	{
		const FName Shown = ShownStance() == EOperativeStance::Wounded ? TEXT("idle_wounded") : ShownStance() == EOperativeStance::Combat ? TEXT("idle_combat") : TEXT("idle_relaxed"); if (Shown != IdleShown) { IdleShown = Shown; IdleTime = 0.f; TransitionTime = .38f; Change(); Trace(TEXT("STANCE"), Low(Shown)); }
		if (bInput)
		{
			const float A = bStrafing ? LocalAngle(Dir) : FMath::Abs(LocalAngle(Dir)) < 50.f ? 0.f : LocalAngle(Dir);
			if (Want >= 300.f && FMath::Abs(A) < 20.f && !Upper.Valid() && !bAiming && ShownStance() != EOperativeStance::Wounded) { if (!bStrafing) SetActorRotation(FRotator(0, Dir.Rotation().Yaw, 0)); Enter(TEXT("start_f"), -1.f, 0.f, TEXT("run start")); } else { Phase = PrevPhase = FMath::Abs(A) > 90.f ? .5f : 0.f; Enter(TEXT("move"), -1.f, 0.f, TEXT("travel")); }
		}
	}
	else if (S == TEXT("start_f")) { if (Stairs > .15f) { Phase = PrevPhase = Body.Time < .3f ? .5f : 0.f; Enter(TEXT("move"), .16f, 0.f, TEXT("steps ahead")); } else if (!bInput) Enter(TEXT("move"), .15f, 0.f, TEXT("start aborted")); else if (FMath::Abs(LocalAngle(Dir)) > 70.f) { Phase = PrevPhase = 0.f; Enter(TEXT("move"), .15f, 0.f, TEXT("direction changed")); } }
	else if (S == TEXT("stop_f")) { if (Stairs > .15f) { Phase = PrevPhase = 0.f; Enter(TEXT("move"), .16f, 0.f, TEXT("steps ahead")); } else if (bInput && StateTime > .12f) { Phase = PrevPhase = 0.f; Enter(TEXT("move"), .18f, 0.f, TEXT("travel resumed")); } }
	else if (S.ToString().StartsWith(TEXT("turn_"))) { if (bInput) { Phase = PrevPhase = 0.f; Enter(TEXT("move"), .16f, 0.f, TEXT("travel")); } }
	else if (S == TEXT("move") && !bAir)
	{
		const float Cy = Mix.Num() && Mix[0].Clip ? Mix[0].Clip->Duration : .66f; const bool bFwd = FMath::Abs(MoveAngle) < 25.f; const float Left = Phase > .1f ? (.95f - Phase) * Cy : 0.f; const bool bWindow = Phase > .90f || Phase < .10f;
		const bool bFlip = bInput && !bStrafing && Sp > 300.f && (Dir | GetVelocity().GetSafeNormal2D()) < -.70;
		if (!bInput && Sp < 14.f) { StopWait = 0.f; Enter(TEXT("idle"), -1.f, 0.f, TEXT("stopped")); }
		else if ((!bInput || bFlip) && Sp > 300.f && bFwd && Stairs < .1f && !Upper.Valid() && !bAiming && bTravelOk && (StopWait > 0.f || Left < .30f || bWindow))
		{
			StopWait += Dt; if (bWindow) { StopWait = 0.f; const float Fr = Phase < .10f ? Phase * Cy * 30.f : 0.f; if (bFlip) { TurnScale = 1.f; Enter(FMath::FindDeltaAngleDegrees(float(GetVelocity().Rotation().Yaw), float(Dir.Rotation().Yaw)) < 0.f ? TEXT("pivot_l180") : TEXT("pivot_r180"), -1.f, Fr, TEXT("direction reversed")); } else Enter(TEXT("stop_f"), -1.f, Fr, TEXT("brake")); }
		}
		else StopWait = 0.f;
	}
	IdleTime += Dt; if (const FOperativeClip* I = Set->Find(IdleShown)) IdleTime = FMath::Fmod(IdleTime, I->Duration);

	// ---- eight-direction mix, one shared phase: left contact 0, right contact 0.5
	if (Sp > 20.f) { const float A = LocalAngle(GetVelocity()); const float Dl = FMath::FindDeltaAngleDegrees(MoveAngle, A); if (FMath::Abs(Dl) > 100.f && State == TEXT("move") && StateTime > .1f) { MoveAngle = A; TransitionTime = .20f; Change(); } else MoveAngle = FRotator::NormalizeAxis(MoveAngle + Dl * (1.f - FMath::Exp(-14.f * Dt))); }
	// the blend weights follow the speed smoothly: a wall may stop the capsule within one frame, the pose must not
	MixSpeed = FMath::Abs(MixSpeed - Sp) < 260.f * Dt * 9.f ? Sp : FMath::FInterpConstantTo(MixSpeed, Sp, Dt, 2300.f); BuildMix();
	if (State == TEXT("move"))
	{
		FVector2D St(0, 0); for (const FGaitMix& G : Mix) { const float A = G.Clip->AimYawPitch.X; const float L = G.W * G.Clip->Speed * G.Clip->Duration; St += FVector2D(FMath::Cos(FMath::DegreesToRadians(A)), FMath::Sin(FMath::DegreesToRadians(A))) * L; }
		const float Len = float(St.Size()) * FMath::Max(.45f, 1.f - MixIdle) * StrideScale(), Hz = Len > 1.f ? FMath::Clamp(Sp / Len, 0.f, 3.2f) : 0.f; GaitHz = Hz; PrevPhase = Phase; float Np = Phase + Hz * Dt; const FGaitMix* Main = nullptr; for (const FGaitMix& G : Mix) if (!Main || G.W > Main->W) Main = &G;
		if (Main) { const uint32 Id = Body.Id; for (const FOperativeEvent E : Main->Clip->Events) { const float P = E.Time / Main->Clip->Duration; for (int32 k = 0; k < 2; ++k) if (P + k > PrevPhase && P + k <= Np) { FOpPlay V; V.Clip = Main->Clip; V.Id = Id; V.Loop = Body.Loop + k; FOperativeEvent Q = E; Fire(Q, V, false); } } }
		if (Np >= 1.f) { Np -= 1.f; ++Body.Loop; } Phase = Np;
	}
	WoundW = FMath::FInterpTo(WoundW, ShownStance() == EOperativeStance::Wounded ? .8f : ShownStance() == EOperativeStance::Combat ? FMath::Clamp(1.f - (Sp - 150.f) / 120.f, 0.f, 1.f) * .85f : 0.f, Dt, 7.f);
	LowerW = FMath::FInterpTo(LowerW, State == TEXT("idle") && Sp < 15.f ? 1.f : 0.f, Dt, 11.f); bWasMoving = bInput;
}

void AOperativeCharacter::BuildMix()
{
	static const FName W8[8] = { TEXT("walk_f"), TEXT("walk_fr"), TEXT("walk_r"), TEXT("walk_br"), TEXT("walk_b"), TEXT("walk_bl"), TEXT("walk_l"), TEXT("walk_fl") }, R8[8] = { TEXT("run_f"), TEXT("run_fr"), TEXT("run_r"), TEXT("run_br"), TEXT("run_b"), TEXT("run_bl"), TEXT("run_l"), TEXT("run_fl") }; static const FName Spr(TEXT("sprint_f"));
	Mix.Reset(); const float Sp = MixSpeed; MixIdle = Sp < 85.f ? 1.f - Sp / 85.f : 0.f; const float A = FMath::Fmod(MoveAngle + 360.f, 360.f) / 45.f; const int32 I0 = int32(A) % 8, I1 = (I0 + 1) % 8; const float T = A - FMath::FloorToFloat(A); const float Run = FMath::Clamp((Sp - 150.f) / 250.f, 0.f, 1.f), Sprint = FMath::Clamp((Sp - 400.f) / 250.f, 0.f, 1.f) * FMath::Clamp(1.f - (FMath::Abs(MoveAngle) - 25.f) / 25.f, 0.f, 1.f);
	auto Add = [&](FName N, float W, int32 Dir) { if (W < .004f) return; const FOperativeClip* C = Set->Find(N); if (!C) return; FGaitMix G; G.Id = N; G.Clip = C; G.W = W; const_cast<FOperativeClip*>(C)->AimYawPitch.X = Dir * 45.f; Mix.Add(G); };
	Add(W8[I0], (1.f - Run) * (1.f - T), I0); Add(W8[I1], (1.f - Run) * T, I1); Add(R8[I0], Run * (1.f - Sprint) * (1.f - T), I0); Add(R8[I1], Run * (1.f - Sprint) * T, I1); Add(Spr, Run * Sprint, 0);
}

FString AOperativeCharacter::DescribeLocomotion() const
{
	if (State != TEXT("move")) return State == TEXT("idle") ? Low(IdleShown) : FString(); FString T; for (const FGaitMix& G : Mix) T += FString::Printf(TEXT("%s %.0f%%  "), *G.Id.ToString(), G.W * (1.f - MixIdle) * 100.f); if (MixIdle > .01f) T += FString::Printf(TEXT("%s %.0f%%"), *IdleShown.ToString(), MixIdle * 100.f); return T;
}

void AOperativeCharacter::TickFacing(float Dt)
{
	const FOpStateDef* D = Def(State); if (!D || bDead) return; const float Yaw = GetActorRotation().Yaw; const bool bAimBody = bAiming || (Upper.Valid() && (Def(Upper.Clip->Id)->Flags & Aimed)); float Want = Yaw; bool bWant = false;
	const FVector To = AimTarget() - GetActorLocation(); const bool bForced = HasEffect(TEXT("fear")) || HasEffect(TEXT("charm")) || HasEffect(TEXT("taunt"));
	if (bForced) { const FVector V = GetVelocity(); if (V.Size2D() > 20.0) { Want = V.Rotation().Yaw; bWant = true; } }
	else if (bAimBody && !bManualAim) { Want = To.Rotation().Yaw; bWant = true; } else if (bStrafing) { Want = FacingYaw; bWant = true; } else if (MoveInput.Size() > .05 && (State == TEXT("move") || State == TEXT("start_f") || State == TEXT("jump_air") || State == TEXT("fall"))) { Want = MoveInput.Rotation().Yaw; bWant = true; }
	if (!bWant || !(D->Flags & FreeFacing)) return; const float Dl = FMath::FindDeltaAngleDegrees(Yaw, Want);
	if (State == TEXT("idle"))
	{	// standing: head and aim grid cover small angles, larger ones take a real step turn
		const float Lim = bAimBody ? 58.f : 40.f; if (FMath::Abs(Dl) > Lim && StateTime > .08f && !Upper.Valid()) { TurnScale = FMath::Clamp(FMath::Abs(Dl) / 90.f, .55f, 1.35f); Enter(Dl < 0.f ? TEXT("turn_l90") : TEXT("turn_r90"), -1.f, 0.f, *FString::Printf(TEXT("%.0f degrees"), Dl)); } else if (Upper.Valid() && FMath::Abs(Dl) > 60.f) AddActorWorldRotation(FRotator(0, FMath::Clamp(Dl, -260.f * Dt, 260.f * Dt), 0));
		return;
	}
	const float Rate = bStrafing || bAimBody ? 420.f : 560.f; const float Ease = FMath::Clamp(FMath::Abs(Dl) / 40.f, .08f, 1.f); AddActorWorldRotation(FRotator(0, FMath::Clamp(Dl, -Rate * Ease * Dt, Rate * Ease * Dt), 0));
}

void AOperativeCharacter::TickAim(float Dt)
{
	const FTransform& C = GetMesh()->GetComponentTransform(); const FOpStateDef* D = Def(State); FVector2f Want = ManualAim; const FVector Mz = MuzzleWorld();
	if (!bManualAim) { FVector L = C.InverseTransformVectorNoScale(AimPoint - Mz); if ((AimPoint - Mz).Size() < 60.0) L = FVector(0, 1, 0); float Y, P; OpMath::DirToAim(L.GetSafeNormal(), Y, P); Want = FVector2f(Y, P); if (FMath::Abs(Y) > 130.f) Want.X = FMath::Sign(Aim.X == 0.f ? Y : Aim.X) * 60.f; }
	Want.X = FMath::Clamp(Want.X, -60.f, 60.f); Want.Y = FMath::Clamp(Want.Y, -35.f, 35.f); const float K = 1.f - FMath::Exp(-13.f * Dt); Aim += (Want - Aim) * K;
	const bool bUpAim = Upper.Valid() && (Def(Upper.Clip->Id)->Flags & Aimed), bBody = D && (D->Flags & Aimed), bHold = bAiming && !Upper.Valid() && D && (D->Priority == 0 || D->Flags & Airborne) && !(D->Flags & Forced); AimW = FMath::FInterpConstantTo(AimW, bUpAim || bBody || bHold ? 1.f : 0.f, Dt, 5.5f);
	// attention
	const bool bNo = !bAutoLook || bDead || (D && D->Flags & NoLook) || Face.bManualGaze; FVector P = bHasLook ? LookPoint : bAiming || AimW > .4f ? AimTarget() : GetActorLocation() + GetActorForwardVector() * 600.0 + FVector(0, 0, 66); if (HasEffect(TEXT("charm")) || HasEffect(TEXT("taunt"))) P = EffectSource + FVector(0, 0, 60);
	LookNow = LookNow.IsNearlyZero() ? P : LookNow + (P - LookNow) * (1.f - FMath::Exp(-7.f * Dt)); const bool bAct = D && D->Priority >= 20; const bool bAny = bHasLook || bAiming || HasEffect(TEXT("charm")) || HasEffect(TEXT("taunt")); const float Tw = bNo || !bAny ? 0.f : bAct || Upper.Valid() ? .25f : .75f; LookW = FMath::FInterpTo(LookW, Tw, Dt, 5.f); EyeW = FMath::FInterpTo(EyeW, bNo || !bAny ? 0.f : .9f, Dt, 7.f);
	// authored states with a different attitude
	if (HasEffect(TEXT("fear"))) { Face.Expression = TEXT("concern"); Face.ExpressionWeight = 1.f; } else if (HasEffect(TEXT("charm"))) { Face.Expression = TEXT("joy"); Face.ExpressionWeight = .8f; } else if (HasEffect(TEXT("taunt"))) { Face.Expression = TEXT("anger"); Face.ExpressionWeight = 1.f; bWasMoving = true; }
}

/** Runs after the capsule moved. A planted foot reads the ground below itself, a swinging foot moves towards the height of the place where it will land. */
void AOperativeCharacter::TickGround(float Dt, const FOpFrame& F)
{
	const FOpDebug& B = GetDebug(); const FVector L = GetActorLocation(); const double Bot = L.Z - GetCapsuleComponent()->GetScaledCapsuleHalfHeight(); FCollisionQueryParams Q(TEXT("feet"), false, this); UWorld* W = GetWorld(); const FVector V = GetVelocity(); const bool bNow = Grounded();
	auto Tr = [&](const FVector& P, FHitResult& H) { return W->LineTraceSingleByChannel(H, FVector(P.X, P.Y, Bot + 46.0), FVector(P.X, P.Y, Bot - 70.0), ECC_Visibility, Q); };
	{	// steps ahead or below: a height change that a 20 degree slope cannot explain
		float Want = 0.f; if (bNow && V.Size2D() > 25.0) { const FVector D = V.GetSafeNormal2D(); double Last = 0.0; bool bLast = false; for (int32 i = -2; i <= (V.Size2D() > 200.0 ? 13 : 8); ++i) { FHitResult H; const FVector P = L + D * (i * 14.0); const bool b = Tr(P, H); if (b && bLast && FMath::Abs(H.ImpactPoint.Z - Last) > 9.0) Want = 1.f; bLast = b; if (b) Last = H.ImpactPoint.Z; } }
		const FVector Fn = Move()->CurrentFloor.HitResult.ImpactNormal; const float Sl = bNow && Fn.Z > .5 && Stairs < .2f && V.Size2D() > 25.0 ? float(FMath::Abs((V.GetSafeNormal2D() | Fn) / Fn.Z)) : 0.f; Slope = FMath::FInterpTo(Slope, Sl, Dt, 7.f);
		Stairs = FMath::FInterpConstantTo(Stairs, Want, Dt, Want > Stairs ? 9.f : 3.f);
	}
	const FOperativeClip* Main = nullptr; float Mw = 0.f; for (const FGaitMix& G : Mix) if (G.W > Mw) { Mw = G.W; Main = G.Clip; }
	for (int32 s = 0; s < 2; ++s)
	{
		FootShift[s] = FVector::ZeroVector; FHitResult H1, H2; const bool b = !B.HeelWorld[s].IsZero() && Tr(B.HeelWorld[s], H1) && Tr(B.BallWorld[s], H2); Ground[s].bHit = b; Ground[s].LandWeight = 0.f; if (!b) continue; double Hz = H1.ImpactPoint.Z, Bz = H2.ImpactPoint.Z; FVector N = (H1.ImpactNormal + H2.ImpactNormal).GetSafeNormal();
		if (State == TEXT("move") && Main && !F.Contact[s] && GaitHz > .1f && V.Size2D() > 60.0)
		{
			// landing spot of the current gait mix
			FVector Mh = FVector::ZeroVector, Mb = FVector::ZeroVector; float Mp = 0.f, Ms = 0.f, Sw = 0.f; for (const FGaitMix& G : Mix) { Mh += G.Clip->LandHeel[s] * G.W; Mb += G.Clip->LandBall[s] * G.W; Mp += FMath::FindDeltaAngleDegrees(0.f, (G.Clip->LandPhase[s] - (s ? .5f : 0.f)) * 360.f) / 360.f * G.W; Ms += G.Clip->StanceShare[s] * G.W; Sw += G.W; } if (Sw > 0.f) { Mh /= Sw; Mb /= Sw; Mp /= Sw; Ms /= Sw; } Mp += s ? .5f : 0.f;
			const float T = 1.f / GaitHz, Left = FMath::Frac(Mp - Phase + 1.f), U = FMath::Clamp(1.f - Left / (1.f - Ms), 0.f, 1.f), K = FMath::SmoothStep(.05f, .70f, U); const FTransform& Cm = GetMesh()->GetComponentTransform(); const FVector Dr = V.GetSafeNormal2D(), Go = V * (Left * T); FHitResult G1, G2, G3, G4; const FVector Ankle = Cm.TransformPosition(FMath::Lerp(Mh, Mb, .28)), Move_ = Go - Dr * (((Ankle - L) | Dr) * (1.f - StrideScale())), Lh = Cm.TransformPosition(Mh) + Move_, Lb = Cm.TransformPosition(Mb) + Move_, Toe = (Lb - Lh) * .53, Back = (Lh - Lb) * .14;          // the boot reaches 9 cm ahead of the ball and 2 cm behind the heel point
			// on steps the whole sole has to find room on one tread: move the foothold a little along the way
			FVector Sh = FVector::ZeroVector; if (Stairs > .3f) for (const float O : { 0.f, 2.f, -2.f, 4.f, -4.f, 6.f, -6.f, 8.f, -8.f, 10.f, -10.f, 12.f, -12.f, 14.f, -14.f, 16.f, -16.f }) if (Tr(Lh + Dr * O, G1) && Tr(Lb + Dr * O, G2) && Tr(Lb + Toe + Dr * O, G3) && Tr(Lh + Back + Dr * O, G4) && FMath::Abs(G1.ImpactPoint.Z - G2.ImpactPoint.Z) < 7.0 && FMath::Abs(G3.ImpactPoint.Z - G2.ImpactPoint.Z) < 5.0 && FMath::Abs(G4.ImpactPoint.Z - G1.ImpactPoint.Z) < 4.0) { Sh = Dr * O; break; }
			const float Ke = K * FMath::SmoothStep(0.f, .16f, StateTime);          // the predicted height fades in, a run that starts on a slope must not kick the foot up
			if (Tr(Lh + Sh, G1) && Tr(Lb + Sh, G2)) { FootShift[s] = Sh * K; PlannedHeel[s] = Lh + Sh; Ground[s].LandZ = float(FMath::Lerp(G1.ImpactPoint.Z, G2.ImpactPoint.Z, .3)); Ground[s].LandWeight = FMath::SmoothStep(.05f, .75f, U) * FMath::SmoothStep(0.f, .16f, StateTime); Hz = FMath::Max(Hz, FMath::Lerp(Hz, double(G1.ImpactPoint.Z), double(Ke))); Bz = FMath::Max(Bz, FMath::Lerp(Bz, double(G2.ImpactPoint.Z), double(Ke))); N = FMath::Lerp(N, (G1.ImpactNormal + G2.ImpactNormal).GetSafeNormal(), double(K)).GetSafeNormal(); }
		}
		Ground[s].HeelZ = float(Hz); Ground[s].BallZ = float(Bz); Ground[s].Normal = N;
	}
	FHitResult H; if (Tr(L, H)) { FloorN = FMath::Lerp(FloorN, H.ImpactNormal, 1.f - FMath::Exp(-10.f * Dt)).GetSafeNormal(); FloorZ = float(H.ImpactPoint.Z - Bot); } else { FloorN = FVector::UpVector; FloorZ = 0.f; }
	const FVector N = Move()->CurrentFloor.HitResult.ImpactNormal; const double Dz = L.Z - LastZ, Ex = N.Z > .5 ? -(V.X * N.X + V.Y * N.Y) / N.Z * Dt : 0.0; const bool bOk = bNow && bWasGround && FMath::Abs(Dz) < 45.0; DeltaZ = bOk ? float(Dz) : 0.f; StepPop = bOk && FMath::Abs(Dz - Ex) > 1.2 ? float(Dz - Ex) : 0.f; LastZ = L.Z; bWasGround = bNow;
}

void AOperativeCharacter::SweepBlade()
{
	const FVector A = GetMesh()->GetSocketLocation(TEXT("blade_base")), B = GetMesh()->GetSocketLocation(TEXT("blade_tip")); TArray<FHitResult> Hs; FCollisionQueryParams Q(TEXT("blade"), false, this);
	GetWorld()->SweepMultiByObjectType(Hs, A, B + (B - A) * .35, FQuat::Identity, FCollisionObjectQueryParams(FCollisionObjectQueryParams::AllDynamicObjects), FCollisionShape::MakeSphere(16.f), Q);
	for (const FHitResult& H : Hs) if (AActor* T = H.GetActor()) if (T != this && !HitThisWindow.Contains(T)) { HitThisWindow.Add(T); ++HitsLanded; Trace(TEXT("CONTACT"), FString::Printf(TEXT("%s struck %s once in window %d, frame %.1f"), *Low(State), *T->GetName(), HitWindow, Body.Frame())); T->TakeDamage(10.f, FDamageEvent(), GetController(), this); }
}

// ================================================================================================ look
void AOperativeCharacter::SetTeam(bool bB)
{
	bTeamB = bB; Mids.Reset(); static const TCHAR* P[5] = { TEXT("Skin"), TEXT("Eyes"), TEXT("Hair"), TEXT("Suit"), TEXT("Armor") };
	for (const TCHAR* N : P) { const int32 I = GetMesh()->GetMaterialIndex(N); UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, *FString::Printf(TEXT("/Game/MorphRig/Materials/MI_Operative_%s_Team%s.MI_Operative_%s_Team%s"), N, bB ? TEXT("B") : TEXT("A"), N, bB ? TEXT("B") : TEXT("A"))); if (I == INDEX_NONE || !M) continue; UMaterialInstanceDynamic* D = UMaterialInstanceDynamic::Create(M, this); GetMesh()->SetMaterial(I, D); Mids.Add(D); }
	if (OutlineMid) { OutlineMid->SetVectorParameterValue(TEXT("TeamColor"), TeamColor()); OutlineMid->SetScalarParameterValue(TEXT("Broken"), bB ? 1.f : 0.f); } ApplyMaterialParams();
}
void AOperativeCharacter::SetOutline(bool b)
{
	const int32 Eyes = OutlineMesh->GetMaterialIndex(TEXT("Eyes")); if (b && Eyes != INDEX_NONE) for (int32 L = 0; L < OutlineMesh->GetNumLODs(); ++L) OutlineMesh->ShowMaterialSection(Eyes, Eyes, false, L);
	OutlineMesh->SetVisibility(b);
}
void AOperativeCharacter::SetWireframe(bool b) { WireMesh->SetVisibility(b); }
void AOperativeCharacter::SetIcon(bool b) { bIcon = b; ApplyMaterialParams(); }
void AOperativeCharacter::SetViewMode(int32 M) { ViewMode = M; ApplyMaterialParams(); }
void AOperativeCharacter::ApplyMaterialParams() { for (UMaterialInstanceDynamic* D : Mids) { D->SetScalarParameterValue(TEXT("Dissolve"), Dissolve); D->SetScalarParameterValue(TEXT("ViewMode"), float(ViewMode)); D->SetScalarParameterValue(TEXT("IconOpacity"), bIcon ? 1.f : 0.f); D->SetScalarParameterValue(TEXT("StatusAmount"), StatusW); D->SetVectorParameterValue(TEXT("StatusColor"), StatusC); } }

void AOperativeCharacter::TickMaterials(float Dt)
{
	float Target = 0.f; if (HasEffect(TEXT("stasis"))) { Target = 1.f; StatusC = FLinearColor(.25f, .75f, 1.f); } else if (State == TEXT("stun_start") || State == TEXT("stun_loop")) { Target = .35f; StatusC = FLinearColor(1.f, .85f, .25f); } StatusW = StatusW > Target ? FMath::FInterpTo(StatusW, Target, Dt, 9.f) : FMath::FInterpTo(StatusW, Target, Dt, 14.f); ApplyMaterialParams(); OutlineMesh->SetHiddenInGame(Dissolve > .15f || bHideOutline); GetMesh()->SetCastShadow(Dissolve < .6f);
}

// ================================================================================================ recipe for the animation worker
void AOperativeCharacter::FillFrame(FOpFrame& F, float Dt)
{
	const uint32 Serial = ++FrameSerial; F = FOpFrame(); F.Serial = Serial; if (!Set) return; if ((GetActorLocation() - LastPos).SizeSquared() > 90.0 * 90.0) { bResetSim = true; MixSpeed = GetSpeed2D(); } LastPos = GetActorLocation(); const bool bFrozen = HasEffect(TEXT("stasis")); F.Dt = bFrozen ? 0.f : Dt; F.bFreeze = bFrozen; F.TransitionSerial = TransitionSerial; F.TransitionTime = TransitionTime; F.bResetSim = bResetSim; bResetSim = false; F.bSecondary = bSecondary;
	const FOpStateDef* D = Def(State); const uint32 Fl = D ? D->Flags : 0; auto Smp = [](const FOperativeClip* C, float T, float W = 1.f) { FOpSample S; S.Seq = C->Sequence; S.Time = C->IsPose() ? 0.f : T; S.Weight = W; S.bLoop = C->IsLoop(); return S; };
	F.BeaconScale = BeaconShow; F.CellScale = CellShow; F.FaceClip = Face.ClipWeight; F.FaceAdd = Face.Add; F.JawAdd = Face.Jaw; F.TongueUp = Face.TongueUp; F.TongueOut = Face.TongueOut; F.TongueBack = Face.TongueBack; F.Gaze = Face.Gaze; F.GazeWeight = Face.GazeWeight;
	if (bViewing)
	{
		TickGround(Dt, F); F.Foot[0] = Ground[0]; F.Foot[1] = Ground[1];
		if (Body.Clip->Form == EOperativeClipForm::Additive) { const FOperativeClip* I = Set->Find(TEXT("idle_combat")); F.Body.Add(Smp(I, FMath::Fmod(SelfTime, I->Duration))); F.Hit = Smp(Body.Clip, Body.Time); F.HitWeight = 1.f; F.bAutoContact = true; F.GroundWeight = 1.f; }
		else { F.Body.Add(Smp(Body.Clip, Body.Time)); F.bRaw = true; F.bSecondary = false; } return;
	}
	const bool bGround = Grounded(); const FOperativeClip* Idle = Set->Find(IdleShown);
	if (State == TEXT("move")) { for (const FGaitMix& G : Mix) F.Body.Add(Smp(G.Clip, Phase * G.Clip->Duration, G.W * (1.f - MixIdle))); if (MixIdle > .001f || Mix.Num() == 0) F.Body.Add(Smp(Idle, IdleTime, FMath::Max(MixIdle, .001f))); float Cl = MixIdle, Cr = MixIdle; for (const FGaitMix& G : Mix) { const float T = Phase * G.Clip->Duration, W = G.W * (1.f - MixIdle); Cl += G.Clip->InContact(true, T) ? W : 0.f; Cr += G.Clip->InContact(false, T) ? W : 0.f; } F.Contact[0] = Cl > .55f; F.Contact[1] = Cr > .55f; }
	else if (State == TEXT("idle") || !Body.Valid()) { F.Body.Add(Smp(Idle, IdleTime)); F.Contact[0] = F.Contact[1] = true; }
	else { const FOperativeClip& C = *Body.Clip; F.Body.Add(Smp(&C, Body.Time)); if (!C.YawCurve.IsEmpty()) F.StripYaw = C.YawCurve.Eval(Body.Time); if (C.ContactL.Num() + C.ContactR.Num() > 0) { F.Contact[0] = C.InContact(true, Body.Time); F.Contact[1] = C.InContact(false, Body.Time); } else F.bAutoContact = true; }
	if (WoundW > .01f && (State == TEXT("move") || State == TEXT("start_f"))) { const FOperativeClip* O = ShownStance() == EOperativeStance::Wounded ? Set->Find(TEXT("idle_wounded")) : Set->Find(TEXT("idle_combat")); F.Overlay = Smp(O, FMath::Fmod(SelfTime, O->Duration)); F.OverlayWeight = WoundW; }
	F.Aim = Aim; const bool bUpAim = Upper.Valid() && (Def(Upper.Clip->Id)->Flags & Aimed); F.bAimBody = (Fl & Aimed) != 0; F.bGripIK = (Fl & Grip) != 0; F.bAimHold = !Upper.Valid() && !F.bAimBody && AimW > .001f && D && (D->Priority == 0 || (Fl & Airborne && !(Fl & Forced))); F.AimWeight = Upper.Valid() ? (bUpAim ? AimW : 0.f) : AimW;
	if (Upper.Valid()) { F.bUpper = true; F.Upper = Smp(Upper.Clip, Upper.Time); F.UpperLowerBody = LowerW; if (Upper.Clip->Id == TEXT("reload")) { const float Fr = Upper.Frame(); F.PouchIK = Curve01(16.f, 21.f, Fr) * (1.f - Curve01(28.f, 33.f, Fr)) * (1.f - LowerW); } }
	if (HitTime >= 0.f && HitPlay.Seq) { F.Hit = HitPlay; F.Hit.Time = FMath::Min(HitTime, .4f); F.HitWeight = HitPower * (Fl & Forced ? .5f : 1.f); }
	F.LookWorld = LookNow; F.LookWeight = LookW; F.EyeWeight = EyeW;
	const bool bFloor = (Fl & Floor) != 0; F.GroundWeight = bFootIK && bGround && !bFloor && !(Fl & Airborne) && State != TEXT("jump_start") ? 1.f : 0.f; F.bFootLock = bFootIK && bGround && !bFloor && !(Fl & Airborne); TickGround(Dt, F); F.Foot[0] = Ground[0]; F.Foot[1] = Ground[1]; F.StepPop = StepPop; F.DeltaZ = DeltaZ; F.FootShift[0] = FootShift[0]; F.FootShift[1] = FootShift[1]; if (State == TEXT("move")) { F.Stride = StrideScale(); F.StrideDir = GetVelocity().GetSafeNormal2D(SMALL_NUMBER, GetActorForwardVector()); } F.Dip = -LandDip;
	if (bFloor && bGround) { float K = 1.f; const FName S = State; const float T = Body.Frame(); if (S == TEXT("knockdown_front") || S == TEXT("knockdown_back")) K = Curve01(5.f, 17.f, T); else if (S == TEXT("getup_front")) K = 1.f - Curve01(26.f, 44.f, T); else if (S == TEXT("getup_back")) K = 1.f - Curve01(24.f, 46.f, T); else if (S == TEXT("death_front")) K = Curve01(8.f, 24.f, T); else if (S == TEXT("death_back")) K = Curve01(10.f, 36.f, T); F.FloorAlign = K; F.FloorNormal = FloorN; F.FloorZ = FloorZ; }
}
