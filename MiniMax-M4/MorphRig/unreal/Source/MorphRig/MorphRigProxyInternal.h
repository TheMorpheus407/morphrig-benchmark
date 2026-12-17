// Shared constants and small helpers for the MorphRig animation proxy.
#pragma once

#include "CoreMinimal.h"
#include "BoneContainer.h"
#include "ReferenceSkeleton.h"

namespace MorphRigProxy
{
	/** Face bones (22) - mirrors skeleton_def.py FACE_BONES. */
	inline const TCHAR* const GFaceBones[] =
	{
		TEXT("jaw"), TEXT("tongue_01"), TEXT("tongue_02"), TEXT("tongue_03"),
		TEXT("eye_l"), TEXT("eye_r"),
		TEXT("eyelid_upper_l"), TEXT("eyelid_lower_l"), TEXT("eyelid_upper_r"), TEXT("eyelid_lower_r"),
		TEXT("brow_inner_l"), TEXT("brow_mid_l"), TEXT("brow_outer_l"),
		TEXT("brow_inner_r"), TEXT("brow_mid_r"), TEXT("brow_outer_r"),
		TEXT("cheek_l"), TEXT("cheek_r"),
		TEXT("lip_upper"), TEXT("lip_lower"), TEXT("lip_corner_l"), TEXT("lip_corner_r")
	};
	inline constexpr int32 GFaceBoneCount = 22;

	inline const TCHAR* const GSecondaryBones[] =
	{
		TEXT("hair_01"), TEXT("hair_02"), TEXT("hair_03"),
		TEXT("cable_01"), TEXT("cable_02"), TEXT("cable_03")
	};
	inline constexpr int32 GSecondaryBoneCount = 6;

	/** 8 locomotion directions: 0 = forward, positive angles turn to the character left. */
	inline const float GDirectionAngles[8] = { 0.f, 45.f, 90.f, 135.f, 180.f, 225.f, 270.f, 315.f };
	inline const TCHAR* const GDirectionSuffix[8] = { TEXT("_f"), TEXT("_fl"), TEXT("_l"), TEXT("_bl"), TEXT("_b"), TEXT("_br"), TEXT("_r"), TEXT("_fr") };

	/** Reference speeds in cm/s (spec: 150 walk, 400 run, 650 sprint). */
	inline constexpr float GWalkSpeed = 150.f;
	inline constexpr float GRunSpeed = 400.f;
	inline constexpr float GSprintSpeed = 650.f;

	inline const TCHAR* const GAimPitchNames[3] = { TEXT("down"), TEXT("level"), TEXT("up") };
	inline const TCHAR* const GAimYawNames[3] = { TEXT("left"), TEXT("center"), TEXT("right") };
	inline constexpr float GAimPitchValues[3] = { -35.f, 0.f, 35.f };
	inline constexpr float GAimYawValues[3] = { -60.f, 0.f, 60.f };

	inline bool IsDescendantOf(const FBoneContainer& BoneContainer, int32 BoneIndex, int32 AncestorIndex)
	{
		if (AncestorIndex == INDEX_NONE)
		{
			return false;
		}
		int32 Parent = BoneContainer.GetParentBoneIndex(BoneIndex);
		int32 Guard = 0;
		while (Parent != INDEX_NONE && Guard++ < 256)
		{
			if (Parent == AncestorIndex)
			{
				return true;
			}
			Parent = BoneContainer.GetParentBoneIndex(Parent);
		}
		return false;
	}

	/** Triangular weights across a 3 sample axis. */
	inline void AxisWeights(float Value, const float Samples[3], float OutWeights[3])
	{
		OutWeights[0] = OutWeights[1] = OutWeights[2] = 0.f;
		if (Value <= Samples[0]) { OutWeights[0] = 1.f; return; }
		if (Value >= Samples[2]) { OutWeights[2] = 1.f; return; }
		for (int32 Index = 0; Index < 2; ++Index)
		{
			if (Value >= Samples[Index] && Value <= Samples[Index + 1])
			{
				const float T = (Samples[Index + 1] - Samples[Index]) > KINDA_SMALL_NUMBER
					? (Value - Samples[Index]) / (Samples[Index + 1] - Samples[Index]) : 0.f;
				OutWeights[Index] = 1.f - T;
				OutWeights[Index + 1] = T;
				return;
			}
		}
	}

	/** Component space transform of a reference pose bone. */
	inline FTransform ReferenceComponentTransform(const FReferenceSkeleton& RefSkeleton, int32 MeshBoneIndex)
	{
		FTransform CS = RefSkeleton.GetRefBonePose()[MeshBoneIndex];
		int32 Parent = RefSkeleton.GetParentIndex(MeshBoneIndex);
		int32 Guard = 0;
		while (Parent != INDEX_NONE && Guard++ < 256)
		{
			// Component space = local transform composed with the parent
			// component space (Unreal composes A * B as "apply A first, then B").
			CS = CS * RefSkeleton.GetRefBonePose()[Parent];
			Parent = RefSkeleton.GetParentIndex(Parent);
		}
		return CS;
	}
}
