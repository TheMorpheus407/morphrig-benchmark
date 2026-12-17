// Animation notify implementation.
#include "MorphRigAnimNotify.h"

#if WITH_EDITOR
#include "Engine/SkeletalMesh.h"
#include "Rendering/SkeletalMeshLODImporterData.h"
#include "Rendering/SkeletalMeshLODModel.h"
#include "Rendering/SkeletalMeshModel.h"
#include "Rendering/SkinWeightProfile.h"
#endif

#include "Animation/AnimSequence.h"
#include "Animation/AnimSequenceBase.h"
#include "Animation/AnimData/IAnimationDataModel.h"
#include "Animation/AnimTypes.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "Materials/MaterialInterface.h"

FString UMorphRigAnimNotify::GetNotifyName_Implementation() const
{
	return EventName.IsEmpty() ? TEXT("MorphRigEvent") : EventName;
}

int32 UMorphRigImportLibrary::AddEventNotifies(UAnimSequence* Sequence, const TArray<FMorphRigNotifySpec>& Specs)
{
#if WITH_EDITOR
	if (!Sequence || Specs.Num() == 0)
	{
		return 0;
	}

	int32 Written = 0;
	for (const FMorphRigNotifySpec& Spec : Specs)
	{
		if (Spec.EventName.IsEmpty())
		{
			continue;
		}

		UMorphRigAnimNotify* Notify = NewObject<UMorphRigAnimNotify>(Sequence);
		Notify->EventName = Spec.EventName;
		Notify->AddToRoot();

		FAnimNotifyEvent Event;
		Event.Notify = Notify;
		Event.NotifyStateClass = nullptr;
		Event.TriggerWeightThreshold = ZERO_ANIMWEIGHT_THRESH;
		Event.NotifyTriggerChance = 1.f;
		Event.MontageTickType = EMontageNotifyTickType::Queued;
		Event.SetTime(Spec.TimeS, EAnimLinkMethod::Absolute);
		Event.TriggerTimeOffset = 0.f;
		Event.EndTriggerTimeOffset = 0.f;
		Event.Duration = 0.f;
		Event.TrackIndex = 0;

		Sequence->Notifies.Add(Event);
		++Written;
	}

	Sequence->SortNotifies();
	Sequence->MarkPackageDirty();
	return Written;
#else
	return 0;
#endif
}

void UMorphRigImportLibrary::MarkAdditive(UAnimSequence* Sequence, UAnimSequence* BaseSequence)
{
#if WITH_EDITOR
	if (!Sequence)
	{
		return;
	}
	Sequence->AdditiveAnimType = EAdditiveAnimationType::AAT_LocalSpaceBase;
	Sequence->RefPoseType = EAdditiveBasePoseType::ABPT_AnimFrame;
	Sequence->RefFrameIndex = 0;
	if (BaseSequence)
	{
		Sequence->RefPoseSeq = BaseSequence;
	}
	Sequence->MarkPackageDirty();
#endif
}

void UMorphRigImportLibrary::SetRootMotionEnabled(UAnimSequence* Sequence, bool bEnabled)
{
#if WITH_EDITOR
	if (!Sequence)
	{
		return;
	}
	Sequence->bEnableRootMotion = bEnabled;
	Sequence->MarkPackageDirty();
#endif
}

TMap<FString, FVector> UMorphRigImportLibrary::GetBoneLocalPositions(const USkeleton* Skeleton, const TArray<FString>& BoneNames)
{
	TMap<FString, FVector> Result;
#if WITH_EDITOR
	if (!Skeleton)
	{
		return Result;
	}
	const FReferenceSkeleton& RefSkeleton = Skeleton->GetReferenceSkeleton();
	for (const FString& BoneName : BoneNames)
	{
		const int32 BoneIndex = RefSkeleton.FindBoneIndex(FName(*BoneName));
		if (BoneIndex == INDEX_NONE)
		{
			continue;
		}
		const FTransform& Local = RefSkeleton.GetRawRefBonePose()[BoneIndex];
		Result.Add(BoneName, Local.GetTranslation());
	}
#endif
	return Result;
}

