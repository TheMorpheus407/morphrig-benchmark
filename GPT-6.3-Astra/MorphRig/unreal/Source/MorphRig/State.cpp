#include "Studio.h"

namespace
{
int Rank(const FString &Id)
{
    if (Id.StartsWith("death_") || Id.StartsWith("dead_") || Id == "respawn")
        return 7;
    if (Id.StartsWith("knockdown_") || Id.StartsWith("prone_") || Id.StartsWith("getup_"))
        return 6;
    if (Id.StartsWith("knockup_") || Id == "knockback")
        return 5;
    if (Id.StartsWith("sleep_"))
        return 4;
    if (Id.StartsWith("stun_"))
        return 3;
    if (Id.StartsWith("jump_") || Id == "fall" || Id == "land_heavy")
        return 2;
    return 1;
}
} // namespace
int FStudio::Priority() const
{
    return Walkable() ? 0 : Rank(Base.Id);
}

FString FStudio::Idle() const
{
    return bWounded ? "idle_wounded" : bCombat ? "idle_combat" : "idle_relaxed";
}
FString FStudio::Travel() const
{
    if (InputSpeed == 0)
        return Idle();
    if (InputSpeed > 500)
        return "sprint_f";
    FString S = InputSpeed > 200 ? "run_" : "walk_";
    if (Move.X > .35)
        S += "f";
    else if (Move.X < -.35)
        S += "b";
    if (Move.Y > .35)
        S += "r";
    else if (Move.Y < -.35)
        S += "l";
    return S;
}

void FStudio::Change(const FString &Id, double Duration)
{
    if (!Index.Contains(Id))
    {
        UE_LOG(LogTemp, Error, TEXT("MORPH | Unknown state %s"), *Id);
        return;
    }
    const double Phase = Moving() ? Base.Time / Current().Length : -1;
    const bool Continue = Walkable();
    FromPose = Previous;
    const auto Before = Base.Id;
    Base.Begin(Id);
    FadeTime = Fade = Duration;
    if (!Walkable() || !Continue)
    {
        Shot.Begin("");
        Impact.Begin("");
        AimWeight = 0;
    }
    if (!bSolo && Moving() && Phase >= 0)
    {
        Base.Time = Phase * Current().Length;
        while (Base.Marker < Current().Marks.Num() && Current().Marks[Base.Marker].Time <= Base.Time)
            Base.Marker++;
    }
    if (Id == "jump_air" || Id == "knockup_air")
        AirTime = 0;
    if (Id == "respawn")
    {
        Height = 0;
        Pulse = 0;
        Condition = ERestriction::None;
    }
    Audio();
    UE_LOG(LogTemp, Display, TEXT("MORPH | t=%.3f  %s > %s  rate=%.2f  pos=(%.1f,%.1f,%.1f)"), ActiveTime, *Before, *Id,
           Rate, Pos.X, Pos.Y, Pos.Z);
}

void FStudio::Show(const FString &Name)
{
    bDemo = false;
    bSolo = true;
    bPause = false;
    Condition = ERestriction::None;
    Move = FVector::ZeroVector;
    InputSpeed = 0;
    Height = 0;
    Speed = 0;
    Shot.Begin("");
    Impact.Begin("");
    FaceSelection = -1;
    bTarget = false;
    bAim = false;
    if (Name == "dialogue")
        SetView(4);
    Change(Name, .1);
}
void FStudio::Reset()
{
    bDemo = false;
    bSolo = false;
    bPause = false;
    bCombat = false;
    bWounded = false;
    bAim = false;
    bTarget = false;
    bGroup = false;
    bXray = false;
    Debug = 0;
    Lod = 0;
    Team = 0;
    Condition = ERestriction::None;
    Move = FVector::ZeroVector;
    Pos = FVector::ZeroVector;
    Target = FVector(460, -160, 154);
    PrevMove = FVector::ForwardVector;
    ApplyRate(1);
    InputSpeed = Speed = Height = Yaw = Ground = AirTime = AimWeight = AimYaw = AimPitch = GoalYaw = GoalPitch = Pulse =
        0;
    FaceWeight = 1;
    MeleeIndex = HitIndex = 0;
    FaceSelection = -1;
    LastEvent.Empty();
    LastSource.Empty();
    EventAge = 10;
    Shot.Begin("");
    Impact.Begin("");
    Previous.Reset();
    FromPose.Reset();
    SetView(0);
    Open(EPanel::None);
    Configure();
    Change(Idle(), 0);
    Rig(0);
}

