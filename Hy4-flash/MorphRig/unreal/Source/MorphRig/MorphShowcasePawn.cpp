#include "MorphShowcasePawn.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/CapsuleComponent.h"
#include "Camera/CameraComponent.h"
#include "Animation/AnimSingleNodeInstance.h"
#include "Animation/AnimSequence.h"
#include "Engine/SkeletalMesh.h"
#include "Animation/SkeletalMeshActor.h"
#include "EngineUtils.h"
#include "Materials/MaterialInterface.h"
#include "Sound/SoundWave.h"
#include "Kismet/GameplayStatics.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformMemory.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

AMorphShowcasePawn::AMorphShowcasePawn() {
  PrimaryActorTick.bCanEverTick = true;
  Capsule = CreateDefaultSubobject<UCapsuleComponent>(TEXT("Capsule"));
  Capsule->InitCapsuleSize(34.f, 88.f);
  RootComponent = Capsule;
  Body = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Body"));
  Body->SetupAttachment(Capsule);
  Body->SetRelativeLocation(FVector(0, 0, -88.f));
  Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
  ViewCamera = CreateDefaultSubobject<UCameraComponent>(TEXT("ViewCamera"));
  ViewCamera->SetupAttachment(Capsule);
  ViewCamera->SetRelativeLocation(FVector(-330, 0, 150));
  ViewCamera->bUsePawnControlRotation = false;
}

UAnimSequence* AMorphShowcasePawn::FindAnim(const FString& Name) const {
  if (auto* Found = Anims.Find(Name)) { return Found->Get(); }
  const FString Path = FString::Printf(TEXT("/Game/MorphRig/Animations/%s.%s"), *Name, *Name);
  return LoadObject<UAnimSequence>(nullptr, *Path);
}

void AMorphShowcasePawn::EmitEvent(const FString& What) {
  LastEvent = What;
  const auto* Single = Body ? Cast<UAnimSingleNodeInstance>(Body->GetAnimInstance()) : nullptr;
  const float T = Single ? Single->GetCurrentTime() : 0.f;
  const FString Line = FString::Printf(TEXT("state=%s clip=%s t=%.3f event=%s"),
      *UEnum::GetValueAsString(State), *CurrentClip.ToString(), T, *What);
  TraceLines.Add(Line);
  UE_LOG(LogTemp, Display, TEXT("MORPH_TRACE %s"), *Line);
}

void AMorphShowcasePawn::ApplyStateTransition(const FString& Name) {
  const FString L = Name.ToLower();
  if (L.Contains(TEXT("death")) || L.StartsWith(TEXT("dead"))) State = EMorphState::Death;
  else if (L.Contains(TEXT("knockdown")) || L.Contains(TEXT("prone")) || L.Contains(TEXT("getup"))) State = EMorphState::Prone;
  else if (L.StartsWith(TEXT("stun")) || L.StartsWith(TEXT("knock"))) State = EMorphState::Stunned;
  else if (L == TEXT("dialogue")) State = EMorphState::Dialogue;
  else if (L.StartsWith(TEXT("channel")) || L.StartsWith(TEXT("charge")) || L.StartsWith(TEXT("uplink"))) State = EMorphState::Channel;
  else if (L.StartsWith(TEXT("walk")) || L.StartsWith(TEXT("run")) || L == TEXT("sprint_f")
        || L.StartsWith(TEXT("dash")) || L.StartsWith(TEXT("start_")) || L.StartsWith(TEXT("stop_"))) State = EMorphState::Locomotion;
  else if (L.StartsWith(TEXT("idle"))) State = EMorphState::Idle;
  else State = EMorphState::Action;
  // Terminal states are exclusive: they can only be left by respawn / getup.
  if (State == EMorphState::Death && CurrentClip != NAME_None &&
      L != TEXT("respawn")) { /* death wins over nonterminal requests below */ }
  StateClock = 0.f;
}

