#include "OperativeClipSet.h"
#include "Animation/AnimSequence.h"
#include "Animation/Skeleton.h"

float FOperativeKeys::Eval(float T, float Default) const
{
	if (Keys.Num() == 0) return Default;
	if (T <= Keys[0].X) return Keys[0].Y;
	for (int32 i = 1; i < Keys.Num(); ++i)
	{
		if (T <= Keys[i].X)
		{
			const float D = Keys[i].X - Keys[i - 1].X;
			return D > KINDA_SMALL_NUMBER ? FMath::Lerp(Keys[i - 1].Y, Keys[i].Y, (T - Keys[i - 1].X) / D) : Keys[i].Y;
		}
	}
	return Keys.Last().Y;
}

float FOperativeClip::EventTime(FName Name, float Default) const
{
	for (const FOperativeEvent& E : Events) if (E.Name == Name) return E.Time;
	return Default;
}

bool FOperativeClip::InContact(bool bLeft, float T) const
{
	for (const FVector2f& R : bLeft ? ContactL : ContactR) if (T >= R.X && T <= R.Y) return true;
	return false;
}

void UOperativeClipSet::MeasureLanding(FOperativeClip& C) const
{
	const USkeleton* Sk = C.Sequence ? C.Sequence->GetSkeleton() : nullptr; if (!Sk || C.Duration <= 0.f) return; const FReferenceSkeleton& R = Sk->GetReferenceSkeleton();
	auto Pose = [&](FName Bone, float T) { FTransform X = FTransform::Identity; for (int32 B = R.FindBoneIndex(Bone); B > 0; B = R.GetParentIndex(B)) { FTransform L; C.Sequence->GetBoneTransform(L, FSkeletonPoseBoneIndex(B), FAnimExtractContext(double(T)), false); X = X * L; } return X; };
	auto Rest = [&](FName Bone) { FTransform X = FTransform::Identity; for (int32 B = R.FindBoneIndex(Bone); B > 0; B = R.GetParentIndex(B)) X = X * R.GetRefBonePose()[B]; return X; };
	for (int32 s = 0; s < 2; ++s)
	{
		const TArray<FVector2f>& Co = s ? C.ContactR : C.ContactL; if (!Co.Num()) continue; float Sum = 0.f, Start = Co[0].X, Best = 9.f; for (const FVector2f& I : Co) { Sum += I.Y - I.X; const float D = FMath::Abs(I.X / C.Duration - (s ? .5f : 0.f)); if (D < Best) { Best = D; Start = I.X; } }
		C.LandPhase[s] = Start / C.Duration; C.StanceShare[s] = FMath::Clamp(Sum / C.Duration, .05f, .9f); const FName Ft(s ? TEXT("foot_r") : TEXT("foot_l")), Bl(s ? TEXT("ball_r") : TEXT("ball_l")); const FTransform F0 = Rest(Ft), B0 = Rest(Bl), F1 = Pose(Ft, Start); const FVector A = F0.GetLocation(), B = B0.GetLocation(), Fw = FVector(B.X - A.X, B.Y - A.Y, 0).GetSafeNormal();
		C.LandHeel[s] = F1.TransformPosition(F0.InverseTransformPosition(FVector(A.X, A.Y, 0) - Fw * 5.0)); C.LandBall[s] = F1.TransformPosition(F0.InverseTransformPosition(FVector(B.X, B.Y, 0)));
	}
}

void UOperativeClipSet::Prepare()
{
	if (Lookup.Num() == Clips.Num() && Clips.Num() > 0) return;
	Lookup.Reset();
	for (int32 i = 0; i < Clips.Num(); ++i)
	{
		FOperativeClip& C = Clips[i];
		Lookup.Add(C.Id, i);
		C.Events.Reset();
		if (!C.Sequence) continue;
		for (const FAnimNotifyEvent& N : C.Sequence->Notifies)
		{
			if (const UOperativeEventNotify* E = Cast<UOperativeEventNotify>(N.Notify))
			{
				FOperativeEvent V; V.Name = E->EventName; V.Socket = E->Socket; V.Id = E->Id; V.Time = N.GetTriggerTime();
				// markers are authored on whole frames; remove the import epsilon so that comparisons are exact
				V.Time = FMath::RoundToFloat(V.Time * 30.f) / 30.f;
				C.Events.Add(V);
			}
		}
		if (C.IsLoop() && C.Speed > 0.f) MeasureLanding(C);
		C.Events.StableSort([](const FOperativeEvent& A, const FOperativeEvent& B) { return A.Time < B.Time; });
	}
}

const FOperativeClip* UOperativeClipSet::Find(FName Id) const
{
	const int32* I = Lookup.Find(Id);
	return I ? &Clips[*I] : nullptr;
}

UOperativeClipSet* UOperativeClipSet::Get()
{
	UOperativeClipSet* S = LoadObject<UOperativeClipSet>(nullptr, TEXT("/Game/MorphRig/Data/DA_OperativeClips.DA_OperativeClips"));
	if (S) S->Prepare();
	return S;
}
