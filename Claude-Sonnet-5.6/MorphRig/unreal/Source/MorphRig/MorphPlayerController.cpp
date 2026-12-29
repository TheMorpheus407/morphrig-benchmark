#line 2 "MorphPlayerController.cpp" // __FILE__ without the build machine's directories
#include "MorphPlayerController.h"

#include "MorphCharacter.h"
#include "MorphDirector.h"
#include "MorphGameMode.h"
#include "MorphHUD.h"
#include "MorphPanel.h"
#include "MorphTargetActor.h"

#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "DrawDebugHelpers.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

AMorphPlayerController::AMorphPlayerController()
{
	bShowMouseCursor = true;
	PrimaryActorTick.bCanEverTick = true;
}

AMorphGameMode* AMorphPlayerController::Room() const
{
	return GetWorld() ? GetWorld()->GetAuthGameMode<AMorphGameMode>() : nullptr;
}

AMorphCharacter* AMorphPlayerController::Operative() const
{
	const AMorphGameMode* Mode = Room();
	return Mode ? Mode->GetOperative() : nullptr;
}

AMorphDirector* AMorphPlayerController::Director() const
{
	const AMorphGameMode* Mode = Room();
	return Mode ? Mode->GetDirector() : nullptr;
}

void AMorphPlayerController::BeginPlay()
{
	Super::BeginPlay();
	FActorSpawnParameters Params;
	CameraRig = GetWorld()->SpawnActor<ACameraActor>(FVector(-300.f, 0.f, 120.f), FRotator::ZeroRotator, Params);
	CameraRig->GetCameraComponent()->bConstrainAspectRatio = false;
	SetViewTarget(CameraRig);

	FInputModeGameAndUI InputMode;
	InputMode.SetHideCursorDuringCapture(false);
	InputMode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	SetInputMode(InputMode);

	if (GEngine && GEngine->GameViewport)
	{
		Panel = SNew(SMorphPanel).Controller(this);
		GEngine->GameViewport->AddViewportWidgetContent(Panel.ToSharedRef(), 10);
	}
	int32 Shown = 1;
	FParse::Value(FCommandLine::Get(), TEXT("MorphPanel="), Shown);
	SetPanelVisible(Shown != 0 && bPanelVisible);
}

void AMorphPlayerController::EndPlay(const EEndPlayReason::Type Reason)
{
	if (Panel.IsValid() && GEngine && GEngine->GameViewport)
	{
		GEngine->GameViewport->RemoveViewportWidgetContent(Panel.ToSharedRef());
	}
	Panel.Reset();
	Super::EndPlay(Reason);
}

void AMorphPlayerController::SetPanelVisible(bool bVisible)
{
	bPanelVisible = bVisible;
	if (Panel.IsValid())
	{
		Panel->SetVisibility(bVisible ? EVisibility::SelfHitTestInvisible : EVisibility::Collapsed);
	}
}

void AMorphPlayerController::SetPanelTab(int32 Tab)
{
	if (Panel.IsValid())
	{
		Panel->SetTab(Tab);
	}
}

void AMorphPlayerController::SelectCamera(EMorphCamera NewMode)
{
	const AMorphCharacter* Character = Operative();
	const float Facing = Character ? Character->GetActorRotation().Yaw : 0.f;
	CameraMode = NewMode;
	Zoom = 1.f;
	Reach = 1.f;
	bFocusValid = false;
	switch (NewMode)
	{
	case EMorphCamera::Orbit: OrbitYaw = Facing + 150.f; OrbitPitch = -9.f; OrbitDistance = 450.f; break;
	case EMorphCamera::Front: ModeYaw = Facing + 180.f; break;
	case EMorphCamera::Side:
		ModeYaw = Facing + 90.f;
		if (Character)
		{
			// take the side view from whichever side the room leaves open
			const FVector From = Character->GetActorLocation();
			const auto At = [&From](float Yaw) { return From - FRotator(-3.f, Yaw, 0.f).Vector() * 540.f; };
			if (ClearPart(From, At(ModeYaw)) < ClearPart(From, At(ModeYaw + 180.f)))
			{
				ModeYaw += 180.f;
			}
		}
		break;
	case EMorphCamera::TopDown: ModeYaw = 0.f; break;
	default: break;
	}
}