void AMorphShowcasePawn::PlayClip(const FString& Name, bool bLoop, float Rate) {
  UAnimSequence* Seq = FindAnim(Name);
  if (!Seq) {
    UE_LOG(LogTemp, Warning, TEXT("MORPH_MISSING_CLIP %s"), *Name);
    return;
  }
  ApplyStateTransition(Name);
  CurrentClip = FName(*Name);
  PlayRate = FMath::Clamp(Rate, 0.5f, 1.5f);
  Body->PlayAnimation(Seq, bLoop);
  if (auto* Single = Cast<UAnimSingleNodeInstance>(Body->GetAnimInstance())) {
    Single->SetPlayRate(PlayRate);
    Single->SetPosition(0.f, false);
  }
  for (const TObjectPtr<ASkeletalMeshActor>& ClonePtr : Clones) {
    ASkeletalMeshActor* Clone = ClonePtr.Get();
    if (!IsValid(Clone)) continue;
    auto* C = Clone->GetSkeletalMeshComponent();
    if (C) { C->PlayAnimation(Seq, bLoop);
      if (auto* S = Cast<UAnimSingleNodeInstance>(C->GetAnimInstance())) S->SetPlayRate(PlayRate); }
  }
  if (Name == TEXT("dialogue") && DialogueSound) {
    UGameplayStatics::PlaySound2D(this, DialogueSound);
    EmitEvent(TEXT("dialogue_audio_start"));
  }
  EmitEvent(TEXT("clip_start"));
}

void AMorphShowcasePawn::SetFaceControl(const FString& Name, float Value) {
  if (!Body) return;
  Body->SetMorphTarget(FName(*Name), FMath::Clamp(Value, 0.f, 1.f));
  EmitEvent(TEXT("face_control ") + Name);
}

void AMorphShowcasePawn::FacePreset(int32 Index) {
  static const TCHAR* Shapes[][4] = {
    {TEXT("smile"), TEXT("cheek_L"), TEXT("cheek_R"), nullptr},
    {TEXT("brow_down_L"), TEXT("brow_down_R"), TEXT("frown"), nullptr},
    {TEXT("brow_up_L"), TEXT("frown"), TEXT("blink_L"), nullptr},
    {TEXT("brow_up_L"), TEXT("brow_up_R"), TEXT("jaw_open"), nullptr},
    {TEXT("squint_L"), TEXT("squint_R"), TEXT("frown"), nullptr},
    {TEXT("squint_L"), TEXT("squint_R"), TEXT("brow_down_L"), nullptr}
  };
  Body->ClearMorphTargets();
  const int32 I = FMath::Clamp(Index, 0, 5);
  for (int32 j = 0; Shapes[I][j]; ++j) Body->SetMorphTarget(FName(Shapes[I][j]), 1.f);
  EmitEvent(FString::Printf(TEXT("face_preset_%d"), I));
}

