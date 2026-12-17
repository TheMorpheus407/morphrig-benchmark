#pragma once

#include "Containers/Ticker.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "GameFramework/HUD.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMisc.h"
#include "ImageCore.h"
#include "ImageUtils.h"
#include "InputKeyEventArgs.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "UnrealClient.h"

// Opt-in local transport for display servers without a Vulkan presentation surface.
// The rendered viewport, game time, audio, character simulation and input handling stay in UE.
class FMorphViewportBridge
{
public:
    void Start()
    {
        if (!FParse::Value(FCommandLine::Get(), TEXT("MorphDisplay="), Directory) || Directory.IsEmpty())
        {
            return;
        }
        Directory = FPaths::ConvertRelativePathToFull(Directory);
        IFileManager::Get().MakeDirectory(*Directory, true);
        CaptureDelegate = UGameViewportClient::OnScreenshotCaptured().AddRaw(this, &FMorphViewportBridge::OnFrame);
        Ticker = FTSTicker::GetCoreTicker().AddTicker(
            FTickerDelegate::CreateRaw(this, &FMorphViewportBridge::Tick));
        UE_LOG(LogTemp, Display, TEXT("MORPH DISPLAY local viewport ready, %s"), *Directory);
    }

    void Stop()
    {
        if (Ticker.IsValid())
        {
            FTSTicker::GetCoreTicker().RemoveTicker(Ticker);
            UGameViewportClient::OnScreenshotCaptured().Remove(CaptureDelegate);
        }
    }

private:
    bool Tick(float)
    {
        UGameViewportClient* Client = GEngine ? GEngine->GameViewport : nullptr;
        if (!Client || !Client->Viewport || !Client->GetWorld() || !Client->GetWorld()->IsGameWorld())
        {
            return true;
        }
        // Each atomically published input batch is consumed exactly once and in key order.
        for (int32 Count = 0; Count < 16; ++Count)
        {
            const FString Path = Directory / FString::Printf(TEXT("input-%08d.txt"), NextBatch);
            if (!IFileManager::Get().FileExists(*Path))
            {
                break;
            }
            FString Text;
            if (!FFileHelper::LoadFileToString(Text, *Path))
            {
                break;
            }
            TArray<FString> Lines;
            Text.ParseIntoArrayLines(Lines);
            for (const FString& Line : Lines)
            {
                Dispatch(*Client, Line);
            }
            ++NextBatch;
            IFileManager::Get().Delete(*Path);
        }
        const double Now = FPlatformTime::Seconds();
        if (Now >= NextFrame && !FScreenshotRequest::IsScreenshotRequested())
        {
            NextFrame = Now + 1.0 / 30.0;
            FScreenshotRequest::RequestScreenshot(false);
        }
        return true;
    }

    void Dispatch(UGameViewportClient& Client, const FString& Line)
    {
        TArray<FString> Fields;
        Line.ParseIntoArrayWS(Fields);
        if (Fields.IsEmpty())
        {
            return;
        }
        const FString& Op = Fields[0];
        if (Op == TEXT("quit"))
        {
            FPlatformMisc::RequestExit(false);
        }
        else if (Op == TEXT("char") && Fields.Num() == 2)
        {
            Client.InputChar(Client.Viewport, 0, static_cast<TCHAR>(FCString::Atoi(*Fields[1])));
        }
        else if ((Op == TEXT("down") || Op == TEXT("up")) && Fields.Num() == 2)
        {
            const FKey Key{FName(*Fields[1])};
            if (Key.IsValid())
            {
                Client.InputKey(FInputKeyEventArgs(Client.Viewport, FInputDeviceId::CreateFromInternalId(0),
                    Key, Op == TEXT("down") ? IE_Pressed : IE_Released, FPlatformTime::Cycles64()));
            }
        }
        else if (Op == TEXT("click") && Fields.Num() == 3)
        {
            APlayerController* Player = Client.GetWorld()->GetFirstPlayerController();
            if (Player && Player->GetHUD())
            {
                const FIntPoint Size = Client.Viewport->GetSizeXY();
                const FVector2D Pos(FMath::Clamp(FCString::Atod(*Fields[1]), 0., 1.) * Size.X,
                                    FMath::Clamp(FCString::Atod(*Fields[2]), 0., 1.) * Size.Y);
                Player->GetHUD()->UpdateAndDispatchHitBoxClickEvents(Pos, IE_Pressed);
            }
        }
    }

    void OnFrame(int32 Width, int32 Height, const TArray<FColor>& Pixels)
    {
        if (Width < 1 || Height < 1 || Pixels.Num() != Width * Height)
        {
            return;
        }
        TArray64<uint8> Encoded;
        if (!FImageUtils::CompressImage(Encoded, TEXT("jpg"), FImageView(Pixels.GetData(), Width, Height), 88))
        {
            return;
        }
        const FString Staging = Directory / TEXT("frame.partial");
        if (FFileHelper::SaveArrayToFile(Encoded, *Staging))
        {
            IFileManager::Get().Move(*(Directory / TEXT("frame.jpg")), *Staging, true);
        }
    }

    FString Directory;
    FTSTicker::FDelegateHandle Ticker;
    FDelegateHandle CaptureDelegate;
    int32 NextBatch = 1;
    double NextFrame = 0;
};