float AMorphPlayerController::ClearPart(const FVector& From, const FVector& To) const
{
	// only the room can block the view: characters and aim targets are ignored
	FCollisionQueryParams Params(SCENE_QUERY_STAT(MorphCamera), false);
	for (TActorIterator<AMorphCharacter> It(GetWorld()); It; ++It)
	{
		Params.AddIgnoredActor(*It);
	}
	for (TActorIterator<AMorphTargetActor> It(GetWorld()); It; ++It)
	{
		Params.AddIgnoredActor(*It);
	}
	FHitResult Hit;
	const bool bBlocked = GetWorld()->SweepSingleByChannel(Hit, From, To, FQuat::Identity, ECC_Camera,
		FCollisionShape::MakeSphere(12.f), Params);
	return bBlocked && !Hit.bStartPenetrating ? Hit.Time : 1.f;
}

void AMorphPlayerController::SetFixedView(const FVector& Target, float Yaw, float Pitch, float Distance, float Fov)
{
	CameraMode = EMorphCamera::Fixed;
	FixedTarget = Target;
	FixedYaw = Yaw;
	FixedPitch = Pitch;
	FixedDistance = Distance;
	FixedFov = Fov;
}

void AMorphPlayerController::UpdateCameraManager(float DeltaSeconds)
{
	const AMorphCharacter* Character = Operative();
	if (CameraRig && Character)
	{
		const float Facing = Character->GetActorRotation().Yaw;
		FVector Target = Character->GetActorLocation() + FVector(0.f, 0.f, 4.f);
		float Yaw = OrbitYaw, Pitch = OrbitPitch, Distance = OrbitDistance, Fov = 45.f;
		float Follow = 9.f;
		switch (CameraMode)
		{
		case EMorphCamera::Orbit:
			// follow the body, also when it lies on the floor
			Target = Character->GetBoneLocation(TEXT("pelvis"));
			break;
		case EMorphCamera::Front:
			Target = Character->GetBoneLocation(TEXT("pelvis"));
			Yaw = ModeYaw; Pitch = -2.f; Distance = 520.f; Fov = 40.f;
			break;
		case EMorphCamera::Side:
			Target = Character->GetBoneLocation(TEXT("pelvis"));
			Yaw = ModeYaw; Pitch = -3.f; Distance = 540.f; Fov = 40.f;
			break;
		case EMorphCamera::TopDown:
			Yaw = ModeYaw; Pitch = -52.f; Distance = 2650.f; Fov = 40.f; // body about 120 px tall at 1080p
			break;
		case EMorphCamera::Face:
			Target = (Character->GetBoneLocation(TEXT("eye_l")) + Character->GetBoneLocation(TEXT("eye_r"))) * 0.5f - FVector(0.f, 0.f, 3.f);
			Yaw = Facing + 168.f; Pitch = -1.f; Distance = 118.f; Fov = 26.f;
			Follow = 7.f;
			break;
		case EMorphCamera::Bust:
			Target = Character->GetBoneLocation(TEXT("spine_03")) + FVector(0.f, 0.f, 12.f);
			Yaw = Facing + 166.f; Pitch = -3.f; Distance = 310.f; Fov = 30.f;
			Follow = 5.f;
			break;
		case EMorphCamera::Hands:
			Target = (Character->GetBoneLocation(TEXT("hand_l")) + Character->GetBoneLocation(TEXT("hand_r"))) * 0.5f;
			Yaw = Facing + 145.f; Pitch = -18.f; Distance = 185.f; Fov = 36.f;
			Follow = 6.f;
			break;
		case EMorphCamera::Lineup:
			Target = FVector(-230.f, 0.f, 95.f);
			Yaw = 180.f; Pitch = -14.f; Distance = 940.f; Fov = 55.f;
			break;
		case EMorphCamera::Fixed:
			Target = FixedTarget;
			Yaw = FixedYaw; Pitch = FixedPitch; Distance = FixedDistance; Fov = FixedFov;
			break;
		}
		if (!bFocusValid || CameraMode == EMorphCamera::Fixed || FVector::DistSquared(Focus, Target) > FMath::Square(250.f))
		{
			Focus = Target;
			bFocusValid = true;
		}
		else
		{
			Focus = FMath::VInterpTo(Focus, Target, DeltaSeconds, Follow);
		}
		const FRotator Rotation(Pitch, Yaw, 0.f);
		FVector Location = Focus - Rotation.Vector() * Distance * Zoom;
		if (CameraMode != EMorphCamera::TopDown && CameraMode != EMorphCamera::Lineup && CameraMode != EMorphCamera::Fixed)
		{
			// keep the room out of the view: pull in at once, ease back out. The probe starts above floor level so
			// that a body lying down does not begin it inside the floor.
			const float Floor = Character->GetActorLocation().Z - Character->GetSimpleCollisionHalfHeight();
			const FVector Eye(Focus.X, Focus.Y, FMath::Max(Focus.Z, Floor + 40.f));
			const float Free = FMath::Max(ClearPart(Eye, Location), 0.35f);
			Reach = Free < Reach ? Free : FMath::FInterpTo(Reach, Free, DeltaSeconds, 3.f);
			Location = Eye + (Location - Eye) * Reach;
		}
		CameraRig->SetActorLocationAndRotation(Location, Rotation);
		CameraRig->GetCameraComponent()->SetFieldOfView(Fov);
		ViewYaw = Yaw;
		DrawOverlay(*Character);
	}
	Super::UpdateCameraManager(DeltaSeconds);
}