void AMorphShowcasePawn::BeginPlay() {
  Super::BeginPlay();
  if (USkeletalMesh* Mesh = LoadObject<USkeletalMesh>(nullptr,
        TEXT("/Game/MorphRig/Meshes/Operative.Operative"))) {
    Body->SetSkeletalMeshAsset(Mesh);
  } else {
    UE_LOG(LogTemp, Error, TEXT("MORPH_NO_MESH - run tools/ue_import.py first"));
  }
  static const TCHAR* Names[] = {
    TEXT("idle_relaxed"), TEXT("idle_combat"), TEXT("idle_wounded"),
    TEXT("walk_f"), TEXT("walk_fl"), TEXT("walk_l"), TEXT("walk_bl"),
    TEXT("walk_b"), TEXT("walk_br"), TEXT("walk_r"), TEXT("walk_fr"),
    TEXT("run_f"), TEXT("run_fl"), TEXT("run_l"), TEXT("run_bl"), TEXT("run_b"),
    TEXT("run_br"), TEXT("run_r"), TEXT("run_fr"), TEXT("sprint_f"),
    TEXT("start_f"), TEXT("stop_f"), TEXT("turn_l90"), TEXT("turn_r90"),
    TEXT("pivot_l180"), TEXT("pivot_r180"), TEXT("jump_start"), TEXT("jump_air"),
    TEXT("jump_land"), TEXT("fall"), TEXT("land_heavy"), TEXT("dash_f"),
    TEXT("dash_b"), TEXT("dash_l"), TEXT("dash_r"), TEXT("blink_out"),
    TEXT("blink_in"), TEXT("melee_1"), TEXT("melee_2"), TEXT("melee_3"),
    TEXT("ranged_fire"), TEXT("ranged_burst"), TEXT("reload"),
    TEXT("cast_directional"), TEXT("cast_ground"), TEXT("cast_self"),
    TEXT("channel_start"), TEXT("channel_loop"), TEXT("channel_end"),
    TEXT("channel_interrupt"), TEXT("charge_start"), TEXT("charge_hold"),
    TEXT("charge_release"), TEXT("charge_cancel"), TEXT("deploy"),
    TEXT("uplink_start"), TEXT("uplink_loop"), TEXT("uplink_end"),
    TEXT("uplink_cancel"), TEXT("hit_f"), TEXT("hit_b"), TEXT("hit_l"),
    TEXT("hit_r"), TEXT("stun_start"), TEXT("stun_loop"), TEXT("stun_end"),
    TEXT("knockback"), TEXT("knockup_start"), TEXT("knockup_air"),
    TEXT("knockdown_front"), TEXT("knockdown_back"), TEXT("prone_front"),
    TEXT("prone_back"), TEXT("getup_front"), TEXT("getup_back"),
    TEXT("sleep_start"), TEXT("sleep_loop"), TEXT("sleep_end"),
    TEXT("death_front"), TEXT("death_back"), TEXT("dead_front"),
    TEXT("dead_back"), TEXT("respawn"), TEXT("greet"), TEXT("victory"),
    TEXT("defeat"), TEXT("dialogue"), TEXT("aim_down_left"),
    TEXT("aim_down_center"), TEXT("aim_down_right"), TEXT("aim_level_left"),
    TEXT("aim_level_center"), TEXT("aim_level_right"), TEXT("aim_up_left"),
    TEXT("aim_up_center"), TEXT("aim_up_right")
  };
  for (const TCHAR* N : Names) {
    const FString Name(N);
    BrowserNames.Add(Name);
    Anims.Add(Name, FindAnim(Name));
  }
  DemoSteps = { TEXT("idle_combat"), TEXT("walk_f"), TEXT("run_f"),
    TEXT("melee_1"), TEXT("ranged_burst"), TEXT("reload"),
    TEXT("cast_directional"), TEXT("channel_start"), TEXT("channel_loop"),
    TEXT("channel_interrupt"), TEXT("charge_start"), TEXT("charge_release"),
    TEXT("deploy"), TEXT("uplink_start"), TEXT("uplink_end"),
    TEXT("hit_f"), TEXT("stun_start"), TEXT("stun_end"),
    TEXT("knockdown_front"), TEXT("getup_front"), TEXT("death_front"),
    TEXT("respawn"), TEXT("greet"), TEXT("victory"), TEXT("dialogue") };
  DialogueSound = LoadObject<USoundWave>(nullptr,
      TEXT("/Game/MorphRig/Audio/dialogue.dialogue"));
  PlayClip(TEXT("idle_relaxed"), true);
  SetView(0);
  UE_LOG(LogTemp, Display, TEXT("MORPH_BEGINPLAY clips=%d mesh=%s"),
      Anims.Num(), Body->GetSkeletalMeshAsset() ? *Body->GetSkeletalMeshAsset()->GetName() : TEXT("none"));
}

