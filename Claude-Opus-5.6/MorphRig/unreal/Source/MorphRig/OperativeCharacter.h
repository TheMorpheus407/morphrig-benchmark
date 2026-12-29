// MORPHRIG - the Operative: command API, prioritised state machine, clip clock with exactly-once markers, locomotion, props and face.
#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "OperativeAnimInstance.h"
#include "OperativeClipSet.h"
#include "OperativeFace.h"
#include "OperativeCharacter.generated.h"

class UOperativeMovementComponent;
class UMaterialInstanceDynamic;
class UAudioComponent;
class AOperativeCharacter;

UENUM(BlueprintType) enum class EOperativeStance : uint8 { Auto, Relaxed, Combat, Wounded };
UENUM(BlueprintType) enum class EOperativeGait : uint8 { Walk, Run, Sprint };

/** state flags, see docs/animation_state_contract.md */
namespace EOpFlag
{
	enum : uint32
	{
		Layered = 1 << 0,      // plays above locomotion while travelling
		Aimed = 1 << 1,        // chest and arms follow the aim grid
		MoveExit = 1 << 2,     // movement input may leave after the recovery marker
		MoveBreak = 1 << 3,    // movement input interrupts (channel, uplink)
		Floor = 1 << 4,        // body lies on the ground: no foot IK, aligns with the slope
		Airborne = 1 << 5,
		FreeFacing = 1 << 6,   // facing may change while the state plays
		Spell = 1 << 7,        // blocked by silence
		Weapon = 1 << 8,       // blocked by disarm
		Forced = 1 << 9,       // caused by somebody else; voluntary actions are rejected
		Social = 1 << 10,
		NoLook = 1 << 11,
		ActExit = 1 << 12,     // a new action may replace it after the recovery marker
		AnyExit = 1 << 13,     // a new action may replace it at any time
		Grip = 1 << 14,        // left hand holds the emitter while aiming
		Planted = 1 << 15      // feet are locked where they stand
	};
}

struct FOpStateDef { FName Clip; FName Next; int32 Priority = 0; uint32 Flags = 0; float BlendIn = .16f; FName Interrupt; };

/** one playback of a clip: markers fire once per crossing and never after the play was replaced */
struct FOpPlay
{
	const FOperativeClip* Clip = nullptr; float Time = 0.f; uint32 Id = 0; int32 Loop = 0; bool bFresh = true, bDone = false, bRecovered = false;
	bool Valid() const { return Clip != nullptr; }
	float Frame() const { return Time * 30.f; }
};

struct FOpTraceLine { double Time = 0; FString Kind, Text; };

DECLARE_MULTICAST_DELEGATE_FourParams(FOnOperativeEvent, AOperativeCharacter*, FName /*state*/, const FOperativeEvent&, uint32 /*play id*/);
DECLARE_MULTICAST_DELEGATE_ThreeParams(FOnOperativeTrace, AOperativeCharacter*, const TCHAR* /*kind*/, const FString& /*text*/);

UCLASS()
class MORPHRIG_API AOperativeCharacter : public ACharacter
{
	GENERATED_BODY()
public:
	AOperativeCharacter(const FObjectInitializer& Init);
	virtual void OnConstruction(const FTransform& T) override;
	virtual void BeginPlay() override;
	/** advances states and clips; called by the movement component right before the capsule moves, so motion and pose belong to the same frame */
	void StepState(float Dt);
	virtual void Landed(const FHitResult& Hit) override;