void AMorphPlayerController::DrawOverlay(const AMorphCharacter& Character) const
{
	if (!bSkeleton)
	{
		return;
	}
	const USkeletalMeshComponent* Mesh = Character.GetMesh();
	const USkeletalMesh* Asset = Mesh ? Mesh->GetSkeletalMeshAsset() : nullptr;
	if (!Asset)
	{
		return;
	}
	const UWorld* World = GetWorld();
	const FReferenceSkeleton& Ref = Asset->GetRefSkeleton();
	for (int32 i = 0; i < Ref.GetNum(); ++i)
	{
		const int32 Parent = Ref.GetParentIndex(i);
		if (Parent == INDEX_NONE)
		{
			continue;
		}
		const FVector A = Mesh->GetBoneLocation(Ref.GetBoneName(Parent));
		const FVector B = Mesh->GetBoneLocation(Ref.GetBoneName(i));
		const FString Name = Ref.GetBoneName(i).ToString();
		const FColor Color = Name.EndsWith(TEXT("_l")) ? FColor(80, 200, 255) : (Name.EndsWith(TEXT("_r")) ? FColor(255, 150, 60) : FColor(120, 255, 120));
		DrawDebugLine(World, A, B, Color, false, -1.f, SDPG_Foreground, 0.35f);
		DrawDebugPoint(World, B, 3.5f, Color, false, -1.f, SDPG_Foreground);
	}
	for (const TCHAR* Socket : { TEXT("socket_muzzle"), TEXT("socket_blade_base"), TEXT("socket_blade_tip"), TEXT("socket_hand_l"), TEXT("socket_hand_r"), TEXT("socket_cell"), TEXT("fx_head") })
	{
		if (Mesh->DoesSocketExist(Socket))
		{
			const FTransform T = Mesh->GetSocketTransform(Socket);
			DrawDebugCoordinateSystem(World, T.GetLocation(), T.Rotator(), 5.f, false, -1.f, SDPG_Foreground, 0.25f);
		}
	}
	// root and capsule
	DrawDebugCoordinateSystem(World, Mesh->GetBoneLocation(TEXT("root")) + FVector(0, 0, 1), Character.GetActorRotation(), 30.f, false, -1.f, SDPG_Foreground, 0.6f);
}