TArray<FString> UMorphRigImportLibrary::GetMeshBoneNames(const USkeletalMesh* Mesh)
{
	TArray<FString> Result;
#if WITH_EDITOR
	if (!Mesh)
	{
		return Result;
	}
	const FReferenceSkeleton& RefSkeleton = Mesh->GetRefSkeleton();
	for (int32 Index = 0; Index < RefSkeleton.GetNum(); ++Index)
	{
		Result.Add(RefSkeleton.GetBoneName(Index).ToString());
	}
#endif
	return Result;
}

int32 UMorphRigImportLibrary::SetMeshMaterials(USkeletalMesh* Mesh, const TArray<UMaterialInterface*>& Materials, const TArray<FString>& SlotNames)
{
#if WITH_EDITOR
	if (!Mesh || Materials.Num() == 0)
	{
		return 0;
	}

	TArray<FSkeletalMaterial> Slots = Mesh->GetMaterials();
	while (Slots.Num() < Materials.Num())
	{
		FSkeletalMaterial NewSlot;
		NewSlot.MaterialSlotName = FName(*FString::Printf(TEXT("Slot_%d"), Slots.Num()));
		Slots.Add(NewSlot);
	}

	for (int32 Index = 0; Index < Materials.Num(); ++Index)
	{
		FSkeletalMaterial& Slot = Slots[Index];
		Slot.MaterialInterface = Materials[Index];
		if (SlotNames.IsValidIndex(Index) && !SlotNames[Index].IsEmpty())
		{
			Slot.MaterialSlotName = FName(*SlotNames[Index]);
		}
	}

	Mesh->SetMaterials(Slots);
	return Materials.Num();
#else
	return 0;
#endif
}

int32 UMorphRigImportLibrary::GetMeshLodCount(const USkeletalMesh* Mesh)
{
	if (!Mesh)
	{
		return 0;
	}
	return Mesh->GetLODNum();
}

TArray<float> UMorphRigImportLibrary::GetMeshLodScreenSizes(const USkeletalMesh* Mesh)
{
	TArray<float> Sizes;
	if (!Mesh)
	{
		return Sizes;
	}
	for (int32 Index = 0; Index < Mesh->GetLODNum(); ++Index)
	{
		const FSkeletalMeshLODInfo* Info = Mesh->GetLODInfo(Index);
		Sizes.Add(Info ? Info->ScreenSize.GetValue() : 0.f);
	}
	return Sizes;
}

int32 UMorphRigImportLibrary::GetAnimNumberOfKeys(const UAnimSequence* Sequence)
{
	if (!Sequence)
	{
		return 0;
	}
#if WITH_EDITOR
	const TScriptInterface<IAnimationDataModel> Model = Sequence->GetDataModelInterface();
	if (Model)
	{
		return Model->GetNumberOfKeys();
	}
#endif
	return Sequence->GetNumberOfSampledKeys();
}

namespace
{
	/** Component space transform of a reference pose bone. */
	FTransform ReferenceComponentTransform(const FReferenceSkeleton& RefSkeleton, int32 MeshBoneIndex)
	{
		FTransform CS = RefSkeleton.GetRefBonePose()[MeshBoneIndex];
		int32 Parent = RefSkeleton.GetParentIndex(MeshBoneIndex);
		int32 Guard = 0;
		while (Parent != INDEX_NONE && Guard++ < 256)
		{
			// Component space = local transform composed with the parent
			// component space (Unreal composes A * B as "apply A first, then B").
			CS = CS * RefSkeleton.GetRefBonePose()[Parent];
			Parent = RefSkeleton.GetParentIndex(Parent);
		}
		return CS;
	}
}

TMap<FString, FVector> UMorphRigImportLibrary::GetMeshBoneComponentPositions(const USkeletalMesh* Mesh, const TArray<FString>& BoneNames)
{
	TMap<FString, FVector> Result;
#if WITH_EDITOR
	if (!Mesh)
	{
		return Result;
	}
	const FReferenceSkeleton& RefSkeleton = Mesh->GetRefSkeleton();
	for (const FString& BoneName : BoneNames)
	{
		const int32 BoneIndex = RefSkeleton.FindBoneIndex(FName(*BoneName));
		if (BoneIndex == INDEX_NONE)
		{
			continue;
		}
		Result.Add(BoneName, ReferenceComponentTransform(RefSkeleton, BoneIndex).GetTranslation());
	}
#endif
	return Result;
}