	// ---- commands (all return false when the current state refuses them)
	/** world space move input, length 0..1 */
	UFUNCTION(BlueprintCallable, Category = "Operative") void SetMove(FVector WorldInput) { MoveInput = FVector(WorldInput.X, WorldInput.Y, 0).GetClampedToMaxSize(1.0); }
	UFUNCTION(BlueprintCallable, Category = "Operative") void SetGait(EOperativeGait G) { Gait = G; }
	/** keep facing this yaw while travelling in any direction; bStrafe=false turns the body into the travel direction */
	UFUNCTION(BlueprintCallable, Category = "Operative") void SetFacing(bool bStrafe, float WorldYaw) { bStrafing = bStrafe; if (bStrafe) FacingYaw = WorldYaw; }
	UFUNCTION(BlueprintCallable, Category = "Operative") void SetAim(bool bEnable) { bAiming = bEnable; }
	UFUNCTION(BlueprintCallable, Category = "Operative") void SetAimPoint(FVector World) { AimPoint = World; bManualAim = false; }
	/** degrees relative to the body: yaw + right, pitch + up */
	UFUNCTION(BlueprintCallable, Category = "Operative") void SetAimAngles(float Yaw, float Pitch) { ManualAim = FVector2f(Yaw, Pitch); bManualAim = true; }
	/** run any named command: jump, dash, blink, melee, ranged_fire, ranged_burst, reload, cast_directional, cast_ground, cast_self, channel, channel_stop, charge, charge_release, charge_cancel, deploy, uplink, uplink_cancel, interrupt, greet, victory, defeat, dialogue */
	UFUNCTION(BlueprintCallable, Category = "Operative") bool Do(FName Command);
	UFUNCTION(BlueprintCallable, Category = "Operative") bool Dash(FVector WorldDirection);
	UFUNCTION(BlueprintCallable, Category = "Operative") bool Hit(FVector FromWorldDirection, float Strength = 1.f);
	/** stun, sleep, knockback, knockup, knockdown (front/back chosen from the impact direction), stasis, root, silence, disarm, fear, charm, taunt */
	UFUNCTION(BlueprintCallable, Category = "Operative") bool Apply(FName Effect, float Seconds, FVector FromWorldDirection);
	UFUNCTION(BlueprintCallable, Category = "Operative") bool Kill(FVector FromWorldDirection);
	UFUNCTION(BlueprintCallable, Category = "Operative") bool Respawn();
	/** immediate clean living state, props restored */
	UFUNCTION(BlueprintCallable, Category = "Operative") void ResetCharacter(bool bToSpawn = true);
	UFUNCTION(BlueprintCallable, Category = "Operative") void SetStance(EOperativeStance S) { Stance = S; }
	UFUNCTION(BlueprintCallable, Category = "Operative") void SetTeam(bool bTeamB);
	UFUNCTION(BlueprintCallable, Category = "Operative") void SetOutline(bool bOn);
	UFUNCTION(BlueprintCallable, Category = "Operative") void SetIcon(bool bOn);
	UFUNCTION(BlueprintCallable, Category = "Operative") void SetWireframe(bool bOn);
	/** 0 textured, 1 clay, 2 world normals, 3 base colour, 4 AO/roughness/metal, 5 UV checker */
	UFUNCTION(BlueprintCallable, Category = "Operative") void SetViewMode(int32 Mode);
	/** play one imported clip exactly as authored */
	UFUNCTION(BlueprintCallable, Category = "Operative") bool ViewClip(FName Id, bool bLoop = true);
	UFUNCTION(BlueprintCallable, Category = "Operative") void EndView();

