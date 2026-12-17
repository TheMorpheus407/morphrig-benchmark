#pragma once

#include "CoreMinimal.h"

/**
 * The complete key map of the showcase.  It is printed by the in-app help
 * overlay (F1) and documented in MorphRig/unreal/README.md.
 */
namespace MorphRigHelp
{
	inline const TCHAR* const Lines[] =
	{
		TEXT("W A S D  move (relative to the body facing)      Shift  sprint"),
		TEXT("Space    jump          Right mouse  aim (yaw / pitch)"),
		TEXT("1 2 3    melee_1 / melee_2 / melee_3              4 5   ranged_fire / ranged_burst"),
		TEXT("6 7 8    cast_directional / cast_ground / cast_self"),
		TEXT("R        reload"),
		TEXT("C X V    channel_start / channel_end / channel_interrupt"),
		TEXT("Z B N    charge_start / charge_release / charge_cancel"),
		TEXT("E        deploy           F G H  uplink_start / uplink_end / uplink_cancel"),
		TEXT("Q        dash (current movement direction)        T Y   blink_out / blink_in"),
		TEXT("J K U I  hit_f / hit_b / hit_l / hit_r"),
		TEXT("O P      stun_start / stun_end                    [ ]   sleep_start / sleep_end"),
		TEXT("semicolon knockup_start   quote knockdown_front  backslash knockdown_back"),
		TEXT("comma    getup_front      period getup_back       slash death_front"),
		TEXT("hyphen   respawn"),
		TEXT("Tab      control panel     F1  help overlay      F2  skeleton overlay"),
		TEXT("F3       control overlay  F4  team toggle        F5/F6  LOD down / up"),
		TEXT("F7       instance count 1/10   F8  reset         F9/F10  playback rate"),
		TEXT("F11      cycle view mode  F12  play the speech sample")
	};

	inline constexpr int32 LineCount = static_cast<int32>(sizeof(Lines) / sizeof(Lines[0]));
}
