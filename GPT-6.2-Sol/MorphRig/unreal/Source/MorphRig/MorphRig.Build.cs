using UnrealBuildTool;
public class MorphRig : ModuleRules
{
    public MorphRig(ReadOnlyTargetRules target) : base(target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicDependencyModuleNames.AddRange(new[] {
            "Core", "CoreUObject", "Engine", "InputCore", "Json", "AnimGraphRuntime",
            "AnimationCore", "Slate", "SlateCore", "ApplicationCore"
        });
    }
}
