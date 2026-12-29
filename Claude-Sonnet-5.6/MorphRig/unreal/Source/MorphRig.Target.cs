using UnrealBuildBase;
using UnrealBuildTool;

public class MorphRigTarget : TargetRules
{
	public MorphRigTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.V7;
		IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;
		ExtraModuleNames.Add("MorphRig");

		if (Target.Platform == UnrealTargetPlatform.Linux)
		{
			// Assertion messages in engine headers embed __FILE__: keep the build machine's engine directory out of
			// the binary. This only reaches the modules compiled for this project (the engine is prebuilt).
			bOverrideBuildEnvironment = true;
			AdditionalCompilerArguments = "-ffile-prefix-map=" + Unreal.EngineDirectory.ParentDirectory!.FullName + "/=";
		}
	}
}
