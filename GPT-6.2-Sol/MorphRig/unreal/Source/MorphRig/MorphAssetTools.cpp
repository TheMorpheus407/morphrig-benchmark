#include "MorphAssetTools.h"
#include "Animation/Skeleton.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimData/IAnimationDataModel.h"
#include "Animation/AnimData/IAnimationDataController.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkeletalMeshSocket.h"

bool UMorphAssetTools::AddAttachmentSocket(USkeletalMesh* Mesh, FName SocketName, FName BoneName)
{
#if WITH_EDITOR
    if (!Mesh || !Mesh->GetSkeleton() || Mesh->GetRefSkeleton().FindBoneIndex(BoneName) == INDEX_NONE)
        return false;

    USkeleton* Skeleton = Mesh->GetSkeleton();
    for (USkeletalMeshSocket* Socket : Skeleton->Sockets)
    {
        if (Socket && Socket->SocketName == SocketName)
        {
            Socket->BoneName = BoneName;
            Skeleton->MarkPackageDirty();
            return true;
        }
    }
    auto* Socket = NewObject<USkeletalMeshSocket>(Mesh, NAME_None, RF_Transactional);
    Socket->SocketName = SocketName;
    Socket->BoneName = BoneName;
    Mesh->AddSocket(Socket, true);
    Skeleton->MarkPackageDirty();
    return true;
#else
    return false;
#endif
}

double UMorphAssetTools::RestoreAnimationRootBinding(UAnimSequence* Animation, bool bTranslateRootMotion)
{
#if WITH_EDITOR
    if (!Animation || !Animation->GetSkeleton() || !Animation->GetDataModel()) return 0;
    const FReferenceSkeleton& Skeleton = Animation->GetSkeleton()->GetReferenceSkeleton();
    if (!Skeleton.GetNum()) return 0;
    const FName Root = Skeleton.GetBoneName(0);
    const auto* Model = Animation->GetDataModel();
    TArray<FTransform> Samples;
    Model->GetBoneTrackTransforms(Root, Samples);
    if (Samples.IsEmpty()) return 0;

    const FVector BindScale = Skeleton.GetRefBonePose()[0].GetScale3D();
    const FVector EncodedScale = Samples[0].GetScale3D();
    if (EncodedScale.GetMin() <= UE_SMALL_NUMBER || BindScale.GetMin() <= UE_SMALL_NUMBER) return 0;
    const double DetectedRatio = BindScale.X / EncodedScale.X;
    const double ScaleMultiplier = DetectedRatio >= 70 && DetectedRatio <= 135 ? 100.0 : 1.0;
    if (ScaleMultiplier == 1.0 && (DetectedRatio < 0.70 || DetectedRatio > 1.35)) return 0;

    double TranslationMultiplier = 1.0;
    if (bTranslateRootMotion)
    {
        const double Travel = FVector::Distance(Samples[0].GetTranslation(), Samples.Last().GetTranslation());
        if (FMath::IsNearlyEqual(Travel, 2.0, 0.05)) TranslationMultiplier = 100.0;
        else if (!FMath::IsNearlyEqual(Travel, 200.0, 3.0)) return 0;
    }
    const FQuat FirstRotation = Samples[0].GetRotation();
    const FQuat BindRotation = Skeleton.GetRefBonePose()[0].GetRotation();
    const FRotator Alignment = (BindRotation * FirstRotation.Inverse()).Rotator();
    const bool CorrectImportAxes = FMath::IsNearlyEqual(Alignment.Yaw, -90.0, 0.5) &&
        FMath::IsNearlyZero(Alignment.Pitch, 0.5) && FMath::IsNearlyZero(Alignment.Roll, 0.5);
    const FQuat Basis = CorrectImportAxes ? FQuat(FVector::UpVector, -UE_HALF_PI) : FQuat::Identity;
    if (ScaleMultiplier == 1.0 && TranslationMultiplier == 1.0 && !CorrectImportAxes) return 1;

    // Preserve authored child offsets, restore the bind root scale and realign the
    // animation-only FBX root. Rotate both root keys together to preserve motion deltas.
    TArray<FVector3f> Positions, Scales;
    TArray<FQuat4f> Rotations;
    Positions.Reserve(Samples.Num());
    Rotations.Reserve(Samples.Num());
    Scales.Reserve(Samples.Num());
    for (const FTransform& Sample : Samples)
    {
        Positions.Emplace(Basis.RotateVector(Sample.GetTranslation() * TranslationMultiplier));
        Rotations.Emplace((Basis * Sample.GetRotation()).GetNormalized());
        Scales.Emplace(Sample.GetScale3D() * ScaleMultiplier);
    }
    auto& Controller = Animation->GetController();
    const IAnimationDataController::FScopedBracket Edit(
        Controller, FText::FromString(TEXT("Restore the imported mesh root binding")), false);
    if (!Controller.SetBoneTrackKeys(Root, Positions, Rotations, Scales, false)) return 0;
    Animation->MarkPackageDirty();
    return ScaleMultiplier;
#else
    return 0;
#endif
}