	// ---- settings
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Operative", meta = (ClampMin = "0.5", ClampMax = "1.5")) float ActionRate = 1.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Operative") bool bFootIK = true;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Operative") bool bSecondary = true;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Operative") bool bAutoLook = true;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Operative") float ChannelSeconds = 2.4f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Operative") float UplinkSeconds = 2.8f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Operative") float BlinkDistance = 420.f;
	FOpFace Face; FVector LookPoint = FVector::ZeroVector; bool bHasLook = false; bool bViewPaused = false; float ViewRate = 1.f; bool bMinimalFx = false; bool bHideOutline = false;

	// ---- queries
	FName GetState() const { return State; }
	FName GetUpperState() const { return Upper.Valid() ? Upper.Clip->Id : NAME_None; }
	const FOpPlay& GetBody() const { return Body; }
	const FOpPlay& GetUpper() const { return Upper; }
	bool IsAlive() const { return !bDead; }
	bool IsViewing() const { return bViewing; }
	bool IsActionable() const;
	bool HasEffect(FName E) const { const float* T = Effects.Find(E); return T && *T > 0.f; }
	const TMap<FName, float>& GetEffects() const { return Effects; }
	FVector2f GetAim() const { return Aim; }
	float GetAimWeight() const { return AimW; }
	float GetSpeed2D() const;
	FString DescribeLocomotion() const;
	const FOpDebug& GetDebug() const;
	float GetPhase() const { return Phase; }
	FName GetIdleClip() const { return IdleShown; } float GetIdleTime() const { return IdleTime; }
	const UOperativeClipSet* GetClips() const { return Set; }
	bool IsAiming() const { return bAiming; }
	bool IsStrafing() const { return bStrafing; }
	float GetDissolve() const { return Dissolve; }
	int32 GetHitsLanded() const { return HitsLanded; }
	bool HasBeacon() const { return bBeaconHome; }
	bool HasCell() const { return bCellSeated; }
	bool IsTeamB() const { return bTeamB; }
	bool IsOutlined() const;
	bool IsIconOn() const { return bIcon; }
	int32 GetViewMode() const { return ViewMode; }
	FLinearColor TeamColor() const { return bTeamB ? FLinearColor(.90f, .28f, .03f) : FLinearColor(.02f, .62f, .78f); }
	EOperativeStance GetStance() const { return Stance; }
	EOperativeStance ShownStance() const;
	static const TMap<FName, FOpStateDef>& States();
	FVector MuzzleWorld() const; FVector AimTarget() const;

	FOnOperativeEvent OnEvent; FOnOperativeTrace OnTrace;
	/** planned heel position of each swinging foot, for the displays and tests */
	FVector PlannedHeel[2] = { FVector::ZeroVector, FVector::ZeroVector };
	/** called by the animation proxy on the game thread */
	void FillFrame(FOpFrame& F, float Dt);

	UPROPERTY() TObjectPtr<USkeletalMeshComponent> OutlineMesh;
	UPROPERTY() TObjectPtr<USkeletalMeshComponent> WireMesh;
	UPROPERTY() TObjectPtr<UAudioComponent> Voice;
	FTransform SpawnTransform; FRandomStream Rng; float SelfTime = 0.f;

