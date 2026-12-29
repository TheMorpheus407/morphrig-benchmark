using UnrealBuildTool;

public class MorphRigEditor : ModuleRules
{
	public MorphRigEditor(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "MorphRig" });
		PrivateDependencyModuleNames.AddRange(new string[] { "UnrealEd", "AnimationBlueprintLibrary", "Json", "JsonUtilities", "AssetTools", "AssetRegistry", "SkeletalMeshUtilitiesCommon", "MeshUtilities", "MaterialEditor", "SkeletalMeshEditor" });
		PublicIncludePaths.Add(ModuleDirectory);
	}
}