void AMorphShowcasePawn::Tick(float Dt) {
  Super::Tick(Dt);
  StateClock += Dt;
  UpdateCamera(Dt);
  UpdateDemo(Dt);
  UpdateFps(Dt);
  if (GEngine && (FpsFrames % 6 == 0)) {
    const FString Hud = FString::Printf(
      TEXT("MORPHRIG OPERATIVE | state=%s clip=%s t=%.2f rate=%.2f\n")
      TEXT("view=%d LOD=%d team=%d instances=%d event=%s fps=%.0f\n")
      TEXT("WASD move | Shift run | Space jump | Q/E turn | 1-3 melee | F fire | R reload\n")
      TEXT("C cast | V channel | B charge | G deploy | H hit | K death | P speech\n")
      TEXT("F1..F5 views | L LOD | T team | I instances | Tab browser | Enter demo"),
      *UEnum::GetValueAsString(State), *CurrentClip.ToString(),
      [] (const UAnimInstance* AI) -> float {
    const auto* S = Cast<UAnimSingleNodeInstance>(AI);
    return S ? S->GetCurrentTime() : 0.f;
  }(Body->GetAnimInstance()),
      PlayRate, ViewMode, LODLevel, TeamIndex, ExtraInstances + 1, *LastEvent,
      FpsAccum > 0 ? FpsFrames / FpsAccum : 0.f);
    GEngine->AddOnScreenDebugMessage(1, 0.35f, FColor::Cyan, Hud);
  }
}

void AMorphShowcasePawn::UpdateCamera(float Dt) {
  FVector Loc; FRotator Rot;
  switch (ViewMode) {
    case 1: Loc = FVector(-330, 0, 145); Rot = FRotator(-6, 0, 0); break;
    case 2: Loc = FVector(-10, 340, 145); Rot = FRotator(-4, 180, 0); break;
    case 3: Loc = FVector(0, 0, 560); Rot = FRotator(-88, 0, 0); break;
    case 4: Loc = FVector(-62, -12, 172); Rot = FRotator(-4, 0, 0); break;
    default: Loc = FVector(-330, 0, 145); Rot = FRotator(-6, 0, 0); break;
  }
  ViewCamera->SetRelativeLocation(Loc);
  ViewCamera->SetRelativeRotation(Rot);
}

void AMorphShowcasePawn::UpdateFps(float Dt) {
  FpsClock += Dt; FpsAccum += Dt; ++FpsFrames;
  if (FpsClock >= 8.f) {
    const float Fps = FpsFrames / FpsAccum;
    UE_LOG(LogTemp, Display, TEXT("MORPH_FPS fps=%.1f frames=%d window=%.2fms "
        "cpu=%s ram=%dMiB rhi=vulkan_sm6 instances=%d view=%d lod=%d"),
        Fps, FpsFrames, 1000.f * FpsAccum / FpsFrames,
        *FPlatformMisc::GetCPUBrand(),
        int32(FPlatformMemory::GetStats().TotalPhysical / 1048576),
        ExtraInstances + 1, ViewMode, LODLevel);
    const FString Csv = FString::Printf(TEXT("%.4f,%.2f,%.3f,%d,%d\n"),
        FpsClock, Fps, 1000.f * FpsAccum / FpsFrames, ExtraInstances + 1, LODLevel);
    FFileHelper::SaveStringToFile(Csv,
      *FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("morph_frametimes.csv")),
      FFileHelper::EEncodingOptions::AutoDetect, &IFileManager::Get(), EFileWrite::FILEWRITE_Append);
    FpsClock = 0.f; FpsAccum = 0.f; FpsFrames = 0;
  }
}

void AMorphShowcasePawn::UpdateDemo(float Dt) {
  if (!bDemo) return;
  DemoClock += Dt;
  if (DemoClock < 2.0f) return;
  DemoClock = 0.f;
  if (DemoIndex >= DemoSteps.Num()) {
    bDemo = false;
    UE_LOG(LogTemp, Display, TEXT("MORPH_DEMO_DONE steps=%d trace_lines=%d"),
        DemoSteps.Num(), TraceLines.Num());
    FString All;
    for (const FString& L : TraceLines) All += L + TEXT("\n");
    FFileHelper::SaveStringToFile(All,
      *FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("morph_demo_trace.txt")));
    return;
  }
  const FString Step = DemoSteps[DemoIndex++];
  const bool bLoop = Step.StartsWith(TEXT("channel_loop"));
  PlayClip(Step, bLoop);
}

