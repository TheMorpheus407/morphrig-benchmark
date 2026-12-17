#include "Lab.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMeshActor.h"
#include "Kismet/GameplayStatics.h"

ALabMode::ALabMode() {
    DefaultPawnClass=ALabOperative::StaticClass(); HUDClass=ALabHud::StaticClass();
    PrimaryActorTick.bCanEverTick=true;
}
void ALabMode::BeginPlay() {
    Super::BeginPlay(); PlaceRoom();
}
void ALabMode::PlaceRoom() {
    for(int i=0;i<3;++i) {
        TArray<AActor*> Found; UGameplayStatics::GetAllActorsWithTag(GetWorld(),FName(*FString::Printf(TEXT("Target%d"),i)),Found);
        if(Found.Num()){Targets.Add(Found[0]);TargetBases.Add(Found[0]->GetActorLocation());}
    }
}
void ALabMode::Tick(float Dt) {
    Super::Tick(Dt); if(!bMoving)return; TargetTime+=Dt;
    for(int i=0;i<Targets.Num();++i) Targets[i]->SetActorLocation(TargetBases[i]+FVector(0,28*FMath::Sin(TargetTime*1.4+i),15*FMath::Sin(TargetTime*2.1+i)));
}
static ALabOperative* Operative(UWorld* W) {return W?Cast<ALabOperative>(UGameplayStatics::GetPlayerPawn(W,0)):nullptr;}
bool ULabViewport::InputKey(const FInputKeyEventArgs& Args) {
    auto* P=Operative(GetWorld());
    if(P && Args.Event==IE_Pressed) {
        if(P->bSearch) {
            if(Args.Key==EKeys::Escape||Args.Key==EKeys::Tab){P->bSearch=false;return true;}
            if(Args.Key==EKeys::BackSpace){P->Query.LeftChopInline(1);P->Page=0;return true;}
            if(Args.Key==EKeys::PageDown){++P->Page;return true;}
            if(Args.Key==EKeys::PageUp){P->Page=FMath::Max(0,P->Page-1);return true;}
            if(Args.Key==EKeys::Enter) {
                const auto& List=P->ViewTab==1?P->FaceEntries:P->ClipList;
                const FString* Match=List.FindByPredicate([&](const FString& E){return E.Equals(P->Query,ESearchCase::IgnoreCase);});
                if(!Match)Match=List.FindByPredicate([&](const FString& E){return E.Contains(P->Query);});
                if(Match){if(P->ViewTab==1){P->CameraMode=3;P->SetFace(*Match);}else P->Command(*Match,true);}
                P->bSearch=false;return true;
            }
        } else if(Args.Key!=EKeys::LeftMouseButton) {
            P->ActionKey(Args.Key);
            if(Args.Key==EKeys::Tab)return true;
        }
    }
    if(P && Args.Key==EKeys::Apostrophe)return true;
    return Super::InputKey(Args);
}
bool ULabViewport::InputChar(FViewport* V,int32 ControllerId,TCHAR Character) {
    if(auto* P=Operative(GetWorld());P&&P->bSearch) {
        if(FChar::IsAlnum(Character)||Character=='_') {P->Query.AppendChar(Character);P->Page=0;}
        return true;
    }
    return Super::InputChar(V,ControllerId,Character);
}