bool AMorphPlayerController::CursorHit(FHitResult& Hit, FVector& Point) const
{
	FVector Origin, Direction;
	if (!DeprojectMousePositionToWorld(Origin, Direction))
	{
		return false;
	}
	FCollisionQueryParams Params(SCENE_QUERY_STAT(MorphCursor), false);
	if (const AMorphCharacter* Character = Operative())
	{
		Params.AddIgnoredActor(Character);
	}
	if (GetWorld()->LineTraceSingleByChannel(Hit, Origin, Origin + Direction * 6000.f, ECC_Visibility, Params))
	{
		Point = Hit.ImpactPoint;
		if (const AMorphTargetActor* Target = Cast<AMorphTargetActor>(Hit.GetActor()))
		{
			Point = Target->GetActorLocation();
		}
	}
	else
	{
		Point = Origin + Direction * 1200.f;
	}
	return true;
}

void AMorphPlayerController::GoTo(int32 Place)
{
	AMorphCharacter* Character = Operative();
	if (!Character)
	{
		return;
	}
	if (AMorphDirector* D = Director())
	{
		D->StopDriving();
	}
	static const FVector Spots[4] = { FVector(0.f, 0.f, 94.f), FVector(-500.f, -420.f, 94.f), FVector(-420.f, 650.f, 94.f), FVector(-330.f, -620.f, 94.f) };
	static const float Yaws[4] = { 0.f, 180.f, 0.f, 0.f };
	const int32 i = FMath::Clamp(Place, 0, 3);
	Character->ResetCharacter();
	Character->SetActorLocationAndRotation(Spots[i], FRotator(0.f, Yaws[i], 0.f), false, nullptr, ETeleportType::TeleportPhysics);
	Character->SetFacingYaw(Yaws[i]);
	Character->ResetSecondary();
	SelectCamera(i == 1 ? EMorphCamera::Hands : (i == 0 ? EMorphCamera::Orbit : EMorphCamera::Side));
}

