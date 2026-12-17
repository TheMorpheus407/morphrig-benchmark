using UnrealBuildTool;
public class MorphRigEditorTarget : TargetRules
{
    public MorphRigEditorTarget(TargetInfo target) : base(target)
    {
        Type = TargetType.Editor;
        DefaultBuildSettings = BuildSettingsVersion.V7;
        IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;
        ExtraModuleNames.Add("MorphRig");
    }
}
