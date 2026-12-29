#include "MorphRigEditorLibrary.h"
#include "OperativeClipSet.h"
#include "Animation/AnimSequence.h"
#include "Animation/Skeleton.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/SkeletalMeshSocket.h"
#include "Engine/Texture2D.h"
#include "EditorFramework/AssetImportData.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "UObject/UObjectHash.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "Rendering/SkeletalMeshLODRenderData.h"
#include "Misc/FileHelper.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

static TSharedPtr<FJsonObject> ReadJson(const FString& Path)
{
	FString Text; TSharedPtr<FJsonObject> Root;
	if (!FFileHelper::LoadFileToString(Text, *Path)) { UE_LOG(LogTemp, Error, TEXT("cannot read %s"), *Path); return nullptr; }
	const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
	FJsonSerializer::Deserialize(Reader, Root);
	return Root;
}

static void ReadKeys(const TSharedPtr<FJsonObject>& Curves, const TCHAR* Name, FOperativeKeys& Out)
{
	Out.Keys.Reset();
	const TArray<TSharedPtr<FJsonValue>>* A;
	if (!Curves.IsValid() || !Curves->TryGetArrayField(Name, A)) return;
	for (const TSharedPtr<FJsonValue>& V : *A)
	{
		const TArray<TSharedPtr<FJsonValue>>& P = V->AsArray();
		if (P.Num() >= 2) Out.Keys.Add(FVector2f(float(P[0]->AsNumber() / 30.0), float(P[1]->AsNumber())));
	}
}

int32 UMorphRigEditorLibrary::BuildClipSet(UOperativeClipSet* Set, const FString& ManifestJson, const FString& FaceMapJson, const FString& AnimationFolder)
{
	const TSharedPtr<FJsonObject> M = ReadJson(ManifestJson), F = ReadJson(FaceMapJson);
	if (!Set || !M.IsValid() || !F.IsValid()) return 0;
	Set->Modify(); Set->Clips.Reset();
	auto AddClips = [&](const TArray<TSharedPtr<FJsonValue>>& List)
	{
		for (const TSharedPtr<FJsonValue>& V : List)
		{
			const TSharedPtr<FJsonObject> O = V->AsObject(); FOperativeClip C;
			const FString Id = O->GetStringField(TEXT("id")), Form = O->GetStringField(TEXT("form"));
			C.Id = *Id; C.Form = Form == TEXT("loop") ? EOperativeClipForm::Loop : Form == TEXT("additive") ? EOperativeClipForm::Additive : Form == TEXT("pose") ? EOperativeClipForm::Pose : EOperativeClipForm::OneShot;
			C.Sequence = LoadObject<UAnimSequence>(nullptr, *FString::Printf(TEXT("%s/A_%s.A_%s"), *AnimationFolder, *Id, *Id));
			C.Group = *O->GetStringField(TEXT("group")); C.Layer = *O->GetStringField(TEXT("intended_layer")); C.Description = O->GetStringField(TEXT("description"));
			C.EntryState = O->GetStringField(TEXT("entry_state")); C.ExitState = O->GetStringField(TEXT("exit_state")); C.InterruptRule = O->GetStringField(TEXT("interrupt_rule"));
			C.Frames = int32(O->GetNumberField(TEXT("frames"))); C.Duration = C.Form == EOperativeClipForm::Pose ? 1.f / 30.f : C.Frames / 30.f;
			C.bRootMotion = O->GetStringField(TEXT("root_motion")) == TEXT("root_motion"); C.Speed = float(O->GetNumberField(TEXT("nominal_speed_cm_s")));
			const TSharedPtr<FJsonObject>* Cu = nullptr; const TSharedPtr<FJsonObject> Curves = O->TryGetObjectField(TEXT("curves"), Cu) ? *Cu : nullptr;
			ReadKeys(Curves, TEXT("speed_curve"), C.SpeedCurve); ReadKeys(Curves, TEXT("speed_curve_back"), C.SpeedCurveBack); ReadKeys(Curves, TEXT("yaw_curve"), C.YawCurve); ReadKeys(Curves, TEXT("dissolve"), C.DissolveCurve);
			const TSharedPtr<FJsonObject>* Aim = nullptr;
			if (Curves.IsValid() && Curves->TryGetObjectField(TEXT("aim"), Aim)) C.AimYawPitch = FVector2f(float((*Aim)->GetNumberField(TEXT("yaw"))), float((*Aim)->GetNumberField(TEXT("pitch"))));
			const TSharedPtr<FJsonObject>* Co = nullptr;
			if (O->TryGetObjectField(TEXT("planted_foot_intervals_frames"), Co))
				for (int32 s = 0; s < 2; ++s)
				{
					const TArray<TSharedPtr<FJsonValue>>* A;
					if ((*Co)->TryGetArrayField(s ? TEXT("r") : TEXT("l"), A)) for (const TSharedPtr<FJsonValue>& R : *A) (s ? C.ContactR : C.ContactL).Add(FVector2f(float(R->AsArray()[0]->AsNumber() / 30.0), float(R->AsArray()[1]->AsNumber() / 30.0)));
				}
			if (!C.Sequence) UE_LOG(LogTemp, Error, TEXT("clip %s has no sequence"), *Id);
			Set->Clips.Add(C);
		}
	};
	AddClips(M->GetArrayField(TEXT("clips")));
	const int32 Count = Set->Clips.Num();
	const TArray<TSharedPtr<FJsonValue>>* Extra; if (M->TryGetArrayField(TEXT("extra_deformation_tests"), Extra)) AddClips(*Extra);

	Set->FaceShapes.Reset(); for (const TSharedPtr<FJsonValue>& V : F->GetArrayField(TEXT("shapes"))) Set->FaceShapes.Add(*V->AsString());
	Set->JawMaxDegrees = float(F->GetNumberField(TEXT("jaw_max_deg")));
	const TSharedPtr<FJsonObject> T = F->GetObjectField(TEXT("tongue")); Set->TongueUpDegrees.Reset();
	for (const TSharedPtr<FJsonValue>& V : T->GetArrayField(TEXT("up_deg"))) Set->TongueUpDegrees.Add(float(V->AsNumber()));
	Set->TongueOutCm = float(T->GetNumberField(TEXT("out_cm"))); Set->TongueBackCm = float(T->GetNumberField(TEXT("back_cm")));
	auto Poses = [&](const TCHAR* Field, TMap<FName, FOperativeFacePose>& Out)
	{
		Out.Reset();
		for (const auto& P : F->GetObjectField(Field)->Values)
		{
			FOperativeFacePose& Q = Out.Add(FName(*FString(P.Key)));
			for (const auto& S : P.Value->AsObject()->Values) if (S.Value->Type == EJson::Number) Q.Values.Add(FName(*FString(S.Key)), float(S.Value->AsNumber()));
		}
	};
	Poses(TEXT("visemes"), Set->Visemes); Poses(TEXT("expressions"), Set->Expressions);
	Set->Prepare(); Set->MarkPackageDirty();
	return Count;
}