void AMorphShowcasePawn::SetView(int32 Mode) { ViewMode = FMath::Clamp(Mode, 0, 4); }
void AMorphShowcasePawn::SetLOD(int32 Lod) {
  LODLevel = FMath::Clamp(Lod, 0, 2);
  const TCHAR* Paths[] = {
    TEXT("/Game/MorphRig/Meshes/Operative.Operative"),
    TEXT("/Game/MorphRig/Meshes/Operative_LOD1.Operative_LOD1"),
    TEXT("/Game/MorphRig/Meshes/Operative_LOD2.Operative_LOD2") };
  if (USkeletalMesh* M = LoadObject<USkeletalMesh>(nullptr, Paths[LODLevel]))
    Body->SetSkeletalMeshAsset(M);
}

void AMorphShowcasePawn::SetTeam(int32 Team) {
  TeamIndex = Team % 2;
  UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr, TeamIndex == 1
    ? TEXT("/Game/MorphRig/Materials/M_Accent_TeamB.M_Accent_TeamB")
    : TEXT("/Game/MorphRig/Materials/M_Accent.M_Accent"));
  if (Mat) { Body->SetMaterial(3, Mat); EmitEvent(TEXT("team_switched")); }
}

void AMorphShowcasePawn::SetInstances(int32 Count) {
  ExtraInstances = FMath::Clamp(Count - 1, 0, 9);
  while (Clones.Num() > ExtraInstances) {
    ASkeletalMeshActor* A = Clones.Pop().Get();
    if (IsValid(A)) A->Destroy();
  }
  while (Clones.Num() < ExtraInstances) {
    FActorSpawnParameters P; P.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
    auto* A = GetWorld()->SpawnActor<ASkeletalMeshActor>(ASkeletalMeshActor::StaticClass(),
        FVector(-260 + Clones.Num() * 60, 180, 90), FRotator(0, 180, 0), P);
    if (A) {
      if (Body->GetSkeletalMeshAsset()) A->GetSkeletalMeshComponent()->SetSkeletalMeshAsset(Body->GetSkeletalMeshAsset());
      A->GetSkeletalMeshComponent()->PlayAnimation(FindAnim(CurrentClip.ToString()), true);
      Clones.Add(A);
    } else break;
  }
  EmitEvent(TEXT("instances_changed"));
}

void AMorphShowcasePawn::ResetCharacter() {
  bChannelActive = false; bCharging = false; bDemo = false;
  SetInstances(1); SetLOD(0); SetTeam(0); SetView(0);
  Body->ClearMorphTargets();
  PlayClip(TEXT("idle_combat"), true);
  EmitEvent(TEXT("reset"));
}

void AMorphShowcasePawn::StopChannel() {
  if (bChannelActive) { bChannelActive = false; PlayClip(TEXT("channel_interrupt")); }
  else if (bCharging) { bCharging = false; PlayClip(TEXT("charge_cancel")); }
  else PlayClip(TEXT("idle_combat"), true);
}

void AMorphShowcasePawn::BrowserNext() {
  if (BrowserNames.Num() == 0) return;
  BrowserIndex = (BrowserIndex + 1) % BrowserNames.Num();
  PlayClip(BrowserNames[BrowserIndex], false);
}

void AMorphShowcasePawn::RunDemo() {
  bDemo = true; DemoIndex = 0; DemoClock = 2.f; TraceLines.Empty();
  UE_LOG(LogTemp, Display, TEXT("MORPH_DEMO_START steps=%d"), DemoSteps.Num());
}

void AMorphShowcasePawn::InputMove(float Axis) { MoveAxis = Axis; }
void AMorphShowcasePawn::InputStrafe(float Axis) { StrafeAxis = Axis; }

