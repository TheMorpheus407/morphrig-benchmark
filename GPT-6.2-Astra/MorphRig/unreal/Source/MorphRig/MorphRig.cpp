#include "Modules/ModuleManager.h"
#include "ViewportBridge.h"
#if WITH_EDITOR
#include "Editor/EditorPerProjectUserSettings.h"
#include "Misc/Paths.h"
#endif

class FMorphRigModule : public FDefaultGameModuleImpl {
    FMorphViewportBridge DisplayBridge;
public:
    virtual void StartupModule() override {
        DisplayBridge.Start();
#if WITH_EDITOR
        FString SourceRoot=FPaths::ConvertRelativePathToFull(FPaths::ProjectDir()/TEXT(".."));
        FPaths::CollapseRelativeDirectories(SourceRoot);
        GetMutableDefault<UEditorPerProjectUserSettings>()->DataSourceFolder.Path=SourceRoot;
#endif
    }
    virtual void ShutdownModule() override { DisplayBridge.Stop(); }
};
IMPLEMENT_PRIMARY_GAME_MODULE(FMorphRigModule, MorphRig, "MorphRig");