void FStudio::Action(const FString &Id)
{
    if (Frozen() && !Id.StartsWith("death_"))
        return;
    if (bSolo)
    {
        bSolo = false;
        Change(Idle());
    }
    if (Id == "respawn")
    {
        if (Base.Id.StartsWith("dead_"))
            Change(Id, .24);
        return;
    }
    if (Priority() >= 7)
        return;
    if (Id.StartsWith("death_"))
    {
        bPause = false;
        Condition = ERestriction::None;
        Change(Id, .16);
        return;
    }
    if (Condition == ERestriction::Root && (Id.StartsWith("dash_") || Id == "blink_out" || Id.StartsWith("jump_")))
        return;
    if (Condition == ERestriction::Silence &&
        (Id.StartsWith("cast_") || Id == "channel_start" || Id == "uplink_start" || Id == "charge_start"))
        return;
    if (Condition == ERestriction::Disarm && (Id.StartsWith("ranged_") || Id.StartsWith("melee_") || Id == "reload"))
        return;
    if (Id.StartsWith("hit_") || Id.StartsWith("ranged_") || Id == "cast_directional")
    {
        auto &Track = Id.StartsWith("hit_") ? Impact : Shot;
        if (!Walkable() || Track.Active())
            return;
        Track.Begin(Id);
        UE_LOG(LogTemp, Display, TEXT("MORPH | t=%.3f  %s + %s"), ActiveTime, *Base.Id, *Id);
        return;
    }
    if (Priority() >= Rank(Id))
        return;
    if (Id == "dialogue")
        SetView(4);
    Change(Id, Id.StartsWith("dash_") ? .07 : .125);
}
void FStudio::EndAction(bool bCancel)
{
    const FString Id = Base.Id;
    if (Id == "channel_loop" || Id == "channel_start")
        Change(bCancel ? "channel_interrupt" : "channel_end", .095);
    else if (Id == "uplink_loop" || Id == "uplink_start")
        Change(bCancel ? "uplink_cancel" : "uplink_end", .12);
    else if (Id == "charge_hold" || Id == "charge_start")
        Change(bCancel ? "charge_cancel" : "charge_release", .11);
    else if (Id == "stun_loop")
        Change("stun_end");
    else if (Id == "sleep_loop")
        Change("sleep_end");
    else if (Id == "prone_front")
        Change("getup_front");
    else if (Id == "prone_back")
        Change("getup_back");
    else if (Id.StartsWith("dead_"))
        Action("respawn");
    else if ((bSolo || Priority() < 2) && bCancel)
    {
        bSolo = false;
        Change(Idle(), .15);
    }
}

void FStudio::Emit(const FStudioClip &C, const FStudioMark &M)
{
    LastEvent = M.Name;
    LastSource = C.Id;
    LastTime = M.Time;
    EventAge = 0;
    if (M.Name == "teleport" && !bSolo)
        Pos += FRotator(0, Yaw, 0).Vector() * 240.;
    if (M.Name == "muzzle" || (M.Name == "release" && C.Id != "reload" && C.Id != "deploy"))
        Pulse = .115;
    UE_LOG(LogTemp, Display, TEXT("MORPH | t=%.3f  %s@%.3f  %s"), ActiveTime, *C.Id, M.Time, *M.Name);
}

// Only the authoritative cursor emits events. Pose samples, overlays, fade tails
// and preview scrubbing have no side effects.
bool FStudio::Advance(FLayer &Layer, double Dt)
{
    if (!Layer.Active())
        return false;
    auto &C = Clip(Layer.Id);
    if (C.Static)
        return false;
    double Remaining = Dt;
    while (Remaining > 1.e-9)
    {
        double Prior = Layer.Time;
        Layer.Time = FMath::Min(C.Length, Prior + Remaining);
        Remaining -= Layer.Time - Prior;
        while (Layer.Marker < C.Marks.Num() && C.Marks[Layer.Marker].Time <= Layer.Time + 1.e-7)
            Emit(C, C.Marks[Layer.Marker++]);
        if (C.Id.StartsWith("dash_"))
        {
            FPoseBuffer A, B;
            Sample(C.Id, Prior, A);
            Sample(C.Id, Layer.Time, B);
            FVector Shift = (B[0].GetLocation() - A[0].GetLocation());
            Shift.Z = 0;
            Pos += FRotator(0, Yaw + ImportYaw, 0).RotateVector(Shift);
            Speed = Shift.Size() / FMath::Max(.0001, Layer.Time - Prior);
        }
        if (C.Id.StartsWith("turn_") || C.Id.StartsWith("pivot_"))
        {
            double Angle = (C.Id.Contains("_l") ? -1. : 1.) * (C.Id.StartsWith("turn_") ? 90. : 180.);
            Yaw += Angle *
                   (FMath::SmoothStep(.15, .85, Layer.Time / C.Length) - FMath::SmoothStep(.15, .85, Prior / C.Length));
        }
        if (Layer.Time < C.Length - 1.e-7)
            return false;
        if (!C.Loop)
            return true;
        Layer.Time = 0;
        Layer.Marker = 0;
    }
    return false;
}

