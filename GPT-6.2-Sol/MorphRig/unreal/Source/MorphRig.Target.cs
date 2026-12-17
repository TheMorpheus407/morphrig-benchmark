using UnrealBuildTool;
public class MorphRigTarget : TargetRules
{
    public MorphRigTarget(TargetInfo target) : base(target)
    {
        Type = TargetType.Game;
        DefaultBuildSettings = BuildSettingsVersion.V7;
        IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;
        ExtraModuleNames.Add("MorphRig");
    }
}