void AMorphPlayerController::Keys(AMorphCharacter& C, float DeltaTime)
{
	AMorphDirector* D = Director();
	AMorphGameMode* G = Room();
	AMorphHUD* HUD = GetHUD<AMorphHUD>();
	const bool bShift = Down(EKeys::LeftShift) || Down(EKeys::RightShift);

	// ---- view controls work at any time
	static const FKey CameraKeys[6] = { EKeys::F1, EKeys::F2, EKeys::F3, EKeys::F4, EKeys::F5, EKeys::F6 };
	for (int32 i = 0; i < 6; ++i)
	{
		if (Pressed(CameraKeys[i]))
		{
			SelectCamera(static_cast<EMorphCamera>(i));
		}
	}
	if (Pressed(EKeys::Home)) SelectCamera(EMorphCamera::Orbit);
	if (Pressed(EKeys::F7)) bSkeleton = !bSkeleton;
	if (Pressed(EKeys::F9) || Pressed(EKeys::Tab)) SetPanelVisible(!bPanelVisible);
	if (Pressed(EKeys::H) && HUD) HUD->bShowHelp = !HUD->bShowHelp;
	if (Pressed(EKeys::F8) && D)
	{
		D->IsBusy() ? D->Stop() : D->StartShowcase();
	}
	if (Pressed(EKeys::Escape))
	{
		if (D && D->IsBusy()) D->Stop();
		else if (HUD && HUD->bShowHelp) HUD->bShowHelp = false;
	}
	const float Orbit = 90.f * DeltaTime;
	const auto Free = [this]()
	{
		if (CameraMode != EMorphCamera::Orbit && CameraRig)
		{
			const FRotator Now = CameraRig->GetActorRotation();
			OrbitYaw = Now.Yaw;
			OrbitPitch = Now.Pitch;
			OrbitDistance = FVector::Distance(CameraRig->GetActorLocation(), Focus);
			CameraMode = EMorphCamera::Orbit;
			Zoom = 1.f;
		}
	};
	if (Down(EKeys::Left)) { Free(); OrbitYaw += Orbit; }
	if (Down(EKeys::Right)) { Free(); OrbitYaw -= Orbit; }
	if (Down(EKeys::Up)) { Free(); OrbitPitch = FMath::Max(-80.f, OrbitPitch - Orbit * 0.6f); }
	if (Down(EKeys::Down)) { Free(); OrbitPitch = FMath::Min(25.f, OrbitPitch + Orbit * 0.6f); }
	if (D && D->IsBusy() && !D->AllowsPlayerInput())
	{
		return; // the script owns the character
	}

	if (Pressed(EKeys::F10) && G) G->SetInstanceCount(G->GetInstanceCount() > 1 ? 1 : 10);
	if (Pressed(EKeys::Y)) C.SetTeam(1 - C.GetTeam());
	if (Pressed(EKeys::N)) C.SetOutline(!C.GetOutline());
	if (Pressed(EKeys::M))
	{
		C.SetViewMode(static_cast<EMorphViewMode>((int32(C.GetViewMode()) + 1) % 4));
	}
	if (Pressed(EKeys::Comma)) C.SetForcedLOD(C.GetForcedLOD() <= -1 ? 2 : C.GetForcedLOD() - 1);
	if (Pressed(EKeys::Period)) C.SetForcedLOD(C.GetForcedLOD() >= 2 ? -1 : C.GetForcedLOD() + 1);
	if (Pressed(EKeys::Hyphen)) C.SetActionRate(C.GetActionRate() - 0.25f);
	if (Pressed(EKeys::Equals)) C.SetActionRate(C.GetActionRate() + 0.25f);
	if (Pressed(EKeys::Backslash)) bLockFacing = !bLockFacing;

	// ---- mobility
	if (Pressed(EKeys::SpaceBar)) C.RequestJump();
	if (Pressed(EKeys::Q))
	{
		const FVector Local = C.GetActorRotation().UnrotateVector(C.GetVelocity().Size2D() > 30.f ? C.GetVelocity() : C.GetActorForwardVector());
		const int32 Direction = FMath::Abs(Local.X) >= FMath::Abs(Local.Y) ? (Local.X >= 0.f ? 0 : 1) : (Local.Y < 0.f ? 2 : 3);
		C.RequestDash(Direction);
	}
	if (Pressed(EKeys::E)) C.RequestBlink();

	// ---- combat
	if (Pressed(EKeys::One)) C.RequestMelee();
	if (Pressed(EKeys::Two)) C.RequestRanged(false);
	if (Pressed(EKeys::Three)) C.RequestRanged(true);
	if (Pressed(EKeys::R)) C.RequestReload();
	if (Pressed(EKeys::Four)) C.RequestCast(0);
	if (Pressed(EKeys::Five)) C.RequestCast(1);
	if (Pressed(EKeys::Six)) C.RequestCast(2);
	if (Pressed(EKeys::F)) C.RequestChannel();
	if (Pressed(EKeys::C)) C.RequestCharge();
	if (Pressed(EKeys::X)) C.InterruptChannelOrCharge();
	if (Pressed(EKeys::G)) C.RequestDeploy();
	if (Pressed(EKeys::V)) C.RequestUplink();

	// ---- reactions
	if (Pressed(EKeys::I)) C.RequestHit(TEXT("f"));
	if (Pressed(EKeys::K)) C.RequestHit(TEXT("b"));
	if (Pressed(EKeys::J)) C.RequestHit(TEXT("l"));
	if (Pressed(EKeys::L)) C.RequestHit(TEXT("r"));
	if (Pressed(EKeys::U)) C.RequestStun();
	if (Pressed(EKeys::O)) C.RequestSleep();
	if (Pressed(EKeys::Semicolon)) C.RequestKnockback();
	if (Pressed(EKeys::Apostrophe)) C.RequestKnockup();
	if (Pressed(EKeys::P)) C.RequestKnockdown(!bShift);
	if (Pressed(EKeys::Z)) C.RequestDeath(!bShift);
	if (Pressed(EKeys::T)) C.RequestRespawn();
	if (D && (Pressed(EKeys::Enter) || Pressed(EKeys::Seven) || Pressed(EKeys::Eight) || Pressed(EKeys::Nine) || Pressed(EKeys::Zero)))
	{
		D->StopDriving();
	}
	if (Pressed(EKeys::Enter)) C.ResetCharacter();
	if (Pressed(EKeys::B)) C.bRooted = !C.bRooted;
	if (Pressed(EKeys::LeftBracket)) C.bSilenced = !C.bSilenced;
	if (Pressed(EKeys::RightBracket)) C.bDisarmed = !C.bDisarmed;
	if (Pressed(EKeys::Slash)) C.bStasis = !C.bStasis;

	// ---- social
	if (Pressed(EKeys::Seven)) C.RequestSocial(TEXT("greet"));
	if (Pressed(EKeys::Eight)) C.RequestSocial(TEXT("victory"));
	if (Pressed(EKeys::Nine)) C.RequestSocial(TEXT("defeat"));
	if (Pressed(EKeys::Zero)) C.RequestDialogue();
}

