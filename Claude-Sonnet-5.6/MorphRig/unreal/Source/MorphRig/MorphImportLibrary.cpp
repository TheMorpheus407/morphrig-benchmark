#line 2 "MorphImportLibrary.cpp" // __FILE__ without the build machine's directories
#include "MorphImportLibrary.h"

#include "Animation/AnimData/IAnimationDataController.h"
#include "Animation/AnimSequence.h"
#include "Animation/IAnimationSequenceCompiler.h"
#include "EditorFramework/AssetImportData.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkeletalMeshSocket.h"
#include "UObject/Package.h"
#include "UObject/UnrealType.h"
#include "UObject/UObjectHash.h"

void UMorphImportLibrary::BeginSequenceEdit(UAnimSequence* Sequence)
{
#if WITH_EDITOR
	if (Sequence)
	{
		UE::Anim::IAnimSequenceCompilingManager::FinishCompilation(MakeArrayView(&Sequence, 1));
		Sequence->GetController().OpenBracket(FText::FromString(TEXT("MorphRig curves")), false);
	}
#endif
}

void UMorphImportLibrary::EndSequenceEdit(UAnimSequence* Sequence)
{
#if WITH_EDITOR
	if (Sequence)
	{
		Sequence->GetController().CloseBracket(false);
		UE::Anim::IAnimSequenceCompilingManager::FinishCompilation(MakeArrayView(&Sequence, 1));
	}
#endif
}

int32 UMorphImportLibrary::ForgetImportSources(UObject* Asset)
{
	int32 Replaced = 0;
#if WITH_EDITORONLY_DATA
	if (!Asset)
	{
		return Replaced;
	}
	TArray<UObject*> Objects;
	GetObjectsWithPackage(Asset->GetPackage(), Objects);
	for (UObject* Object : Objects)
	{
		for (TFieldIterator<FObjectPropertyBase> It(Object->GetClass()); It; ++It)
		{
			UClass* Class = It->PropertyClass;
			if (!Class || !Class->IsChildOf(UAssetImportData::StaticClass()))
			{
				continue;
			}
			UObject* Old = It->GetObjectPropertyValue_InContainer(Object);
			if (!Old)
			{
				continue;
			}
			// an empty record of the declared class: editor code expects the pointer to stay valid
			UObject* Empty = Class->HasAnyClassFlags(CLASS_Abstract) ? nullptr : NewObject<UObject>(Object, Class);
			It->SetObjectPropertyValue_InContainer(Object, Empty);
			Old->Rename(nullptr, GetTransientPackage(), REN_DontCreateRedirectors | REN_NonTransactional);
			++Replaced;
		}
	}
#if WITH_EDITOR
	if (USkeletalMesh* Mesh = Cast<USkeletalMesh>(Asset))
	{
		for (int32 LOD = 0; LOD < Mesh->GetLODNum(); ++LOD)
		{
			FSkeletalMeshLODInfo* Info = Mesh->GetLODInfo(LOD);
			if (Info && !Info->SourceImportFilename.IsEmpty())
			{
				Info->SourceImportFilename.Reset();
				++Replaced;
			}
		}
	}
#endif
	if (Replaced > 0)
	{
		Asset->MarkPackageDirty();
	}
#endif
	return Replaced;
}

FTransform UMorphImportLibrary::GetBoneComponentTransform(USkeletalMesh* Mesh, FName BoneName)
{
	FTransform Result = FTransform::Identity;
	if (!Mesh)
	{
		return Result;
	}
	const FReferenceSkeleton& Ref = Mesh->GetRefSkeleton();
	int32 Bone = Ref.FindBoneIndex(BoneName);
	while (Bone != INDEX_NONE)
	{
		Result *= Ref.GetRefBonePose()[Bone];
		Bone = Ref.GetParentIndex(Bone);
	}
	return Result;
}

bool UMorphImportLibrary::AddSocketFromComponentSpace(USkeletalMesh* Mesh, FName SocketName, FName BoneName, FVector Position, FVector Forward)
{
	if (!Mesh || Mesh->GetRefSkeleton().FindBoneIndex(BoneName) == INDEX_NONE)
	{
		return false;
	}
#if WITH_EDITOR
	const FTransform Bone = GetBoneComponentTransform(Mesh, BoneName);
	const FQuat Rotation = FRotationMatrix::MakeFromX(Forward.GetSafeNormal()).ToQuat();
	const FTransform Local = FTransform(Rotation, Position).GetRelativeTransform(Bone);
	USkeletalMeshSocket* Socket = NewObject<USkeletalMeshSocket>(Mesh, SocketName);
	Socket->SocketName = SocketName;
	Socket->BoneName = BoneName;
	Socket->RelativeLocation = Local.GetLocation();
	Socket->RelativeRotation = Local.Rotator();
	Socket->RelativeScale = FVector::OneVector;
	Mesh->AddSocket(Socket, false);
	Mesh->MarkPackageDirty();
	return true;
#else
	return false; // import helper, editor builds only
#endif
}

TArray<float> UMorphImportLibrary::SetLODScreenSizes(USkeletalMesh* Mesh, const TArray<float>& Sizes)
{
	TArray<float> Stored;
	if (!Mesh)
	{
		return Stored;
	}
	for (int32 LOD = 0; LOD < Mesh->GetLODNum(); ++LOD)
	{
		if (FSkeletalMeshLODInfo* Info = Mesh->GetLODInfo(LOD))
		{
			if (Sizes.IsValidIndex(LOD))
			{
				Info->ScreenSize = FPerPlatformFloat(Sizes[LOD]);
			}
			Stored.Add(Info->ScreenSize.Default);
		}
	}
	Mesh->MarkPackageDirty();
	return Stored;
}

TArray<FString> UMorphImportLibrary::DescribeSkeleton(USkeletalMesh* Mesh)
{
	TArray<FString> Out;
	if (!Mesh)
	{
		return Out;
	}
	const FReferenceSkeleton& Ref = Mesh->GetRefSkeleton();
	for (int32 i = 0; i < Ref.GetNum(); ++i)
	{
		const FName Name = Ref.GetBoneName(i);
		const FTransform T = GetBoneComponentTransform(Mesh, Name);
		const int32 Parent = Ref.GetParentIndex(i);
		Out.Add(FString::Printf(TEXT("%s,%s,%.3f,%.3f,%.3f"), *Name.ToString(),
			Parent == INDEX_NONE ? TEXT("") : *Ref.GetBoneName(Parent).ToString(), T.GetLocation().X, T.GetLocation().Y, T.GetLocation().Z));
	}
	return Out;
}
