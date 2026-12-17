using UnrealBuildTool;
public class MorphRig : ModuleRules
{
    public MorphRig(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicDependencyModuleNames.AddRange(new[] { "Core", "CoreUObject", "Engine", "InputCore", "Json", "SlateCore", "Slate" });
    }
}