void AMorphPlayerController::Movement(AMorphCharacter& C)
{
	AMorphDirector* D = Director();
	FVector2D Move(0.f, 0.f);
	if (Down(EKeys::W)) Move.X += 1.f;
	if (Down(EKeys::S)) Move.X -= 1.f;
	if (Down(EKeys::D)) Move.Y += 1.f;
	if (Down(EKeys::A)) Move.Y -= 1.f;
	const bool bKeys = !Move.IsNearlyZero();
	if (bKeys && D && D->IsDriving())
	{
		D->StopDriving();
	}
	if (D && D->IsDriving())
	{
		return;
	}
	const bool bRmb = Down(EKeys::RightMouseButton);
	const int32 Gait = (Down(EKeys::LeftShift) || Down(EKeys::RightShift)) ? 2 : ((Down(EKeys::LeftControl) || Down(EKeys::RightControl)) ? 0 : 1);
	C.SetGait(Gait);
	if (bKeys)
	{
		C.SetMoveInput(FRotator(0.f, ViewYaw, 0.f).RotateVector(FVector(Move.X, Move.Y, 0.f)).GetSafeNormal());
		bWasMoving = true;
	}
	else if (bWasMoving)
	{
		C.SetMoveInput(FVector::ZeroVector);
		bWasMoving = false;
	}
	C.SetFaceMovement(bKeys && !bRmb && !bLockFacing && !bPanelAim);

	// ---- aim
	const bool bBusyAiming = C.GetAction() == EMorphAction::Ranged || C.GetAction() == EMorphAction::Cast ||
		C.GetAction() == EMorphAction::Channel || C.GetAction() == EMorphAction::Charge;
	FHitResult Hit;
	FVector Point;
	if (bRmb && CursorHit(Hit, Point))
	{
		C.SetAimPoint(Point);
		C.SetAimHeld(true);
		C.SetFacingYaw((Point - C.GetActorLocation()).Rotation().Yaw);
	}
	else if (bPanelAim)
	{
		C.SetAimAngles(PanelAimYaw, PanelAimPitch);
		C.SetAimHeld(true);
	}
	else
	{
		C.SetAimHeld(false);
		if (bLookAtCursor && CursorHit(Hit, Point))
		{
			C.SetAimPoint(Point);
		}
		else if (!bBusyAiming && !bPendingShot)
		{
			C.ClearAimPoint();
		}
	}
}