void FStudio::AdvanceState()
{
    if (bSolo)
    {
        if (bRepeat)
        {
            const FString Name = Base.Id;
            Change(Name, .09);
        }
        return;
    }
    static const TMap<FString, FString> Next = {
        {"channel_start", "channel_loop"}, {"charge_start", "charge_hold"},    {"uplink_start", "uplink_loop"},
        {"stun_start", "stun_loop"},       {"sleep_start", "sleep_loop"},      {"jump_start", "jump_air"},
        {"knockup_start", "knockup_air"},  {"knockdown_front", "prone_front"}, {"knockdown_back", "prone_back"},
        {"death_front", "dead_front"},     {"death_back", "dead_back"},        {"blink_out", "blink_in"}};
    if (auto *Id = Next.Find(Base.Id))
    {
        Change(*Id, Id->StartsWith("dead_") ? 0 : .095);
        return;
    }
    Change(Travel(), .15);
}
void FStudio::Update(double Dt)
{
    Pulse = FMath::Max(0., Pulse - Dt);
    Speed = 0;
    if (!bSolo)
    {
        if (Condition == ERestriction::Root)
            InputSpeed = 0;
        if (Condition == ERestriction::Fear || Condition == ERestriction::Charm || Condition == ERestriction::Taunt)
        {
            FVector Wanted = (Target - Pos).GetSafeNormal2D();
            GoalYaw = FMath::Clamp(FMath::UnwindDegrees(Wanted.Rotation().Yaw - Yaw), -60., 60.);
            bTarget = true;
            if (Condition == ERestriction::Taunt)
                InputSpeed = 0;
            else
            {
                Move = FRotator(0, Yaw, 0).UnrotateVector(Wanted) * (Condition == ERestriction::Fear ? -1. : 1.);
                InputSpeed = Condition == ERestriction::Charm && FVector::Dist2D(Target, Pos) < 95 ? 0 : 150;
            }
        }
        if (Walkable())
        {
            const bool Wants = InputSpeed > 0;
            const bool Forward = Move.X > .98;
            if (Base.Id == "start_f")
            {
                if (!Wants)
                    Change("stop_f");
                else if (!Forward)
                    Change(Travel());
            }
            else if (Base.Id == "stop_f")
            {
                if (Wants)
                    Change(Travel());
            }
            else if (Moving())
            {
                if (!Wants)
                    Change(PrevMove.X > .98 ? "stop_f" : Idle(), .12);
                else if (Travel() != Base.Id)
                    Change(Travel());
            }
            else if (Wants)
                Change(Forward ? "start_f" : Travel(), .08);
            else if (Base.Id != Idle())
                Change(Idle(), .18);
            if (Moving())
            {
                Speed = InputSpeed;
                PrevMove = Move;
            }
            if (Base.Id == "start_f")
                Speed = FMath::Lerp(0., InputSpeed, FMath::SmoothStep(.1, .98, Base.Time / Current().Length));
            if (Base.Id == "stop_f")
                Speed = Condition == ERestriction::Root
                            ? 0
                            : 105 * (1. - FMath::SmoothStep(0., .65, Base.Time / Current().Length));
            Pos += FRotator(0, Yaw, 0).RotateVector(Base.Id == "stop_f" ? PrevMove : Move) * Speed * Dt;
        }
        if (Base.Id == "jump_air" || Base.Id == "fall" || Base.Id == "knockup_air")
        {
            const bool Forced = Base.Id == "knockup_air";
            AirTime += Dt;
            double T = FMath::Clamp(AirTime / (Forced ? 1.14 : .9), 0., 1.);
            Height = (Forced ? 128. : 83.) * 4 * T * (1. - T);
            if (!Forced)
            {
                Pos += FRotator(0, Yaw, 0).RotateVector(Move) * InputSpeed * Dt;
                if (T > .54 && Base.Id != "fall")
                    Change("fall");
            }
            if (T >= 1.)
                Change(Forced ? "land_heavy" : "jump_land", .08);
        }
        else
            Height = FMath::Max(0., Height - 420. * Dt);
        if (Base.Id == "knockback")
            Pos -= FRotator(0, Yaw, 0).Vector() * Dt * 310. * FMath::Sin(PI * Base.Time / Current().Length);
    }
    if (Advance(Shot, Dt))
        Shot.Begin("");
    if (Advance(Impact, Dt))
        Impact.Begin("");
    if (Advance(Base, Dt))
        AdvanceState();
    Pos.X = FMath::Clamp(Pos.X, -940., 940.);
    Pos.Y = FMath::Clamp(Pos.Y, -860., 860.);
    Ground = StudioFloor(Pos);
    Pos.Z = FMath::FInterpTo(Pos.Z, Ground, Dt, 19);
}
