#include "Studio.h"
#include "CanvasItem.h"
#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Styling/CoreStyle.h"

namespace
{
FLinearColor InkColor(const TCHAR *Hex, double Alpha = 1)
{
    auto C = FLinearColor::FromSRGBColor(FColor::FromHex(Hex));
    C.A = Alpha;
    return C;
}
FString DisplayName(FString Id)
{
    return Id.Replace(TEXT("_"), TEXT(" ")).ToUpper();
}
} // namespace

void AStudioHUD::DrawHUD()
{
    Super::DrawHUD();
    auto *Host = GetWorld()->GetAuthGameMode<AStudioMode>();
    if (!Canvas || !Host || !Host->Stage)
        return;
    auto &S = *Host->Stage;
    if (!S.bHud)
        return;
    const float K = FMath::Min(Canvas->SizeX / 1920.f, Canvas->SizeY / 1080.f);
    if (K < .01f)
        return;
    const double W = Canvas->SizeX / K, H = Canvas->SizeY / K;
    const auto Black = InkColor(TEXT("0B141D"), .975), Panel = InkColor(TEXT("101D27"), .95),
               Soft = InkColor(TEXT("263845")), Bright = InkColor(TEXT("F3F8F9")), Muted = InkColor(TEXT("AAC1CE")),
               Mint = S.Accent(), Warm = InkColor(TEXT("FFD38A"));
    auto Box = [&](double X, double Y, double Width, double Height, FLinearColor C)
    { DrawRect(C, X * K, Y * K, Width * K, Height * K); };
    auto Line = [&](double X, double Y, double X2, double Y2, FLinearColor C, double Weight = 2)
    { DrawLine(X * K, Y * K, X2 * K, Y2 * K, C, K * Weight); };
    auto Label = [&](double X, double Y, FString Text, FLinearColor C, int Size = 13, bool Bold = false)
    {
        auto Font = FCoreStyle::GetDefaultFontStyle(Bold ? TEXT("Bold") : TEXT("Regular"),
                                                    FMath::Max(7, FMath::RoundToInt(Size * K)));
        FCanvasTextItem Item({FMath::RoundToDouble(X * K), FMath::RoundToDouble(Y * K)}, FText::FromString(Text), Font,
                             C);
        Item.Font = GEngine->GetMediumFont();
        Canvas->DrawItem(Item);
    };
    if (!S.bReady)
    {
        Box(0, 0, W, H, Black);
        Label(80, 100, "MORPHRIG    /    LOAD ERROR", Warm, 23, true);
        Label(80, 168, "Unit or motion catalog missing. See Saved/Logs/MorphRig.log", Bright, 15);
        return;
    }
    float MX = -1, MY = -1;
    S.PC->GetMousePosition(MX, MY);
    MX /= K;
    MY /= K;
    auto Hover = [&](double X, double Y, double Width, double Height)
    { return MX >= X && MX < X + Width && MY >= Y && MY < Y + Height; };
    auto Button = [&](double X, double Y, double Width, FString Text, bool Active = false)
    {
        bool Over = Hover(X, Y, Width, 42);
        Box(X, Y, Width, 42, Over || Active ? Mint : Soft);
        Label(X + 14, Y + 10, Text, Over || Active ? Black : Bright, 12, true);
        return S.bClick && Over;
    };
    auto &Clip = S.Current();
    if (S.bXray)
    {
        for (int i = 1; i < S.Names.Num(); i++)
        {
            int Parent = S.Parent[i];
            if (Parent < 0 || (S.FaceMask.Contains(i) && S.View != 4))
                continue;
            FVector A = Project(S.Bone(Parent)), B = Project(S.Bone(i));
            if (A.Z <= 0 || B.Z <= 0)
                continue;
            auto Col = S.UpperMask.Contains(i) ? Mint : Warm;
            DrawLine(A.X, A.Y, B.X, B.Y, Black, K * 4);
            DrawLine(A.X, A.Y, B.X, B.Y, Col, K * 1.7);
            DrawRect(Bright, B.X - 2 * K, B.Y - 2 * K, 4 * K, 4 * K);
        }
    }

    // Camera rail and team insignia. Delta and twin bars distinguish teams without color.
    Box(0, 0, W, 82, Black);
    if (S.Team)
    {
        Line(36, 59, 54, 23, Mint, 5);
        Line(54, 23, 72, 59, Mint, 5);
        Line(34, 59, 74, 59, Mint, 5);
    }
    else
    {
        Line(36, 59, 52, 22, Mint, 7);
        Line(52, 59, 68, 22, Mint, 7);
    }
    Label(90, 18, "MORPHRIG", Bright, 22, true);
    Label(92, 51, "M O T I O N    S T U D I O", Muted, 9, true);
    Line(304, 20, 304, 62, Soft);
    for (int i = 0; i < 7; i++)
    {
        const TCHAR *Views[] = {TEXT("FRONT"), TEXT("SIDE"),     TEXT("ORBIT"), TEXT("CHASE"),
                                TEXT("FACE"),  TEXT("TACTICAL"), TEXT("WIDE")};
        double X = 342 + i * 127.;
        bool Over = Hover(X - 8, 0, 124, 80);
        Label(X, 30, FString::FromInt(i + 1), Muted, 12);
        Label(X + 21, 29, Views[i], i == S.View || Over ? Mint : Bright, 12, true);
        if (i == S.View)
            Box(X, 76, 103, 4, Mint);
        if (S.bClick && Over)
            S.SetView(i);
    }
    if (Button(W - 642, 20, 135, "F1   HELP", S.Panel == EPanel::Help))
        S.Open(S.Panel == EPanel::Help ? EPanel::None : EPanel::Help);
    if (Button(W - 497, 20, 154, "F2   MOTIONS", S.Panel == EPanel::Browser))
        S.Open(S.Panel == EPanel::Browser ? EPanel::None : EPanel::Browser);
    if (Button(W - 333, 20, 149, "F3   FACIAL", S.Panel == EPanel::Face))
        S.Open(S.Panel == EPanel::Face ? EPanel::None : EPanel::Face);
    if (Button(W - 174, 20, 142, "F4   DEMO", S.bDemo))
        S.ToggleDemo();

    // Left instrument readout.
    Box(32, 112, 345, 162, Panel);
    Box(32, 112, 4, 162, Mint);
    Label(58, 132, S.Status(), Mint, 12, true);
    Label(247, 132, FString::Printf(TEXT("%02d / %02d"), S.Index.FindRef(S.Base.Id) + 1, S.Clips.Num()), Muted, 12,
          true);
    Label(57, 162, DisplayName(S.Base.Id), Bright, S.Base.Id.Len() > 15 ? 16 : 19, true);
    FString Layers;
    if (S.Shot.Active())
        Layers = S.Shot.Id;
    if (S.Impact.Active())
        Layers += (Layers.IsEmpty() ? FString() : FString(" + ")) + S.Impact.Id;
    if (Layers.IsEmpty())
        Layers = S.AimWeight > .05 ? TEXT("aim grid")
                 : Clip.Static     ? TEXT("pose")
                 : Clip.Loop       ? TEXT("loop")
                                   : TEXT("one shot");
    Label(58, 205, DisplayName(Layers), S.Shot.Active() || S.Impact.Active() ? Warm : Muted,
          Layers.Len() > 22 ? 10 : 12, true);
    Label(58, 236, FString::Printf(TEXT("%.0f cm/s     Y %+.0f      P %+.0f"), S.Speed * S.Rate, S.AimYaw, S.AimPitch),
          Bright, 13);
    Box(32, 284, 345, 76, Panel);
    Label(58, 298, "LAST MARKER", Muted, 11, true);
    if (!S.LastEvent.IsEmpty())
    {
        Label(58, 322, FString::Printf(TEXT("%s   %.2f s"), *DisplayName(S.LastEvent), S.LastTime),
              S.EventAge < .42 ? Mint : Bright, 13, true);
    }
    else
        Label(58, 321, "Waiting for event", Bright, 13);
    Box(32, 370, 345, 62, Panel);
    Label(58, 390,
          FString::Printf(TEXT("%s     /     %s     /     %.1f ms"), S.Team ? TEXT("DELTA") : TEXT("TWIN"),
                          S.Lod ? *FString::Printf(TEXT("LOD %d"), S.Lod - 1) : TEXT("AUTO"), S.FrameMs),
          Bright, 12, true);
    if (S.Panel == EPanel::None)
    {
        const double X = W - 302;
        Box(X, 112, 270, 169, Panel);
        Label(X + 22, 130, "QUICK ACTIONS", Muted, 11, true);
        if (Button(X + 20, 159, 230, "I     SPOKEN LINE"))
            S.Show("dialogue");
        if (Button(X + 20, 213, 230, "F7   " + FString(S.bGroup ? "SINGLE UNIT" : "TEN UNITS"), S.bGroup))
        {
            S.bGroup = !S.bGroup;
            S.Configure();
            S.SetView(S.bGroup ? 6 : 0);
        }
        if (S.Base.Id.StartsWith("channel") || S.Base.Id.StartsWith("uplink") || S.Base.Id.StartsWith("charge"))
        {
            Box(X, 292, 270, 131, Panel);
            if (Button(X + 20, 308, 230, "ENTER    FINISH"))
                S.EndAction(false);
            if (Button(X + 20, 362, 230, "BACKSPACE    CANCEL"))
                S.EndAction(true);
        }
    }
    const double Dock = H - 122;
    Box(0, Dock, W, 122, Black);
    if (Button(33, Dock + 18, 112, S.Frozen() ? "PLAY" : "PAUSE", S.Frozen()))
        S.Pause();
    if (Button(155, Dock + 18, 122, "REPLAY"))
        S.Show(S.Base.Id);
    if (Button(287, Dock + 18, 126, "REPEAT", S.bRepeat))
        S.bRepeat = !S.bRepeat;
    const double A = 452, B = W - 531;
    double Length = FMath::Max(.0001, Clip.Length);
    double Cursor = FMath::Clamp(S.Base.Time / Length, 0., 1.);
    Box(A, Dock + 39, B - A, 4, Soft);
    Box(A, Dock + 39, (B - A) * Cursor, 4, Mint);
    for (const auto &M : Clip.Marks)
    {
        double X = A + (B - A) * M.Time / Length;
        Box(X, Dock + 29, 3, 22, Warm);
        if (Hover(X - 11, Dock, 22, 58))
            Label(X - 20, Dock + 4, M.Name, Warm, 11, true);
    }
    Box(A + (B - A) * Cursor - 3, Dock + 26, 6, 30, Bright);
    if (S.bClick && Hover(A, Dock + 26, B - A, 35) && Clip.Length > 0)
    {
        if (!S.bSolo)
            S.Show(Clip.Id);
        S.bPause = true;
        S.Fade = 0;
        S.Base.Time = Length * (MX - A) / (B - A);
        S.Base.Marker = 0;
        while (S.Base.Marker < Clip.Marks.Num() && Clip.Marks[S.Base.Marker].Time <= S.Base.Time)
            S.Base.Marker++;
        S.Audio();
    }
    Label(B + 29, Dock + 25, FString::Printf(TEXT("%05.2f  /  %05.2f s"), S.Base.Time, Clip.Length), Bright, 13, true);
    if (Button(W - 333, Dock + 18, 47, "-"))
        S.ApplyRate(S.Rate - .25);
    Label(W - 268, Dock + 26, FString::Printf(TEXT("%.2fx"), S.Rate), Mint, 14, true);
    if (Button(W - 193, Dock + 18, 47, "+"))
        S.ApplyRate(S.Rate + .25);
    if (Button(W - 136, Dock + 18, 105, "RESET"))
        S.Reset();
    Label(34, Dock + 79,
          "WASD    MOVE         SHIFT    RUN         ARROWS    AIM         SPACE    JUMP         RMB    ORBIT         "
          "WHEEL    ZOOM",
          Muted, 12, true);
    Label(
        W - 857, Dock + 79,
        "F5    SHADING         F6    TEAM         F8    LOD         F9    BONES         F10    HUD         ESC    BACK",
        Muted, 12, true);
    if (S.Panel == EPanel::None)
        return;
    double X = W - 575, Y = 112;
    Box(X, Y, 543, 817, Black);
    Box(X, Y, 543, 4, Mint);
    const bool Browser = S.Panel == EPanel::Browser, Face = S.Panel == EPanel::Face;
    Label(X + 26, Y + 24, Browser ? "Motion library" : Face ? "Facial controls" : "Studio controls", Bright, 20, true);
    if (Button(X + 441, Y + 20, 78, "ESC"))
    {
        S.Open(EPanel::None);
        return;
    }
    if (Browser)
    {
        Box(X + 24, Y + 78, 495, 50, Soft);
        Label(X + 40, Y + 91, S.Query.IsEmpty() ? TEXT("Type to search...") : S.Query,
              S.Query.IsEmpty() ? Muted : Bright, 14);
        Label(X + 424, Y + 92, FString::Printf(TEXT("%d / %d"), S.Results.Num(), S.Clips.Num()), Mint, 12, true);
        int First = (S.Selection / 13) * 13;
        for (int Row = 0; Row < 13; Row++)
        {
            int N = First + Row;
            if (!S.Results.IsValidIndex(N))
                break;
            int Id = S.Results[N];
            auto &C = S.Clips[Id];
            double Top = Y + 151 + Row * 44.;
            bool Over = Hover(X + 24, Top, 495, 42), Sel = N == S.Selection;
            if (Sel || Over)
                Box(X + 24, Top, 495, 42, Sel ? Mint : Soft);
            Label(X + 40, Top + 10, FString::Printf(TEXT("%02d"), Id + 1), Sel ? Black : Muted);
            Label(X + 97, Top + 10, C.Id, Sel ? Black : Bright, 13, true);
            Label(X + 398, Top + 10, C.Static ? FString("POSE") : FString::Printf(TEXT("%.2f s"), C.Length),
                  Sel ? Black : Muted);
            if (S.bClick && Over)
                S.Select(N);
        }
        if (S.Results.IsEmpty())
            Label(X + 40, Y + 166, "No matches. Delete clears the search.", Muted, 14);
        Label(X + 26, Y + 741, "Up / down    Select       Enter    Play       Del    Clear", Muted);
        if (Button(X + 25, Y + 768, 119, "PREV"))
            S.Selection = FMath::Max(S.Selection - 13, 0);
        Label(X + 209, Y + 777,
              FString::Printf(TEXT("Page %d of %d"), First / 13 + 1, FMath::Max(1, (S.Results.Num() + 12) / 13)),
              Bright, 12, true);
        if (Button(X + 399, Y + 768, 119, "NEXT"))
            S.Selection = FMath::Min(S.Selection + 13, FMath::Max(0, S.Results.Num() - 1));
    }
    else if (Face)
    {
        Label(X + 26, Y + 82, "Up / down    Select      Left / right    Amount", Muted);
        for (int i = 0; i < 24; i++)
        {
            int N = i + 24 * S.ControlPage;
            if (!S.Controls.IsValidIndex(N))
                break;
            if (Button(X + 25 + (i % 2) * 250, Y + 127 + (i / 2) * 45, 244, DisplayName(S.Controls[N]),
                       S.FaceSelection == N))
                S.FaceSelection = S.FaceSelection == N ? -1 : N;
        }
        double T = Y + 690;
        Label(X + 26, T - 1, FString::Printf(TEXT("%.0f%%"), 100 * S.FaceWeight), Mint, 12, true);
        Box(X + 107, T + 9, 405, 5, Soft);
        Box(X + 107, T + 9, 405 * S.FaceWeight, 5, Mint);
        if (Hover(X + 107, T - 6, 405, 34) && S.Held(EKeys::LeftMouseButton))
            S.FaceWeight = (MX - X - 107) / 405.;
        if (Button(X + 25, Y + 733, 129, "CLEAR"))
            S.FaceSelection = -1;
        if (Button(X + 165, Y + 733, 169, "NEXT PAGE"))
            S.ControlPage = (S.ControlPage + 1) % FMath::Max(1, (S.Controls.Num() + 23) / 24);
        if (Button(X + 345, Y + 733, 171, "I    SPEECH"))
        {
            S.Open(EPanel::None);
            S.Show("dialogue");
        }
        Label(X + 26, Y + 788,
              FString::Printf(TEXT("Page %d of %d      /      %d controls"), S.ControlPage + 1,
                              (S.Controls.Num() + 23) / 24, S.Controls.Num()),
              Muted, 11);
    }
    else
    {
        struct FRow
        {
            const TCHAR *Key;
            const TCHAR *Action;
        };
        static const FRow Rows[] = {{TEXT("WASD   Shift   Ctrl+W"), TEXT("Walk / run / sprint")},
                                    {TEXT("Q E    8 9    Shift 8 9"), TEXT("Face / turn / pivot")},
                                    {TEXT("Arrows    Apostrophe"), TEXT("Aim / toggle center")},
                                    {TEXT("T    Alt+WASD Q E"), TEXT("Track / move target")},
                                    {TEXT("Space   Tab   B"), TEXT("Jump / dash / blink")},
                                    {TEXT("J   N   Y"), TEXT("Ready / wounded / status")},
                                    {TEXT("F   G   M"), TEXT("Fire / burst / melee")},
                                    {TEXT("R   V"), TEXT("Reload / deploy")},
                                    {TEXT("Z   X   C"), TEXT("Cast forward / ground / self")},
                                    {TEXT("O   P   U"), TEXT("Channel / charge / uplink")},
                                    {TEXT("Enter    Backspace"), TEXT("Finish or get up / cancel")},
                                    {TEXT("H    K   Shift+K   L"), TEXT("Hit / deaths / respawn")},
                                    {TEXT("Ctrl + 1 2 3 4"), TEXT("Stun / sleep / shove / lift")},
                                    {TEXT("Ctrl + 5 6"), TEXT("Knock down front / back")},
                                    {TEXT("Ctrl + 7 8 9"), TEXT("Greet / victory / defeat")},
                                    {TEXT("I    F2    F3"), TEXT("Dialogue / clips / face")},
                                    {TEXT("1 to 7   RMB   Wheel"), TEXT("Camera / orbit / zoom")},
                                    {TEXT("[   ]    /    End"), TEXT("Rate / pause / repeat")},
                                    {TEXT("F4   F7   F12"), TEXT("Demo / crowd / reset")},
                                    {TEXT("Esc"), TEXT("Close panel / leave / quit")}};
        for (int i = 0; i < UE_ARRAY_COUNT(Rows); i++)
        {
            double Top = Y + 84 + i * 35.8;
            if (i % 2 == 0)
                Box(X + 22, Top - 5, 497, 34, Panel);
            Label(X + 32, Top, Rows[i].Key, Mint, 12, true);
            Label(X + 234, Top, Rows[i].Action, Bright, 12);
        }
    }
}