void AMorphShowcasePawn::InputClipByKey(FKey Key) {
  static const TMap<FKey, FString> Map = {
    {EKeys::SpaceBar, TEXT("jump_start")}, {EKeys::Q, TEXT("turn_l90")},
    {EKeys::E, TEXT("turn_r90")}, {EKeys::One, TEXT("melee_1")},
    {EKeys::Two, TEXT("melee_2")}, {EKeys::Three, TEXT("melee_3")},
    {EKeys::F, TEXT("ranged_fire")}, {EKeys::R, TEXT("reload")},
    {EKeys::C, TEXT("cast_directional")}, {EKeys::G, TEXT("deploy")},
    {EKeys::H, TEXT("hit_f")}, {EKeys::P, TEXT("dialogue")},
    {EKeys::K, TEXT("death_front")}, {EKeys::B, TEXT("charge_start")} };
  if (const FString* Clip = Map.Find(Key)) PlayClipSimple(*Clip);
}

void AMorphShowcasePawn::SetupPlayerInputComponent(UInputComponent* IC) {
  Super::SetupPlayerInputComponent(IC);
  auto Bind = [IC, this](const FKey Key, auto Func) {
    IC->BindKey(Key, IE_Pressed, this, Func);
  };

  Bind(EKeys::W, &AMorphShowcasePawn::InputForward);
  Bind(EKeys::S, &AMorphShowcasePawn::InputBack);
  Bind(EKeys::A, &AMorphShowcasePawn::InputLeft);
  Bind(EKeys::D, &AMorphShowcasePawn::InputRight);
  Bind(EKeys::SpaceBar, &AMorphShowcasePawn::InputClipByKey); // jump_start
  Bind(EKeys::Q, &AMorphShowcasePawn::InputClipByKey); // turn_l90
  Bind(EKeys::E, &AMorphShowcasePawn::InputClipByKey); // turn_r90
  Bind(EKeys::One, &AMorphShowcasePawn::InputClipByKey); // melee_1
  Bind(EKeys::Two, &AMorphShowcasePawn::InputClipByKey); // melee_2
  Bind(EKeys::Three, &AMorphShowcasePawn::InputClipByKey); // melee_3
  Bind(EKeys::F, &AMorphShowcasePawn::InputClipByKey); // ranged_fire
  Bind(EKeys::R, &AMorphShowcasePawn::InputClipByKey); // reload
  Bind(EKeys::C, &AMorphShowcasePawn::InputClipByKey); // cast_directional
  Bind(EKeys::G, &AMorphShowcasePawn::InputClipByKey); // deploy
  Bind(EKeys::H, &AMorphShowcasePawn::InputClipByKey); // hit_f
  Bind(EKeys::P, &AMorphShowcasePawn::InputClipByKey); // dialogue
  Bind(EKeys::K, &AMorphShowcasePawn::InputClipByKey); // death_front
  Bind(EKeys::B, &AMorphShowcasePawn::InputClipByKey); // charge_start
  Bind(EKeys::V, &AMorphShowcasePawn::StopChannel);
  Bind(EKeys::L, &AMorphShowcasePawn::InputLOD);
  Bind(EKeys::T, &AMorphShowcasePawn::InputTeam);
  Bind(EKeys::I, &AMorphShowcasePawn::InputInstances);
  Bind(EKeys::F1, &AMorphShowcasePawn::InputView0);
  Bind(EKeys::F2, &AMorphShowcasePawn::InputView1);
  Bind(EKeys::F3, &AMorphShowcasePawn::InputView2);
  Bind(EKeys::F4, &AMorphShowcasePawn::InputView3);
  Bind(EKeys::F5, &AMorphShowcasePawn::InputView4);
  Bind(EKeys::Tab, &AMorphShowcasePawn::BrowserNext);
  Bind(EKeys::Enter, &AMorphShowcasePawn::RunDemo);
  Bind(EKeys::Escape, &AMorphShowcasePawn::ResetCharacter);
}
