// Runtime loader for animation_manifest.json and face_rig.json.
#include "MorphRigManifest.h"

#include "Animation/AnimSequence.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "Dom/JsonObject.h"

DEFINE_LOG_CATEGORY_STATIC(LogMorphRigManifest, Log, All);

namespace MorphRigManifestPrivate
{
	static const TCHAR* DataFileName = TEXT("animation_manifest.json");
	static const TCHAR* FaceFileName = TEXT("face_rig.json");

	static bool ReadJson(const FString& Path, FString& OutText)
	{
		if (!FPaths::FileExists(Path))
		{
			return false;
		}
		return FFileHelper::LoadFileToString(OutText, *Path);
	}

	static bool ParseJson(const FString& Text, TSharedPtr<FJsonObject>& OutObject, FString& OutError)
	{
		const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(Text);
		return FJsonSerializer::Deserialize(Reader, OutObject) && OutObject.IsValid();
	}
}

UMorphRigManifest* UMorphRigManifest::Get()
{
	static UMorphRigManifest* Instance = nullptr;
	if (!Instance)
	{
		Instance = NewObject<UMorphRigManifest>(GetTransientPackage(), NAME_None, RF_Transient);
		Instance->AddToRoot();
		Instance->LoadFromDisk();
	}
	return Instance;
}

UMorphRigManifest* UMorphRigManifest::Reload()
{
	UMorphRigManifest* Instance = Get();
	Instance->LoadFromDisk();
	return Instance;
}

FString UMorphRigManifest::ResolveDataPath(const TCHAR* FileName) const
{
	const TArray<FString> Candidates =
	{
		FPaths::ProjectContentDir() / TEXT("Data") / FileName,
		FPaths::ProjectDir() / TEXT("Content") / TEXT("Data") / FileName,
		FPaths::ProjectDir() / TEXT("Data") / FileName,
		FPaths::ProjectSavedDir() / TEXT("Data") / FileName,
	};
	for (const FString& Candidate : Candidates)
	{
		if (FPaths::FileExists(Candidate))
		{
			return FPaths::ConvertRelativePathToFull(Candidate);
		}
	}
	return FPaths::ConvertRelativePathToFull(Candidates[0]);
}

void UMorphRigManifest::LoadFromDisk()
{
	Clips.Reset();
	ClipById.Reset();
	FaceChannels.Reset();
	FacePresets.Reset();
	FaceVisemes.Reset();
	FaceSweeps.Reset();
	AdditiveBase = nullptr;
	MissingAssetCount = 0;

	ManifestPath = ResolveDataPath(MorphRigManifestPrivate::DataFileName);
	FaceRigPath = ResolveDataPath(MorphRigManifestPrivate::FaceFileName);

	FString Text;
	if (!MorphRigManifestPrivate::ReadJson(ManifestPath, Text))
	{
		UE_LOG(LogMorphRigManifest, Error, TEXT("MorphRig: animation manifest not found at %s - the animation controller will have no clips."), *ManifestPath);
	}
	else
	{
		ParseManifest(Text);
	}

	FString FaceText;
	if (MorphRigManifestPrivate::ReadJson(FaceRigPath, FaceText))
	{
		ParseFaceRig(FaceText);
	}
	else
	{
		UE_LOG(LogMorphRigManifest, Warning, TEXT("MorphRig: face rig not found at %s"), *FaceRigPath);
	}

	// Resolve the assets.  Missing assets are logged loudly but never fatal.
	for (FMorphRigClipMeta& Clip : Clips)
	{
		if (Clip.UnrealAsset.IsEmpty())
		{
			continue;
		}
		UAnimSequence* Seq = Cast<UAnimSequence>(StaticLoadObject(UAnimSequence::StaticClass(), nullptr, *Clip.UnrealAsset));
		if (!Seq)
		{
			++MissingAssetCount;
			UE_LOG(LogMorphRigManifest, Error, TEXT("MorphRig: clip '%s' asset missing: %s"), *Clip.Id, *Clip.UnrealAsset);
			continue;
		}
		Clip.Sequence = Seq;
	}

	// Face sweeps are addressed by channel name.
	for (const FMorphRigFaceChannel& Channel : FaceChannels)
	{
		const FString AssetPath = FString::Printf(TEXT("/Game/Operative/Face/face_%s"), *Channel.Name);
		UAnimSequence* Seq = Cast<UAnimSequence>(StaticLoadObject(UAnimSequence::StaticClass(), nullptr, *AssetPath));
		if (!Seq)
		{
			UE_LOG(LogMorphRigManifest, Warning, TEXT("MorphRig: face sweep asset missing for channel '%s' (%s)"), *Channel.Name, *AssetPath);
			continue;
		}
		FaceSweeps.Add(Channel.Name, Seq);
	}

	const FMorphRigClipMeta* Base = FindClip(TEXT("additive_base"));
	if (Base && Base->Sequence)
	{
		AdditiveBase = Base->Sequence;
	}

	UE_LOG(LogMorphRigManifest, Log, TEXT("MorphRig: manifest loaded %d clips (%d assets missing), %d face channels, %d presets, %d visemes"),
		Clips.Num(), MissingAssetCount, FaceChannels.Num(), FacePresets.Num(), FaceVisemes.Num());
}