float UMorphRigImportLibrary::GetMeshReferenceTopZ(const USkeletalMesh* Mesh)
{
	float TopZ = 0.f;
#if WITH_EDITOR
	if (!Mesh)
	{
		return 0.f;
	}
	const FReferenceSkeleton& RefSkeleton = Mesh->GetRefSkeleton();
	for (int32 Index = 0; Index < RefSkeleton.GetNum(); ++Index)
	{
		const float Z = ReferenceComponentTransform(RefSkeleton, Index).GetTranslation().Z;
		TopZ = FMath::Max(TopZ, Z);
	}
#endif
	return TopZ;
}

FString UMorphRigImportLibrary::GetMeshReferenceTopBone(const USkeletalMesh* Mesh)
{
	FString BoneName;
#if WITH_EDITOR
	if (!Mesh)
	{
		return BoneName;
	}
	const FReferenceSkeleton& RefSkeleton = Mesh->GetRefSkeleton();
	float TopZ = 0.f;
	for (int32 Index = 0; Index < RefSkeleton.GetNum(); ++Index)
	{
		const float Z = ReferenceComponentTransform(RefSkeleton, Index).GetTranslation().Z;
		if (Z > TopZ)
		{
			TopZ = Z;
			BoneName = RefSkeleton.GetBoneName(Index).ToString();
		}
	}
#endif
	return BoneName;
}

int32 UMorphRigImportLibrary::GetAnimAdditiveType(const UAnimSequence* Sequence)
{
	if (!Sequence)
	{
		return 0;
	}
	return static_cast<int32>(Sequence->GetAdditiveAnimType());
}

bool UMorphRigImportLibrary::GetAnimRootMotionEnabled(const UAnimSequence* Sequence)
{
	return Sequence ? Sequence->HasRootMotion() : false;
}

int32 UMorphRigImportLibrary::GetAnimNotifyCount(const UAnimSequence* Sequence)
{
	if (!Sequence)
	{
		return 0;
	}
	return Sequence->Notifies.Num();
}

