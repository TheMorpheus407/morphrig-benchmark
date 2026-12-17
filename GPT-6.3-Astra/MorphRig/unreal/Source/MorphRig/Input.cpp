#include "Studio.h"
#include "Kismet/KismetSystemLibrary.h"

void FStudio::Search()
{
    Results.Reset();
    for (int i = 0; i < Clips.Num(); i++)
        if (Query.IsEmpty() || Clips[i].Id.Contains(Query))
            Results.Add(i);
    Selection = 0;
}
void FStudio::Open(EPanel Value)
{
    Panel = Value;
    if (Panel != EPanel::None)
        bHud = true;
    if (Panel == EPanel::Browser)
    {
        Query.Empty();
        Search();
        Selection = Index.FindRef(Base.Id);
        bDemo = false;
    }
    if (Panel == EPanel::Face)
    {
        SetView(4);
        bDemo = false;
        bAim = false;
        bTarget = false;
    }
    else
        FaceSelection = -1;
}
void FStudio::Select(int Item)
{
    if (!Results.IsValidIndex(Item))
        return;
    Selection = Item;
    Show(Clips[Results[Item]].Id);
}

void FStudio::Browser()
{
    FString Old = Query;
    for (char C = 'A'; C <= 'Z'; C++)
    {
        if (Press(FKey(FName(*FString::Chr(C)))))
            Query.AppendChar(C + 32);
    }
    if (Press(EKeys::One))
        Query.AppendChar('1');
    if (Press(EKeys::Two))
        Query.AppendChar('2');
    if (Press(EKeys::Three))
        Query.AppendChar('3');
    if (Press(EKeys::Nine))
        Query.AppendChar('9');
    if (Press(EKeys::Zero))
        Query.AppendChar('0');
    if (Press(EKeys::Eight))
        Query.AppendChar('8');
    if (Press(EKeys::SpaceBar) || Press(EKeys::Hyphen))
        Query.AppendChar('_');
    if (Press(EKeys::BackSpace))
        Query.LeftChopInline(1);
    if (Press(EKeys::Delete))
        Query.Empty();
    if (Query != Old)
    {
        Query.LeftInline(30);
        Search();
    }
    int Step =
        (Press(EKeys::Down) || Press(EKeys::MouseScrollDown)) - (Press(EKeys::Up) || Press(EKeys::MouseScrollUp));
    if (Press(EKeys::PageDown))
        Step = 13;
    if (Press(EKeys::PageUp))
        Step = -13;
    Selection = FMath::Clamp(Selection + Step, 0, FMath::Max(0, Results.Num() - 1));
    if (Press(EKeys::Enter))
        Select(Selection);
}

FString FStudio::Status() const
{
    static const TCHAR *Labels[] = {TEXT("LIVE"),   TEXT("ROOTED"), TEXT("SILENCE"), TEXT("DISARM"),
                                    TEXT("STASIS"), TEXT("FEAR"),   TEXT("CHARM"),   TEXT("TAUNT")};
    return bPause ? TEXT("PAUSED") : bDemo ? TEXT("DEMO") : bSolo ? TEXT("VIEWER") : Labels[int(Condition)];
}

void FStudio::SetRestriction()
{
    Condition = ERestriction((int(Condition) + 1) % 8);
    if (VoicePlayer.IsValid())
        VoicePlayer->SetPaused(Frozen());
    if (Condition == ERestriction::Silence &&
        (Base.Id.StartsWith("channel_") || Base.Id.StartsWith("uplink_") || Base.Id.StartsWith("charge_")))
        EndAction(true);
    bTarget = false;
}