void UMorphRigManifest::ParseManifest(const FString& Json)
{
	TSharedPtr<FJsonObject> Root;
	FString Error;
	if (!MorphRigManifestPrivate::ParseJson(Json, Root, Error))
	{
		UE_LOG(LogMorphRigManifest, Error, TEXT("MorphRig: could not parse animation manifest: %s"), *Error);
		return;
	}

	const TArray<TSharedPtr<FJsonValue>>* Entries = nullptr;
	if (!Root->TryGetArrayField(TEXT("clips"), Entries) || !Entries)
	{
		UE_LOG(LogMorphRigManifest, Error, TEXT("MorphRig: animation manifest has no 'clips' array"));
		return;
	}

	for (const TSharedPtr<FJsonValue>& Value : *Entries)
	{
		const TSharedPtr<FJsonObject>* ObjPtr = nullptr;
		if (!Value.IsValid() || !Value->TryGetObject(ObjPtr) || !ObjPtr) { continue; }
		const TSharedPtr<FJsonObject> Obj = *ObjPtr;

		FMorphRigClipMeta Clip;
		Obj->TryGetStringField(TEXT("id"), Clip.Id);
		Obj->TryGetStringField(TEXT("form"), Clip.Form);
		Obj->TryGetStringField(TEXT("root_motion"), Clip.RootMotion);
		Obj->TryGetStringField(TEXT("layer"), Clip.Layer);
		Obj->TryGetStringField(TEXT("unreal_asset"), Clip.UnrealAsset);
		Obj->TryGetStringField(TEXT("export_file"), Clip.ExportFile);
		Obj->TryGetNumberField(TEXT("duration_s"), Clip.DurationS);
		Obj->TryGetNumberField(TEXT("blend_in_s"), Clip.BlendInS);
		Obj->TryGetNumberField(TEXT("blend_out_s"), Clip.BlendOutS);
		Obj->TryGetNumberField(TEXT("nominal_speed_cm_s"), Clip.NominalSpeedCmS);
		Obj->TryGetBoolField(TEXT("loop"), Clip.bLoop);
		Obj->TryGetBoolField(TEXT("placeholder"), Clip.bPlaceholder);

		const TArray<TSharedPtr<FJsonValue>>* Events = nullptr;
		if (Obj->TryGetArrayField(TEXT("events"), Events) && Events)
		{
			for (const TSharedPtr<FJsonValue>& EventValue : *Events)
			{
				const TSharedPtr<FJsonObject>* EventObj = nullptr;
				if (!EventValue.IsValid() || !EventValue->TryGetObject(EventObj) || !EventObj) { continue; }
				const TSharedPtr<FJsonObject> EO = *EventObj;

				FMorphRigEvent Event;
				EO->TryGetStringField(TEXT("name"), Event.Name);
				EO->TryGetNumberField(TEXT("time_s"), Event.TimeS);

				const TSharedPtr<FJsonObject>* Data = nullptr;
				if (EO->TryGetObjectField(TEXT("data"), Data) && Data)
				{
					for (const auto& Pair : (*Data)->Values)
					{
						const FString Key(Pair.Key);
						FString ValueStr;
						if (Pair.Value.IsValid() && Pair.Value->TryGetString(ValueStr))
						{
							Event.Data.Add(Key, ValueStr);
						}
						else if (Pair.Value.IsValid() && Pair.Value->Type == EJson::Number)
						{
							Event.Data.Add(Key, FString::SanitizeFloat(Pair.Value->AsNumber()));
						}
					}
				}

				if (!Event.Name.IsEmpty())
				{
					Clip.Events.Add(Event);
				}
			}
		}

		if (Clip.Id.IsEmpty())
		{
			continue;
		}
		ClipById.Add(Clip.Id, Clip);
		Clips.Add(Clip);
	}
}