int32 UMorphRigImportLibrary::BuildLodChain(USkeletalMesh* BaseMesh, const TArray<USkeletalMesh*>& LodMeshes)
{
#if WITH_EDITOR
	if (!BaseMesh)
	{
		return 0;
	}
	FSkeletalMeshModel* BaseModel = BaseMesh->GetImportedModel();
	if (!BaseModel)
	{
		return 0;
	}

	const FReferenceSkeleton& BaseSkeleton = BaseMesh->GetRefSkeleton();
	int32 Added = 0;

	for (USkeletalMesh* LodMesh : LodMeshes)
	{
		if (!LodMesh || LodMesh == BaseMesh)
		{
			continue;
		}
		FSkeletalMeshModel* LodModel = LodMesh->GetImportedModel();
		if (!LodModel || LodModel->LODModels.Num() == 0)
		{
			continue;
		}

		FSkeletalMeshLODModel* NewLod = FSkeletalMeshLODModel::CreateCopy(&LodModel->LODModels[0]);

		// The LOD was imported against its own skeleton: remap the bone
		// indices onto the base skeleton by bone name.
		const FReferenceSkeleton& LodSkeleton = LodMesh->GetRefSkeleton();
		auto RemapBone = [&LodSkeleton, &BaseSkeleton](FBoneIndexType BoneIndex) -> FBoneIndexType
		{
			const FName BoneName = LodSkeleton.GetBoneName(BoneIndex);
			const int32 BaseIndex = BaseSkeleton.FindBoneIndex(BoneName);
			return BaseIndex == INDEX_NONE ? (FBoneIndexType)0 : (FBoneIndexType)BaseIndex;
		};

		for (FBoneIndexType& ActiveBone : NewLod->ActiveBoneIndices)
		{
			ActiveBone = RemapBone(ActiveBone);
		}
		for (FSkelMeshSection& Section : NewLod->Sections)
		{
			for (FBoneIndexType& BoneMapIndex : Section.BoneMap)
			{
				BoneMapIndex = RemapBone(BoneMapIndex);
			}
		}
		for (FBoneIndexType& RequiredBone : NewLod->RequiredBones)
		{
			RequiredBone = RemapBone(RequiredBone);
		}

		// The skin weight profiles carry bone indices as well and have to use
		// the profile name of the base mesh.
		if (NewLod->SkinWeightProfiles.Num() > 0)
		{
			FName BaseProfileName = NAME_None;
			if (BaseModel->LODModels.Num() > 0 && BaseModel->LODModels[0].SkinWeightProfiles.Num() > 0)
			{
				BaseProfileName = BaseModel->LODModels[0].SkinWeightProfiles.CreateConstIterator()->Key;
			}
			TMap<FName, FImportedSkinWeightProfileData> Remapped;
			for (const TPair<FName, FImportedSkinWeightProfileData>& Pair : NewLod->SkinWeightProfiles)
			{
				FImportedSkinWeightProfileData Data = Pair.Value;
				for (FRawSkinWeight& Weight : Data.SkinWeights)
				{
					for (int32 Influence = 0; Influence < MAX_TOTAL_INFLUENCES; ++Influence)
					{
						Weight.InfluenceBones[Influence] = RemapBone(Weight.InfluenceBones[Influence]);
					}
				}
				for (SkeletalMeshImportData::FVertInfluence& Influence : Data.SourceModelInfluences)
				{
					Influence.BoneIndex = RemapBone(Influence.BoneIndex);
				}
				Remapped.Add(BaseProfileName != NAME_None ? BaseProfileName : Pair.Key, MoveTemp(Data));
			}
			NewLod->SkinWeightProfiles = MoveTemp(Remapped);
		}

		// Move the LOD geometry from the LOD reference pose into the base pose.
		const FMatrix44f LodToBase = FMatrix44f(LodMesh->GetRefPoseMatrix(0).InverseFast() * BaseMesh->GetRefPoseMatrix(0));
		for (FSkelMeshSection& Section : NewLod->Sections)
		{
			for (FSoftSkinVertex& Vertex : Section.SoftVertices)
			{
				Vertex.Position = LodToBase.TransformPosition(Vertex.Position);
				Vertex.TangentX = LodToBase.TransformVector(Vertex.TangentX);
				Vertex.TangentY = LodToBase.TransformVector(Vertex.TangentY);
				Vertex.TangentZ = LodToBase.TransformVector(Vertex.TangentZ);
			}
		}

		BaseModel->LODModels.Add(NewLod);

		FSkeletalMeshLODInfo& LodInfo = BaseMesh->AddLODInfo();
		LodInfo.ScreenSize = FPerPlatformFloat(Added == 0 ? 0.5f : 0.2f);
		LodInfo.LODHysteresis = 0.02f;
		LodInfo.bImportWithBaseMesh = true;
		++Added;
	}

	if (Added > 0)
	{
		BaseMesh->Build();
		BaseMesh->MarkPackageDirty();
	}
	return Added;
#else
	return 0;
#endif
}

TMap<FString, FVector> UMorphRigImportLibrary::GetMeshBoneLocalPositions(const USkeletalMesh* Mesh, const TArray<FString>& BoneNames)
{
	TMap<FString, FVector> Result;
#if WITH_EDITOR
	if (!Mesh)
	{
		return Result;
	}
	const FReferenceSkeleton& RefSkeleton = Mesh->GetRefSkeleton();
	for (const FString& BoneName : BoneNames)
	{
		const int32 BoneIndex = RefSkeleton.FindBoneIndex(FName(*BoneName));
		if (BoneIndex == INDEX_NONE)
		{
			continue;
		}
		const FTransform& Local = RefSkeleton.GetRawRefBonePose()[BoneIndex];
		Result.Add(BoneName, Local.GetTranslation());
	}
#endif
	return Result;
}