void AMorphPlayerController::Mouse(AMorphCharacter& C, float DeltaTime)
{
	float X = 0.f, Y = 0.f;
	const bool bInside = GetMousePosition(X, Y);
	const FVector2D Now = bInside ? FVector2D(X, Y) : LastMouse;
	const FVector2D Delta = Now - LastMouse;
	LastMouse = Now;
	if (Down(EKeys::MiddleMouseButton) && !Pressed(EKeys::MiddleMouseButton))
	{
		if (CameraMode != EMorphCamera::Orbit && CameraRig)
		{
			const FRotator View = CameraRig->GetActorRotation();
			OrbitYaw = View.Yaw;
			OrbitPitch = View.Pitch;
			OrbitDistance = FVector::Distance(CameraRig->GetActorLocation(), Focus);
			CameraMode = EMorphCamera::Orbit;
			Zoom = 1.f;
		}
		OrbitYaw += Delta.X * 0.35f;
		OrbitPitch = FMath::Clamp(OrbitPitch - Delta.Y * 0.25f, -80.f, 25.f);
	}
	const float Wheel = (Pressed(EKeys::MouseScrollUp) ? -1.f : 0.f) + (Pressed(EKeys::MouseScrollDown) ? 1.f : 0.f);
	if (Wheel != 0.f)
	{
		if (Dragged)
		{
			FVector Origin, Direction;
			if (DeprojectMousePositionToWorld(Origin, Direction))
			{
				Dragged->SetActorLocation(Dragged->GetActorLocation() - Direction * Wheel * 40.f);
			}
		}
		else
		{
			Zoom = FMath::Clamp(Zoom * (Wheel > 0.f ? 1.12f : 0.89f), 0.35f, 3.f);
		}
	}
	const AMorphDirector* D = Director();
	if (D && D->IsBusy() && !D->AllowsPlayerInput())
	{
		Dragged = nullptr;
		return;
	}
	if (Pressed(EKeys::LeftMouseButton))
	{
		FHitResult Hit;
		FVector Point;
		if (CursorHit(Hit, Point))
		{
			Dragged = Cast<AMorphTargetActor>(Hit.GetActor());
			if (Dragged)
			{
				Dragged->SetSelected(true);
			}
			else
			{
				C.SetAimPoint(Point);
				const float Yaw = (Point - C.GetActorLocation()).Rotation().Yaw;
				C.SetFacingYaw(Yaw);
				const float Turn = FMath::FindDeltaAngleDegrees(C.GetActorRotation().Yaw, Yaw);
				if (FMath::Abs(Turn) > 70.f && C.GetVelocity().Size2D() < 10.f && C.RequestTransition(Turn < 0.f ? TEXT("turn_l90") : TEXT("turn_r90")))
				{
					bPendingShot = true;
				}
				else
				{
					C.RequestRanged(false);
				}
			}
		}
	}
	if (bPendingShot && C.GetAction() != EMorphAction::Transition)
	{
		bPendingShot = false;
		C.RequestRanged(false);
	}
	if (Dragged)
	{
		if (Down(EKeys::LeftMouseButton))
		{
			FVector Origin, Direction;
			if (DeprojectMousePositionToWorld(Origin, Direction) && CameraRig)
			{
				const FVector Normal = CameraRig->GetActorForwardVector();
				const float Denominator = Direction | Normal;
				if (FMath::Abs(Denominator) > 0.05f)
				{
					const float T = ((Dragged->GetActorLocation() - Origin) | Normal) / Denominator;
					FVector To = Origin + Direction * T;
					To.Z = FMath::Clamp(To.Z, 20.f, 330.f);
					Dragged->SetActorLocation(To);
				}
			}
		}
		else
		{
			Dragged->SetSelected(false);
			Dragged = nullptr;
		}
	}
}

void AMorphPlayerController::PlayerTick(float DeltaTime)
{
	Super::PlayerTick(DeltaTime);
	AMorphCharacter* Character = Operative();
	if (!Character)
	{
		return;
	}
	Keys(*Character, DeltaTime);
	Mouse(*Character, DeltaTime);
	const AMorphDirector* D = Director();
	if (!D || !D->IsBusy() || D->AllowsPlayerInput())
	{
		Movement(*Character);
	}
}
