using UnrealBuildTool;
public class MorphRig : ModuleRules
{
    public MorphRig(ReadOnlyTargetRules Target) : base(Target)
    {
        PrivateDependencyModuleNames.Add("ImageCore");
        if (Target.bBuildEditor) PrivateDependencyModuleNames.Add("UnrealEd");
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicDependencyModuleNames.AddRange(new[] {
            "Core", "CoreUObject", "Engine", "InputCore", "AnimationCore", "Json"
        });
    }
}