TArray<FString> UMorphRigEditorLibrary::BuildSockets(USkeletalMesh* Mesh, const FString& SkeletonJson)
{
	TArray<FString> Out; const TSharedPtr<FJsonObject> J = ReadJson(SkeletonJson); if (!Mesh || !J.IsValid()) return Out;
	const FReferenceSkeleton& R = Mesh->GetRefSkeleton(); TArray<FTransform> CS;
	for (int32 i = 0; i < R.GetNum(); ++i) { const int32 P = R.GetParentIndex(i); CS.Add(P == INDEX_NONE ? R.GetRefBonePose()[i] : R.GetRefBonePose()[i] * CS[P]); }
	TArray<TObjectPtr<USkeletalMeshSocket>>& List = Mesh->GetMeshOnlySocketList(); List.Reset();
	auto Vec = [](const TSharedPtr<FJsonObject>& O, const TCHAR* N) { const TArray<TSharedPtr<FJsonValue>>& A = O->GetArrayField(N); return FVector(A[0]->AsNumber(), A[1]->AsNumber(), A[2]->AsNumber()); };
	for (const TSharedPtr<FJsonValue>& V : J->GetArrayField(TEXT("sockets")))
	{
		const TSharedPtr<FJsonObject> O = V->AsObject(); const FName Bone(*O->GetStringField(TEXT("bone"))); const int32 B = R.FindBoneIndex(Bone); if (B == INDEX_NONE) { Out.Add(O->GetStringField(TEXT("name")) + TEXT(";missing bone")); continue; }
		const FTransform C(FRotationMatrix::MakeFromXZ(Vec(O, TEXT("axis_x")), Vec(O, TEXT("axis_z"))).ToQuat(), Vec(O, TEXT("component_position_cm")));
		const FTransform L = C.GetRelativeTransform(CS[B]);
		USkeletalMeshSocket* S = NewObject<USkeletalMeshSocket>(Mesh); S->SocketName = *O->GetStringField(TEXT("name")); S->BoneName = Bone; S->RelativeLocation = L.GetLocation(); S->RelativeRotation = L.Rotator(); S->RelativeScale = FVector::OneVector; Mesh->AddSocket(S, false);
		Out.Add(FString::Printf(TEXT("%s;%s;%.4f"), *S->SocketName.ToString(), *Bone.ToString(), ((FTransform(S->RelativeRotation, S->RelativeLocation) * CS[B]).GetLocation() - C.GetLocation()).Size()));
	}
	Mesh->MarkPackageDirty(); return Out;
}

TArray<FString> UMorphRigEditorLibrary::DescribeSkeleton(USkeletalMesh* Mesh)
{
	TArray<FString> Out; if (!Mesh) return Out; const FReferenceSkeleton& R = Mesh->GetRefSkeleton(); TArray<FTransform> CS;
	for (int32 i = 0; i < R.GetNum(); ++i)
	{
		const int32 P = R.GetParentIndex(i); CS.Add(P == INDEX_NONE ? R.GetRefBonePose()[i] : R.GetRefBonePose()[i] * CS[P]); const FVector L = CS[i].GetLocation(); const FQuat Q = CS[i].GetRotation();
		Out.Add(FString::Printf(TEXT("%s;%s;%.4f;%.4f;%.4f;%.6f;%.6f;%.6f;%.6f"), *R.GetBoneName(i).ToString(), P == INDEX_NONE ? TEXT("") : *R.GetBoneName(P).ToString(), L.X, L.Y, L.Z, Q.X, Q.Y, Q.Z, Q.W));
	}
	return Out;
}

