#include "Lab.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "CanvasItem.h"
#include "Components/SkeletalMeshComponent.h"
#include "Kismet/GameplayStatics.h"

namespace {
const FLinearColor Ink(.016,.032,.04,.96),Panel(.022,.043,.051,.95),Plate(.065,.097,.105,1);
const FLinearColor Paper(.88,.92,.9,1),Dim(.53,.64,.64,1),Teal(.31,.85,.75,1),Amber(1,.49,.22,1);
}
void ALabHud::Rect(float X,float Y,float W,float H,FLinearColor C) { DrawRect(C,X*S,Y*S,W*S,H*S); }
void ALabHud::Text(const FString& Str,float X,float Y,float Size,FLinearColor C) {
    auto* Font=GEngine->GetMediumFont();
    FCanvasTextItem Item(FVector2D(X*S,Y*S),FText::FromString(Str),Font,C);
    Item.Scale=FVector2D(Size*S/Font->GetMaxCharHeight()); Item.bCentreY=false;
    Canvas->DrawItem(Item);
}
void ALabHud::Button(FName Id,const FString& Label,float X,float Y,float W,float H,bool Selected) {
    Rect(X,Y,W,H,Selected?FLinearColor(.09,.21,.2,.99):Plate);
    if(Selected)Rect(X,Y,2,H,Teal);
    Text(Label,X+9,Y+3,15,Selected?Teal:Paper);
    AddHitBox({X*S,Y*S},{W*S,H*S},Id,true,10);
}
void ALabHud::DrawHUD() {
    Super::DrawHUD();auto* P=Cast<ALabOperative>(GetOwningPawn());if(!Canvas||!P)return;
    S=FMath::Min(Canvas->ClipX/1380.f,Canvas->ClipY/800.f);
    float W=Canvas->ClipX/S,H=Canvas->ClipY/S;
    float X=W-276,Y=22;
    const auto Accent=P->Team?Teal:Amber;
    Rect(22,22,211,68,Ink);Rect(22,22,4,68,Accent);
    Text("MORPHRIG",38,26,31,Paper);Text("OPERATIVE LABORATORY",39,63,13,Dim);
    static const TCHAR* V[]={TEXT("Front inspection"),TEXT("Profile inspection"),TEXT("Tactical view"),TEXT("Facial inspection"),TEXT("Third person")};
    Rect(22,H-62,414,39,Ink);Text(V[P->CameraMode],35,H-54,18,Paper);
    Text(FString::Printf(TEXT("%d  /  5"),P->CameraMode+1),259,H-51,14,Dim);
    Button("camera","View",342,H-56,77,27);
    Rect(X,Y,254,H-44,Panel);
    Text("INSPECTOR",X+16,Y+13,14,Teal);
    Text("Motion desk",X+14,Y+33,33,Paper);
    Rect(X+14,Y+80,225,1,Plate);
    float A=Y+94;
    Button("tab_clips","Clips",X+14,A,71,25,P->ViewTab==0);
    Button("tab_face","Face",X+90,A,72,25,P->ViewTab==1);
    Button("tab_system","Setup",X+167,A,72,25,P->ViewTab==2);
    A+=42;
    if(P->ViewTab<2) {
        Button("search",P->bSearch?P->Query+TEXT("|"):P->Query.IsEmpty()?TEXT("Search   [Tab]"):P->Query,X+14,A,225,27,P->bSearch);A+=37;
        Results.Reset();
        auto& L=P->ViewTab==0?P->ClipList:P->FaceEntries;
        for(const auto& Id:L) if(Id.Contains(P->Query)) Results.Add(Id);
        int Pages=FMath::Max(1,FMath::DivideAndRoundUp(Results.Num(),9));P->Page=FMath::Clamp(P->Page,0,Pages-1);
        for(int i=0;i<9&&i+P->Page*9<Results.Num();++i) {
            FString Name=Results[i+P->Page*9];bool Selected=P->ViewTab?Name==P->FaceLabel:Name==P->DisplayClip();
            if(Selected) Rect(X+14,A,225,25,FLinearColor(.092,.18,.18,1));
            Text(Name,X+21,A+2,16,Selected?Teal:Paper);
            AddHitBox({(X+14)*S,A*S},{225*S,25*S},FName(*FString::Printf(TEXT("select_%d"),i+P->Page*9)),true,11);
            A+=26;
        }
        A=Y+408;
        Button("previous","<",X+14,A,39,24);Text(FString::Printf(TEXT("%02d  /  %02d"),P->Page+1,Pages),X+92,A+3,14,Dim);
        Button("next",">",X+200,A,39,24);
    } else {
        auto Row=[&](FName Id,const FString& V){Button(Id,V,X+14,A,225,26);A+=31;};
        Row("camera",FString("View   /   ")+V[P->CameraMode]);
        Row("team",P->Team?"Team   /   twin mark":"Team   /   single mark");
        Row("lod",P->LOD?FString::Printf(TEXT("LOD   /   %d"),P->LOD-1):"LOD   /   automatic");
        Row("normal",P->bNormals?"Surface   /   normals":"Surface   /   textured");
        Row("bones",P->bBones?"Skeleton   /   on":"Skeleton   /   off");
        Row("crowd",P->bTen?"Instances   /   10":"Instances   /   1");
        Row("targets",P->bTargetMove?"Targets   /   moving":"Targets   /   fixed");
        Row("speech","Play spoken performance");
        Row("trace",P->bDemo?"Stop sequence":"Run state sequence");
        Row("reset","Reset operative");
    }
    A=Y+454;Rect(X+14,A,225,1,Plate);
    Text("PLAYBACK",X+15,A+15,13,Teal);
    FString Id=P->DisplayClip();auto C=P->Clips.Find(Id);
    double Time=P->Upper.Id.IsEmpty()?P->Base.Time:P->Upper.Time;
    Text(Id,X+15,A+37,22,Paper);
    double Duration=C?C->Duration:0,Frac=Duration>0?Time/Duration:0;
    Rect(X+15,A+73,224,3,Plate);Rect(X+15,A+73,224*FMath::Clamp(Frac,0.,1.),3,Accent);
    if(C) for(auto& E:C->Marks) Rect(X+15+224*FMath::Clamp(E.At/Duration,0.,1.),A+70,1,9,Paper);
    Text(FString::Printf(TEXT("%.2f / %.2f s"),Time,Duration),X+15,A+82,15,Dim);
    Text(FString::Printf(TEXT("%.2fx"),P->Rate),X+194,A+82,15,Paper);
    Text("Last marker",X+15,A+114,14,Dim);Text(P->LastEvent,X+15,A+133,16,Paper);
    Text(FString::Printf(TEXT("Yaw %+.0f    Pitch %+.0f"),P->AimYaw,P->AimPitch),X+15,A+165,15,Dim);
    Text(P->Condition+"   /   "+FString::Printf(TEXT("%.0f cm/s"),P->GetVelocity().Size2D()),X+15,A+189,16,Paper);
    // A second marker and paired graphics identify team independently of the hue.
    Rect(X+16,H-82,5,15,Accent);if(P->Team)Rect(X+23,H-82,5,15,Accent);
    Text(P->Team?"Team B":"Team A",X+35,H-83,15,Paper);
    Button("help",P->bHelp?"Close controls":"Controls  [H]",X+124,H-88,115,26,P->bHelp);
    if(P->CameraMode==2) {
        FVector2D Pix;
        if(GetOwningPlayerController()->ProjectWorldLocationToScreen(P->GetActorLocation()+FVector(0,0,105),Pix)){
            float L=Pix.X/S,T=Pix.Y/S-8;
            Rect(L-7,T,5,5,Accent);
            if(P->Team) Rect(L+1,T,5,5,Accent);
        }
    }
    if(P->bBones){
        auto* M=P->GetMesh();for(int i=1;i<M->GetNumBones();++i){auto N=M->GetBoneName(i);auto PN=M->GetParentBone(N);
            FVector2D U,V2;if(GetOwningPlayerController()->ProjectWorldLocationToScreen(M->GetSocketLocation(N),U)
              &&GetOwningPlayerController()->ProjectWorldLocationToScreen(M->GetSocketLocation(PN),V2)) DrawLine(U.X,U.Y,V2.X,V2.Y,Teal,1.5*S);}
    }
    if(P->bHelp){
        float L=22,B=109;
        Rect(L,B,446,595,Ink);Text("Operator controls",L+16,B+12,26,Paper);
        static const TCHAR* Help[]={
            TEXT("W A S D     Move in room axes"),TEXT("Shift / Ctrl     Run / forward sprint"),TEXT("Q E     Rotate facing"),
            TEXT("Arrows / right mouse     Aim / toggle"),TEXT("1–5     Front, profile, tactical, face, third person"),
            TEXT("Space / Z / X     Jump, dash direction, blink"),TEXT("J / B / K     Single shot, burst, blade combo"),
            TEXT("R / F / G     Reload, cast, deploy"),TEXT("C / U / V     Start or finish channel, uplink, charge"),
            TEXT("I     Interrupt / cancel sustained action"),TEXT("Y / O     Directional hit / stun and recover"),
            TEXT("F7 / F8     Sleep and wake / knockup"),TEXT("F9 / F10     Front or back knockdown and getup"),
            TEXT("Delete / Shift Delete     Death front / back, respawn"),TEXT("F5 / F6     Wounded / control condition"),
            TEXT("T / L / N / F4     Team, LOD, crowd, skeleton"),TEXT("M / P     Move targets / run state sequence"),
            TEXT("- / =     Playback rate from 0.5x to 1.5x"),TEXT("Tab / Enter     Search / preview first match"),
            TEXT("Backspace     Reset character and exit clip viewer"),TEXT("Apostrophe     Play spoken performance"),TEXT("Brackets / Shift     90 degree turn / 180 pivot"),TEXT("F3     Surface normal inspection")
        };
        for(int i=0;i<UE_ARRAY_COUNT(Help);++i) Text(Help[i],L+17,B+59+22*i,15.5,i%2?Dim:Paper);
    }
}
void ALabHud::NotifyHitBoxClick(FName Box) {
    Super::NotifyHitBoxClick(Box);auto* P=Cast<ALabOperative>(GetOwningPawn());if(!P)return;
    FString Id=Box.ToString();
    if(Id.StartsWith("select_")){int I=FCString::Atoi(*Id.Mid(7));if(!Results.IsValidIndex(I))return;
        if(P->ViewTab==1){P->CameraMode=3;P->SetFace(Results[I]);}else P->Command(Results[I],true);
        P->bSearch=false;return;}
    if(Id.StartsWith("tab_")){P->ViewTab=Id=="tab_clips"?0:Id=="tab_face"?1:2;P->Query.Empty();P->Page=0;P->bSearch=false;if(P->ViewTab==1)P->CameraMode=3;return;}
    if(Id=="search"){P->bSearch=true;return;}
    if(Id=="previous"){--P->Page;return;}if(Id=="next"){++P->Page;return;}
    if(Id=="camera"){P->CameraMode=(P->CameraMode+1)%5;return;}
    if(Id=="help"){P->bHelp=!P->bHelp;return;}
    static const TMap<FString,FKey> Keys={{"team",EKeys::T},{"lod",EKeys::L},{"bones",EKeys::F4},{"normal",EKeys::F3},{"crowd",EKeys::N},
        {"targets",EKeys::M},{"speech",EKeys::Apostrophe},{"trace",EKeys::P},{"reset",EKeys::BackSpace}};
    if(auto* K=Keys.Find(Id))P->ActionKey(*K);
}
