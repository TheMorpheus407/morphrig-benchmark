"""Timing, contact and state metadata. The last source sample is the end boundary."""
import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ALIGN = json.loads((ROOT/'source/audio/dialogue_alignment.json').read_text())
DIRECTIONS = {'f':(0,-1), 'fl':(.70710678,-.70710678), 'l':(1,0), 'bl':(.70710678,.70710678),
              'b':(0,1), 'br':(-.70710678,.70710678), 'r':(-1,0), 'fr':(-.70710678,-.70710678)}
DURATIONS = {
    'idle_relaxed':108,'idle_combat':80,'idle_wounded':96,'sprint_f':18,'start_f':22,'stop_f':25,
    'turn_l90':25,'turn_r90':25,'pivot_l180':29,'pivot_r180':29,'jump_start':20,'jump_air':24,
    'jump_land':23,'fall':32,'land_heavy':31,'blink_out':12,'blink_in':13,'melee_1':24,'melee_2':27,
    'melee_3':35,'ranged_fire':13,'ranged_burst':22,'reload':66,'cast_directional':28,'cast_ground':39,'cast_self':29,
    'channel_start':20,'channel_loop':48,'channel_end':18,'channel_interrupt':13,
    'charge_start':25,'charge_hold':33,'charge_release':23,'charge_cancel':18,'deploy':53,
    'uplink_start':28,'uplink_loop':51,'uplink_end':21,'uplink_cancel':16,'stun_start':23,'stun_loop':51,
    'stun_end':32,'knockback':24,'knockup_start':19,'knockup_air':33,'knockdown_front':42,'knockdown_back':47,
    'prone_front':58,'prone_back':67,'getup_front':65,'getup_back':73,'sleep_start':74,'sleep_loop':82,
    'sleep_end':62,'death_front':63,'death_back':71,'respawn':66,'greet':59,'victory':81,'defeat':77,
    'dialogue':math.ceil(ALIGN['duration_seconds']*30)
}
EVENTS = {
    'start_f':[('foot_R',.33),('foot_L',.88)],'stop_f':[('foot_L',.24),('foot_R',.66)],
    'jump_start':[('takeoff',.84)],'jump_land':[('foot_L',.05),('foot_R',.08)],
    'land_heavy':[('foot_R',.04),('foot_L',.08)],'blink_out':[('teleport',1)],'blink_in':[('foot_L',.2)],
    'ranged_fire':[('muzzle_fire',.37)],'ranged_burst':[('muzzle_fire',.23),('muzzle_fire',.49),('muzzle_fire',.73)],
    'reload':[('reload_handoff',.36),('reload_insert',.78)],'deploy':[('deploy_attach',.26),('deploy_release',.72)],
    'channel_start':[('channel_start',.87)],'channel_end':[('channel_end',.35)],'channel_interrupt':[('channel_interrupt',.08)],
    'charge_start':[('charge_start',.78)],'charge_release':[('charge_release',.4)],'charge_cancel':[('charge_cancel',.24)],
    'uplink_start':[('uplink_start',.91)],'uplink_end':[('uplink_end',.4)],'uplink_cancel':[('uplink_cancel',.16)],
    'respawn':[('restore',.64)],'knockdown_front':[('floor_contact',.79)],'knockdown_back':[('floor_contact',.85)],
    'getup_front':[('hand_plant',.25),('foot_L',.66)],'getup_back':[('hand_plant',.36),('foot_R',.72)],
    'death_front':[('floor_contact',.73)],'death_back':[('floor_contact',.79)],'dialogue':[('relief',6.79*30/DURATIONS['dialogue'])],
}
STATES = {'jump_start':('ground','air'),'jump_air':('air','air'),'jump_land':('air','ground'),
          'fall':('air','fall'),'land_heavy':('fall','ground'),'blink_out':('ground','phased'),
          'blink_in':('phased','ground'),'respawn':('dead','ground'),'knockup_start':('living','knockup'),
          'knockup_air':('knockup','knockup'),'start_f':('ground','travel'),'stop_f':('travel','ground')}


def clips():
    rows=list(csv.DictReader((ROOT/'source/generators/required_animations.csv').open()))
    for row in rows:
        name=row['id']
        form=row['form']
        family, _, variant=name.partition('_')
        steps = 1 if form=='pose' else {'walk':32,'run':22,'dash':15,'hit':12}.get(family,DURATIONS.get(name))
        if not steps:
            raise ValueError(name)
        markers=list(EVENTS.get(name,[]))
        state=STATES.get(name,('ground','ground'))
        if family in ('walk','run','sprint'):
            markers=[('foot_L',0),('foot_R',.5)]
            state=('travel','travel')
        elif family in ('turn','pivot'):
            markers=[('foot_L',.39),('foot_R',.87)]
        elif family=='melee':
            window={'1':(.38,.59),'2':(.42,.62),'3':(.49,.7)}[variant]
            markers=[('hit_open',window[0]),('hit_close',window[1]),('recovery',window[1]+.1)]
        elif family=='cast':
            markers=[('cast_release',{'ground':.66,'directional':.48,'self':.57}[variant])]
        elif family in ('sleep','stun','charge','channel','uplink'):
            state=('ground',family) if variant=='start' else (family,family if variant in ('loop','hold') else 'ground')
        elif family in ('death','dead','knockdown','prone','getup'):
            terminal='dead_'+variant if family in ('death','dead') else 'prone_'+variant
            state=(('living',terminal) if family in ('death','knockdown') else
                   (terminal,'ground') if family=='getup' else (terminal,terminal))
        elif family=='aim':
            state=('living','living')
        yield {
            'id':name,'form':form,'source_action':name,'export_file':f'export/animations/{name}.fbx',
            'export_take':name,'unreal_asset':f'/Game/Operative/Animations/{name}',
            'frame_range':[1,steps+1],'frame_count':steps+1,'fps':30,'duration_seconds':steps/30,'loop':form=='loop',
            'root_motion_policy':row['root_movement'],'nominal_speed_cm_s':{'walk':150,'run':400,'sprint':650,'dash':200/(steps/30)}.get(family,0),
            'layer':('additive_upper' if family=='hit' else 'upper' if family in ('aim','ranged') or name=='cast_directional' else 'full'),
            'entry_state':state[0],'exit_state':state[1],
            'events':[{'name':k,'frame':1+round(t*steps),'time_seconds':round(t*steps)/30} for k,t in markers],
            'behavior':row['required_behavior']
        }


def save_manifest():
    items=list(clips())
    (ROOT/'docs/animation_manifest.json').write_text(json.dumps(
        dict(schema_version=1,timing='30 Hz. Frame 1 = 0 seconds. The final sample is the clip boundary; poses repeat their sole authored transform across one sample interval for FBX.',
             aim_convention='Yaw positive anatomical right; pitch positive up. Yaw [-60,0,60], pitch [-35,0,35] in degrees.',
             clips=items),indent=2)+'\n')


if __name__=='__main__':
    save_manifest()