private:
	UPROPERTY() TObjectPtr<UOperativeClipSet> Set;
	UPROPERTY() TArray<TObjectPtr<UMaterialInstanceDynamic>> Mids;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> OutlineMid;
	UOperativeMovementComponent* Move() const;

	// state machine
	FName State = TEXT("idle"); FOpPlay Body, Upper; uint32 NextPlay = 1, TransitionSerial = 1; float TransitionTime = .2f; float StateTime = 0.f, HoldTimer = 0.f; bool bLeaving = false;
	TMap<FName, float> Effects; bool bDead = false, bDeathLogged = false; FName Queued; float QueuedAge = 0.f; bool bViewing = false, bViewLoop = true; FVector EffectSource = FVector::ZeroVector; float ProneSeconds = 1.1f;
	const FOpStateDef* Def(FName S) const { return States().Find(S); }
	bool Has(uint32 Flag) const { const FOpStateDef* D = Def(State); return D && (D->Flags & Flag); }
	bool Enter(FName S, float Blend = -1.f, float StartFrame = 0.f, const TCHAR* Why = TEXT(""));
	void ToLocomotion(float Blend, const TCHAR* Why);
	bool StartUpper(FName Clip, float StartFrame = 0.f);
	void StopUpper(const TCHAR* Why);
	bool Request(FName S, const TCHAR* Why);
	bool Refuse(FName S, const TCHAR* Why);
	bool InterruptAction(const TCHAR* Why);
	void Advance(FOpPlay& P, float Dt, bool bUpper);
	void Fire(const FOperativeEvent& E, FOpPlay& P, bool bUpper);
	void Finished();
	void TickEffects(float Dt);
	void TickFacing(float Dt);
	void TickLocomotion(float Dt);
	void TickAim(float Dt);
	void TickGround(float Dt, const FOpFrame& F);
	void TickMaterials(float Dt);
	void Trace(const TCHAR* Kind, const FString& Text);
	void Change() { ++TransitionSerial; }
	bool Grounded() const;
	/** shorter steps on stairs and slopes; the cadence rises by the same factor */
	float StrideScale() const { return FMath::Min(FMath::Lerp(1.f, .52f, Stairs), 1.f - .24f * FMath::Clamp(Slope / .364f, 0.f, 1.f)); }
	float LocalAngle(const FVector& World) const;

	// locomotion
	FVector MoveInput = FVector::ZeroVector; EOperativeGait Gait = EOperativeGait::Run; bool bStrafing = false; float FacingYaw = 0.f; float Phase = 0.f, MoveAngle = 0.f; EOperativeStance Stance = EOperativeStance::Auto; float CombatTimer = 0.f; FName IdleShown = TEXT("idle_relaxed"); float IdleTime = 0.f; float PivotYaw = 0.f, TurnScale = 1.f, YawDone = 0.f; FVector DriveDir = FVector::ForwardVector; float AirTime = 0.f, FallStart = 0.f; float LandDip = 0.f, LandDipV = 0.f; FVector LastEffectPush = FVector::ZeroVector; float WoundW = 0.f; float LowerW = 1.f; bool bWasMoving = false; float StopWait = 0.f; float RequestSpeed() const;
	struct FGaitMix { FName Id; const FOperativeClip* Clip = nullptr; float W = 0.f; }; TArray<FGaitMix, TInlineAllocator<8>> Mix; float MixIdle = 0.f; void BuildMix(); float PrevPhase = 0.f;

	// aim, attention, ground
	bool bAiming = false, bManualAim = false; FVector AimPoint = FVector(400, 0, 120); FVector2f ManualAim = FVector2f::ZeroVector, Aim = FVector2f::ZeroVector; float AimW = 0.f; FVector LookNow = FVector::ZeroVector; float LookW = 0.f, EyeW = 0.f;
	FOpFootGround Ground[2]; FVector FloorN = FVector::UpVector; float FloorZ = 0.f; double LastZ = 0.0; float StepPop = 0.f, DeltaZ = 0.f; bool bWasGround = false; float GaitHz = 0.f, MixSpeed = 0.f, Stairs = 0.f, Slope = 0.f; FVector FootShift[2] = { FVector::ZeroVector, FVector::ZeroVector }; FVector LastPos = FVector::ZeroVector; FVector FaceDir = FVector::ForwardVector; float LastDt = 0.f; uint32 FrameSerial = 0; bool bResetSim = true;

	// props and look
	bool bBeaconHome = true, bCellSeated = true; float BeaconShow = 1.f, CellShow = 1.f; float Dissolve = 0.f, StatusW = 0.f; FLinearColor StatusC = FLinearColor::White; int32 HitsLanded = 0; bool bTeamB = false, bIcon = true; int32 ViewMode = 0; FOpSample HitPlay; float HitTime = -1.f, HitPower = 1.f; FName HitClip; int32 HitWindow = 0; TSet<TWeakObjectPtr<AActor>> HitThisWindow;
	void ApplyMaterialParams(); void SweepBlade();
	/** audio position reported by the mixer; the dialogue clip follows it */
	void OnVoice(const UAudioComponent* Comp, const class USoundWave* Wave, float Percent); float VoicePos = 0.f, VoiceStamp = -9.f;
public:
	/** clip time minus audio time in seconds, 0 without audible playback */
	float LipSyncError() const;
};
