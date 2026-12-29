#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "MorphPlayerController.generated.h"

class ACameraActor;
class AMorphCharacter;
class AMorphDirector;
class AMorphGameMode;
class AMorphTargetActor;
class SMorphPanel;

enum class EMorphCamera : uint8 { Orbit, Front, Side, TopDown, Face, Hands, Bust, Lineup, Fixed };

/** Keyboard / mouse controls, inspection cameras and the Slate control panel. */
UCLASS()
class AMorphPlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	AMorphPlayerController();
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void PlayerTick(float DeltaTime) override;
	virtual void UpdateCameraManager(float DeltaSeconds) override;

	AMorphCharacter* Operative() const;
	AMorphGameMode* Room() const;
	AMorphDirector* Director() const;

	void SelectCamera(EMorphCamera NewMode);
	EMorphCamera GetCameraMode() const { return CameraMode; }
	void SetFixedView(const FVector& Target, float Yaw, float Pitch, float Distance, float Fov);
	void SetPanelVisible(bool bVisible);
	bool IsPanelVisible() const { return bPanelVisible; }
	void SetPanelTab(int32 Tab);
	TSharedPtr<SMorphPanel> GetPanel() const { return Panel; }
	void SetSkeletonOverlay(bool bEnable) { bSkeleton = bEnable; }
	bool GetSkeletonOverlay() const { return bSkeleton; }

	// panel state
	bool bLockFacing = false;
	bool bPanelAim = false;
	float PanelAimYaw = 0.f;
	float PanelAimPitch = 0.f;
	bool bLookAtCursor = false;
	int32 TreadmillGait = 1;

	void GoTo(int32 Place); // 0 viewer pad, 1 prop station, 2 ramp, 3 steps

private:
	UPROPERTY() TObjectPtr<ACameraActor> CameraRig;
	UPROPERTY() TObjectPtr<AMorphTargetActor> Dragged;
	TSharedPtr<SMorphPanel> Panel;
	bool bPanelVisible = true;
	bool bSkeleton = false;
	bool bPendingShot = false;
	bool bWasMoving = false;

	EMorphCamera CameraMode = EMorphCamera::Orbit;
	float OrbitYaw = 150.f;
	float OrbitPitch = -9.f;
	float OrbitDistance = 450.f;
	float ModeYaw = 180.f;
	float Zoom = 1.f;
	float Reach = 1.f; // unobstructed part of the camera distance, eased back out
	FVector Focus = FVector::ZeroVector;
	bool bFocusValid = false;
	FVector FixedTarget = FVector::ZeroVector;
	float FixedYaw = 0.f, FixedPitch = 0.f, FixedDistance = 400.f, FixedFov = 40.f;
	FVector2D LastMouse = FVector2D::ZeroVector;
	float ViewYaw = 0.f;

	bool Pressed(const FKey& Key) const { return WasInputKeyJustPressed(Key); }
	bool Down(const FKey& Key) const { return IsInputKeyDown(Key); }
	void Keys(AMorphCharacter& Character, float DeltaTime);
	void Mouse(AMorphCharacter& Character, float DeltaTime);
	void Movement(AMorphCharacter& Character);
	bool CursorHit(FHitResult& Hit, FVector& Point) const;
	float ClearPart(const FVector& From, const FVector& To) const;
	void DrawOverlay(const AMorphCharacter& Character) const;
};
