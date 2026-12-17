#include "Lab.h"
#include "Animation/AnimSequence.h"
#include "Animation/MorphTarget.h"
#include "Components/AudioComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Camera/CameraTypes.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/CommandLine.h"
#include "HAL/FileManager.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Sound/SoundWave.h"
#include "DrawDebugHelpers.h"
#include "UnrealClient.h"
#include "Engine/Engine.h"

namespace {
TSharedPtr<FJsonObject> DataFile(const FString& Name) {
    FString S; TSharedPtr<FJsonObject> Data;
    FFileHelper::LoadFileToString(S,*(FPaths::ProjectContentDir()/"MotionData"/Name));
    if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(S),Data)) UE_LOG(LogTemp,Error,TEXT("Invalid motion data: %s"),*Name);
    return Data;
}
bool Starts(const FString& Value, std::initializer_list<const TCHAR*> Prefixes) {
    for(auto Prefix:Prefixes) if(Value.StartsWith(Prefix)) return true;
    return false;
}
}
ALabOperative::ALabOperative() {
    PrimaryActorTick.bCanEverTick=true;
    GetCapsuleComponent()->InitCapsuleSize(28,90);
    GetMesh()->SetRelativeLocation(FVector(0,0,-90));
    GetMesh()->SetRelativeRotation(FRotator(0,-90,0));
    GetMesh()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
    GetMesh()->VisibilityBasedAnimTickOption=EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
    GetMesh()->SetAnimationMode(EAnimationMode::AnimationBlueprint);
    GetCharacterMovement()->bOrientRotationToMovement=false;
    GetCharacterMovement()->MaxWalkSpeed=150;
    GetCharacterMovement()->MaxStepHeight=21;
    GetCharacterMovement()->SetWalkableFloorAngle(36);
    GetCharacterMovement()->JumpZVelocity=415;
    GetCharacterMovement()->BrakingDecelerationWalking=1800;
    bUseControllerRotationYaw=false;
    Voice=CreateDefaultSubobject<UAudioComponent>("Spoken performance");
    Voice->SetupAttachment(GetRootComponent());
    Voice->bAutoActivate=false;
    Voice->bAllowSpatialization=false;
}
void ALabOperative::LoadInventory() {
    auto* Mesh=LoadObject<USkeletalMesh>(nullptr,TEXT("/Game/Operative/Operative.Operative"));
    if (!Mesh) { UE_LOG(LogTemp,Error,TEXT("MORPH: Operative mesh missing")); return; }
    GetMesh()->SetSkeletalMesh(Mesh);
    GetMesh()->SetAnimInstanceClass(UMorphMotion::StaticClass());
    for(auto Morph:Mesh->GetMorphTargets()) if (Morph) Morphs.Add(Morph->GetName());
    Morphs.Sort();
    FaceEntries={TEXT("Neutral"),TEXT("Confidence"),TEXT("Anger"),TEXT("Concern"),TEXT("Surprise"),TEXT("Pain"),TEXT("Focus")};
    FaceEntries.Append(Morphs);
    for(auto Side:{TEXT("_L"),TEXT("_R")})
        for(auto Dir:{TEXT("EyeLeft"),TEXT("EyeRight"),TEXT("EyeUp"),TEXT("EyeDown")})
            FaceEntries.Add(FString(Dir)+Side);
    auto Table=DataFile("manifest.json");
    if (!Table) return;
    for(auto V:Table->GetArrayField(TEXT("clips"))) {
        auto Obj=V->AsObject(); FString Id=Obj->GetStringField(TEXT("id"));
        FClip Item; Item.Loop=Obj->GetBoolField(TEXT("loop"));
        Item.Pose=Obj->GetStringField(TEXT("form"))=="pose";
        Item.Root=Obj->GetStringField(TEXT("root_motion_policy"))=="root_motion";
        Item.Anim=LoadObject<UAnimSequence>(nullptr,*(FString("/Game/Operative/Animations/")+Id+"."+Id));
        if(!Item.Anim) { UE_LOG(LogTemp,Error,TEXT("MORPH: Missing animation %s"),*Id); continue; }
        Item.Duration=FMath::Max(Item.Anim->GetPlayLength(),1.0/30.0);
        for(auto EV:Obj->GetArrayField(TEXT("events"))) {
            auto E=EV->AsObject(); Item.Marks.Add({E->GetStringField(TEXT("name")),E->GetNumberField(TEXT("time_seconds"))});
        }
        Item.Marks.StableSort([](const FMark& A,const FMark& B){return A.At<B.At;});
        Assets.Add(Item.Anim); Clips.Add(Id,MoveTemp(Item)); ClipList.Add(Id);
    }
    auto Face=DataFile("dialogue_face.json");
    if(Face) for(auto V:Face->GetArrayField(TEXT("frames"))) {
        TMap<FString,float> Frame;
        for(auto P:V->AsObject()->Values) Frame.Add(FString(P.Key.ToView()),P.Value->AsNumber());
        SpeechFrames.Add(MoveTemp(Frame));
    }
    Speech=LoadObject<USoundWave>(nullptr,TEXT("/Game/Operative/DialogueVoice.DialogueVoice"));
    if(Speech) Voice->SetSound(Speech);
    for(int i=0;i<GetMesh()->GetNumMaterials();++i) {
        if(GetMesh()->GetMaterialSlotNames().IsValidIndex(i) && GetMesh()->GetMaterialSlotNames()[i].ToString().Contains("Signal"))
            Signal=GetMesh()->CreateAndSetMaterialInstanceDynamic(i);
    }
}
void ALabOperative::BeginPlay() {
    Super::BeginPlay(); LoadInventory(); ApplyTeam(); PlayBase("idle_relaxed");
    if(!bReplica) {
        if(auto* PC=GetWorld()->GetFirstPlayerController()) {
            PC->bShowMouseCursor=true; PC->bEnableClickEvents=true;
            FInputModeGameAndUI Mode; Mode.SetHideCursorDuringCapture(false);
            PC->SetInputMode(Mode);
        }
        bGroundProbe=FParse::Param(FCommandLine::Get(),TEXT("MorphGroundTest"));
        if(bGroundProbe){SetActorLocation(FVector(-65,-450,92));Facing=180;}
        bCapture=FParse::Param(FCommandLine::Get(),TEXT("MorphCapture"));
        bBenchmark=FParse::Param(FCommandLine::Get(),TEXT("MorphBenchmark"));
        bDemo=FParse::Param(FCommandLine::Get(),TEXT("MorphTrace"));
        if(FParse::Value(FCommandLine::Get(),TEXT("MorphFilm="),FilmDir) && !FilmDir.IsEmpty()) {
            FilmDir=FPaths::ConvertRelativePathToFull(FilmDir);
            IFileManager::Get().MakeDirectory(*FilmDir,true);
            FApp::SetFixedDeltaTime(1./30.);
            FApp::SetUseFixedTimeStep(true);
            FParse::Value(FCommandLine::Get(),TEXT("MorphFilmFrames="),FilmLength);
            FilmLength=FMath::Max(1,FilmLength);
            bDemo=true;
            UE_LOG(LogTemp,Display,TEXT("MORPH FILM %d frames at 30 Hz"),FilmLength);
        }
        UE_LOG(LogTemp,Display,TEXT("MORPH READY: %d clips, %d morphs, %d material slots"),Clips.Num(),Morphs.Num(),GetMesh()->GetNumMaterials());
    }
}
FTrack ALabOperative::NewTrack(const FString& Id) { FTrack T; T.Id=Id; return T; }
void ALabOperative::PlayBase(const FString& Id,bool PreservePhase) {
    if(!Clips.Contains(Id)) return;
    Previous=Base; Base=NewTrack(Id);
    if(PreservePhase && Clips.Contains(Previous.Id)) {
        Base.Time=Previous.Time/Clips[Previous.Id].Duration*Clips[Id].Duration;
        auto& E=Clips[Id].Marks;
        while(Base.Next<E.Num() && E[Base.Next].At<=Base.Time) Base.Next++;
    }
    BlendClock=Previous.Id.IsEmpty()?1:0;
    if(!bReplica) UE_LOG(LogTemp,Display,TEXT("MORPH STATE %s -> %s"),*Previous.Id,*Id);
}
FSample ALabOperative::Sample(const FTrack& T) const {
    if(auto* C=Clips.Find(T.Id)) return {C->Anim,T.Time};
    return {};
}
FString ALabOperative::DisplayClip() const { return !Upper.Id.IsEmpty()?Upper.Id:Base.Id; }
bool ALabOperative::Terminal() const { return bDead || Starts(Base.Id,{TEXT("death_"),TEXT("dead_")}); }
bool ALabOperative::Mobile() const {
    return !bLock && !Terminal() && Condition!="Root" && Condition!="Stasis" && !bGallery;
}
void ALabOperative::SetTeam() { Team=1-Team; ApplyTeam(); for(auto R:Replicas) { R->Team=Team; R->ApplyTeam(); } }
void ALabOperative::ApplyTeam() { if(Signal) Signal->SetVectorParameterValue("TeamAccent",Team?FLinearColor(.04,.76,.72,1):FLinearColor(1,.135,.024,1)); }
void ALabOperative::ResetLab() {
    Voice->Stop(); Voice->SetPitchMultiplier(1); bBeaconPlaced=false; GetCharacterMovement()->StopMovementImmediately();
    GetCharacterMovement()->SetMovementMode(MOVE_Walking);
    SetActorLocation(FVector(0,0,92),false);
    SetActorRotation(FRotator::ZeroRotator); TurnAmount=0;
    bLock=bDead=bAirborne=bDash=bGallery=bAiming=false;
    Family.Empty(); Phase.Empty(); Upper={}; Impact={}; UpperFadeId.Empty(); UpperWeight=UpperTail=HitTail=0; AimYaw=AimPitch=Facing=0;
    Condition="Normal"; bWounded=false; Rate=1;
    PlayBase("idle_relaxed"); SetFace("Neutral");
}
void ALabOperative::SetFace(const FString& Id) {
    if(Id=="Neutral") { FaceValues.Empty(); }
    else if(Morphs.Contains(Id)||Id.StartsWith("Eye")) { float Old=FaceValues.FindRef(Id); FaceValues.Add(Id,Old>.49?0:1); }
    else {
        FaceValues.Empty();
        auto Pair=[&](const FString& Key,float L,float R) {FaceValues.Add(Key+"_L",L);FaceValues.Add(Key+"_R",R);};
        if(Id=="Confidence") { Pair("Smile",.92,.68); Pair("Cheek",.55,.38); Pair("BrowUp",.25,.52); }
        if(Id=="Anger") {Pair("BrowDown",1,.83); Pair("Squint",.7,.53); Pair("Frown",.53,.6);}
        if(Id=="Concern") {Pair("BrowUp",.75,.55); Pair("Frown",.8,.64); FaceValues.Add("Pucker",.22);}
        if(Id=="Surprise") {Pair("BrowUp",1,1); FaceValues.Add("JawOpen",.8);FaceValues.Add("Funnel",.7);}
        if(Id=="Pain") {Pair("Squint",1,.71); Pair("BrowDown",.81,.63);Pair("Frown",.45,.84);FaceValues.Add("JawOpen",.29);}
        if(Id=="Focus") {Pair("Squint",.62,.45);Pair("BrowDown",.53,.37);FaceValues.Add("LipSeal",.8);}
    }
    FaceLabel=Id;
}
void ALabOperative::Command(const FString& Id,bool Preview) {
    if(!Clips.Contains(Id)) return;
    if(Preview) {
        bBeaconPlaced=false;Voice->Stop(); bGallery=true; bLock=true; bDead=false; bDash=false; Family.Empty(); Phase.Empty();
        Upper={}; Impact={}; UpperWeight=0; bAiming=false; PlayBase(Id); Condition="Clip viewer";
        if(Id=="dialogue"){CameraMode=3;if(Speech) Voice->Play();}
        return;
    }
    if(bGallery) {bGallery=false; bLock=false; Condition="Normal"; PlayBase("idle_combat");}
    bool Death=Id.StartsWith("death_"), Disable=Starts(Id,{TEXT("knockdown_"),TEXT("knockup_start"),TEXT("stun_start"),TEXT("sleep_start")});
    if(Terminal() && Id!="respawn") return;
    if(Condition=="Stasis" && !Death) return;
    if((Condition=="Silence" && Starts(Id,{TEXT("cast"),TEXT("channel"),TEXT("charge"),TEXT("uplink")})) ||
        (Condition=="Disarm" && Starts(Id,{TEXT("melee"),TEXT("ranged")}))) return;
    auto DisablePriority=[](const FString& Name) {
        if(Starts(Name,{TEXT("prone_"),TEXT("getup_"),TEXT("knockdown_")})) return 4;
        if(Name.StartsWith("knockup_")) return 3;
        if(Name.StartsWith("sleep_")) return 2;
        if(Name.StartsWith("stun_")) return 1;
        return 0;
    };
    const int CurrentDisable=DisablePriority(Base.Id);
    if(Disable && DisablePriority(Id)<=CurrentDisable) return;
    if(Base.Id=="respawn" && !Death) return;
    if(Id.StartsWith("hit_")) { if(!CurrentDisable) Impact=NewTrack(Id); return; }
    if(Id=="respawn" || Death || Disable) {
        Voice->Stop(); Upper={}; Impact={}; UpperWeight=UpperTail=HitTail=0; UpperFadeId.Empty();
        bAirborne=bDash=bAiming=false; TurnAmount=0;
        Family.Empty(); Phase.Empty(); bLock=true; bDead=Death; Condition="Normal";
        GetCharacterMovement()->StopMovementImmediately();
        PlayBase(Id);
        if(Id=="respawn") {SetFace("Neutral");bBeaconPlaced=false;}
        return;
    }
    if(!Family.IsEmpty() && Phase=="Exit") return;
    if(!Family.IsEmpty() && Id.StartsWith(Family+"_") && !Starts(Id,{*(Family+"_start"),*(Family+"_loop"),*(Family+"_hold")})) {
        Phase="Exit"; PlayBase(Id); return;
    }
    if(Phase=="Disable") {
        const bool Match=(Base.Id=="prone_front"&&Id=="getup_front")||(Base.Id=="prone_back"&&Id=="getup_back")
            ||(Base.Id=="stun_loop"&&Id=="stun_end")||(Base.Id=="sleep_loop"&&Id=="sleep_end");
        if(Match){Phase="Exit";PlayBase(Id);}
        return;
    }
    if(bLock) return;
    if(Id.StartsWith("ranged_")||Id=="cast_directional") {Upper=NewTrack(Id);UpperFadeId.Empty();return;}
    if(Id=="deploy") bBeaconPlaced=false;
    if(Id=="jump_start" && !GetCharacterMovement()->IsMovingOnGround()) return;
    Voice->Stop();
    bLock=true; Upper={}; UpperWeight=0;
    if(Id.EndsWith("_start") && Starts(Id,{TEXT("channel_"),TEXT("charge_"),TEXT("uplink_")})) {
        Id.Split("_",&Family,nullptr); Phase="Enter";
    }
    if(Id.StartsWith("dash_")) { bDash=true;GetCharacterMovement()->StopMovementImmediately(); }
    if(Starts(Id,{TEXT("turn_"),TEXT("pivot_")})) TurnAmount=(Id.Contains("_l")?-1:1)*(Id.StartsWith("turn_")?90:180);
    if(Id=="dialogue") {CameraMode=3; if(Speech) Voice->Play();}
    PlayBase(Id);
}
void ALabOperative::Complete(const FString& Id) {
    if(bGallery) return;
    if(Id.StartsWith("death_")) {PlayBase(Id=="death_front"?"dead_front":"dead_back");return;}
    if(Id.StartsWith("knockdown_")) {Phase="Disable";PlayBase(Id=="knockdown_front"?"prone_front":"prone_back");return;}
    if(Id=="knockup_start"){Phase="Disable";LaunchCharacter(FVector(0,0,410),false,true);PlayBase("knockup_air");return;}
    if(Id=="stun_start"||Id=="sleep_start"){Phase="Disable"; PlayBase(Id=="stun_start"?"stun_loop":"sleep_loop");return;}
    if(Id=="blink_out"){PlayBase("blink_in");return;}
    if(Id=="jump_start"){if(!bAirborne)Jump();bAirborne=true;PlayBase("jump_air");bLock=false;return;}
    if(!Family.IsEmpty() && Phase=="Enter"){Phase="Hold";PlayBase(Family+(Family=="charge"?"_hold":"_loop"));return;}
    bool DidTurn=TurnAmount!=0;
    if(DidTurn){Facing=FMath::UnwindDegrees(Facing+TurnAmount);SetActorRotation(FRotator(0,Facing,0));TurnAmount=0;}
    Family.Empty(); Phase.Empty(); bLock=false; bDash=false;
    PlayBase(bWounded?"idle_wounded":"idle_combat");
    if(DidTurn)BlendClock=1;
}
void ALabOperative::Event(const FString& Id,const FMark& M) {
    LastEvent=FString::Printf(TEXT("%s   %.2f s"),*M.Name,M.At);
    if(!bReplica) UE_LOG(LogTemp,Display,TEXT("MORPH EVENT %s %s %.4f"),*Id,*M.Name,M.At);
    if(bReplica) return;
    if(M.Name=="takeoff" && Id=="jump_start" && !bGallery && !bAirborne) {
        Jump(); bAirborne=true;
    }
    if(bGroundProbe && (M.Name=="foot_L"||M.Name=="foot_R")) {
        const FName Toe=M.Name=="foot_L"?FName("toe_L"):FName("toe_R");
        const FVector At=GetMesh()->GetSocketLocation(Toe);
        FHitResult Floor; FCollisionQueryParams Params(SCENE_QUERY_STAT(MorphContactProbe),false,this);
        if(GetWorld()->LineTraceSingleByChannel(Floor,At+FVector(0,0,36),At-FVector(0,0,60),ECC_Visibility,Params))
            UE_LOG(LogTemp,Display,TEXT("MORPH CONTACT route=%d %s actor_x=%.2f toe_z=%.2f floor_z=%.2f normal_z=%.3f"),GroundRoute,*M.Name,GetActorLocation().X,At.Z,Floor.ImpactPoint.Z,Floor.ImpactNormal.Z);
    }
    if(M.Name=="deploy_release" && !bGallery) {
        PlacedBeacon=GetMesh()->GetSocketTransform("beacon",RTS_World);
        bBeaconPlaced=true;
    }
    if(M.Name=="teleport" && !bGallery) {
        const FVector Origin=GetActorLocation()-FVector(0,0,87);
        FHitResult Hit; AddActorWorldOffset(GetActorForwardVector()*200,true,&Hit);
        for(const FVector& At:{Origin,GetActorLocation()-FVector(0,0,87)})
            DrawDebugCircle(GetWorld(),At,25,24,Team?FColor(64,224,210):FColor(255,138,62),false,.18,0,1.4,FVector::ForwardVector,FVector::RightVector,false);
    }
    if(M.Name=="muzzle_fire" || M.Name=="cast_release") {
        auto Origin=GetMesh()->GetSocketLocation("emitter_muzzle");
        if(!GetMesh()->DoesSocketExist("emitter_muzzle")) Origin=GetMesh()->GetSocketLocation("hand_R");
        FVector Direction=(Origin-GetMesh()->GetSocketLocation("forearm_R")).GetSafeNormal();
        DrawDebugLine(GetWorld(),Origin,Origin+Direction*230,FColor(255,164,73),false,.08,0,1.8);
    }
}
void ALabOperative::Advance(FTrack& T,float Dt,bool Full) {
    auto* C=Clips.Find(T.Id);
    if(!C || C->Pose) return;
    float Step=Dt*Rate;
    if(Full && !bGallery && Starts(T.Id,{TEXT("walk_"),TEXT("run_"),TEXT("sprint_")})) {
        float Nom=T.Id.StartsWith("walk_")?150:T.Id.StartsWith("run_")?400:650;
        Step=Dt*FMath::Clamp(Speed/Nom,.2,1.55);
    }
    double New=T.Time+Step;
    while(true) {
        while(T.Next<C->Marks.Num() && C->Marks[T.Next].At<=FMath::Min(New,C->Duration)+1e-5) Event(T.Id,C->Marks[T.Next++]);
        if(Full && bDash && !bGallery && C->Root) {
            FTransform Delta=C->Anim->ExtractRootMotionFromRange(T.Time,FMath::Min(New,C->Duration),FAnimExtractContext());
            FVector Shift=GetMesh()->GetComponentQuat().RotateVector(Delta.GetTranslation()); Shift.Z=0;
            AddActorWorldOffset(Shift,true);
        }
        if(New<C->Duration) {T.Time=New;break;}
        if(C->Loop){New-=C->Duration;T.Next=0;T.Time=0;continue;}
        T.Time=C->Duration;
        if(Full){Complete(T.Id);}
        else if(&T==&Upper){UpperFadeId=T.Id; UpperTail=.12; T={};}
        else T={};
        break;
    }
}
FString ALabOperative::Locomotion(const FVector& Velocity) const {
    float Angle=FMath::RadiansToDegrees(FMath::Atan2(Velocity.Y,Velocity.X));
    int Dir=(FMath::RoundToInt(Angle/45)+8)%8;
    static const TCHAR* D[]={TEXT("f"),TEXT("fr"),TEXT("r"),TEXT("br"),TEXT("b"),TEXT("bl"),TEXT("l"),TEXT("fl")};
    if(Speed>450 && Dir==0) return "sprint_f";
    return FString(Speed>205?"run_":"walk_")+D[Dir];
}
void ALabOperative::Move(float Dt) {
    auto* PC=Cast<APlayerController>(Controller);
    if(!PC) return;
    FVector Input=FVector::ZeroVector;
    auto Held=[&](FKey K){return !bSearch && PC->IsInputKeyDown(K);};
    if(bGroundProbe) Input=FVector(-1,0,0);
    else if(bDemo) Input=DemoMove;
    else Input=FVector(Held(EKeys::W)-Held(EKeys::S),Held(EKeys::D)-Held(EKeys::A),0);
    double Turn=Held(EKeys::E)-Held(EKeys::Q);
    Facing=FMath::UnwindDegrees(Facing+Turn*Dt*105);
    if(Condition=="Fear") Input=-GetActorForwardVector();
    if(Condition=="Charm") Input=(FVector(-480,135,0)-GetActorLocation()).GetSafeNormal2D();
    if(Condition=="Taunt") Facing=(FVector(-480,135,0)-GetActorLocation()).Rotation().Yaw;
    if(!bLock&&!bSearch) SetActorRotation(FRotator(0,Facing,0));
    auto V=GetActorQuat().UnrotateVector(Input.GetSafeNormal());
    const bool CanSprint=V.X>.92 && Held(EKeys::LeftControl);
    GetCharacterMovement()->MaxWalkSpeed=Rate*(CanSprint?650:(Held(EKeys::LeftShift)||bDemo)?400:150);
    if(Mobile() && !Input.IsNearlyZero()) AddMovementInput(Input.GetSafeNormal());
    Speed=GetVelocity().Size2D();
    if(bLock||bGallery||Terminal()) return;
    if(GetCharacterMovement()->IsFalling()){
        if(Base.Id!="jump_air" && Base.Id!="fall") PlayBase("fall");
        if(Base.Id=="jump_air" && GetVelocity().Z < -230) PlayBase("fall");
        bAirborne=true;return;
    }
    if(bAirborne) return;
    bool Gait=Starts(Base.Id,{TEXT("walk_"),TEXT("run_"),TEXT("sprint_")});
    bool Travelling=Speed>12 && (!Input.IsNearlyZero() || Speed>45);
    if(Travelling) {
        FString Goal=Locomotion(GetActorQuat().UnrotateVector(GetVelocity()));
        if(!Gait && Base.Id!="start_f") {PlayBase("start_f");return;}
        if(Base.Id=="start_f" && Base.Time<.14) return;
        if(Goal!=Base.Id) PlayBase(Goal,Gait);
    } else if(Gait) {bLock=true;PlayBase("stop_f");}
    else if(Base.Id.StartsWith("idle_") && bWounded && Base.Id!="idle_wounded") PlayBase("idle_wounded");
}
void ALabOperative::Landed(const FHitResult& Hit) {
    Super::Landed(Hit); if(bGallery||Terminal())return;
    if(Base.Id=="knockup_air"){PlayBase("knockdown_back");return;}
    if(bAirborne) {bLock=true;bAirborne=false;PlayBase(GetVelocity().Z<-480?"land_heavy":"jump_land");}
}
void ALabOperative::Animate(float Dt) {
    BlendClock+=Dt; Mix.Base=Sample(Base); Mix.Old=Sample(Previous);
    Mix.BaseBlend=FMath::SmoothStep(0.,.14,BlendClock);
    const auto* Clip=Clips.Find(Base.Id);
    const bool Vanished=Clip && ((Base.Id=="blink_out" && Base.Time>=Clip->Duration-2./30.)
        ||(Base.Id=="blink_in" && Base.Time<2./30.));
    if(GetMesh()->IsVisible()==Vanished)GetMesh()->SetVisibility(!Vanished);
    Mix.StripRoot=Clips.Contains(Base.Id)&&Clips[Base.Id].Root;
    Mix.StripOldRoot=Clips.Contains(Previous.Id)&&Clips[Previous.Id].Root;
    Mix.LockBeacon=bBeaconPlaced;
    if(bBeaconPlaced)Mix.Beacon=PlacedBeacon.GetRelativeTransform(GetMesh()->GetComponentTransform());
    if(!bReplica && Base.Id=="channel_loop") {
        auto Muzzle=GetMesh()->GetSocketLocation("emitter_muzzle");
        auto Direction=(Muzzle-GetMesh()->GetSocketLocation("forearm_R")).GetSafeNormal();
        DrawDebugLine(GetWorld(),Muzzle,Muzzle+Direction*235,Team?FColor(64,224,210):FColor(241,140,58),false,0,0,1.5);
    }
    if(!Upper.Id.IsEmpty()) {
        UpperWeight=FMath::Min(1.,UpperWeight+Dt/.08); Mix.Layer=Sample(Upper);
    } else {
        UpperTail=FMath::Max(0.,UpperTail-Dt);
        UpperWeight=FMath::Min(UpperWeight,UpperTail/.12);
        if(auto* C=Clips.Find(UpperFadeId)) Mix.Layer={C->Anim,C->Duration};
    }
    Mix.UpperWeight=UpperWeight; Mix.Hit=Sample(Impact); Mix.HitWeight=Impact.Id.IsEmpty()?0:1;
    Mix.MaskLayer=UpperWeight>.05;
    float Want=(!bGallery&&!bLock&&(bAiming||!Upper.Id.IsEmpty()))?1.f:0.f;
    Mix.AimWeight=FMath::FInterpTo(Mix.AimWeight,Want,Dt,13);
    Mix.AimX=FMath::Abs(AimYaw)/60; Mix.AimY=FMath::Abs(AimPitch)/35;
    FString H=AimYaw<0?"left":"right",V=AimPitch<0?"down":"up";
    auto Aim=[&](FString Name){if(auto* C=Clips.Find(Name)) return FSample{C->Anim,0};return FSample{};};
    Mix.AimCenter=Mix.Aim[0]=Aim("aim_level_center"); Mix.Aim[1]=Aim("aim_level_"+H);
    Mix.Aim[2]=Aim("aim_"+V+"_center"); Mix.Aim[3]=Aim("aim_"+V+"_"+H);
    bool Grounded=(!bGallery&&!bLock&&!Terminal()&&GetCharacterMovement()->IsMovingOnGround() && !bReplica);
    Mix.Terrain=Grounded;
    if(Grounded) {
        FCollisionQueryParams Params(SCENE_QUERY_STAT(MorphFeet),false,this);
        for(int S=0;S<2;++S){
            FName Name=S?FName("foot_R"):FName("foot_L");
            if(!GetMesh()->DoesSocketExist(Name)) Name=S?FName("foot.R"):FName("foot.L");
            const FVector Foot=GetMesh()->GetSocketLocation(Name);
            const FVector Toe=GetMesh()->GetSocketLocation(S?FName("toe_R"):FName("toe_L"));
            const float Plane=GetMesh()->GetComponentLocation().Z;
            const FVector Forecast=GetVelocity().GetClampedToMaxSize(400)*.045;
            auto TraceFloor=[&](FVector Point,FHitResult& Hit){
                Point.Z=Plane;
                return GetWorld()->LineTraceSingleByChannel(Hit,Point+FVector(0,0,68),Point-FVector(0,0,65),ECC_Visibility,Params);
            };
            FHitResult Heel,Forefoot;
            float Offset=0; FVector Normal=FVector::UpVector;
            if(TraceFloor(Foot,Heel)){
                double Ground=Heel.ImpactPoint.Z;
                Normal=GetMesh()->GetComponentQuat().UnrotateVector(Heel.ImpactNormal);
                if(TraceFloor(Toe+Forecast,Forefoot) && Forefoot.ImpactPoint.Z>Ground+7.5) {
                    bool SameGrade=Heel.ImpactNormal.Z<.985 && FVector::DotProduct(Heel.ImpactNormal,Forefoot.ImpactNormal)>.997;
                    if(!SameGrade)Ground=Forefoot.ImpactPoint.Z;
                }
                Offset=FMath::Clamp(Ground-Plane,-40.,42.);
                if(FMath::Abs(Offset)<.3) Offset=0;
            }
            // A toe nearing a riser needs clearance before the authored contact.
            // Smooth the return from the high tread over the following stance.
            float Gain=Offset>Mix.Floor[S]?80.f:26.f;
            Mix.Floor[S]=FMath::FInterpTo(Mix.Floor[S],Offset,Dt,Gain);
            Mix.Normal[S]=FMath::VInterpTo(Mix.Normal[S],Normal,Dt,16).GetSafeNormal();
        }
        if(FMath::IsNearlyZero(Mix.Floor[0],.15f)&&FMath::IsNearlyZero(Mix.Floor[1],.15f)
            &&Mix.Normal[0].Z>.999 &&Mix.Normal[1].Z>.999) Mix.Terrain=false;
    }
    int F0=FMath::FloorToInt(Base.Time*30);float F=FMath::Frac(Base.Time*30);
    bool Speaking=Base.Id=="dialogue" && SpeechFrames.IsValidIndex(F0);
    for(auto& M:Morphs) {
        float W=FaceValues.FindRef(M);
        if(Speaking) {
            float A=SpeechFrames[F0].FindRef(M);
            float B=SpeechFrames.IsValidIndex(F0+1)?SpeechFrames[F0+1].FindRef(M):A;
            W=FMath::Max(W,FMath::Lerp(A,B,F));
        }
        GetMesh()->SetMorphTarget(FName(*M),W);
    }
    for(int Eye=0;Eye<2;++Eye) {
        FString Side=Eye?"_R":"_L";
        Mix.EyeYaw[Eye]=18*(FaceValues.FindRef("EyeRight"+Side)-FaceValues.FindRef("EyeLeft"+Side));
        Mix.EyePitch[Eye]=14*(FaceValues.FindRef("EyeUp"+Side)-FaceValues.FindRef("EyeDown"+Side));
    }
}
void ALabOperative::Controls(float Dt) {
    auto* PC=Cast<APlayerController>(Controller);
    if(!PC||bSearch)return;
    auto Axis=[&](FKey A,FKey B){return PC->IsInputKeyDown(A)-PC->IsInputKeyDown(B);};
    int H=Axis(EKeys::Right,EKeys::Left),V=Axis(EKeys::Up,EKeys::Down);
    if(H||V) {bAiming=true; AimYaw=FMath::Clamp(AimYaw+H*Dt*77.,-60.,60.);AimPitch=FMath::Clamp(AimPitch+V*Dt*60.,-35.,35.);}
}
void ALabOperative::ActionKey(FKey K) {
    if(K==EKeys::One){CameraMode=0;}
    else if(K==EKeys::Two){CameraMode=1;}
    else if(K==EKeys::Three){CameraMode=2;}
    else if(K==EKeys::Four){CameraMode=3;}
    else if(K==EKeys::Five){CameraMode=4;}
    else if(K==EKeys::Tab){if(ViewTab==2)ViewTab=0;bSearch=!bSearch;Query.Empty();Page=0;}
    else if(K==EKeys::H){bHelp=!bHelp;}
    else if(K==EKeys::BackSpace){bDemo=false;ResetLab();}
    else if(K==EKeys::T){SetTeam();}
    else if(K==EKeys::L){LOD=(LOD+1)%4; GetMesh()->SetForcedLOD(LOD);}
    else if(K==EKeys::F4){bBones=!bBones;}
    else if(K==EKeys::F3){
        bNormals=!bNormals; auto* Show=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/Operative/Materials/SurfaceNormals.SurfaceNormals"));
        for(int i=0;i<GetMesh()->GetNumMaterials();++i) {
            UMaterialInterface* Mat=bNormals?Show:GetMesh()->GetSkeletalMeshAsset()->GetMaterials()[i].MaterialInterface.Get();
            if(!bNormals && GetMesh()->GetMaterialSlotNames()[i].ToString().Contains("Signal"))Mat=Signal;
            GetMesh()->SetMaterial(i,Mat);
        }
    }
    else if(K==EKeys::LeftBracket || K==EKeys::RightBracket){
        bool Pivot=GetWorld()->GetFirstPlayerController()->IsInputKeyDown(EKeys::LeftShift);
        Command(FString(Pivot?"pivot_":"turn_")+(K==EKeys::LeftBracket?"l":"r")+(Pivot?"180":"90"));
    }
    else if(K==EKeys::N){UpdateCrowd(!bTen);}
    else if(K==EKeys::P){bDemo=!bDemo; ResetLab();DemoClock=0;DemoStep=0;DemoMove={};}
    else if(K==EKeys::Hyphen){Rate=FMath::Max(.5,Rate-.25);Voice->SetPitchMultiplier(Rate);}
    else if(K==EKeys::Equals){Rate=FMath::Min(1.5,Rate+.25);Voice->SetPitchMultiplier(Rate);}
    else if(K==EKeys::SpaceBar){Command("jump_start");}
    else if(K==EKeys::Z){
        auto* PC=Cast<APlayerController>(Controller); FString Dir="f";
        if(PC && PC->IsInputKeyDown(EKeys::S))Dir="b";
        else if(PC && PC->IsInputKeyDown(EKeys::A))Dir="l";
        else if(PC && PC->IsInputKeyDown(EKeys::D))Dir="r";
        Command("dash_"+Dir);
    }
    else if(K==EKeys::X){Command("blink_out");}
    else if(K==EKeys::J){Command("ranged_fire");}
    else if(K==EKeys::B){Command("ranged_burst");}
    else if(K==EKeys::K){ Command("melee_"+FString::FromInt(++Slash)); Slash%=3;}
    else if(K==EKeys::R){Command("reload");}
    else if(K==EKeys::F){Command("cast_directional");}
    else if(K==EKeys::C){Command(Family=="channel"?"channel_end":"channel_start");}
    else if(K==EKeys::U){Command(Family=="uplink"?"uplink_end":"uplink_start");}
    else if(K==EKeys::V){Command(Family=="charge"?"charge_release":"charge_start");}
    else if(K==EKeys::I && !Family.IsEmpty()){Command(Family+(Family=="channel"?"_interrupt":"_cancel"));}
    else if(K==EKeys::G){Command("deploy");}
    else if(K==EKeys::Y){static const TCHAR* D[]={TEXT("f"),TEXT("l"),TEXT("b"),TEXT("r")};Command(FString("hit_")+D[HitIndex++%4]);}
    else if(K==EKeys::O){Command(Base.Id=="stun_loop"?"stun_end":"stun_start");}
    else if(K==EKeys::F7){Command(Base.Id=="sleep_loop"?"sleep_end":"sleep_start");}
    else if(K==EKeys::F8){Command("knockup_start");}
    else if(K==EKeys::F9){Command(Base.Id=="prone_front"?"getup_front":"knockdown_front");}
    else if(K==EKeys::F10){Command(Base.Id=="prone_back"?"getup_back":"knockdown_back");}
    else if(K==EKeys::Delete){Command(Terminal()?"respawn":(GetWorld()->GetFirstPlayerController()->IsInputKeyDown(EKeys::LeftShift)?"death_back":"death_front"));}
    else if(K==EKeys::F5){bWounded=!bWounded;if(!bLock)PlayBase(bWounded?"idle_wounded":"idle_combat");}
    else if(K==EKeys::F6){
        static const TCHAR* Names[]={TEXT("Normal"),TEXT("Root"),TEXT("Silence"),TEXT("Disarm"),TEXT("Stasis"),TEXT("Fear"),TEXT("Charm"),TEXT("Taunt")};
        Condition=Names[++DisableIndex%8];
    }
    else if(K==EKeys::Apostrophe){Command("dialogue");}
    else if(K==EKeys::M){bTargetMove=!bTargetMove; if(auto* Mode=GetWorld()->GetAuthGameMode<ALabMode>()) Mode->MoveTarget(bTargetMove);}
    else if(K==EKeys::RightMouseButton){bAiming=!bAiming;}
}
void ALabOperative::UpdateCrowd(bool Crowd) {
    bTen=Crowd;
    if(!Crowd) {for(auto R:Replicas) if(R)R->Destroy();Replicas.Empty();return;}
    if(Replicas.Num())return;
    for(int i=0;i<9;++i) {
        // The positive-X deck is the dedicated ensemble bay; apparatus is on negative X.
        FVector At(117.+(i/3)*132,(i%3-1)*158.+(i/3%2)*31,92.15);
        FTransform T(GetActorRotation(),At);
        auto* R=GetWorld()->SpawnActorDeferred<ALabOperative>(GetClass(),T,nullptr,nullptr,ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
        if(!R)continue;
        R->bReplica=true;R->InstanceNo=i+1;R->Team=Team;R->FinishSpawning(T);
        R->GetCapsuleComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        R->GetCharacterMovement()->DisableMovement();
        static const TCHAR* Loops[]={TEXT("idle_relaxed"),TEXT("idle_combat"),TEXT("channel_loop"),TEXT("uplink_loop"),TEXT("idle_wounded")};
        R->PlayBase(Loops[i%5]);R->Base.Time=i*.11;Replicas.Add(R);
    }
}
void ALabOperative::CalcCamera(float Dt,FMinimalViewInfo& V) {
    FVector Feet=GetActorLocation()-FVector(0,0,GetCapsuleComponent()->GetScaledCapsuleHalfHeight());
    FVector Offset, Focus; V.FOV=43;
    switch(CameraMode){
        case 1: Focus={0,0,93};Offset={16,-505,40};break;
        case 2: Focus={0,0,65};Offset={1087,315,1668};V.FOV=54;break;
        case 3: Focus={0,0,164};Offset={135,-7,5};V.FOV=31;break;
        case 4: Focus={0,0,110};Offset={-270,110,105};V.FOV=44;break;
        default: Focus={0,0,94};Offset={495,137,42};break;
    }
    if(CameraMode==3 && GetMesh()->DoesSocketExist("head")) Focus=GetMesh()->GetSocketLocation("head")-Feet+FVector(0,0,9);
    FQuat Q=GetActorQuat(); if(CameraMode==2)Q=FQuat::Identity;
    FVector Center=Feet+(CameraMode==3?Focus:Q.RotateVector(Focus));
    V.Location=Center+Q.RotateVector(Offset);
    if(bTen && Replicas.Num() && (CameraMode==0||CameraMode==2)) {
        FBox Group(EForceInit::ForceInit); Group+=GetActorLocation();
        for(const auto& Actor:Replicas) if(Actor)Group+=Actor->GetActorLocation();
        Center=Group.GetCenter(); Center.Z+=4;
        if(CameraMode==0) {
            const double Reach=FMath::Max(785.,Group.GetSize().Size2D()*1.65);
            V.Location=Center+FVector(.86,.49,.33).GetSafeNormal()*Reach; V.FOV=46;
        } else {
            Center.Z-=30;V.Location=Center+FVector(1087,315,1668);
        }
    }
    V.Rotation=(Center-V.Location).Rotation();
    // Set the specimen left of the inspector, preserving full viewport aspect.
    V.OffCenterProjectionOffset=FVector2D(.16,0);
    V.AspectRatio=16.f/9.f;V.bConstrainAspectRatio=false;V.PostProcessBlendWeight=0;
}
void ALabOperative::Demo(float Dt) {
    struct Cue { float T; const TCHAR* Op; };
    static const Cue Cues[]={
        {0,TEXT("move")},{.9,TEXT("ranged_burst")},{1.35,TEXT("reverse")},{1.6,TEXT("hit_l")},{2.4,TEXT("cast_directional")},{3.1,TEXT("stop")},
        {4.1,TEXT("channel_start")},{5.6,TEXT("channel_interrupt")},{6.7,TEXT("charge_start")},{8.1,TEXT("charge_release")},
        {9.5,TEXT("slow")},{9.6,TEXT("melee_2")},{11.7,TEXT("fast")},{11.8,TEXT("dash_r")},{12.8,TEXT("normal")},
        {13,TEXT("uplink_start")},{14.5,TEXT("uplink_cancel")},{15.6,TEXT("knockdown_back")},{18.5,TEXT("getup_back")},
        {21.4,TEXT("cast_ground")},{21.6,TEXT("death_front")},{25.5,TEXT("respawn")},{29,TEXT("jump_start")},
        {29.6,TEXT("death_back")},{33.6,TEXT("respawn")},{37.5,TEXT("end")}
    };
    DemoClock+=Dt;
    while(DemoStep<UE_ARRAY_COUNT(Cues)&&DemoClock>=Cues[DemoStep].T) {
        FString Op=Cues[DemoStep++].Op;
        UE_LOG(LogTemp,Display,TEXT("MORPH CUE %s t=%.3f rate=%.2f position=%s"),*Op,DemoClock,Rate,*GetActorLocation().ToCompactString());
        if(Op=="move"){DemoMove=FVector(0,1,0);bAiming=true;AimYaw=28;AimPitch=8;}
        else if(Op=="reverse"){DemoMove=FVector(0,-1,0);AimYaw=-21;}
        else if(Op=="stop"){DemoMove={};bAiming=false;AimPitch=AimYaw=0;}
        else if(Op=="slow")Rate=.5;
        else if(Op=="fast")Rate=1.5;
        else if(Op=="normal")Rate=1;
        else if(Op=="end"){bDemo=false;UE_LOG(LogTemp,Display,TEXT("MORPH TRACE COMPLETE"));if(FParse::Param(FCommandLine::Get(),TEXT("MorphTrace")))FPlatformMisc::RequestExit(false);}
        else Command(Op);
    }
}
void ALabOperative::LogBenchmark(float Dt) {
    BenchClock+=Dt;
    if(BenchClock<4)return;
    if(BenchClock<12) {BenchFrames.Add(FApp::GetDeltaTime()*1000.);return;}
    FString Data=TEXT("frame,frame_ms\n");
    for(int i=0;i<BenchFrames.Num();++i) Data+=FString::Printf(TEXT("%d,%.5f\n"),i+1,BenchFrames[i]);
    FString Path=FPaths::ProjectSavedDir()/FString::Printf(TEXT("frametimes_%d.csv"),bTen?10:1);
    FFileHelper::SaveStringToFile(Data,*Path);
    UE_LOG(LogTemp,Display,TEXT("MORPH BENCH %s %d frames"),*Path,BenchFrames.Num());
    if(BenchStage==0){UpdateCrowd(true);BenchStage=1;BenchClock=0;BenchFrames.Empty();}
    else {bBenchmark=false;FPlatformMisc::RequestExit(false);}
}
void ALabOperative::CheckTerrain(float Dt) {
    GroundElapsed+=Dt;
    GroundMax=FMath::Max(GroundMax,GetActorLocation().Z-92.2);
    if(GetActorLocation().X<=-385 || GroundElapsed>6.0) {
        UE_LOG(LogTemp,Display,TEXT("MORPH TERRAIN route=%d x=%.2f peak_ground_cm=%.2f elapsed=%.3f"),GroundRoute,GetActorLocation().X,GroundMax,GroundElapsed);
        if(GroundRoute==0){
            ++GroundRoute;GroundElapsed=GroundMax=0;
            GetCharacterMovement()->StopMovementImmediately();
            SetActorLocation(FVector(-65,-212,92),false);
            PlayBase("idle_relaxed");BlendClock=1;Mix.Floor[0]=Mix.Floor[1]=0;
        } else {bGroundProbe=false;FPlatformMisc::RequestExit(false);}
    }
}
void ALabOperative::RecordFilmFrame() {
    if(FilmFrame<0){++FilmFrame;return;}
    if(FilmFrame==FilmLength) {
        // The last request is processed after the viewport draws the previous tick.
        const FString Last=FilmDir/FString::Printf(TEXT("%05d.png"),FilmLength);
        if(IFileManager::Get().FileSize(*Last)>0){
            UE_LOG(LogTemp,Display,TEXT("MORPH FILM COMPLETE %d frames"),FilmLength);
            FPlatformMisc::RequestExit(false);
        }
        return;
    }
    ++FilmFrame;
    const FString Name=FilmDir/FString::Printf(TEXT("%05d.png"),FilmFrame);
    FScreenshotRequest::RequestScreenshot(Name,true,false);
}
void ALabOperative::Tick(float Dt) {
    Super::Tick(Dt);
    if(!bReplica) {
        if(bCapture) {
            CaptureClock+=Dt;
            static const TCHAR* Names[]={TEXT("front"),TEXT("face"),TEXT("tactical"),TEXT("run"),TEXT("speech")};
            if(CaptureStep==1 && CaptureClock>2.9)CameraMode=3;
            if(CaptureStep==2 && CaptureClock>5.2)CameraMode=2;
            if(CaptureStep==3 && CaptureClock>7.5 && Base.Id!="run_fr"){CameraMode=0;Command("run_fr",true);}
            if(CaptureStep==4 && CaptureClock>9.8 && Base.Id!="dialogue"){CameraMode=3;Command("dialogue",true);}
            if(CaptureStep<5 && CaptureClock>2.5+CaptureStep*2.3) {
                FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir()/FString(Names[CaptureStep++])+".png",true,false);
            }
            if(CaptureClock>13)FPlatformMisc::RequestExit(false);
        }
        if(bDemo && (FilmDir.IsEmpty()||FilmFrame>=0)) Demo(Dt);
        if(!FilmDir.IsEmpty())RecordFilmFrame();
        if(bBenchmark) LogBenchmark(Dt);
        if(bGroundProbe)CheckTerrain(Dt);
        Controls(Dt);Move(Dt);
    }
    if(Condition!="Stasis") {
        Advance(Base,Dt,true); Advance(Upper,Dt,false); Advance(Impact,Dt,false); Animate(Dt);
    }
}