void UMorphRigEditorLibrary::FlagMorphCurves(USkeletalMesh* Mesh, const TArray<FName>& Names)
{
	if (!Mesh || !Mesh->GetSkeleton()) return; USkeleton* S = Mesh->GetSkeleton();
	for (const FName& N : Names) { S->AddCurveMetaData(N); S->SetCurveMetaDataMorphTarget(N, true); }
	S->MarkPackageDirty();
}

TArray<FString> UMorphRigEditorLibrary::DescribeLods(USkeletalMesh* Mesh)
{
	TArray<FString> Out; if (!Mesh || !Mesh->GetResourceForRendering()) return Out;
	for (int32 i = 0; i < Mesh->GetResourceForRendering()->LODRenderData.Num(); ++i)
	{
		const FSkeletalMeshLODRenderData& L = Mesh->GetResourceForRendering()->LODRenderData[i]; int32 Tris = 0, Inf = 0;
		for (const FSkelMeshRenderSection& S : L.RenderSections) { Tris += S.NumTriangles; Inf = FMath::Max(Inf, S.MaxBoneInfluences); }
		Out.Add(FString::Printf(TEXT("%d;%d;%d;%d;%d;%d"), i, Tris, L.GetNumVertices(), L.RenderSections.Num(), Inf, L.ActiveBoneIndices.Num()));
	}
	return Out;
}

void UMorphRigEditorLibrary::SetLodScreenSizes(USkeletalMesh* Mesh, const TArray<float>& Sizes)
{
	if (!Mesh) return;
	for (int32 i = 0; i < Sizes.Num() && i < Mesh->GetLODNum(); ++i) if (FSkeletalMeshLODInfo* L = Mesh->GetLODInfo(i)) { L->ScreenSize = FPerPlatformFloat(Sizes[i]); L->LODHysteresis = .02f; }
	Mesh->MarkPackageDirty();
}

int64 UMorphRigEditorLibrary::TextureBytes(UTexture2D* Texture) { return Texture ? int64(Texture->CalcTextureMemorySizeEnum(TMC_AllMips)) : 0; }

void UMorphRigEditorLibrary::SetLocalAdditive(UAnimSequence* Sequence)
{
	if (!Sequence) return;
	Sequence->Modify(); Sequence->AdditiveAnimType = AAT_LocalSpaceBase; Sequence->RefPoseType = ABPT_AnimFrame; Sequence->RefPoseSeq = Sequence; Sequence->RefFrameIndex = 0; Sequence->PostEditChange(); Sequence->MarkPackageDirty();
}

int32 UMorphRigEditorLibrary::MakeImportPathsRelative(UObject* Asset)
{
	if (!Asset) return 0; FString File; if (!FPackageName::TryConvertLongPackageNameToFilename(Asset->GetOutermost()->GetName(), File, FPackageName::GetAssetPackageExtension())) return 0;
	const FString Dir = FPaths::ConvertRelativePathToFull(FPaths::GetPath(File)) / TEXT(""); int32 Count = 0;
	auto Full = [&](const FString& P) { if (!FPaths::IsRelative(P)) return P; const FString A = FPaths::ConvertRelativePathToFull(Dir, P); return FPaths::FileExists(A) ? A : FPaths::ConvertRelativePathToFull(P); };          // the engine writes paths relative to its own binaries
	auto Fix = [&](FString& Path) { if (Path.IsEmpty()) return; FString Rel = Full(Path); if (FPaths::MakePathRelativeTo(Rel, *Dir) && Rel != Path) { Path = Rel; ++Count; } };
	if (UTexture* T = Cast<UTexture>(Asset)) if (T->AssetImportData && T->AssetImportData->GetClass() != UAssetImportData::StaticClass())
	{	// the texture importer keeps a full record of its run, including machine paths: a plain file link is all that reimport needs
		const FString Src = Full(T->AssetImportData->GetFirstFilename()); UAssetImportData* N = NewObject<UAssetImportData>(T, TEXT("SourceLink")); N->Update(Src); T->AssetImportData = N; ++Count;
	}
	TArray<UObject*> Subs; GetObjectsWithOuter(Asset, Subs, true); for (UObject* O : Subs) if (UAssetImportData* D = Cast<UAssetImportData>(O)) for (FAssetImportInfo::FSourceFile& S : D->SourceData.SourceFiles) Fix(S.RelativeFilename);
	if (USkeletalMesh* M = Cast<USkeletalMesh>(Asset)) for (int32 i = 0; i < M->GetLODNum(); ++i) if (FSkeletalMeshLODInfo* L = M->GetLODInfo(i)) Fix(L->SourceImportFilename);
	if (Count) Asset->MarkPackageDirty();
	return Count;
}