void UMorphRigManifest::ParseFaceRig(const FString& Json)
{
	TSharedPtr<FJsonObject> Root;
	FString Error;
	if (!MorphRigManifestPrivate::ParseJson(Json, Root, Error))
	{
		UE_LOG(LogMorphRigManifest, Error, TEXT("MorphRig: could not parse face rig: %s"), *Error);
		return;
	}

	const TArray<TSharedPtr<FJsonValue>>* Channels = nullptr;
	if (Root->TryGetArrayField(TEXT("channels"), Channels) && Channels)
	{
		for (const TSharedPtr<FJsonValue>& Value : *Channels)
		{
			const TSharedPtr<FJsonObject>* ObjPtr = nullptr;
			if (!Value.IsValid() || !Value->TryGetObject(ObjPtr) || !ObjPtr) { continue; }
			const TSharedPtr<FJsonObject> Obj = *ObjPtr;

			FMorphRigFaceChannel Channel;
			Obj->TryGetStringField(TEXT("name"), Channel.Name);
			Obj->TryGetNumberField(TEXT("min"), Channel.Min);
			Obj->TryGetNumberField(TEXT("max"), Channel.Max);
			Obj->TryGetStringField(TEXT("description"), Channel.Description);
			if (!Channel.Name.IsEmpty())
			{
				FaceChannels.Add(Channel);
			}
		}
	}

	auto ParseWeightMap = [this](const TSharedPtr<FJsonObject>& Parent, const TCHAR* Key, TMap<FString, FMorphRigFaceWeightMap>& OutMap)
	{
		const TSharedPtr<FJsonObject>* Group = nullptr;
		if (!Parent->TryGetObjectField(Key, Group) || !Group) { return; }
		for (const auto& Pair : (*Group)->Values)
		{
			const FString GroupKey(Pair.Key);
			const TSharedPtr<FJsonObject>* Weights = nullptr;
			if (!Pair.Value.IsValid() || !Pair.Value->TryGetObject(Weights) || !Weights) { continue; }
			FMorphRigFaceWeightMap ChannelMap;
			for (const auto& W : (*Weights)->Values)
			{
				if (W.Value.IsValid() && W.Value->Type == EJson::Number)
				{
					ChannelMap.Weights.Add(FString(W.Key), static_cast<float>(W.Value->AsNumber()));
				}
			}
			OutMap.Add(GroupKey, ChannelMap);
		}
	};

	ParseWeightMap(Root, TEXT("presets"), FacePresets);
	ParseWeightMap(Root, TEXT("visemes"), FaceVisemes);
}