void FStudio::Input(double Dt)
{
    if (Press(EKeys::F12) || Press(EKeys::Home))
    {
        Reset();
        return;
    }
    if (Press(EKeys::Escape))
    {
        if (Panel != EPanel::None)
            Open(EPanel::None);
        else if (bDemo || bSolo)
            Reset();
        else
            UKismetSystemLibrary::QuitGame(Mode, PC, EQuitPreference::Quit, false);
        return;
    }
    if (Press(EKeys::F1))
        Open(Panel == EPanel::Help ? EPanel::None : EPanel::Help);
    if (Press(EKeys::F2))
    {
        if (Panel == EPanel::Browser && Press(EKeys::Enter))
            Select(Selection);
        Open(Panel == EPanel::Browser ? EPanel::None : EPanel::Browser);
        return;
    }
    if (Press(EKeys::F3))
        Open(Panel == EPanel::Face ? EPanel::None : EPanel::Face);
    if (Press(EKeys::F4))
    {
        ToggleDemo();
        return;
    }
    if (Press(EKeys::F5))
    {
        Debug = (Debug + 1) % 3;
        Configure();
    }
    if (Press(EKeys::F6))
    {
        Team = 1 - Team;
        Configure();
    }
    if (Press(EKeys::F7))
    {
        bGroup = !bGroup;
        Configure();
        SetView(bGroup ? 6 : 0);
    }
    if (Press(EKeys::F8))
    {
        Lod = (Lod + 1) % 4;
        Configure();
    }
    if (Press(EKeys::F9))
        bXray = !bXray;
    if (Press(EKeys::F10))
    {
        bHud = !bHud;
        if (!bHud)
            Open(EPanel::None);
    }
    if (Press(EKeys::Pause) || Press(EKeys::Slash))
        Pause();
    if (Press(EKeys::End))
        bRepeat = !bRepeat;
    if (Press(EKeys::LeftBracket))
        ApplyRate(Rate - .25);
    if (Press(EKeys::RightBracket))
        ApplyRate(Rate + .25);
    if (Held(EKeys::RightMouseButton))
    {
        float X = 0, Y = 0;
        PC->GetInputMouseDelta(X, Y);
        Orbit += X * 2.7;
        Pitch -= Y * 2.7;
    }
    if (bDemo)
        return;
    Move = FVector::ZeroVector;
    InputSpeed = 0;
    if (Panel == EPanel::Browser)
    {
        Browser();
        return;
    }
    Zoom = FMath::Clamp(Zoom + (Press(EKeys::MouseScrollDown) - Press(EKeys::MouseScrollUp)) * .08, .5, 2.);
    if (Panel == EPanel::Face)
    {
        if (!Controls.IsEmpty())
        {
            int Sign = Press(EKeys::Down) - Press(EKeys::Up);
            if (Sign)
                FaceSelection = (FaceSelection + Sign + Controls.Num()) % Controls.Num();
            if (Sign)
                ControlPage = FaceSelection / 24;
            if (Press(EKeys::BackSpace))
                FaceSelection = -1;
            FaceWeight = FMath::Clamp(FaceWeight + Dt * (Held(EKeys::Right) - Held(EKeys::Left)), 0., 1.);
        }
        if (Press(EKeys::I))
        {
            Open(EPanel::None);
            Show("dialogue");
        }
        return;
    }
    const bool Shift = Held(EKeys::LeftShift) || Held(EKeys::RightShift);
    const bool Ctrl = Held(EKeys::LeftControl) || Held(EKeys::RightControl);
    const bool Alt = Held(EKeys::LeftAlt) || Held(EKeys::RightAlt);
    const FKey Numbers[] = {EKeys::One, EKeys::Two,   EKeys::Three, EKeys::Four, EKeys::Five,
                            EKeys::Six, EKeys::Seven, EKeys::Eight, EKeys::Nine};
    const TCHAR *Disabled[] = {TEXT("stun_start"),    TEXT("sleep_start"),     TEXT("knockback"),
                               TEXT("knockup_start"), TEXT("knockdown_front"), TEXT("knockdown_back"),
                               TEXT("greet"),         TEXT("victory"),         TEXT("defeat")};
    for (int i = 0; i < 9; i++)
        if (Press(Numbers[i]))
        {
            if (Ctrl)
                Action(Disabled[i]);
            else if (i < 7)
                SetView(i);
            else
                Action(Shift ? (i == 7 ? "pivot_l180" : "pivot_r180") : (i == 7 ? "turn_l90" : "turn_r90"));
        }
    if (Press(EKeys::Y) && !bSolo)
        SetRestriction();
    if (Press(EKeys::K))
        Action(Shift ? "death_back" : "death_front");
    if (Press(EKeys::L))
        Action("respawn");
    if (Frozen())
        return;
    if (Press(EKeys::Enter))
        EndAction(false);
    if (Press(EKeys::BackSpace))
        EndAction(true);
    if (Press(EKeys::T))
        bTarget = !bTarget;
    if (Press(EKeys::J))
        bCombat = !bCombat;
    if (Press(EKeys::N))
        bWounded = !bWounded;
    if (Press(EKeys::Apostrophe))
    {
        bAim = !bAim;
        GoalYaw = GoalPitch = 0;
    }
    double Dx = Held(EKeys::Right) - Held(EKeys::Left), Dy = Held(EKeys::Up) - Held(EKeys::Down);
    double Side = Held(EKeys::D) - Held(EKeys::A), Fwd = Held(EKeys::W) - Held(EKeys::S);
    double Turn = Held(EKeys::E) - Held(EKeys::Q);
    if (Alt && (Fwd != 0 || Side != 0 || Turn != 0))
    {
        bTarget = true;
        Target += FVector(Fwd * 150, Side * 150, Turn * 85) * Dt;
        Target.Z = FMath::Clamp(Target.Z, 35., 250.);
    }
    else
    {
        Move = FVector(Fwd, Side, 0).GetSafeNormal();
        if (Move.SizeSquared() > .1)
        {
            InputSpeed = Ctrl && Fwd > 0 && Side == 0 ? 650 : Shift ? 400 : 150;
            if (bSolo)
            {
                bSolo = false;
                Change(Idle());
            }
        }
        if (Walkable())
            Yaw += Turn * Dt * 95;
    }
    if (Dx != 0 || Dy != 0)
    {
        bAim = true;
        bTarget = false;
        GoalYaw = FMath::Clamp(GoalYaw + Dx * Dt * 80, -60., 60.);
        GoalPitch = FMath::Clamp(GoalPitch + Dy * Dt * 58, -35., 35.);
    }
    if (Press(EKeys::SpaceBar))
        Action("jump_start");
    if (Press(EKeys::Tab))
        Action(Side < 0 ? "dash_l" : Side > 0 ? "dash_r" : Fwd < 0 ? "dash_b" : "dash_f");
    if (Press(EKeys::B))
        Action("blink_out");
    if (Press(EKeys::F))
        Action("ranged_fire");
    if (Press(EKeys::G))
        Action("ranged_burst");
    if (Press(EKeys::R))
        Action("reload");
    if (Press(EKeys::V))
        Action("deploy");
    if (Press(EKeys::Z))
        Action("cast_directional");
    if (Press(EKeys::X))
        Action("cast_ground");
    if (Press(EKeys::C))
        Action("cast_self");
    if (Press(EKeys::M))
        Action(FString::Printf(TEXT("melee_%d"), MeleeIndex++ % 3 + 1));
    if (Press(EKeys::O))
        Action("channel_start");
    if (Press(EKeys::P))
        Action("charge_start");
    if (Press(EKeys::U))
        Action("uplink_start");
    if (Press(EKeys::I))
        Show("dialogue");
    if (Press(EKeys::H))
    {
        const TCHAR *Hits[] = {TEXT("hit_f"), TEXT("hit_l"), TEXT("hit_b"), TEXT("hit_r")};
        Action(Hits[HitIndex++ % 4]);
    }
}
