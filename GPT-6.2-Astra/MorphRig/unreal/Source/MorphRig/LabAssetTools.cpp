#include "LabAssetTools.h"
#include "Engine/SkeletalMesh.h"
#include "Animation/AnimSequence.h"
#if WITH_EDITOR
#include "EditorFramework/AssetImportData.h"
#include "Engine/Texture.h"
#endif
#include "Engine/SkeletalMeshSocket.h"
bool ULabAssetTools::MakeAttachment(USkeletalMesh* Mesh,FName Name,FName Bone,FVector MeshPosition) {
#if WITH_EDITOR
    if(!Mesh) return false;
    auto& Ref=Mesh->GetRefSkeleton();
    int32 Index=Ref.FindBoneIndex(Bone);
    if(Index==INDEX_NONE) return false;
    FTransform RefCS=Ref.GetRefBonePose()[Index];
    for(Index=Ref.GetParentIndex(Index);Index!=INDEX_NONE;Index=Ref.GetParentIndex(Index)) RefCS*=Ref.GetRefBonePose()[Index];
    auto& All=Mesh->GetMeshOnlySocketList();
    auto Found=All.FindByPredicate([&](auto S){return S && S->SocketName==Name;});
    USkeletalMeshSocket* Socket=Found?(*Found).Get():NewObject<USkeletalMeshSocket>(Mesh,NAME_None,RF_Transactional);
    Socket->BoneName=Bone;Socket->SocketName=Name;Socket->RelativeLocation=RefCS.InverseTransformPosition(MeshPosition);
    if(!Found) All.Add(Socket);
    Mesh->MarkPackageDirty();return true;
#else
    return false;
#endif
}

FVector ULabAssetTools::RootTravel(UAnimSequence* Animation) {
    return Animation?Animation->ExtractRootMotionFromRange(0,Animation->GetPlayLength(),FAnimExtractContext()).GetTranslation():FVector::ZeroVector;
}

bool ULabAssetTools::SetSourcePath(UObject* ImportData,const FString& SourceFilename) {
#if WITH_EDITOR
    auto* Data=Cast<UAssetImportData>(ImportData);
    if(!Data) return false;
    // Texture translator graph node IDs may embed the original absolute filename.
    // Plain 2D atlases rely on the image factory and only need native source data.
    if(auto* Texture=Cast<UTexture>(Data->GetOuter());Texture && Data->GetClass()!=UAssetImportData::StaticClass()) {
        Data=NewObject<UAssetImportData>(Texture);
        Texture->AssetImportData=Data;
        Data->Update(SourceFilename);
    }
    Data->UpdateFilenameOnly(SourceFilename);
    return FPaths::IsSamePath(Data->GetFirstFilename(),SourceFilename) &&
        Data->GetSourceData().SourceFiles.Num()>0 &&
        !Data->GetSourceData().SourceFiles[0].RelativeFilename.StartsWith(TEXT(".."));
#else
    return false;
#endif
}
