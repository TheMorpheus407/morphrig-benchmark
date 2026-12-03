#include "MorphRig.h"
#include "MorphShowcasePawn.h"
#include "EngineUtils.h"
#include "HAL/IConsoleManager.h"
#include "Engine/World.h"

static AMorphShowcasePawn* FindShowcasePawn() {
  if (GEngine) {
    for (const FWorldContext& Ctx : GEngine->GetWorldContexts()) {
      UWorld* W = Ctx.World();
      if (!W) continue;
      for (TActorIterator<AMorphShowcasePawn> It(W); It; ++It) { if (*It) return *It; }
    }
  }
  return nullptr;
}

#define MORPH_CMD(Cmd, Help, Body) \
  IConsoleManager::Get().RegisterConsoleCommand(TEXT(Cmd), TEXT(Help), \
    FConsoleCommandWithArgsDelegate::CreateLambda([](const TArray<FString>& Args) { \
      AMorphShowcasePawn* P = FindShowcasePawn(); \
      if (!P) { UE_LOG(LogTemp, Warning, TEXT("MORPH_NO_PAWN")); return; } \
      Body \
    }), ECVF_Default)

void FMorphRigModule::StartupModule() {
  MORPH_CMD("morph.clip", "Play any named clip: morph.clip walk_f",
    { if (Args.Num()) P->PlayClip(Args[0]); });
  MORPH_CMD("morph.view", "Camera 0=third 1=front 2=side 3=top 4=face",
    { if (Args.Num()) P->SetView(FCString::Atoi(*Args[0])); });
  MORPH_CMD("morph.lod", "Set LOD 0..2",
    { if (Args.Num()) P->SetLOD(FCString::Atoi(*Args[0])); });
  MORPH_CMD("morph.team", "Switch accent 0/1",
    { if (Args.Num()) P->SetTeam(FCString::Atoi(*Args[0])); });
  MORPH_CMD("morph.instances", "Set simultaneous operative count 1..10",
    { if (Args.Num()) P->SetInstances(FCString::Atoi(*Args[0])); });
  MORPH_CMD("morph.rate", "Action rate 0.5..1.5",
    { if (Args.Num()) { const float R = FMath::Clamp(FCString::Atof(*Args[0]), 0.5f, 1.5f);
        P->PlayClip(P->CurrentClip.ToString(), false, R); } });
  MORPH_CMD("morph.demo", "Run deterministic combined-state demonstration",
    { P->RunDemo(); });
  MORPH_CMD("morph.browser", "Next clip in the searchable 96-entry browser",
    { P->BrowserNext(); });
  MORPH_CMD("morph.reset", "Reset character, lod, team, instances and pose",
    { P->ResetCharacter(); });
  MORPH_CMD("morph.channelstop", "Interrupt channel or cancel charge at current time",
    { P->StopChannel(); });
  MORPH_CMD("morph.face", "Set one facial/viseme control 0..1: morph.face blink_L 1",
    { if (Args.Num() == 2) P->SetFaceControl(Args[0], FCString::Atof(*Args[1])); });
  MORPH_CMD("morph.facepreset", "Expression preset 0=joy 1=anger 2=sad 3=surprise 4=pain 5=focus",
    { if (Args.Num()) P->FacePreset(FCString::Atoi(*Args[0])); });
  MORPH_CMD("morph.list", "Print all 96 required clip names",
    { UE_LOG(LogTemp, Display, TEXT("MORPH_CLIPS "
      "idle_relaxed idle_combat idle_wounded walk_f walk_fl walk_l walk_bl walk_b walk_br walk_r walk_fr "
      "run_f run_fl run_l run_bl run_b run_br run_r run_fr sprint_f start_f stop_f turn_l90 turn_r90 "
      "pivot_l180 pivot_r180 jump_start jump_air jump_land fall land_heavy dash_f dash_b dash_l dash_r "
      "blink_out blink_in melee_1 melee_2 melee_3 ranged_fire ranged_burst reload cast_directional "
      "cast_ground cast_self channel_start channel_loop channel_end channel_interrupt charge_start "
      "charge_hold charge_release charge_cancel deploy uplink_start uplink_loop uplink_end uplink_cancel "
      "hit_f hit_b hit_l hit_r stun_start stun_loop stun_end knockback knockup_start knockup_air "
      "knockdown_front knockdown_back prone_front prone_back getup_front getup_back sleep_start "
      "sleep_loop sleep_end death_front death_back dead_front dead_back respawn greet victory defeat "
      "dialogue aim_down_left aim_down_center aim_down_right aim_level_left aim_level_center "
      "aim_level_right aim_up_left aim_up_center aim_up_right")); });
}

void FMorphRigModule::ShutdownModule() {}

IMPLEMENT_PRIMARY_GAME_MODULE(FMorphRigModule, MorphRig, "MorphRig")
